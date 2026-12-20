import random
from datetime import date, timedelta
from itertools import product

from team.services import add_member, archive_member, day_summary, mark_absent, mark_present
from team.stats import day_stats
from team.tests.test_team import ManagerTestCase
from tips.day import Shift
from tips.models import TipStatus

MONDAY = date(2026, 11, 30)


def shares(total):
    return {member.name: member.share_cents for member in total.members}


class StatsTest(ManagerTestCase):
    def test_adds_up_each_day(self):
        """Ana works both days, Bob one: not the same as sharing 30 € in two."""
        self.add_tip(1000, day=MONDAY)
        self.add_tip(2000, day=MONDAY + timedelta(days=1))
        mark_present(self.ana.id, MONDAY, Shift.MORNING)
        mark_present(self.ana.id, MONDAY + timedelta(days=1), Shift.MORNING)
        mark_present(self.bob.id, MONDAY + timedelta(days=1), Shift.MORNING)

        week = day_stats(MONDAY).week

        self.assertEqual(shares(week), {"Ana": 2000, "Bob": 1000, "Chloé": 0})
        self.assertEqual([member.shifts for member in week.members], [2, 1, 0])

    def test_matches_the_daily_screens(self):
        """Random month: the total is the sum of what each day showed."""
        rng = random.Random(2026)
        team = [self.ana, self.bob, self.chloe]
        days = [date(2026, 11, number) for number in range(1, 31)]
        for day, shift in product(days, Shift):
            for _ in range(rng.randint(0, 4)):
                self.add_tip(rng.randint(100, 5_000), rng.choice(TipStatus.values), day, shift)
            for member in rng.sample(team, rng.randint(0, 3)):
                mark_present(member.id, day, shift)

        month = day_stats(days[0]).month

        expected = dict.fromkeys(["Ana", "Bob", "Chloé"], 0)
        unallocated = 0
        for day in days:
            summary = day_summary(day)
            self.assertEqual(sum(pot.pot_cents for pot in summary.shifts), summary.pot_cents)
            unallocated += sum(pot.unallocated_cents for pot in summary.shifts)
            for name, cents in shares(summary.stats.day).items():
                expected[name] += cents

        self.assertEqual(shares(month), expected)
        self.assertEqual(month.unallocated_cents, unallocated)
        self.assertEqual(month.pot_cents, sum(expected.values()) + unallocated)

    def test_week_across_two_years(self):
        self.add_tip(100, day=date(2025, 12, 31))
        self.add_tip(200, day=date(2026, 1, 1))

        stats = day_stats(date(2026, 1, 1))

        self.assertEqual(
            (stats.week.first, stats.week.last), (date(2025, 12, 29), date(2026, 1, 4))
        )
        self.assertEqual(stats.previous_day_cents, 100)
        self.assertEqual(stats.week.pot_cents, 300)
        self.assertEqual((stats.month.pot_cents, stats.year.pot_cents), (200, 200))

    def test_chart_points(self):
        self.add_tip(500, day=date(2026, 2, 28))
        self.add_tip(700, day=date(2026, 12, 1))

        stats = day_stats(date(2026, 12, 1))

        self.assertEqual([point.cents for point in stats.daily], [0, 700, 0, 0, 0, 0, 0])
        self.assertEqual(stats.daily[0].first, MONDAY)
        self.assertEqual(len(stats.monthly), 12)
        self.assertEqual((stats.monthly[1].cents, stats.monthly[11].cents), (500, 700))

    def test_only_confirmed_tips(self):
        self.add_tip(1000, TipStatus.PENDING, MONDAY)
        self.add_tip(2000, TipStatus.REFUSED, MONDAY)

        self.assertEqual(day_stats(MONDAY).year.pot_cents, 0)

    def test_archived_members_stay_where_they_worked(self):
        eve = add_member(first_name="Eve")
        mark_present(eve.id, MONDAY, Shift.MORNING)
        archive_member(eve.id)
        self.assertIn("Eve", shares(day_stats(MONDAY).week))

        mark_absent(eve.id, MONDAY, Shift.MORNING)
        self.assertNotIn("Eve", shares(day_stats(MONDAY).week))

    def test_in_the_api(self):
        self.add_tip(1000, day=MONDAY)

        stats = self.client.get(f"/api/manager/days/{MONDAY}").json()["stats"]

        self.assertEqual(stats["month"]["pot_cents"], 1000)
        self.assertEqual(stats["daily"][0], {"first": "2026-11-30", "cents": 1000})

    def test_dates_out_of_range(self):
        self.assertEqual(self.client.get("/api/manager/days/0001-01-01").status_code, 404)
        self.assertEqual(self.client.get("/api/manager/days/2000-01-01").status_code, 200)
