from django.contrib.auth import authenticate, login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import LoginSerializer


@method_decorator(ensure_csrf_cookie, name="dispatch")
class SessionView(APIView):
    """Says if the manager is logged in, and sets the CSRF cookie."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"authenticated": request.user.is_authenticated})


# REST Framework checks CSRF only for logged-in users, so ask for it here.
# Otherwise another site could log the manager into someone else's account.
@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        form = LoginSerializer(data=request.data)
        form.is_valid(raise_exception=True)

        user = authenticate(request, **form.validated_data)
        if user is None:
            return Response({"detail": "Wrong username or password."}, status.HTTP_401_UNAUTHORIZED)

        login(request, user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class LogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)
