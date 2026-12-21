from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import DatabaseError
from django.test import TestCase
from django.utils import timezone

from tips.day import Shift
from tips.models import EventKind, Tip, TipEvent, TipStatus
from tips.provider import WEBHOOK_DEADLINE, NoAnswer, ProviderError, ProviderStatus, Report
from tips.services import AmountMismatch, request_tip, settle_missed_tips, settle_tip

LONG_AGO = WEBHOOK_DEADLINE * 2
TOKEN = "tok_test"


def add_tip(age=LONG_AGO):
    created_at = timezone.now() - age
    return Tip.objects.create(
        amount_cents=1250,
        day=created_at.date(),
        shift=Shift.MORNING,
        created_at=created_at,
        requested_at=created_at,
    )


def history(tip):
    """[(kind, outcome)], oldest first. "" when no result came with it."""
    return list(tip.events.order_by("at", "id").values_list("kind", "outcome"))


class RecordTest(TestCase):
    """Each call, webhook and reconciliation leaves one event."""

    def setUp(self):
        patcher = patch("tips.services.payment_provider")
        self.provider = patcher.start().return_value
        self.addCleanup(patcher.stop)

    def test_payment_call(self):
        key = uuid4()

        tip = request_tip(key, 1250, TOKEN)
        request_tip(key, 1250, TOKEN)

        # A retry asks again: two calls, one tip.
        self.assertEqual(history(tip), [(EventKind.REQUESTED, ""), (EventKind.REQUESTED, "")])

    def test_provider_down(self):
        self.provider.request_payment.side_effect = ProviderError
        key = uuid4()

        with self.assertRaises(ProviderError):
            request_tip(key, 1250, TOKEN)

        tip = Tip.objects.get(idempotency_key=key)
        self.assertEqual(history(tip), [(EventKind.REQUESTED, ""), (EventKind.UNREACHABLE, "")])

    def test_no_answer(self):
        self.provider.request_payment.side_effect = NoAnswer

        tip = request_tip(uuid4(), 1250, TOKEN)

        self.assertEqual(history(tip), [(EventKind.REQUESTED, ""), (EventKind.UNANSWERED, "")])

    def test_webhook_then_duplicate_then_conflict(self):
        tip = add_tip()

        settle_tip(tip.id, 1250, TipStatus.CONFIRMED)
        settle_tip(tip.id, 1250, TipStatus.CONFIRMED)
        with self.assertLogs("tips.services", "WARNING"):
            settle_tip(tip.id, 1250, TipStatus.REFUSED)

        self.assertEqual(
            history(tip),
            [
                (EventKind.WEBHOOK, TipStatus.CONFIRMED),
                (EventKind.DUPLICATE, TipStatus.CONFIRMED),
                (EventKind.CONFLICT, TipStatus.REFUSED),
            ],
        )

    def test_held(self):
        tip = add_tip()

        with self.assertRaises(AmountMismatch):
            settle_tip(tip.id, 1, TipStatus.CONFIRMED)

        self.assertEqual(history(tip), [(EventKind.MISMATCH, TipStatus.CONFIRMED)])

    def test_reconciled(self):
        tip = add_tip()
        self.provider.payment_status.return_value = Report(ProviderStatus.CONFIRMED, 1250)

        with self.assertLogs("tips.services", "WARNING"):
            settle_missed_tips()

        self.assertEqual(history(tip), [(EventKind.RECONCILED, TipStatus.CONFIRMED)])

    def test_unknown_to_provider(self):
        tip = add_tip()
        self.provider.payment_status.return_value = None

        with self.assertLogs("tips.services", "WARNING"):
            settle_missed_tips()

        self.assertEqual(history(tip), [(EventKind.UNKNOWN, TipStatus.REFUSED)])

    def test_still_pending_leaves_none(self):
        tip = add_tip()
        self.provider.payment_status.return_value = Report(ProviderStatus.PENDING, 1250)

        settle_missed_tips()

        self.assertEqual(history(tip), [])


class TogetherTest(TestCase):
    """Each event commits with the change it records, or neither does."""

    def setUp(self):
        patcher = patch("tips.services.payment_provider")
        self.provider = patcher.start().return_value
        self.addCleanup(patcher.stop)

        # As if the database failed while writing the event.
        patcher = patch.object(TipEvent.objects, "create", side_effect=DatabaseError)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.tip = add_tip()

    def test_payment_call(self):
        before = self.tip.requested_at

        with self.assertRaises(DatabaseError):
            request_tip(self.tip.idempotency_key, 1250, TOKEN)

        self.tip.refresh_from_db()
        self.assertEqual(self.tip.requested_at, before)
        self.provider.request_payment.assert_not_called()

    def test_settle(self):
        with self.assertRaises(DatabaseError):
            settle_tip(self.tip.id, 1250, TipStatus.CONFIRMED)

        self.tip.refresh_from_db()
        self.assertEqual(self.tip.status, TipStatus.PENDING)

    def test_unknown_to_provider(self):
        self.provider.payment_status.return_value = None

        with self.assertRaises(DatabaseError):
            settle_missed_tips()

        self.tip.refresh_from_db()
        self.assertEqual(self.tip.status, TipStatus.PENDING)


class EventsViewTest(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("manager"))
        self.tip = add_tip()

    def url(self, tip_id):
        return f"/api/manager/tips/{tip_id}/events"

    def test_lists_oldest_first(self):
        now = timezone.now()
        TipEvent.objects.create(
            tip=self.tip, kind=EventKind.WEBHOOK, outcome=TipStatus.CONFIRMED, at=now
        )
        TipEvent.objects.create(tip=self.tip, kind=EventKind.REQUESTED, at=now - LONG_AGO)

        response = self.client.get(self.url(self.tip.id))

        self.assertEqual(response.status_code, 200)
        events = response.json()
        self.assertEqual(
            [(event["kind"], event["outcome"]) for event in events],
            [("REQUESTED", None), ("WEBHOOK", "CONFIRMED")],
        )
        self.assertIn("at", events[0])

    def test_tip_older_than_the_log(self):
        self.assertEqual(self.client.get(self.url(self.tip.id)).json(), [])

    def test_unknown_tip(self):
        self.assertEqual(self.client.get(self.url(uuid4())).status_code, 404)

    def test_needs_login(self):
        self.client.logout()

        self.assertIn(self.client.get(self.url(self.tip.id)).status_code, [401, 403])
