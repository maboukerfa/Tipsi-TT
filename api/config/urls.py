from django.urls import path

from config.views import HealthView

urlpatterns = [
    path("api/health", HealthView.as_view()),
]
