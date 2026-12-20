from datetime import date

from django.urls import path, register_converter

from team.views import (
    AttendanceView,
    DayView,
    MemberView,
    NewTeamView,
    StaffView,
    TeamView,
    ThisWeekView,
    TodayView,
    WeekView,
)
from tips.day import Shift


class DayConverter:
    """2026-12-17 in an address -> date. An impossible date is a 404."""

    # From the year 2000: the year 1 has no day before it.
    regex = "2[0-9]{3}-[0-9]{2}-[0-9]{2}"

    def to_python(self, value):
        return date.fromisoformat(value)

    def to_url(self, value):
        return value.isoformat()


class ShiftConverter:
    regex = "|".join(Shift.values)

    def to_python(self, value):
        return Shift(value)

    def to_url(self, value):
        return value


register_converter(DayConverter, "day")
register_converter(ShiftConverter, "shift")

urlpatterns = [
    path("days/today", TodayView.as_view()),
    path("days/<day:day>", DayView.as_view()),
    path("days/<day:day>/<shift:shift>/attendance/<int:member_id>", AttendanceView.as_view()),
    path("weeks/today", ThisWeekView.as_view()),
    path("weeks/<day:day>", WeekView.as_view()),
    path("members", StaffView.as_view()),
    path("members/<int:member_id>", MemberView.as_view()),
    path("teams", NewTeamView.as_view()),
    path("teams/<int:team_id>", TeamView.as_view()),
]
