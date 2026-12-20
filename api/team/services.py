from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from django.db import transaction

from team.models import Attendance, ClosedMonth, Member, Team
from team.stats import Stats, day_stats
from tips.day import Shift, shifts, today
from tips.models import Tip
from tips.services import confirmed_cents, day_tips


class UnknownMember(Exception):
    pass


class UnknownTeam(Exception):
    pass


class TeamInUse(Exception):
    """People are still in this team."""


class ArchivedMember(Exception):
    """Someone who left cannot be planned after that day."""


class MonthClosed(Exception):
    """The team was already paid for that day."""


@dataclass(frozen=True)
class ShiftPot:
    shift: Shift
    pot_cents: int

    # The whole pot when nobody is present, otherwise 0.
    unallocated_cents: int

    # Member ids.
    present: list[int]


@dataclass(frozen=True)
class DaySummary:
    day: date
    today: date
    pot_cents: int
    shifts: list[ShiftPot]
    tips: list[Tip]
    stats: Stats


def day_summary(day):
    """A day, and the totals around it.

    Shares are calculated here, never stored: they always match the tips and
    the attendance.
    """
    tips = day_tips(day)

    present = defaultdict(list)
    for attendance in Attendance.objects.filter(day=day).order_by("member_id"):
        present[attendance.shift].append(attendance.member_id)

    # A past day keeps its evening, even if the restaurant has no shifts any more.
    used = {*shifts(), *(tip.shift for tip in tips)}

    pots = []
    for shift in Shift:
        if shift not in used:
            continue

        pot_cents = confirmed_cents(tip for tip in tips if tip.shift == shift)
        unallocated_cents = 0 if present[shift] else pot_cents
        pots.append(ShiftPot(shift, pot_cents, unallocated_cents, present[shift]))

    return DaySummary(
        day=day,
        today=today(),
        pot_cents=confirmed_cents(tips),
        shifts=pots,
        tips=tips,
        stats=day_stats(day),
    )


def mark_present(member_id, day, shift):
    """Planned is present: one table, for the past and the days to come.

    Archived people are accepted until the day they left, so a mistake on a day
    they worked can be corrected.
    """
    member = _find_member(member_id)
    if not member.active and day > member.archived_on:
        raise ArchivedMember

    _check_open(day)
    Attendance.objects.get_or_create(member=member, day=day, shift=shift)


def mark_absent(member_id, day, shift):
    member = _find_member(member_id)

    _check_open(day)
    Attendance.objects.filter(member=member, day=day, shift=shift).delete()


def close_month(month):
    """Lock the planning of a month. Returns False if it was locked already."""
    _, created = ClosedMonth.objects.get_or_create(first_day=month)
    return created


def is_closed(month):
    return ClosedMonth.objects.filter(first_day=month).exists()


def closed_months():
    return set(ClosedMonth.objects.values_list("first_day", flat=True))


def _check_open(day):
    if is_closed(day.replace(day=1)):
        raise MonthClosed


@dataclass(frozen=True)
class Staff:
    today: date
    teams: list[Team]
    members: list[Member]


def staff():
    """The teams and everyone, archived people included."""
    return Staff(
        today=today(),
        teams=list(Team.objects.order_by("name")),
        members=list(Member.objects.all()),
    )


def add_member(**details):
    return Member.objects.create(**details)


def edit_member(member_id, **details):
    if not Member.objects.filter(id=member_id).update(**details):
        raise UnknownMember


@transaction.atomic
def archive_member(member_id):
    """Days worked stay. Days to come are freed, or they would still take a share."""
    member = _find_member(member_id)

    # A second call must not move the date.
    if not member.active:
        return

    member.archived_on = today()
    member.save(update_fields=["archived_on"])

    Attendance.objects.filter(member=member, day__gt=member.archived_on).delete()


def add_team(name):
    """Adding a team that exists changes nothing. "cuisine" is "Cuisine"."""
    team, _ = Team.objects.get_or_create(name__iexact=name, defaults={"name": name})
    return team


def remove_team(team_id):
    team = Team.objects.filter(id=team_id).first()
    if team is None:
        raise UnknownTeam
    if team.member_set.filter(archived_on=None).exists():
        raise TeamInUse

    team.delete()


def _find_member(member_id):
    member = Member.objects.filter(id=member_id).first()
    if member is None:
        raise UnknownMember

    return member
