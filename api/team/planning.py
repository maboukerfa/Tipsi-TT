"""Who works when, for a week."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models import Q

from team.models import Attendance, ClosedMonth, Member, Team
from tips.day import Shift, shifts, today, week_of


@dataclass(frozen=True)
class PlannedMember:
    id: int
    name: str
    archived_on: date | None
    team: int | None
    planned: list[Attendance]


@dataclass(frozen=True)
class WeekPlan:
    first: date
    last: date
    today: date
    shifts: list[Shift]
    teams: list[Team]
    members: list[PlannedMember]

    # Days of a month already paid.
    locked: list[date]


def week_plan(day):
    """Everyone who was in the team that week, even if they left since."""
    first, last = week_of(day)
    members = Member.objects.filter(Q(archived_on=None) | Q(archived_on__gte=first))

    planned = defaultdict(list)
    for attendance in Attendance.objects.filter(day__range=(first, last)).order_by("day", "id"):
        planned[attendance.member_id].append(attendance)

    return WeekPlan(
        first=first,
        last=last,
        today=today(),
        shifts=shifts(),
        teams=list(Team.objects.order_by("name")),
        members=[
            PlannedMember(
                member.id, member.name, member.archived_on, member.team_id, planned[member.id]
            )
            for member in members
        ],
        locked=_locked_days(first),
    )


def _locked_days(monday):
    days = [monday + timedelta(days=offset) for offset in range(7)]

    # A week can be in two months, and only one of them paid.
    months = {day.replace(day=1) for day in days}
    rows = ClosedMonth.objects.filter(first_day__in=months)
    closed = set(rows.values_list("first_day", flat=True))
    return [day for day in days if day.replace(day=1) in closed]
