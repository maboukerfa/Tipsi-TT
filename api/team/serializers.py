from rest_framework import serializers

from team.iban import VISIBLE_DIGITS, parse_iban
from team.models import Attendance, Member, Team
from tips.serializers import DayTipSerializer


class TeamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Team
        fields = ["id", "name"]

        # The service accepts a name that exists: no need to refuse it here.
        extra_kwargs = {"name": {"validators": []}}


class MemberSerializer(serializers.ModelSerializer):
    # Longer than an IBAN: people type spaces. Never sent back, only its end.
    iban = serializers.CharField(max_length=50, required=False, allow_blank=True, write_only=True)
    iban_end = serializers.SerializerMethodField()

    class Meta:
        model = Member
        fields = [
            "id",
            "first_name",
            "last_name",
            "email",
            "start_date",
            "team",
            "iban",
            "iban_end",
            "archived_on",
        ]

        # Changed by archiving only.
        read_only_fields = ["archived_on"]

        # Empty only for people added before this field existed.
        extra_kwargs = {"start_date": {"required": True, "allow_null": False}}

    def get_iban_end(self, member):
        """Empty = none yet."""
        return member.iban[-VISIBLE_DIGITS:]

    def validate_iban(self, value):
        if not value:
            return ""

        try:
            return parse_iban(value)
        except ValueError as error:
            raise serializers.ValidationError(str(error)) from error


class StaffSerializer(serializers.Serializer):
    today = serializers.DateField()
    teams = TeamSerializer(many=True)
    members = MemberSerializer(many=True)


class AttendanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Attendance
        fields = ["day", "shift"]


class PlannedMemberSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    archived_on = serializers.DateField(allow_null=True)
    team = serializers.IntegerField(allow_null=True)
    planned = AttendanceSerializer(many=True)


class WeekPlanSerializer(serializers.Serializer):
    first = serializers.DateField()
    last = serializers.DateField()
    today = serializers.DateField()
    shifts = serializers.ListField(child=serializers.CharField())
    teams = TeamSerializer(many=True)
    members = PlannedMemberSerializer(many=True)
    locked = serializers.ListField(child=serializers.DateField())


class MemberTotalSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    active = serializers.BooleanField()
    shifts = serializers.IntegerField()
    share_cents = serializers.IntegerField()


class PeriodTotalSerializer(serializers.Serializer):
    first = serializers.DateField()
    last = serializers.DateField()
    pot_cents = serializers.IntegerField()
    unallocated_cents = serializers.IntegerField()
    members = MemberTotalSerializer(many=True)


class PointSerializer(serializers.Serializer):
    first = serializers.DateField()
    cents = serializers.IntegerField()


class StatsSerializer(serializers.Serializer):
    previous_day_cents = serializers.IntegerField()
    day = PeriodTotalSerializer()
    week = PeriodTotalSerializer()
    month = PeriodTotalSerializer()
    year = PeriodTotalSerializer()
    daily = PointSerializer(many=True)
    monthly = PointSerializer(many=True)


class ShiftPotSerializer(serializers.Serializer):
    shift = serializers.CharField()
    pot_cents = serializers.IntegerField()
    unallocated_cents = serializers.IntegerField()
    present = serializers.ListField(child=serializers.IntegerField())


class DaySummarySerializer(serializers.Serializer):
    day = serializers.DateField()
    today = serializers.DateField()
    pot_cents = serializers.IntegerField()
    shifts = ShiftPotSerializer(many=True)
    tips = DayTipSerializer(many=True)
    stats = StatsSerializer()
