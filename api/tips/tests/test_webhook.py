import hashlib
import hmac
import json
import time
from threading import Barrier, Thread
from unittest.mock import patch
from uuid import uuid4

from django.db import DatabaseError, connection
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from tips import services
from tips.day import Shift
from tips.models import EventKind, Tip, TipStatus

SECRET = "test-secret"
JSON = "application/json"

# Past the 5 minutes allowed.
SIX_MINUTES = 6 * 60


def now_seconds():
    return int(time.time())


def sign(body, timestamp):
    return hmac.new(SECRET.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()


@override_settings(PSP_WEBHOOK_SECRET=SECRET)
class WebhookTest(TestCase):
    def setUp(self):
        now = timezone.now()
        self.tip = Tip.objects.create(
            id=uuid4(), amount_cents=1250, day=now.date(), shift=Shift.MORNING, created_at=now
        )
        self.event_id = uuid4()

    def send(self, signature=None, timestamp=None, **changes):
        event = {
            "event_id": str(self.event_id),
            "reference": str(self.tip.id),
            "amount_cents": 1250,
            "outcome": "CONFIRMED",
        }
        body = json.dumps(event | changes).encode()
        timestamp = now_seconds() if timestamp is None else timestamp
        signature = sign(body, timestamp) if signature is None else signature
        return self.send_raw(body, timestamp, signature)

    def send_raw(self, body, timestamp, signature):
        return self.client.post(
            "/api/webhooks/payments",
            body,
            content_type=JSON,
            headers={"X-Psp-Timestamp": str(timestamp), "X-Psp-Signature": signature},
        )

    def assert_status(self, status):
        self.tip.refresh_from_db()
        self.assertEqual(self.tip.status, status)

    def test_confirms(self):
        self.assertEqual(self.send().status_code, 200)

        self.assert_status(TipStatus.CONFIRMED)
        self.assertIsNotNone(self.tip.settled_at)

    def test_refuses(self):
        self.assertEqual(self.send(outcome="REFUSED").status_code, 200)

        self.assert_status(TipStatus.REFUSED)

    def test_replay_changes_nothing(self):
        self.send()
        self.tip.refresh_from_db()
        settled_at = self.tip.settled_at

        self.assertEqual(self.send().status_code, 200)

        self.assert_status(TipStatus.CONFIRMED)
        self.assertEqual(self.tip.settled_at, settled_at)

    def test_first_result_wins(self):
        self.send(outcome="REFUSED")

        # Another result is another event.
        with self.assertLogs("tips.services", "WARNING"):
            response = self.send(outcome="CONFIRMED", event_id=str(uuid4()))
            self.assertEqual(response.status_code, 200)

        self.assert_status(TipStatus.REFUSED)

    def test_forged_signature(self):
        for signature in ["", "0" * 64, "é"]:
            with self.subTest(signature):
                self.assertEqual(self.send(signature).status_code, 401)

        self.assert_status(TipStatus.PENDING)

    def test_needs_an_event_id(self):
        body = json.dumps(
            {"reference": str(self.tip.id), "amount_cents": 1250, "outcome": "CONFIRMED"}
        ).encode()
        timestamp = now_seconds()

        self.assertEqual(self.send_raw(body, timestamp, sign(body, timestamp)).status_code, 400)
        self.assert_status(TipStatus.PENDING)

    def test_same_event_is_skipped(self):
        # Seen before: answered without touching the tip.
        self.send()

        with patch.object(Tip.objects, "settle") as settle:
            self.assertEqual(self.send().status_code, 200)

        settle.assert_not_called()
        kinds = list(self.tip.events.order_by("at", "id").values_list("kind", flat=True))
        self.assertEqual(kinds, [EventKind.WEBHOOK, EventKind.DUPLICATE])

    def test_failed_event_is_not_kept(self):
        # Not applied: the provider's retry must get through.
        with patch.object(Tip.objects, "settle", side_effect=DatabaseError):
            with self.assertRaises(DatabaseError):
                services.settle_tip(self.tip.id, 1250, TipStatus.CONFIRMED, event_id=self.event_id)

        self.assertEqual(self.send().status_code, 200)
        self.assert_status(TipStatus.CONFIRMED)

    def test_changed_body(self):
        """A true signature does not cover another body."""
        body = json.dumps(
            {"reference": str(self.tip.id), "amount_cents": 1250, "outcome": "REFUSED"}
        ).encode()

        timestamp = now_seconds()
        response = self.send_raw(
            body.replace(b"REFUSED", b"CONFIRMED"), timestamp, sign(body, timestamp)
        )

        self.assertEqual(response.status_code, 401)
        self.assert_status(TipStatus.PENDING)

    def test_out_of_time(self):
        """A captured webhook cannot be replayed later, nor signed for later."""
        for offset in [-SIX_MINUTES, SIX_MINUTES]:
            with self.subTest(offset):
                self.assertEqual(self.send(timestamp=now_seconds() + offset).status_code, 401)

        self.assert_status(TipStatus.PENDING)

    def test_within_time(self):
        # A retry or a slow network: still fine.
        self.assertEqual(self.send(timestamp=now_seconds() - 60).status_code, 200)

        self.assert_status(TipStatus.CONFIRMED)

    def test_changed_timestamp(self):
        """A true signature does not cover another time."""
        body = json.dumps(
            {"reference": str(self.tip.id), "amount_cents": 1250, "outcome": "CONFIRMED"}
        ).encode()
        timestamp = now_seconds() - SIX_MINUTES

        response = self.send_raw(body, now_seconds(), sign(body, timestamp))

        self.assertEqual(response.status_code, 401)
        self.assert_status(TipStatus.PENDING)

    def test_bad_timestamp(self):
        # "²" passes str.isdigit() but not int().
        for timestamp in ["", "abc", "1.5", "²"]:
            with self.subTest(timestamp):
                self.assertEqual(self.send(timestamp=timestamp).status_code, 401)

        self.assert_status(TipStatus.PENDING)

    def test_wrong_amount(self):
        # Money moved for an amount we did not ask: held for a human. Pending,
        # it would block its month's payouts forever.
        self.assertEqual(self.send(amount_cents=1).status_code, 422)

        self.assert_status(TipStatus.HELD)

    def test_refusal_with_wrong_amount(self):
        # No money moved: the amount does not matter.
        self.assertEqual(self.send(amount_cents=1, outcome="REFUSED").status_code, 200)

        self.assert_status(TipStatus.REFUSED)

    def test_unknown_tip(self):
        self.assertEqual(self.send(reference=str(uuid4())).status_code, 404)

    def test_malformed(self):
        for changes in [
            {"amount_cents": 1250.0},
            {"amount_cents": "1250"},
            {"outcome": "PENDING"},
            {"reference": "nope"},
        ]:
            with self.subTest(changes):
                self.assertEqual(self.send(**changes).status_code, 400)

        self.assert_status(TipStatus.PENDING)

    def test_arrives_before_provider_call_returns(self):
        def settle_at_once(reference, amount_cents, token):
            self.assertEqual(self.send(reference=str(reference)).status_code, 200)

        with patch("tips.services.payment_provider") as provider:
            provider.return_value.request_payment.side_effect = settle_at_once
            response = self.client.post(
                "/api/tips",
                {"amount_cents": 1250, "token": "tok_test"},
                content_type=JSON,
                headers={"Idempotency-Key": str(uuid4())},
            )

        self.assertEqual(Tip.objects.get(id=response.json()["id"]).status, TipStatus.CONFIRMED)


@override_settings(PSP_WEBHOOK_SECRET=SECRET)
class ConcurrentWebhookTest(TransactionTestCase):
    """Each webhook runs in its own thread, so on its own database connection."""

    def test_one_result_wins(self):
        now = timezone.now()
        tip = Tip.objects.create(
            id=uuid4(), amount_cents=1250, day=now.date(), shift=Shift.MORNING, created_at=now
        )
        outcomes = [TipStatus.CONFIRMED, TipStatus.REFUSED]

        # Both read the tip as pending before either writes. Checking the
        # status in Python, then saving, would let both win.
        both_read = Barrier(len(outcomes), timeout=5)
        find_tip = services.find_tip

        def find_then_wait(tip_id):
            found = find_tip(tip_id)
            both_read.wait()
            return found

        codes = []

        def deliver(outcome):
            event = {
                "event_id": str(uuid4()),
                "reference": str(tip.id),
                "amount_cents": 1250,
                "outcome": outcome,
            }
            body = json.dumps(event).encode()
            timestamp = now_seconds()
            try:
                response = Client().post(
                    "/api/webhooks/payments",
                    body,
                    content_type=JSON,
                    headers={
                        "X-Psp-Timestamp": str(timestamp),
                        "X-Psp-Signature": sign(body, timestamp),
                    },
                )
                codes.append(response.status_code)
            finally:
                # Left open, it keeps the test database from being dropped.
                connection.close()

        threads = [Thread(target=deliver, args=[outcome]) for outcome in outcomes]
        with (
            patch("tips.services.find_tip", find_then_wait),
            self.assertLogs("tips.services", "WARNING") as logs,
        ):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

        self.assertEqual(codes, [200, 200])

        # One won, the other was told it came late.
        tip.refresh_from_db()
        self.assertIn(tip.status, outcomes)
        loser = next(outcome for outcome in outcomes if outcome != tip.status)
        self.assertEqual(len(logs.records), 1)
        self.assertIn(f"ignored a late {loser}", logs.output[0])
