from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.utils import timezone

from tips.day import Shift
from tips.models import Tip, TipStatus
from tips.provider import WEBHOOK_DEADLINE, ProviderError, ProviderStatus, Report
from tips.services import request_tip, settle_missed_tips, settle_tip

LONG_AGO = WEBHOOK_DEADLINE * 2


class SettleMissedTipsTest(TestCase):
    """The webhook never came: the app asks the provider."""

    def setUp(self):
        patcher = patch("tips.services.payment_provider")
        self.payment_status = patcher.start().return_value.payment_status
        self.addCleanup(patcher.stop)

        self.payment_status.return_value = Report(ProviderStatus.CONFIRMED, 1250)

    def add_tip(self, age=LONG_AGO, status=TipStatus.PENDING):
        created_at = timezone.now() - age
        return Tip.objects.create(
            id=uuid4(),
            amount_cents=1250,
            status=status,
            day=created_at.date(),
            shift=Shift.MORNING,
            created_at=created_at,
            requested_at=created_at,
        )

    def status(self, tip):
        tip.refresh_from_db()
        return tip.status

    def test_settles_as_the_provider_says(self):
        for outcome in [ProviderStatus.CONFIRMED, ProviderStatus.REFUSED]:
            with self.subTest(outcome):
                tip = self.add_tip()
                self.payment_status.return_value = Report(outcome, 1250)

                settle_missed_tips()

                self.assertEqual(self.status(tip), outcome)
                self.payment_status.assert_called_with(tip.id)

    def test_leaves_recent_and_settled_tips(self):
        # Recent: the webhook may still come.
        self.add_tip(age=WEBHOOK_DEADLINE / 2)
        self.add_tip(status=TipStatus.REFUSED)

        settle_missed_tips()

        self.payment_status.assert_not_called()

    def test_keeps_pending_until_done(self):
        tip = self.add_tip()
        self.payment_status.return_value = Report(ProviderStatus.PENDING, 1250)

        settle_missed_tips()

        self.assertEqual(self.status(tip), TipStatus.PENDING)

    def test_refuses_what_never_reached_the_provider(self):
        # Nobody was charged. Pending, it would be asked about at every run.
        tip = self.add_tip()
        self.payment_status.return_value = None

        settle_missed_tips()

        self.assertEqual(self.status(tip), TipStatus.REFUSED)

    def test_leaves_a_tip_being_retried(self):
        # The customer retries after a 502 while the reconciler asks: the
        # provider does not know it yet, but is about to charge.
        tip = self.add_tip()

        def retry_meanwhile(tip_id):
            request_tip(tip.idempotency_key, 1250, "tok_test")
            return None

        self.payment_status.side_effect = retry_meanwhile

        settle_missed_tips()

        self.assertEqual(self.status(tip), TipStatus.PENDING)
        settle_tip(tip.id, 1250, TipStatus.CONFIRMED)
        self.assertEqual(self.status(tip), TipStatus.CONFIRMED)

    def test_other_amount_is_held(self):
        # Same check as the webhook. Held, it blocks no payout. The other tips
        # are still settled.
        wrong, right = self.add_tip(), self.add_tip()
        self.payment_status.side_effect = lambda tip_id: Report(
            ProviderStatus.CONFIRMED, 999 if tip_id == wrong.id else 1250
        )

        settle_missed_tips()

        self.assertEqual(self.status(wrong), TipStatus.HELD)
        self.assertEqual(self.status(right), TipStatus.CONFIRMED)

    def test_refusal_with_other_amount(self):
        tip = self.add_tip()
        self.payment_status.return_value = Report(ProviderStatus.REFUSED, 999)

        settle_missed_tips()

        self.assertEqual(self.status(tip), TipStatus.REFUSED)

    def test_provider_down(self):
        # Counted, not raised: the payouts must still be asked about.
        tip = self.add_tip()
        self.payment_status.side_effect = ProviderError("down")

        with self.assertLogs("tips.services", "ERROR"):
            self.assertEqual(settle_missed_tips(), 1)

        self.assertEqual(self.status(tip), TipStatus.PENDING)

    def test_one_bad_answer_stops_nothing(self):
        # A 5xx or an unreadable answer about one tip.
        bad, good = self.add_tip(), self.add_tip()

        def answer(tip_id):
            if tip_id == bad.id:
                raise ProviderError("unreadable answer")
            return Report(ProviderStatus.CONFIRMED, 1250)

        self.payment_status.side_effect = answer

        with self.assertLogs("tips.services", "ERROR"):
            self.assertEqual(settle_missed_tips(), 1)

        self.assertEqual(self.status(bad), TipStatus.PENDING)
        self.assertEqual(self.status(good), TipStatus.CONFIRMED)
