import hashlib
import hmac
import json
import time
from datetime import date, timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import Client, override_settings
from django.utils import timezone

from payouts.models import Payout, PayoutStatus
from payouts.services import last_month, settle_missed_payouts
from team.models import Attendance, ClosedMonth, Member
from team.tests.test_team import ManagerTestCase
from tips.day import Shift, today
from tips.models import Tip, TipStatus
from tips.provider import WEBHOOK_DEADLINE, ProviderError, ProviderStatus, Report
from tips.services import AmountMismatch, confirmed_tips, settle_tip

SECRET = "test-secret"
JSON = "application/json"
OCTOBER = date(2026, 10, 1)
NOVEMBER = date(2026, 11, 1)
DAY = date(2026, 11, 14)
ANA_IBAN = "FR7699999000010000000018933"
BOB_IBAN = "FR7699999000010000000024559"


class FakeProvider:
    """Remembers what it is asked to pay. Can stop working."""

    def __init__(self):
        self.received = []
        self.works_for = None

        # {reference: Report}, what it answers when asked.
        self.reports = {}

    def request_payout(self, reference, amount_cents, iban):
        if self.works_for == 0:
            raise ProviderError("down")
        if self.works_for is not None:
            self.works_for -= 1

        self.received.append((reference, amount_cents, iban))

    def payout_status(self, reference):
        if self.works_for == 0:
            raise ProviderError("down")

        # An error stored as the report: a bad answer about this one only.
        report = self.reports.get(reference)
        if isinstance(report, ProviderError):
            raise report

        return report


@override_settings(PSP_WEBHOOK_SECRET=SECRET)
class PayoutTestCase(ManagerTestCase):
    """€10.01 shared by Ana and Bob in November. Both have an account."""

    def setUp(self):
        super().setUp()
        Member.objects.filter(id=self.ana.id).update(iban=ANA_IBAN)
        Member.objects.filter(id=self.bob.id).update(iban=BOB_IBAN)
        self.add_tip(1001, day=DAY)
        self.set_present(self.ana, self.bob, day=DAY)

        self.provider = FakeProvider()
        patcher = patch("payouts.services.payment_provider", return_value=self.provider)
        patcher.start()
        self.addCleanup(patcher.stop)

    def get(self, month="2026-11"):
        return self.client.get(f"/api/manager/payouts/{month}").json()

    def pay(self, month="2026-11"):
        return self.client.post(f"/api/manager/payouts/{month}").status_code

    def payout(self, member):
        return Payout.objects.get(member=member)

    def statuses(self):
        return {row["name"]: row["status"] for row in self.get()["payouts"]}

    def send(self, signature=None, **changes):
        body = json.dumps(changes).encode()
        timestamp = int(time.time())
        signed = hmac.new(
            SECRET.encode(), f"{timestamp}.".encode() + body, hashlib.sha256
        ).hexdigest()
        return Client().post(
            "/api/webhooks/payouts",
            body,
            content_type=JSON,
            headers={
                "X-Psp-Timestamp": str(timestamp),
                "X-Psp-Signature": signed if signature is None else signature,
            },
        )

    def settle(self, member, outcome="CONFIRMED", **changes):
        payout = self.payout(member)
        event = {
            "event_id": str(uuid4()),
            "reference": str(payout.reference),
            "amount_cents": payout.amount_cents,
        }
        return self.send(**(event | {"outcome": outcome} | changes))


class SettleMissedTest(PayoutTestCase):
    """The webhook never came: the app asks the provider."""

    def setUp(self):
        super().setUp()
        self.pay()
        Payout.objects.update(created_at=timezone.now() - WEBHOOK_DEADLINE * 2)

    def report(self, member, outcome, amount_cents=None):
        payout = self.payout(member)
        self.provider.reports[payout.reference] = Report(
            outcome, amount_cents or payout.amount_cents
        )

    def test_settles_as_the_provider_says(self):
        self.report(self.ana, ProviderStatus.CONFIRMED)
        self.report(self.bob, ProviderStatus.REFUSED)

        settle_missed_payouts()

        self.assertEqual(self.statuses(), {"Ana": "CONFIRMED", "Bob": "REFUSED"})

    def test_leaves_recent_payouts(self):
        Payout.objects.update(created_at=timezone.now())
        self.report(self.ana, ProviderStatus.CONFIRMED)

        settle_missed_payouts()

        self.assertEqual(self.statuses(), {"Ana": "PENDING", "Bob": "PENDING"})

    def test_keeps_pending_without_a_result(self):
        # Ana: not done yet. Bob: never reached the provider, and unlike a tip
        # not refused. "Verser" may be sending it right now: a refusal would
        # let the next click pay him again, under a new reference.
        self.report(self.ana, ProviderStatus.PENDING)

        settle_missed_payouts()

        self.assertEqual(self.statuses(), {"Ana": "PENDING", "Bob": "PENDING"})

    def test_other_amount_stays_pending(self):
        self.report(self.ana, ProviderStatus.CONFIRMED, amount_cents=1)
        self.report(self.bob, ProviderStatus.CONFIRMED)

        settle_missed_payouts()

        self.assertEqual(self.statuses(), {"Ana": "PENDING", "Bob": "CONFIRMED"})

    def test_one_bad_answer_stops_nothing(self):
        self.provider.reports[self.payout(self.ana).reference] = ProviderError("unreadable")
        self.report(self.bob, ProviderStatus.CONFIRMED)

        with self.assertLogs("payouts.services", "ERROR"):
            self.assertEqual(settle_missed_payouts(), 1)

        self.assertEqual(self.statuses(), {"Ana": "PENDING", "Bob": "CONFIRMED"})

    def test_command_asks_payouts_when_tips_fail(self):
        # Before, a bad answer about one tip skipped every payout, at every run.
        self.add_tip(800, TipStatus.PENDING, day=DAY)
        Tip.objects.update(requested_at=timezone.now() - WEBHOOK_DEADLINE * 2)
        self.report(self.ana, ProviderStatus.CONFIRMED)

        with patch("tips.services.payment_provider") as tips_provider:
            tips_provider.return_value.payment_status.side_effect = ProviderError("5xx")
            with self.assertLogs("tips.services", "ERROR"), self.assertRaises(CommandError):
                call_command("reconcile")

        self.assertEqual(self.statuses()["Ana"], "CONFIRMED")

    def test_command(self):
        self.report(self.ana, ProviderStatus.CONFIRMED)

        call_command("reconcile")

        self.assertEqual(self.statuses()["Ana"], "CONFIRMED")

    def test_command_with_provider_down(self):
        self.provider.works_for = 0

        with self.assertRaises(CommandError):
            call_command("reconcile")


class PayTest(PayoutTestCase):
    def test_estimate_saves_nothing(self):
        month = self.get()

        self.assertEqual((month["month"], month["state"]), ("2026-11", "OPEN"))
        self.assertEqual((month["pot_cents"], month["paid_cents"]), (1001, 0))
        self.assertEqual(sorted(row["amount_cents"] for row in month["payouts"]), [500, 501])
        self.assertEqual({row["account_end"] for row in month["payouts"]}, {"8933", "4559"})
        self.assertFalse(Payout.objects.exists())

    def test_pays_everyone_their_share(self):
        self.assertEqual(self.pay(), 204)

        self.assertEqual({iban for _, _, iban in self.provider.received}, {ANA_IBAN, BOB_IBAN})
        self.assertEqual(sum(cents for _, cents, _ in self.provider.received), 1001)
        self.assertEqual(self.statuses(), {"Ana": "PENDING", "Bob": "PENDING"})

        # The copy kept on each payout is encrypted too.
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT iban FROM {Payout._meta.db_table}")
            stored = " ".join(iban for (iban,) in cursor.fetchall())
        self.assertNotIn(ANA_IBAN, stored)
        self.assertNotIn(BOB_IBAN, stored)

        self.settle(self.ana)
        self.settle(self.bob)

        month = self.get()
        self.assertEqual((month["state"], month["paid_cents"]), ("CLOSED", 1001))
        self.assertEqual(self.statuses(), {"Ana": "CONFIRMED", "Bob": "CONFIRMED"})

    def test_same_amounts_as_the_statistics(self):
        self.add_tip(777, day=DAY + timedelta(days=1), shift=Shift.EVENING)
        self.set_present(
            self.ana, self.bob, self.chloe, day=DAY + timedelta(days=1), shift=Shift.EVENING
        )
        shown = {
            member["name"]: member["share_cents"]
            for member in self.get_day(DAY)["stats"]["month"]["members"]
        }

        self.pay()

        rows = self.get()["payouts"]
        self.assertEqual({row["name"]: row["amount_cents"] for row in rows}, shown)

    def test_second_click_pays_nobody_twice(self):
        self.pay()
        self.settle(self.ana)
        self.assertEqual(self.pay(), 204)

        # Ana is paid: not sent again. Bob is pending: same reference.
        references = [reference for reference, _, _ in self.provider.received]
        self.assertEqual(len(references), 3)
        self.assertEqual(references.count(self.payout(self.ana).reference), 1)
        self.assertEqual(references.count(self.payout(self.bob).reference), 2)
        self.assertEqual(Payout.objects.count(), 2)

    def test_two_clicks_at_once_start_one(self):
        self.pay()
        payout = self.payout(self.ana)

        # The other click read the payout before it was sent.
        self.assertFalse(Payout.objects.start(payout.id, ANA_IBAN))
        self.assertEqual(self.payout(self.ana).reference, payout.reference)

    def test_missing_iban_does_not_stop_the_others(self):
        Member.objects.filter(id=self.ana.id).update(iban="")

        self.assertEqual(self.pay(), 204)
        self.assertEqual(self.statuses(), {"Ana": "DUE", "Bob": "PENDING"})

        Member.objects.filter(id=self.ana.id).update(iban=ANA_IBAN)
        self.pay()
        self.assertEqual(self.statuses(), {"Ana": "PENDING", "Bob": "PENDING"})

    def test_refused_then_paid_on_another_account(self):
        self.pay()
        refused = self.payout(self.ana)
        self.settle(self.ana, "REFUSED")
        self.assertEqual(self.statuses()["Ana"], "REFUSED")

        Member.objects.filter(id=self.ana.id).update(iban=BOB_IBAN)
        self.pay()
        payout = self.payout(self.ana)

        self.assertNotEqual(payout.reference, refused.reference)
        self.assertEqual((payout.iban, payout.amount_cents), (BOB_IBAN, refused.amount_cents))
        self.assertEqual(self.settle(self.ana).status_code, 200)
        self.assertEqual(self.statuses()["Ana"], "CONFIRMED")

    def test_provider_stops_halfway(self):
        self.provider.works_for = 1

        self.assertEqual(self.pay(), 502)
        self.assertEqual(self.get()["state"], "CLOSED")

        # Bob's request may have arrived, so it keeps its reference.
        self.assertEqual(self.statuses(), {"Ana": "PENDING", "Bob": "PENDING"})

        self.provider.works_for = None
        self.assertEqual(self.pay(), 204)

        paid = {reference: iban for reference, _, iban in self.provider.received}
        self.assertEqual(sorted(paid.values()), [ANA_IBAN, BOB_IBAN])

    def test_unfinished_month(self):
        self.add_tip(1000, day=today())
        self.set_present(self.ana, day=today())
        month = f"{today():%Y-%m}"

        self.assertEqual(self.get(month)["state"], "RUNNING")
        self.assertEqual(self.pay(month), 409)
        self.assertFalse(ClosedMonth.objects.exists())

    def test_tips_without_anyone(self):
        self.add_tip(300, day=DAY, shift=Shift.EVENING)

        self.assertEqual(self.get()["unstaffed"], [{"day": str(DAY), "shift": "EVENING"}])
        self.assertEqual(self.pay(), 409)
        self.assertFalse(ClosedMonth.objects.exists())
        self.assertEqual(self.provider.received, [])

    def test_pending_tip(self):
        """Confirmed after closing, it would be in no payout."""
        tip = self.add_tip(800, TipStatus.PENDING, day=DAY)

        self.assertEqual(self.pay(), 409)
        self.assertFalse(ClosedMonth.objects.exists())
        self.assertEqual(self.provider.received, [])

        Tip.objects.filter(id=tip.id).update(status=TipStatus.REFUSED)
        self.assertEqual(self.pay(), 204)

    def test_held_tip_blocks_nothing(self):
        # Confirmed for another amount: held for a human, in no payout.
        tip = self.add_tip(800, TipStatus.PENDING, day=DAY)
        with self.assertRaises(AmountMismatch):
            settle_tip(tip.id, 1, TipStatus.CONFIRMED)

        self.assertEqual(self.pay(), 204)
        self.assertEqual(sum(cents for _, cents, _ in self.provider.received), 1001)

    def test_counts_pending_tips(self):
        # Shown before "Verser", so the refusal is no surprise.
        self.add_tip(800, TipStatus.PENDING, day=DAY)

        self.assertEqual(self.get()["pending_tips"], 1)

    def test_month_without_tips(self):
        self.assertEqual(self.pay("2026-10"), 409)
        self.assertFalse(ClosedMonth.objects.exists())

    def test_late_tip_is_shown(self):
        """The amounts are final, but the money must not vanish silently."""
        self.pay()
        self.add_tip(250, day=DAY)

        month = self.get()
        self.assertEqual((month["pot_cents"], month["late_cents"]), (1251, 250))
        self.assertEqual(sum(row["amount_cents"] for row in month["payouts"]), 1001)

    def test_archived_person_is_paid(self):
        self.client.delete(f"/api/manager/members/{self.ana.id}")

        self.pay()

        self.assertEqual(self.statuses()["Ana"], "PENDING")

    def test_bad_months(self):
        for month in ["2026-13", "2026-00", "2026-1", "november", "1999-11"]:
            with self.subTest(month):
                self.assertEqual(self.client.get(f"/api/manager/payouts/{month}").status_code, 404)

    def test_last_month(self):
        for day, month in [
            (date(2026, 12, 17), NOVEMBER),
            (date(2026, 12, 1), NOVEMBER),
            (date(2027, 1, 31), date(2026, 12, 1)),
        ]:
            with self.subTest(day), patch("payouts.services.today", return_value=day):
                self.assertEqual(last_month(), month)
                last = self.client.get("/api/manager/payouts/last").json()
                self.assertEqual(last["month"], f"{month:%Y-%m}")

    def test_needs_login(self):
        for call in [Client().get, Client().post]:
            self.assertEqual(call("/api/manager/payouts/2026-11").status_code, 403)

        self.assertFalse(Payout.objects.exists())


class MarkTest(PayoutTestCase):
    """Saturday morning, €10.01: Ana and Bob. Saturday evening, €6.00: Ana alone."""

    def setUp(self):
        super().setUp()
        self.evening = self.add_tip(600, day=DAY, shift=Shift.EVENING)
        self.set_present(self.ana, day=DAY, shift=Shift.EVENING)

    def marks(self):
        """{cents: (mark, paid to, owed to)}"""
        return {
            tip["amount_cents"]: (tip["mark"], tip["paid_to"], tip["owed_to"])
            for tip in self.get()["tips"]
        }

    def test_marked_at_each_payout(self):
        ana, bob = self.ana.id, self.bob.id
        self.assertEqual(self.marks(), {})

        self.pay()
        self.assertEqual(self.marks(), {1001: ("DUE", [], [ana, bob]), 600: ("DUE", [], [ana])})

        self.settle(self.ana)
        self.assertEqual(self.marks(), {1001: ("PARTLY", [ana], [bob]), 600: ("PAID", [ana], [])})

        self.settle(self.bob)
        self.assertEqual(self.marks(), {1001: ("PAID", [ana, bob], []), 600: ("PAID", [ana], [])})

    def test_refusal_does_not_mark(self):
        self.pay()
        self.settle(self.ana, "REFUSED")

        self.assertEqual(self.marks()[600], ("DUE", [], [self.ana.id]))

    def test_second_click_marks_once(self):
        self.pay()
        self.pay()

        self.assertEqual(Payout.tips.through.objects.count(), 3)

    def test_late_tip_is_in_no_payout(self):
        self.pay()
        self.add_tip(250, day=DAY)

        self.assertEqual(self.marks()[250], ("LATE", [], []))
        self.assertEqual(self.get()["late_cents"], 250)

    def test_only_confirmed_tips(self):
        # A pending one cannot be there: see test_pending_tip.
        self.add_tip(700, TipStatus.REFUSED, day=DAY)
        self.pay()

        self.assertEqual(self.marks().keys(), {1001, 600})

    def test_tip_confirmed_while_closing(self):
        """It is not in the amounts, so it must not look paid: nothing is closed."""

        def confirm_one_more(*period):
            self.add_tip(900, day=DAY)
            return confirmed_tips(*period)

        with patch("payouts.services.confirmed_tips", side_effect=confirm_one_more):
            self.assertEqual(self.pay(), 409)

        self.assertFalse(ClosedMonth.objects.exists())
        self.assertFalse(Payout.objects.exists())
        self.assertEqual(self.provider.received, [])


class LockTest(PayoutTestCase):
    def test_paid_month_cannot_change(self):
        self.pay()
        before = Attendance.objects.count()

        self.assertEqual(self.client.put(self.attendance_url(self.chloe.id, DAY)).status_code, 409)
        self.assertEqual(self.client.delete(self.attendance_url(self.ana.id, DAY)).status_code, 409)
        self.assertEqual(Attendance.objects.count(), before)

        # The month after is still open.
        self.set_present(self.chloe, day=date(2026, 12, 1))

    def test_week_shared_by_two_months(self):
        """30 November is a Monday."""
        self.pay()

        week = self.client.get("/api/manager/weeks/2026-12-01").json()

        self.assertEqual(week["locked"], ["2026-11-30"])


class TwoMonthsTest(PayoutTestCase):
    """October and November are both unpaid. Ana is alone in October: €5."""

    def setUp(self):
        super().setUp()
        self.add_tip(500, day=date(2026, 10, 14))
        self.set_present(self.ana, day=date(2026, 10, 14))

    def test_paid_out_of_order(self):
        """Each month is closed and paid on its own."""
        self.assertEqual(self.pay(), 204)
        self.assertEqual(self.pay("2026-10"), 204)

        ana = dict(Payout.objects.filter(member=self.ana).values_list("month", "amount_cents"))
        self.assertEqual(sorted(ana), [OCTOBER, NOVEMBER])
        self.assertEqual(ana[OCTOBER], 500)
        self.assertEqual(len(self.provider.received), 3)

    def test_other_unpaid_months(self):
        """The page opens on the last month only, so an older one is easy to forget."""
        self.assertEqual(self.get()["unpaid_months"], ["2026-10"])
        self.assertEqual(self.get("2026-10")["unpaid_months"], ["2026-11"])

        self.pay("2026-10")

        self.assertEqual(self.get()["unpaid_months"], [])

    def test_skips_empty_and_running(self):
        """September has no confirmed tip. The running month cannot be paid yet."""
        self.add_tip(300, status=TipStatus.REFUSED, day=date(2026, 9, 14))
        self.add_tip(700, day=today())

        self.assertEqual(self.get()["unpaid_months"], ["2026-10"])


class WebhookTest(PayoutTestCase):
    def setUp(self):
        super().setUp()
        self.pay()

    def assert_status(self, status):
        self.assertEqual(self.payout(self.ana).status, status)

    def test_replay_changes_nothing(self):
        self.settle(self.ana)
        settled_at = self.payout(self.ana).settled_at

        self.assertEqual(self.settle(self.ana).status_code, 200)
        self.assertEqual(self.payout(self.ana).settled_at, settled_at)

    def test_first_result_wins(self):
        self.settle(self.ana)

        with self.assertLogs("payouts.services", "WARNING"):
            self.assertEqual(self.settle(self.ana, "REFUSED").status_code, 200)

        self.assert_status(PayoutStatus.CONFIRMED)

    def test_old_refusal_after_a_new_try(self):
        """The first try is refused twice by the provider, the second in between."""
        old = self.payout(self.ana)
        self.settle(self.ana, "REFUSED")
        self.pay()

        event = {
            "event_id": str(uuid4()),
            "reference": str(old.reference),
            "amount_cents": old.amount_cents,
        }
        self.assertEqual(self.send(**event, outcome="REFUSED").status_code, 404)
        self.assert_status(PayoutStatus.PENDING)

    def test_same_event_is_skipped(self):
        event_id = str(uuid4())
        self.settle(self.ana, event_id=event_id)

        with patch.object(Payout.objects, "settle") as settle:
            self.assertEqual(self.settle(self.ana, event_id=event_id).status_code, 200)

        settle.assert_not_called()

    def test_needs_an_event_id(self):
        self.assertEqual(self.settle(self.ana, event_id=None).status_code, 400)
        self.assert_status(PayoutStatus.PENDING)

    def test_refusal_with_wrong_amount(self):
        # No money moved: the amount does not matter.
        self.assertEqual(self.settle(self.ana, "REFUSED", amount_cents=1).status_code, 200)

        self.assertEqual(self.payout(self.ana).status, PayoutStatus.REFUSED)

    def test_refused_webhooks(self):
        cases = [
            (401, {"signature": "0" * 64}),
            (422, {"amount_cents": 1}),
            (404, {"reference": str(uuid4())}),
            (400, {"amount_cents": "501"}),
            (400, {"outcome": "DUE"}),
        ]
        for status, changes in cases:
            with self.subTest(changes):
                self.assertEqual(self.settle(self.ana, **changes).status_code, status)

        self.assert_status(PayoutStatus.PENDING)
