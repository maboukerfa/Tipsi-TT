"""Once a month, the restaurant pays each person their share.

close the month, save what everyone is owed
and which tips it is made of                    one transaction
                   |
     send each payout to the provider           outside of it
                   |
        CONFIRMED or REFUSED                    by webhook, later
"""

import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import models, transaction
from django.utils import timezone

from payouts.models import Payout, PayoutStatus
from team.models import Member
from team.services import close_month, closed_months, is_closed
from team.stats import month_presence, month_total, unstaffed_shifts
from tips.day import Shift, today
from tips.models import ReceivedEvent, Tip
from tips.provider import WEBHOOK_DEADLINE, ProviderError, ProviderStatus, payment_provider
from tips.services import confirmed_cents, confirmed_tips, count_pending_tips, tip_months

logger = logging.getLogger(__name__)


class MonthNotPayable(Exception):
    """The message says why."""


class UnknownPayout(Exception):
    pass


class AmountMismatch(Exception):
    """The provider reports another amount than ours."""


class MonthState(models.TextChoices):
    RUNNING = "RUNNING"
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class TipMark(models.TextChoices):
    """Did the team get this tip?"""

    PAID = "PAID"
    PARTLY = "PARTLY"
    DUE = "DUE"

    # Confirmed after the month was closed: in no payout.
    LATE = "LATE"


@dataclass(frozen=True)
class MarkedTip:
    tip: Tip
    mark: TipMark

    # Member ids.
    paid_to: list[int]
    owed_to: list[int]


@dataclass(frozen=True)
class MonthPayouts:
    month: date
    state: MonthState
    pot_cents: int
    paid_cents: int

    # Confirmed after the month was closed: nobody is paid for it.
    late_cents: int

    unstaffed: list[tuple[date, Shift]]

    # They block closing, so 0 once closed.
    pending_tips: int
    payouts: list[Payout]

    # Empty until the month is closed.
    tips: list[MarkedTip]

    # Other months to pay. The page opens on the last one only, so an older
    # one is easy to forget.
    unpaid_months: list[date]


def last_month():
    """The last one that is over."""
    return (today().replace(day=1) - timedelta(days=1)).replace(day=1)


def month_payouts(month):
    """Until the month is closed, the payouts are an estimate and are not saved."""
    total = month_total(month)
    if not is_closed(month):
        return MonthPayouts(
            month=month,
            state=MonthState.OPEN if _is_over(total) else MonthState.RUNNING,
            pot_cents=total.pot_cents,
            paid_cents=0,
            late_cents=0,
            unstaffed=unstaffed_shifts(month),
            pending_tips=count_pending_tips(total.first, total.last),
            payouts=_owed(month, total),
            tips=[],
            unpaid_months=_unpaid_months(besides=month),
        )

    saved = Payout.objects.filter(month=month).select_related("member")
    payouts = list(saved.order_by("-amount_cents", "member__first_name", "member_id"))
    confirmed = [payout for payout in payouts if payout.status == PayoutStatus.CONFIRMED]
    return MonthPayouts(
        month=month,
        state=MonthState.CLOSED,
        pot_cents=total.pot_cents,
        paid_cents=_sum(confirmed),
        late_cents=total.pot_cents - _sum(payouts),
        unstaffed=[],
        pending_tips=0,
        payouts=payouts,
        tips=_marked_tips(total, payouts),
        unpaid_months=_unpaid_months(besides=month),
    )


def _unpaid_months(besides):
    """Over, with confirmed tips, never paid. Oldest first."""
    running = today().replace(day=1)
    closed = closed_months()
    return [month for month in tip_months(before=running) if month not in closed | {besides}]


def _marked_tips(total, payouts):
    """Nothing to update when someone is paid: the mark follows the payouts."""
    by_id = {payout.id: payout for payout in payouts}
    paid_to, owed_to = defaultdict(list), defaultdict(list)

    links = Payout.tips.through.objects.filter(payout__in=payouts).order_by("id")
    for payout_id, tip_id in links.values_list("payout_id", "tip_id"):
        payout = by_id[payout_id]
        side = paid_to if payout.status == PayoutStatus.CONFIRMED else owed_to
        side[tip_id].append(payout.member_id)

    return [
        MarkedTip(tip, _mark(paid_to[tip.id], owed_to[tip.id]), paid_to[tip.id], owed_to[tip.id])
        for tip in confirmed_tips(total.first, total.last)
    ]


def _mark(paid_to, owed_to):
    if paid_to:
        return TipMark.PARTLY if owed_to else TipMark.PAID

    return TipMark.DUE if owed_to else TipMark.LATE


def pay_month(month):
    """Close the month, then send what is not paid yet. Safe to call again."""
    _close(month)

    unpaid = Payout.objects.filter(month=month).exclude(status=PayoutStatus.CONFIRMED)
    for payout in unpaid.select_related("member").order_by("id"):
        _send(payout)


@transaction.atomic
def _close(month):
    # First, so a second click waits here, then finds the saved amounts.
    if not close_month(month):
        return

    total = month_total(month)
    if not _is_over(total):
        raise MonthNotPayable("This month is not over.")
    # Confirmed after closing, it would be in no payout.
    if count_pending_tips(total.first, total.last) > 0:
        raise MonthNotPayable("Some tips are still pending.")
    if total.pot_cents == 0:
        raise MonthNotPayable("No tips this month.")
    if total.unallocated_cents > 0:
        raise MonthNotPayable("Some tips have nobody to share them.")

    _link_tips(Payout.objects.bulk_create(_owed(month, total)), total)


def _link_tips(payouts, total):
    """Write down which tips each payout is made of: those of the shifts they worked."""
    tips = confirmed_tips(total.first, total.last)

    # A webhook may confirm a tip between the two reads. It would look paid
    # without being in any amount, so cancel everything and let the manager retry.
    if confirmed_cents(tips) != total.pot_cents:
        raise MonthNotPayable("A tip was just confirmed.")

    payout_of = {payout.member_id: payout for payout in payouts}
    present = month_presence(total.first)
    link = Payout.tips.through
    link.objects.bulk_create(
        link(payout=payout_of[member_id], tip=tip)
        for tip in tips
        for member_id in present[tip.day, tip.shift]
    )


def _send(payout):
    """Never in a transaction: the webhook must find the payout."""
    if payout.status != PayoutStatus.PENDING:
        # No account yet. This must not stop the others from being paid.
        if not payout.member.iban:
            return

        if not Payout.objects.start(payout.id, payout.member.iban):
            return

        payout.refresh_from_db()

    # Pending already: same reference again, so the provider pays once.
    payment_provider().request_payout(payout.reference, payout.amount_cents, payout.iban)


def settle_payout(reference, amount_cents, outcome, event_id=None):
    """Apply the provider's result. The first one wins, a replay changes nothing.

    event_id: the webhook's, the same at every delivery. Seen: skipped.
    """
    payout = Payout.objects.filter(reference=reference).first()
    if payout is None:
        raise UnknownPayout

    # A refusal moved no money: its amount does not matter.
    if payout.amount_cents != amount_cents and outcome != PayoutStatus.REFUSED:
        raise AmountMismatch

    # Noted with the settle or not at all, as for a tip.
    with transaction.atomic():
        if event_id is not None and not ReceivedEvent.objects.first_time(event_id):
            return

        settled = Payout.objects.settle(reference, outcome)

    if settled:
        return

    payout.refresh_from_db()
    if payout.status != outcome:
        logger.warning("Payout %s is %s, ignored a late %s", reference, payout.status, outcome)


def settle_missed_payouts():
    """Same as settle_missed_tips, for payouts.

    created_at is when the month was closed, not when this try was sent: a payout
    sent again may be asked about early. The provider then answers PENDING.

    Unknown to the provider, it stays pending, unlike a tip: "Verser" may be
    sending it right now, and a refusal would let the next click pay it again.

    Returns how many got no usable answer: the next run asks again.
    """
    stale = Payout.objects.filter(
        status=PayoutStatus.PENDING, created_at__lt=timezone.now() - WEBHOOK_DEADLINE
    )
    provider = payment_provider()
    unanswered = 0

    for payout in stale:
        # One bad answer must not stop the others.
        try:
            report = provider.payout_status(payout.reference)
        except ProviderError as error:
            logger.error(
                "Payout %s: no usable answer from the provider: %s", payout.reference, error
            )
            unanswered += 1
            continue

        if report is None or report.status == ProviderStatus.PENDING:
            continue

        try:
            settle_payout(payout.reference, report.amount_cents, report.status)
        except AmountMismatch:
            logger.error(
                "Payout %s: the provider says %s cents", payout.reference, report.amount_cents
            )
            continue

        logger.warning(
            "Payout %s: webhook missed, the provider says %s", payout.reference, report.status
        )

    return unanswered


def _is_over(total):
    return total.last < today()


def _owed(month, total):
    members = Member.objects.in_bulk()
    return [
        Payout(month=month, member=members[share.id], amount_cents=share.share_cents)
        for share in total.members
        if share.share_cents > 0
    ]


def _sum(payouts):
    return sum(payout.amount_cents for payout in payouts)
