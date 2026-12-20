from datetime import date

from django.urls import path, register_converter

from payouts.views import LastPayoutsView, PayoutsView, PayoutWebhookView


class MonthConverter:
    """2026-11 in an address -> the first day of that month."""

    regex = "2[0-9]{3}-(?:0[1-9]|1[0-2])"

    def to_python(self, value):
        return date.fromisoformat(f"{value}-01")

    def to_url(self, value):
        return f"{value:%Y-%m}"


register_converter(MonthConverter, "month")

urlpatterns = [
    path("manager/payouts/last", LastPayoutsView.as_view()),
    path("manager/payouts/<month:month>", PayoutsView.as_view()),
    path("webhooks/payouts", PayoutWebhookView.as_view()),
]
