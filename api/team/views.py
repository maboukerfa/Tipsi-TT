"""Manager only: settings.py locks every view that is not a PublicView."""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from team import services
from team.planning import week_plan
from team.serializers import (
    DaySummarySerializer,
    MemberSerializer,
    StaffSerializer,
    TeamSerializer,
    WeekPlanSerializer,
)
from tips.day import today


class DayView(APIView):
    def get(self, request, day):
        return Response(DaySummarySerializer(services.day_summary(day)).data)


class TodayView(APIView):
    """The server says which day it is: at 00:30 the browser is a day ahead."""

    def get(self, request):
        return Response(DaySummarySerializer(services.day_summary(today())).data)


class WeekView(APIView):
    def get(self, request, day):
        return Response(WeekPlanSerializer(week_plan(day)).data)


class ThisWeekView(APIView):
    def get(self, request):
        return Response(WeekPlanSerializer(week_plan(today())).data)


class AttendanceView(APIView):
    def put(self, request, day, shift, member_id):
        try:
            services.mark_present(member_id, day, shift)
        except services.UnknownMember:
            return _unknown_member()
        except services.ArchivedMember:
            return Response({"detail": "This person is archived."}, status.HTTP_409_CONFLICT)
        except services.MonthClosed:
            return _month_closed()

        return Response(status=status.HTTP_204_NO_CONTENT)

    def delete(self, request, day, shift, member_id):
        try:
            services.mark_absent(member_id, day, shift)
        except services.UnknownMember:
            return _unknown_member()
        except services.MonthClosed:
            return _month_closed()

        return Response(status=status.HTTP_204_NO_CONTENT)


class StaffView(APIView):
    def get(self, request):
        return Response(StaffSerializer(services.staff()).data)

    def post(self, request):
        form = MemberSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        member = services.add_member(**form.validated_data)

        return Response(MemberSerializer(member).data, status.HTTP_201_CREATED)


class MemberView(APIView):
    def put(self, request, member_id):
        form = MemberSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            services.edit_member(member_id, **form.validated_data)
        except services.UnknownMember:
            return _unknown_member()

        return Response(status=status.HTTP_204_NO_CONTENT)

    def delete(self, request, member_id):
        try:
            services.archive_member(member_id)
        except services.UnknownMember:
            return _unknown_member()

        return Response(status=status.HTTP_204_NO_CONTENT)


class NewTeamView(APIView):
    def post(self, request):
        form = TeamSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        team = services.add_team(form.validated_data["name"])

        return Response(TeamSerializer(team).data, status.HTTP_201_CREATED)


class TeamView(APIView):
    def delete(self, request, team_id):
        try:
            services.remove_team(team_id)
        except services.UnknownTeam:
            return Response({"detail": "Unknown team."}, status.HTTP_404_NOT_FOUND)
        except services.TeamInUse:
            return Response({"detail": "This team has members."}, status.HTTP_409_CONFLICT)

        return Response(status=status.HTTP_204_NO_CONTENT)


def _month_closed():
    return Response({"detail": "This month is already paid."}, status.HTTP_409_CONFLICT)


def _unknown_member():
    return Response({"detail": "Unknown member."}, status.HTTP_404_NOT_FOUND)
