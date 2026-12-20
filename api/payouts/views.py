from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from config.views import PublicView
from payouts import services
from payouts.serializers import MonthPayoutsSerializer
from tips.provider import ProviderError
from tips.serializers import PaymentResultSerializer
from tips.signature import SIGNATURE_HEADER, TIMESTAMP_HEADER, is_signed


class PayoutsView(APIView):
    def get(self, request, month):
        return Response(MonthPayoutsSerializer(services.month_payouts(month)).data)

    def post(self, request, month):
        """Pay the month, or try again what is not paid yet."""
        try:
            services.pay_month(month)
        except services.MonthNotPayable as error:
            return Response({"detail": str(error)}, status.HTTP_409_CONFLICT)
        except ProviderError:
            return Response(
                {"detail": "Payment provider unavailable."}, status.HTTP_502_BAD_GATEWAY
            )

        return Response(status=status.HTTP_204_NO_CONTENT)


class LastPayoutsView(APIView):
    """The server says which month is over: at 00:30 on the 1st, it is not."""

    def get(self, request):
        payouts = services.month_payouts(services.last_month())
        return Response(MonthPayoutsSerializer(payouts).data)


class PayoutWebhookView(PublicView):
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
            services.settle_payout(
                data["reference"], data["amount_cents"], data["outcome"], data["event_id"]
            )
        except services.UnknownPayout:
            return Response({"detail": "Unknown payout."}, status.HTTP_404_NOT_FOUND)
        except services.AmountMismatch:
            return Response({"detail": "Amount differs."}, status.HTTP_422_UNPROCESSABLE_ENTITY)

        return Response({"detail": "Received."})
