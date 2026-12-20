from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class PublicView(APIView):
    """A view open to anyone.

    It ignores the session on purpose. Otherwise a logged-in manager who tips
    from the same browser would be asked for a CSRF token.
    """

    authentication_classes = []
    permission_classes = [AllowAny]


class HealthView(PublicView):
    def get(self, request):
        return Response({"status": "ok"})
