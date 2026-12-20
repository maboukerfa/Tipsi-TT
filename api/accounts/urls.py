from django.urls import path

from accounts.views import LoginView, LogoutView, SessionView

urlpatterns = [
    path("session", SessionView.as_view()),
    path("login", LoginView.as_view()),
    path("logout", LogoutView.as_view()),
]
