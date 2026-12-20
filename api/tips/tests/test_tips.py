from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import IntegrityError, connection
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from tips.day import Shift
from tips.models import Tip, TipStatus
from tips.provider import NoAnswer, ProviderError

JSON = "application/json"
KEY_HEADER = "Idempotency-Key"
TOKEN = "tok_test"


class NewTipTest(TestCase):
    def setUp(self):
        patcher = patch("tips.services.payment_provider")
        self.request_payment = patcher.start().return_value.request_payment
        self.addCleanup(patcher.stop)

        self.key = uuid4()

    def post(self, client=None, key=None, **changes):
        data = {"amount_cents": 1250, "token": TOKEN} | changes
        headers = {KEY_HEADER: str(key or self.key)}
        return (client or self.client).post("/api/tips", data, content_type=JSON, headers=headers)

    def test_is_pending_and_asks_provider(self):
        response = self.post()

        self.assertEqual(response.status_code, 202)
        tip = Tip.objects.get()
        self.assertEqual(
            response.json(), {"id": str(tip.id), "amount_cents": 1250, "status": "PENDING"}
        )
        self.request_payment.assert_called_once_with(tip.id, 1250, TOKEN)

    def test_never_takes_a_card(self):
        # The card goes to the provider, never here.
        data = {"amount_cents": 1250, "card": "card_ok"}
        response = self.client.post(
            "/api/tips", data, content_type=JSON, headers={KEY_HEADER: str(self.key)}
        )

        self.assertEqual(response.status_code, 400)
        self.request_payment.assert_not_called()

    def test_server_makes_the_id(self):
        # The key never becomes the ID: the provider and the address see only ours.
        tip_id = self.post().json()["id"]

        self.assertNotEqual(tip_id, str(self.key))
        self.assertEqual(Tip.objects.get(id=tip_id).idempotency_key, self.key)

    def test_double_click_gives_one_tip(self):
        first = self.post()
        response = self.post()

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["id"], first.json()["id"])
        self.assertEqual(Tip.objects.count(), 1)

    def test_another_key_is_another_tip(self):
        self.post()
        self.post(key=uuid4())

        self.assertEqual(Tip.objects.count(), 2)

    def test_needs_a_key(self):
        for key in ["", "nope", "1234"]:
            with self.subTest(key):
                headers = {KEY_HEADER: key} if key else {}
                data = {"amount_cents": 1250, "token": TOKEN}
                response = self.client.post("/api/tips", data, content_type=JSON, headers=headers)
                self.assertEqual(response.status_code, 400)

        self.assertEqual(Tip.objects.count(), 0)

    def test_id_in_the_body_is_ignored(self):
        # A browser cannot choose the ID: it is also the provider's reference.
        chosen = uuid4()

        self.post(id=str(chosen))

        self.assertFalse(Tip.objects.filter(id=chosen).exists())

    def test_same_key_other_amount_is_refused(self):
        self.post()
        response = self.post(amount_cents=2000)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(Tip.objects.get().amount_cents, 1250)

    def test_settled_tip_is_not_paid_again(self):
        self.post()
        Tip.objects.update(status=TipStatus.CONFIRMED)

        response = self.post()

        self.assertEqual(response.json()["status"], "CONFIRMED")
        self.request_payment.assert_called_once()

    def test_refused_meanwhile_is_not_charged(self):
        # The reconciler refuses the tip after the retry read it as pending.
        self.post()
        get_or_create = Tip.objects.get_or_create

        def refuse_after_read(**kwargs):
            found, created = get_or_create(**kwargs)
            Tip.objects.settle(found.id, TipStatus.REFUSED)
            return found, created

        with patch.object(Tip.objects, "get_or_create", refuse_after_read):
            response = self.post()

        self.assertEqual(response.json()["status"], "REFUSED")
        self.request_payment.assert_called_once()

    def test_accepts_limits(self):
        for cents in [100, 50_000]:
            with self.subTest(cents):
                response = self.post(key=uuid4(), amount_cents=cents)
                self.assertEqual(response.status_code, 202)

    def test_refuses_bad_amounts(self):
        for amount in [99, 50_001, -1250, 12.5, 1250.0, "1250", True, None]:
            with self.subTest(amount):
                self.assertEqual(self.post(amount_cents=amount).status_code, 400)

        self.assertEqual(Tip.objects.count(), 0)

    def test_provider_down_then_retry(self):
        self.request_payment.side_effect = ProviderError
        self.assertEqual(self.post().status_code, 502)
        self.assertEqual(Tip.objects.get().status, TipStatus.PENDING)

        self.request_payment.side_effect = None
        self.assertEqual(self.post().status_code, 202)
        self.assertEqual(Tip.objects.count(), 1)

    def test_no_answer_stays_pending(self):
        # The provider may have charged: an error would invite a second tip.
        self.request_payment.side_effect = NoAnswer

        response = self.post()

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["status"], TipStatus.PENDING)
        self.assertEqual(Tip.objects.get().status, TipStatus.PENDING)

    def test_logged_in_manager_can_tip(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(User.objects.create_user("manager"))

        self.assertEqual(self.post(browser).status_code, 202)


class OrderTest(TransactionTestCase):
    def test_tip_is_committed_before_provider_call(self):
        def check(reference, amount_cents, token):
            self.assertFalse(connection.in_atomic_block)
            self.assertTrue(Tip.objects.filter(id=reference).exists())

        with patch("tips.services.payment_provider") as provider:
            provider.return_value.request_payment.side_effect = check
            data = {"amount_cents": 1250, "token": TOKEN}
            headers = {KEY_HEADER: str(uuid4())}
            response = self.client.post("/api/tips", data, content_type=JSON, headers=headers)

        self.assertEqual(response.status_code, 202)


class TipTest(TestCase):
    def test_shows_status(self):
        now = timezone.now()
        tip = Tip.objects.create(
            id=uuid4(), amount_cents=500, day=now.date(), shift=Shift.MORNING, created_at=now
        )

        response = self.client.get(f"/api/tips/{tip.id}")

        self.assertEqual(
            response.json(), {"id": str(tip.id), "amount_cents": 500, "status": "PENDING"}
        )

    def test_unknown(self):
        self.assertEqual(self.client.get(f"/api/tips/{uuid4()}").status_code, 404)

    def test_database_refuses_bad_amount(self):
        now = timezone.now()
        with self.assertRaises(IntegrityError):
            Tip.objects.create(
                id=uuid4(), amount_cents=99, day=now.date(), shift=Shift.MORNING, created_at=now
            )
