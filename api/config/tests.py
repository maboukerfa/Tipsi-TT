from django.test import SimpleTestCase
from django.urls import get_resolver
from rest_framework.permissions import IsAuthenticated

PUBLIC = {
    "api/health",
    "api/tips",
    "api/tips/<uuid:tip_id>",
    "api/webhooks/payments",
    "api/webhooks/payouts",
    "api/session",
    "api/login",
}


def routes(patterns, prefix=""):
    for entry in patterns:
        route = prefix + str(entry.pattern)
        if hasattr(entry, "url_patterns"):
            yield from routes(entry.url_patterns, route)
            continue

        yield route, entry.callback.cls


class AccessTest(SimpleTestCase):
    def test_every_other_route_needs_login(self):
        """A new public route must be added to PUBLIC, so on purpose."""
        found = dict(routes(get_resolver().url_patterns))

        self.assertLessEqual(PUBLIC, found.keys())
        for route in found.keys() - PUBLIC:
            with self.subTest(route):
                self.assertEqual(found[route].permission_classes, [IsAuthenticated])
