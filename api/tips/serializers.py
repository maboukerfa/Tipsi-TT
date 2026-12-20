from rest_framework import serializers

from tips.models import MAX_CENTS, MIN_CENTS, Tip, TipEvent, TipStatus


class CentsField(serializers.IntegerField):
    """Whole cents only. The parent class also takes "1250" and 1250.0."""

    def to_internal_value(self, data):
        # type() and not isinstance(): True is an int in Python.
        if type(data) is not int:
            self.fail("invalid")

        return super().to_internal_value(data)


class NewTipSerializer(serializers.Serializer):
    amount_cents = CentsField(min_value=MIN_CENTS, max_value=MAX_CENTS)

    # The provider made it from the card, in the browser: we never see the card.
    token = serializers.CharField(max_length=100)


class TipSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tip
        fields = ["id", "amount_cents", "status"]


class PaymentResultSerializer(serializers.Serializer):
    # The same at every delivery of one result: the second one is skipped.
    event_id = serializers.UUIDField()
    reference = serializers.UUIDField()
    amount_cents = CentsField()
    outcome = serializers.ChoiceField([TipStatus.CONFIRMED, TipStatus.REFUSED])


class TipEventSerializer(serializers.ModelSerializer):
    # None rather than "": most events carry no result.
    outcome = serializers.SerializerMethodField()

    class Meta:
        model = TipEvent
        fields = ["kind", "outcome", "at"]

    def get_outcome(self, event):
        return event.outcome or None


class DayTipSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tip
        fields = ["id", "amount_cents", "status", "shift", "created_at"]
