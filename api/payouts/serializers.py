from rest_framework import serializers

from team.iban import VISIBLE_DIGITS


class PayoutSerializer(serializers.Serializer):
    member = serializers.IntegerField(source="member_id")
    name = serializers.CharField(source="member.name")
    account_end = serializers.SerializerMethodField()
    amount_cents = serializers.IntegerField()
    status = serializers.CharField()

    def get_account_end(self, payout):
        """Enough to recognise the account. Empty = none yet."""
        return payout.account[-VISIBLE_DIGITS:]


class MarkedTipSerializer(serializers.Serializer):
    id = serializers.UUIDField(source="tip.id")
    day = serializers.DateField(source="tip.day")
    shift = serializers.CharField(source="tip.shift")
    created_at = serializers.DateTimeField(source="tip.created_at")
    amount_cents = serializers.IntegerField(source="tip.amount_cents")
    mark = serializers.CharField()
    paid_to = serializers.ListField(child=serializers.IntegerField())
    owed_to = serializers.ListField(child=serializers.IntegerField())


class MonthPayoutsSerializer(serializers.Serializer):
    month = serializers.DateField(format="%Y-%m")
    state = serializers.CharField()
    pot_cents = serializers.IntegerField()
    paid_cents = serializers.IntegerField()
    late_cents = serializers.IntegerField()
    unstaffed = serializers.SerializerMethodField()
    pending_tips = serializers.IntegerField()
    payouts = PayoutSerializer(many=True)
    tips = MarkedTipSerializer(many=True)
    unpaid_months = serializers.ListField(child=serializers.DateField(format="%Y-%m"))

    def get_unstaffed(self, payouts):
        return [{"day": day, "shift": shift} for day, shift in payouts.unstaffed]
