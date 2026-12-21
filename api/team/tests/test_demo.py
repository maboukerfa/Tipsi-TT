from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings

from team.iban import parse_iban
from team.models import Attendance, Member
from team.services import add_member, archive_member, day_summary
from tips.day import Shift, today
from tips.models import EventKind, Tip, TipStatus


@override_settings(DEMO=True)
class LoadDemoTest(TestCase):
    @override_settings(DEMO=False)
    def test_nothing_without_demo(self):
        # A real restaurant's first start: no sample people or tips.
        call_command("load_demo")

        self.assertEqual((Member.objects.count(), Tip.objects.count()), (0, 0))

    def test_fills_two_days(self):
        call_command("load_demo")

        now = day_summary(today())
        yesterday = day_summary(today() - timedelta(days=1))

        statuses = {TipStatus.PENDING, TipStatus.CONFIRMED, TipStatus.REFUSED}
        self.assertEqual({tip.status for tip in now.tips}, statuses)
        self.assertEqual((now.pot_cents, yesterday.pot_cents), (1350, 2600))
        self.assertEqual(
            (now.stats.day.unallocated_cents, yesterday.stats.day.unallocated_cents), (0, 0)
        )

    def test_history(self):
        call_command("load_demo")

        # One day later if the oldest is a Monday, when it is closed.
        oldest = Tip.objects.order_by("day").first().day
        self.assertIn((today() - oldest).days, [88, 89])

        # Every older day with tips has people to share them.
        for offset in range(2, 90):
            summary = day_summary(today() - timedelta(days=offset))
            self.assertEqual(summary.stats.day.unallocated_cents, 0)

    def test_every_tip_has_a_history(self):
        call_command("load_demo")

        settled_by = {EventKind.WEBHOOK, EventKind.RECONCILED}
        kinds = set()
        for tip in Tip.objects.prefetch_related("events"):
            events = sorted(tip.events.all(), key=lambda event: (event.at, event.id))
            kinds |= {event.kind for event in events}
            self.assertEqual(events[0].kind, EventKind.REQUESTED)

            # The settling event says when, and what, like the real ones.
            settling = [event for event in events if event.kind in settled_by]
            if tip.status == TipStatus.PENDING:
                self.assertEqual(settling, [])
                continue

            [event] = settling
            self.assertEqual((event.at, event.outcome), (tip.settled_at, tip.status))

        self.assertLessEqual({EventKind.DUPLICATE, EventKind.RECONCILED}, kinds)

    def test_accounts_are_valid(self):
        """All but one: David has not given his."""
        call_command("load_demo")

        accounts = Member.objects.exclude(iban="").values_list("iban", flat=True)
        self.assertEqual([parse_iban(iban) for iban in accounts], list(accounts))
        self.assertEqual(len(accounts), 3)

    @override_settings(EVENING_START=None)
    def test_without_shifts(self):
        call_command("load_demo")

        self.assertFalse(Attendance.objects.exclude(shift=Shift.MORNING).exists())
        self.assertEqual(day_summary(today()).stats.day.unallocated_cents, 0)

    def test_planned_days(self):
        call_command("load_demo")

        self.assertTrue(Attendance.objects.filter(day__gt=today()).exists())
        self.assertFalse(Tip.objects.filter(day__gt=today()).exists())

    def test_any_start_time(self):
        """Around 05:00 in Paris, and just after midnight."""
        for hour, minute in [(3, 59), (4, 0), (4, 10), (12, 0), (23, 30)]:
            moment = datetime(2026, 12, 17, hour, minute, tzinfo=UTC)
            with self.subTest(moment), patch("django.utils.timezone.now", return_value=moment):
                call_command("load_demo")

                self.assertEqual(day_summary(today()).pot_cents, 1350)
                self.assertEqual(day_summary(today() - timedelta(days=1)).pot_cents, 2600)
                self.assertFalse(Tip.objects.filter(created_at__gt=moment).exists())

                Tip.objects.all().delete()
                Attendance.objects.all().delete()
                Member.objects.all().delete()

    def test_restart_changes_nothing(self):
        call_command("load_demo")
        before = (Member.objects.count(), Tip.objects.count(), Attendance.objects.count())

        call_command("load_demo")

        after = (Member.objects.count(), Tip.objects.count(), Attendance.objects.count())
        self.assertEqual(before, after)

    def test_leaves_an_existing_team_alone(self):
        archive_member(add_member(first_name="Eve").id)

        call_command("load_demo")

        self.assertEqual((Member.objects.count(), Tip.objects.count()), (1, 0))


class CreateManagerTest(TestCase):
    @override_settings(MANAGER_PASSWORD="first")
    def test_uses_the_password(self):
        call_command("create_manager")

        self.assertTrue(User.objects.get().check_password("first"))

    def test_restart_keeps_the_password(self):
        # Once only: a later MANAGER_PASSWORD changes nothing.
        with self.settings(MANAGER_PASSWORD="first"):
            call_command("create_manager")
        with self.settings(MANAGER_PASSWORD="other"):
            call_command("create_manager")

        self.assertTrue(User.objects.get().check_password("first"))
