"""Totals per week, month and year."""

from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import product

from team.models import Attendance, Member
from team.split import split_pot
from tips.day import Shift, today, week_of
from tips.services import shift_pots

ONE_DAY = timedelta(days=1)


@dataclass(frozen=True)
class MemberTotal:
    id: int
    name: str
    active: bool
    shifts: int
    share_cents: int


@dataclass(frozen=True)
class PeriodTotal:
    first: date
    last: date
    pot_cents: int
    unallocated_cents: int
    members: list[MemberTotal]


@dataclass(frozen=True)
class Point:
    """One dot of the chart. For a month, `first` is its first day."""

    first: date
    cents: int


@dataclass(frozen=True)
class Stats:
    previous_day_cents: int
    day: PeriodTotal
    week: PeriodTotal
    month: PeriodTotal
    year: PeriodTotal
    daily: list[Point]
    monthly: list[Point]


def day_stats(day):
    """Totals of a day, and of the week, month and year around it.

    A total adds up the shares of each shift. Splitting the whole month at once
    would give another result: people do not all work the same shifts.
    """
    week, month, year = week_of(day), _month(day), _year(day)

    # One read for everything. A week can start the year before.
    first = min(week[0], year[0], day - ONE_DAY)
    last = max(week[1], year[1])
    pots = shift_pots(first, last)
    present = _present_by_shift(first, last)
    members = list(Member.objects.all())

    def total(period):
        return _total(period, pots, present, members)

    return Stats(
        previous_day_cents=_pot((day - ONE_DAY, day - ONE_DAY), pots),
        day=total((day, day)),
        week=total(week),
        month=total(month),
        year=total(year),
        daily=[Point(day, _pot((day, day), pots)) for day in _days(week)],
        monthly=[
            Point(start, _pot(_month(start), pots))
            for start in (date(day.year, number, 1) for number in range(1, 13))
        ],
    )


def month_total(day):
    """What each person is owed for the month of this day."""
    period = _month(day)
    members = list(Member.objects.all())
    return _total(period, shift_pots(*period), _present_by_shift(*period), members)


def month_presence(day):
    """Who worked on each shift of the month, {(day, shift): [member ids]}."""
    return _present_by_shift(*_month(day))


def unstaffed_shifts(day):
    """Shifts of the month with tips, but nobody to share them."""
    period = _month(day)
    pots = shift_pots(*period)
    present = _present_by_shift(*period)
    return [slot for slot in product(_days(period), Shift) if slot in pots and not present[slot]]


def _total(period, pots, present, members):
    worked = defaultdict(int)
    shares = defaultdict(int)
    for day, shift in product(_days(period), Shift):
        split = split_pot(pots.get((day, shift), 0), present[day, shift], day)
        for member_id, cents in split.items():
            worked[member_id] += 1
            shares[member_id] += cents

    pot_cents = _pot(period, pots)
    totals = [
        MemberTotal(member.id, member.name, member.active, worked[member.id], shares[member.id])
        for member in members
        if member.active or worked[member.id]
    ]

    return PeriodTotal(
        first=period[0],
        last=period[1],
        pot_cents=pot_cents,
        unallocated_cents=pot_cents - sum(shares.values()),
        # Stable sort: equal shares stay in name order.
        members=sorted(totals, key=lambda member: -member.share_cents),
    )


def _pot(period, pots):
    return sum(pots.get(slot, 0) for slot in product(_days(period), Shift))


def _present_by_shift(first, last):
    """Shifts to come are planned, not worked: they do not count yet."""
    rows = Attendance.objects.filter(day__range=(first, min(last, today())))

    present = defaultdict(list)
    for day, shift, member_id in rows.values_list("day", "shift", "member_id"):
        present[day, shift].append(member_id)

    return present


def _days(period):
    first, last = period
    return [first + timedelta(days=offset) for offset in range((last - first).days + 1)]


def _month(day):
    return day.replace(day=1), day.replace(day=monthrange(day.year, day.month)[1])


def _year(day):
    return date(day.year, 1, 1), date(day.year, 12, 31)
