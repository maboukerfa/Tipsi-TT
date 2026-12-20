from django.urls import include, path

from config.views import HealthView

urlpatterns = [
    path("api/health", HealthView.as_view()),
    path("api/", include("accounts.urls")),
    path("api/", include("tips.urls")),
    path("api/manager/", include("team.urls")),
    path("api/", include("payouts.urls")),
]
