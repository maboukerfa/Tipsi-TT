from uuid import UUID

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from config.views import PublicView
from tips import services
from tips.provider import ProviderError
from tips.serializers import (
    NewTipSerializer,
    PaymentResultSerializer,
    TipEventSerializer,
    TipSerializer,
)
from tips.signature import SIGNATURE_HEADER, TIMESTAMP_HEADER, is_signed

# Made by the browser, once per tip: a retry sends the same one.
IDEMPOTENCY_HEADER = "Idempotency-Key"


class NewTipView(PublicView):
    def post(self, request):
        try:
            key = UUID(request.headers.get(IDEMPOTENCY_HEADER, ""))
        except ValueError:
            return Response(
                {"detail": f"{IDEMPOTENCY_HEADER} must be a UUID."}, status.HTTP_400_BAD_REQUEST
            )

        form = NewTipSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data

        try:
            tip = services.request_tip(key, data["amount_cents"], data["token"])
        except services.AmountConflict:
            return Response(
                {"detail": "This tip exists with another amount."}, status.HTTP_409_CONFLICT
            )
        except ProviderError:
            return Response(
                {"detail": "Payment provider unavailable."}, status.HTTP_502_BAD_GATEWAY
            )

        return Response(TipSerializer(tip).data, status.HTTP_202_ACCEPTED)


class TipView(PublicView):
    def get(self, request, tip_id):
        try:
            tip = services.find_tip(tip_id)
        except services.UnknownTip:
            return Response({"detail": "Unknown tip."}, status.HTTP_404_NOT_FOUND)

        return Response(TipSerializer(tip).data)


class PaymentWebhookView(PublicView):
    """Called by the provider. The signature replaces the login."""

    def post(self, request):
        # Raw bytes, before parsing: that is what the provider signed.
        timestamp = request.headers.get(TIMESTAMP_HEADER, "")
        if not is_signed(request.body, timestamp, request.headers.get(SIGNATURE_HEADER, "")):
            return Response({"detail": "Bad signature."}, status.HTTP_401_UNAUTHORIZED)

        form = PaymentResultSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data

        try:
            services.settle_tip(
                data["reference"], data["amount_cents"], data["outcome"], event_id=data["event_id"]
            )
        except services.UnknownTip:
            return Response({"detail": "Unknown tip."}, status.HTTP_404_NOT_FOUND)
        except services.AmountMismatch:
            return Response({"detail": "Amount differs."}, status.HTTP_422_UNPROCESSABLE_ENTITY)

        return Response({"detail": "Received."})


class TipEventsView(APIView):
    """A tip's history, for the manager."""

    def get(self, request, tip_id):
        try:
            events = services.tip_events(tip_id)
        except services.UnknownTip:
            return Response({"detail": "Unknown tip."}, status.HTTP_404_NOT_FOUND)

        return Response(TipEventSerializer(events, many=True).data)
