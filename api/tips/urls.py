from django.urls import path

from tips.views import NewTipView, PaymentWebhookView, TipEventsView, TipView

urlpatterns = [
    path("tips", NewTipView.as_view()),
    path("tips/<uuid:tip_id>", TipView.as_view()),
    path("webhooks/payments", PaymentWebhookView.as_view()),
    path("manager/tips/<uuid:tip_id>/events", TipEventsView.as_view()),
]
