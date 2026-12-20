from django.contrib.auth.models import User
from django.test import Client, TestCase

JSON = "application/json"
TODAY = "/api/manager/days/today"
WEB = "http://localhost:3000"


class LoginTest(TestCase):
    """Goes through the same steps as the browser, CSRF check included."""

    def setUp(self):
        User.objects.create_user("gerant", password="secret")
        self.browser = Client(enforce_csrf_checks=True)

    def post(self, path, data=None, origin=WEB):
        cookie = self.browser.cookies.get("csrftoken")
        headers = {"Origin": origin, "X-CSRFToken": cookie.value if cookie else ""}
        return self.browser.post(path, data or {}, content_type=JSON, headers=headers)

    def login(self, password="secret", **options):
        credentials = {"username": "gerant", "password": password}
        return self.post("/api/login", credentials, **options)

    def is_logged_in(self):
        return self.browser.get("/api/session").json()["authenticated"]

    def test_login_then_logout(self):
        self.assertFalse(self.is_logged_in())
        self.assertEqual(self.browser.get(TODAY).status_code, 403)

        self.assertEqual(self.login().status_code, 204)
        self.assertTrue(self.is_logged_in())
        self.assertEqual(self.browser.get(TODAY).status_code, 200)

        self.assertEqual(self.post("/api/logout").status_code, 204)
        self.assertFalse(self.is_logged_in())
        self.assertEqual(self.browser.get(TODAY).status_code, 403)

    def test_wrong_password(self):
        self.is_logged_in()

        self.assertEqual(self.login("wrong").status_code, 401)
        self.assertFalse(self.is_logged_in())

    def test_missing_field(self):
        self.is_logged_in()

        self.assertEqual(self.post("/api/login", {"username": "gerant"}).status_code, 400)

    def test_login_needs_csrf_token(self):
        # No call to /api/session, so no cookie.
        self.assertEqual(self.login().status_code, 403)

    def test_login_from_another_site(self):
        self.is_logged_in()

        self.assertEqual(self.login(origin="http://evil.example").status_code, 403)
