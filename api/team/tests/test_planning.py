from datetime import date, timedelta
from unittest.mock import patch

from django.test import override_settings

from team.models import Attendance, Member, Team
from team.tests.test_team import ManagerTestCase
from tips.day import Shift, today

SUNDAY = date(2026, 12, 6)


class PlanningTest(ManagerTestCase):
    def get_week(self, day):
        return self.client.get(f"/api/manager/weeks/{day}").json()

    def planned(self, day):
        """{name: [(day, shift)]}, without the people who are free."""
        return {
            member["name"]: [(slot["day"], slot["shift"]) for slot in member["planned"]]
            for member in self.get_week(day)["members"]
            if member["planned"]
        }

    def test_week_runs_monday_to_sunday(self):
        self.set_present(self.ana, day=SUNDAY)
        self.set_present(self.bob, day=SUNDAY + timedelta(days=1))

        week = self.get_week(SUNDAY)

        self.assertEqual((week["first"], week["last"]), ("2026-11-30", "2026-12-06"))
        self.assertEqual(self.planned(SUNDAY), {"Ana": [("2026-12-06", "MORNING")]})

    def test_lists_teams_and_free_people(self):
        team = Team.objects.create(name="Cuisine")
        self.ana.team = team
        self.ana.save()

        week = self.get_week(SUNDAY)

        self.assertEqual(week["teams"], [{"id": team.id, "name": "Cuisine"}])
        self.assertEqual(
            [(member["name"], member["team"]) for member in week["members"]],
            [("Ana", team.id), ("Bob", None), ("Chloé", None)],
        )

    def test_both_shifts_of_a_day(self):
        self.set_present(self.ana, day=SUNDAY)
        self.set_present(self.ana, day=SUNDAY, shift=Shift.EVENING)
        self.assertEqual(len(self.planned(SUNDAY)["Ana"]), 2)

        self.client.delete(self.attendance_url(self.ana.id, SUNDAY, Shift.MORNING))
        self.assertEqual(self.planned(SUNDAY), {"Ana": [("2026-12-06", "EVENING")]})

    def test_days_to_come(self):
        """They can be planned, but do not count as worked yet."""
        tomorrow = today() + timedelta(days=1)
        self.set_present(self.ana, day=tomorrow)

        self.assertIn("Ana", self.planned(tomorrow))
        year = self.get_day(tomorrow)["stats"]["year"]
        self.assertEqual({member["shifts"] for member in year["members"]}, {0})

    def test_archiving_frees_days_to_come(self):
        tomorrow = today() + timedelta(days=1)
        self.set_present(self.ana, day=today())
        self.set_present(self.ana, day=tomorrow)

        self.client.delete(f"/api/manager/members/{self.ana.id}")

        self.assertEqual(Attendance.objects.get().day, today())
        self.assertEqual(
            self.client.put(self.attendance_url(self.ana.id, tomorrow)).status_code, 409
        )

        # A past day can still be corrected, and the last day too.
        self.set_present(self.ana, day=SUNDAY)
        self.assertIn("Ana", self.planned(SUNDAY))
        self.set_present(self.ana, day=today(), shift=Shift.EVENING)

    def test_archived_person_stays_locked(self):
        """Archived on the 17th: the 18th is refused, even once it has come."""
        tomorrow = today() + timedelta(days=1)
        self.client.delete(f"/api/manager/members/{self.ana.id}")

        with patch("team.services.today", return_value=tomorrow):
            response = self.client.put(self.attendance_url(self.ana.id, tomorrow))

        self.assertEqual(response.status_code, 409)

    def test_listed_until_the_week_they_left(self):
        """Even without a planned day: a mistake can still be corrected."""
        Member.objects.filter(id=self.ana.id).update(archived_on=SUNDAY)

        def names(day):
            return [member["name"] for member in self.get_week(day)["members"]]

        self.assertEqual(names(SUNDAY), ["Ana", "Bob", "Chloé"])
        self.assertEqual(names(SUNDAY + timedelta(days=1)), ["Bob", "Chloé"])
        self.assertEqual(self.get_week(SUNDAY)["members"][0]["archived_on"], str(SUNDAY))

    def test_this_week(self):
        week = self.client.get("/api/manager/weeks/today").json()

        self.assertLessEqual(week["first"], str(today()))
        self.assertGreaterEqual(week["last"], str(today()))

    @override_settings(EVENING_START=None)
    def test_without_shifts(self):
        self.assertEqual(self.get_week(SUNDAY)["shifts"], ["MORNING"])
