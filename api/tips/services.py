import logging

from django.db import transaction
from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from tips.day import business_day, shift_at
from tips.models import EventKind, ReceivedEvent, Tip, TipEvent, TipStatus
from tips.provider import (
    WEBHOOK_DEADLINE,
    NoAnswer,
    ProviderError,
    ProviderStatus,
    payment_provider,
)

logger = logging.getLogger(__name__)


class UnknownTip(Exception):
    pass


class AmountConflict(Exception):
    """This tip ID is already used for another amount."""


class AmountMismatch(Exception):
    """The provider reports another amount than ours."""


def request_tip(key, amount_cents, token):
    """Record the tip, then ask the provider for the payment.

    In this order, and never in one transaction: the webhook must find the tip
    even if it arrives before the provider call returns. The same key gives the
    same tip, so a retry is charged once.
    """
    now = timezone.now()
    tip, _ = Tip.objects.get_or_create(
        idempotency_key=key,
        defaults={
            "amount_cents": amount_cents,
            "day": business_day(now),
            "shift": shift_at(now),
            "created_at": now,
        },
    )

    if tip.amount_cents != amount_cents:
        raise AmountConflict

    # Noted before the call, so the reconciler leaves it alone. Settled
    # meanwhile: not charged again.
    if not _mark_requested(tip.id):
        tip.refresh_from_db()
        return tip

    # A retry asks again. The provider knows the reference, so it charges once.
    # After the commit: the call never holds the tip's row lock.
    try:
        payment_provider().request_payment(tip.id, tip.amount_cents, token)
    except NoAnswer:
        # Maybe charged: pending, until the webhook or the reconciler says.
        _record(tip.id, EventKind.UNANSWERED)
    except ProviderError:
        _record(tip.id, EventKind.UNREACHABLE)
        raise

    return tip


def _mark_requested(tip_id):
    """requested_at and its REQUESTED event, committed together.

    Before the call: its webhook may come before the call returns.
    """
    with transaction.atomic():
        if not Tip.objects.mark_requested(tip_id):
            return False

        _record(tip_id, EventKind.REQUESTED)
        return True


def find_tip(tip_id):
    tip = Tip.objects.filter(id=tip_id).first()
    if tip is None:
        raise UnknownTip

    return tip


def settle_tip(tip_id, amount_cents, outcome, by=EventKind.WEBHOOK, event_id=None):
    """Apply the provider's result. The first one wins, a replay changes nothing.

    by: who brought it, the webhook or the reconciler. Kept in the tip's history.
    event_id: the webhook's, the same at every delivery. Seen: skipped.
    """
    tip = find_tip(tip_id)

    # A refusal moved no money: its amount does not matter. Money moved for
    # another amount: held, so a human checks it and its month can be paid.
    if tip.amount_cents != amount_cents and outcome != TipStatus.REFUSED:
        _hold(tip.id)
        raise AmountMismatch

    # Noted with the settle or not at all: a failure lets the retry through.
    with transaction.atomic():
        if event_id is not None and not ReceivedEvent.objects.first_time(event_id):
            _record(tip_id, EventKind.DUPLICATE, outcome)
            return

        _settle(tip, outcome, by)


def _settle(tip, outcome, by):
    # The status still decides: the reconciler's results carry no event ID.
    if Tip.objects.settle(tip.id, outcome):
        _record(tip.id, by, outcome)
        return

    tip.refresh_from_db()
    if tip.status == outcome:
        _record(tip.id, EventKind.DUPLICATE, outcome)
        return

    logger.warning("Tip %s is %s, ignored a late %s", tip.id, tip.status, outcome)
    _record(tip.id, EventKind.CONFLICT, outcome)


def settle_missed_tips():
    """Ask the provider about tips pending past the webhook deadline.

    Their webhook was lost, if the app was down while the provider retried.
    Returns how many got no usable answer: the next run asks again.
    """
    cutoff = timezone.now() - WEBHOOK_DEADLINE
    stale = Tip.objects.filter(status=TipStatus.PENDING, requested_at__lt=cutoff)
    provider = payment_provider()
    unanswered = 0

    for tip in stale:
        # A 5xx or an unreadable answer about one tip must not stop the others,
        # nor the payouts after them.
        try:
            report = provider.payment_status(tip.id)
        except ProviderError as error:
            logger.error("Tip %s: no usable answer from the provider: %s", tip.id, error)
            unanswered += 1
            continue

        # Never reached the provider: nobody was charged. If the customer
        # retried while we asked, requested_at moved and this does nothing.
        if report is None:
            if _refuse_unknown(tip.id, cutoff):
                logger.warning("Tip %s: unknown to the provider, refused", tip.id)
            continue

        if report.status == ProviderStatus.PENDING:
            continue

        # Same checks as the webhook.
        try:
            settle_tip(tip.id, report.amount_cents, report.status, EventKind.RECONCILED)
        except AmountMismatch:
            logger.error("Tip %s: the provider says %s cents", tip.id, report.amount_cents)
            continue

        logger.warning("Tip %s: webhook missed, the provider says %s", tip.id, report.status)

    return unanswered


def tip_events(tip_id):
    """The tip's history, oldest first."""
    tip = find_tip(tip_id)
    return list(tip.events.order_by("at", "id"))


def _hold(tip_id):
    """HELD and its MISMATCH event, committed together. Held already: nothing."""
    with transaction.atomic():
        if Tip.objects.settle(tip_id, TipStatus.HELD):
            _record(tip_id, EventKind.MISMATCH, TipStatus.CONFIRMED)


def _refuse_unknown(tip_id, cutoff):
    """The refusal and its UNKNOWN event, committed together."""
    with transaction.atomic():
        if not Tip.objects.filter(requested_at__lt=cutoff).settle(tip_id, TipStatus.REFUSED):
            return False

        _record(tip_id, EventKind.UNKNOWN, TipStatus.REFUSED)
        return True


def _record(tip_id, kind, outcome=""):
    # Call it in the transaction of the change it records: both commit, or
    # neither. UNREACHABLE and UNANSWERED change nothing, so they stand alone.
    TipEvent.objects.create(tip_id=tip_id, kind=kind, outcome=outcome)


def day_tips(day):
    # The ID settles ties, so the list never jumps between two refreshes.
    return list(Tip.objects.filter(day=day).order_by("-created_at", "id"))


def confirmed_cents(tips):
    """Takes the list on screen, so the pot always matches the tips shown."""
    return sum(tip.amount_cents for tip in tips if tip.status == TipStatus.CONFIRMED)


def confirmed_tips(first, last):
    """Newest first."""
    confirmed = Tip.objects.filter(status=TipStatus.CONFIRMED, day__range=(first, last))
    return list(confirmed.order_by("-created_at", "id"))


def count_pending_tips(first, last):
    return Tip.objects.filter(status=TipStatus.PENDING, day__range=(first, last)).count()


def tip_months(before):
    """First days of the months with a confirmed tip before that day, oldest first."""
    confirmed = Tip.objects.filter(status=TipStatus.CONFIRMED, day__lt=before)
    months = confirmed.annotate(month=TruncMonth("day")).values_list("month", flat=True)
    return list(months.order_by("month").distinct())


def shift_pots(first, last):
    """Confirmed cents, {(day, shift): cents}. Shifts without tips are left out."""
    confirmed = Tip.objects.filter(status=TipStatus.CONFIRMED, day__range=(first, last))
    rows = confirmed.values_list("day", "shift").annotate(Sum("amount_cents"))
    return {(day, shift): cents for day, shift, cents in rows}
