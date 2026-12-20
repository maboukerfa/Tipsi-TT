from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from team.models import Attendance, Member, Team
from tips.day import Shift, today
from tips.models import Tip, TipStatus

JSON = "application/json"
DAY = date(2026, 12, 1)
IBAN = "FR7699999000010000000018933"
DINA = {
    "first_name": " Dina ",
    "last_name": "Morel",
    "email": "dina@example.com",
    "start_date": "2026-12-01",
    "team": None,
}


class ManagerTestCase(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("manager")
        self.client.force_login(self.manager)

        self.ana = Member.objects.create(first_name="Ana")
        self.bob = Member.objects.create(first_name="Bob")
        self.chloe = Member.objects.create(first_name="Chloé")

    def add_tip(self, cents, status=TipStatus.CONFIRMED, day=DAY, shift=Shift.MORNING):
        return Tip.objects.create(
            id=uuid4(),
            amount_cents=cents,
            status=status,
            day=day,
            shift=shift,
            created_at=timezone.now(),
        )

    def attendance_url(self, member_id, day=DAY, shift=Shift.MORNING):
        return f"/api/manager/days/{day}/{shift}/attendance/{member_id}"

    def set_present(self, *members, day=DAY, shift=Shift.MORNING):
        for member in members:
            response = self.client.put(self.attendance_url(member.id, day, shift))
            self.assertEqual(response.status_code, 204)

    def get_day(self, day=DAY):
        return self.client.get(f"/api/manager/days/{day}").json()

    def shares(self, day=DAY):
        return {
            member["name"]: member["share_cents"]
            for member in self.get_day(day)["stats"]["day"]["members"]
            if member["shifts"]
        }


class DayTest(ManagerTestCase):
    def test_shares_between_present_members(self):
        self.add_tip(700)
        self.add_tip(300)
        self.set_present(self.ana, self.bob)

        summary = self.get_day()

        self.assertEqual(summary["pot_cents"], 1000)
        self.assertEqual(self.shares(), {"Ana": 500, "Bob": 500})

        chloe = summary["stats"]["day"]["members"][2]
        self.assertEqual((chloe["shifts"], chloe["share_cents"]), (0, 0))

    def test_each_shift_shares_its_own_tips(self):
        """Ana works in the morning, Bob and Chloé in the evening."""
        self.add_tip(2000)
        self.add_tip(10_000, shift=Shift.EVENING)
        self.set_present(self.ana)
        self.set_present(self.bob, self.chloe, shift=Shift.EVENING)
        self.assertEqual(self.shares(), {"Ana": 2000, "Bob": 5000, "Chloé": 5000})

        self.set_present(self.bob)
        self.assertEqual(self.shares(), {"Ana": 1000, "Bob": 6000, "Chloé": 5000})
        self.assertEqual(self.get_day()["pot_cents"], 12_000)

    def test_lists_every_tip_but_shares_confirmed_ones(self):
        self.add_tip(1000)
        self.add_tip(2000, TipStatus.PENDING)
        self.add_tip(4000, TipStatus.REFUSED)
        self.set_present(self.ana)

        summary = self.get_day()

        self.assertEqual(summary["pot_cents"], 1000)
        self.assertEqual(
            {(tip["amount_cents"], tip["status"]) for tip in summary["tips"]},
            {(1000, "CONFIRMED"), (2000, "PENDING"), (4000, "REFUSED")},
        )

    def test_days_are_separate(self):
        self.add_tip(1000)
        self.add_tip(5000, day=DAY + timedelta(days=1))
        self.set_present(self.ana)
        self.set_present(self.bob, day=DAY + timedelta(days=1))

        self.assertEqual(self.shares(), {"Ana": 1000})
        self.assertEqual(self.shares(DAY + timedelta(days=1)), {"Bob": 5000})

    def test_nobody_present(self):
        self.add_tip(1000)

        summary = self.get_day()

        self.assertEqual(self.shares(), {})
        self.assertEqual(summary["stats"]["day"]["unallocated_cents"], 1000)

    def test_one_shift_without_anyone(self):
        self.add_tip(1000)
        self.add_tip(3000, shift=Shift.EVENING)
        self.set_present(self.ana)

        self.assertEqual(
            self.get_day()["shifts"],
            [
                {
                    "shift": "MORNING",
                    "pot_cents": 1000,
                    "unallocated_cents": 0,
                    "present": [self.ana.id],
                },
                {
                    "shift": "EVENING",
                    "pot_cents": 3000,
                    "unallocated_cents": 3000,
                    "present": [],
                },
            ],
        )

    @override_settings(EVENING_START=None)
    def test_without_shifts(self):
        self.add_tip(1000)
        self.assertEqual([pot["shift"] for pot in self.get_day()["shifts"]], ["MORNING"])

        # Recorded when the restaurant had shifts: still shown, still shared.
        self.add_tip(3000, shift=Shift.EVENING)
        self.assertEqual([pot["pot_cents"] for pot in self.get_day()["shifts"]], [1000, 3000])

    def test_late_attendance_changes_shares(self):
        self.add_tip(1000)
        self.set_present(self.ana)
        self.assertEqual(self.shares(), {"Ana": 1000})

        self.set_present(self.bob)
        self.assertEqual(self.shares(), {"Ana": 500, "Bob": 500})

        self.client.delete(self.attendance_url(self.ana.id))
        self.assertEqual(self.shares(), {"Bob": 1000})

    def test_empty_day(self):
        summary = self.get_day()

        self.assertEqual((summary["pot_cents"], summary["tips"]), (0, []))

    def test_today_follows_the_restaurant_not_the_clock(self):
        """23:30 UTC is 00:30 in Paris: still the evening of the 17th."""
        with patch("django.utils.timezone.now") as now:
            now.return_value = datetime(2026, 12, 17, 23, 30, tzinfo=UTC)
            summary = self.client.get("/api/manager/days/today").json()

        self.assertEqual((summary["day"], summary["today"]), ("2026-12-17", "2026-12-17"))

    def test_impossible_date(self):
        self.assertEqual(self.client.get("/api/manager/days/2026-02-30").status_code, 404)


class AttendanceTest(ManagerTestCase):
    def test_present_twice_counts_once(self):
        self.set_present(self.ana, self.ana)

        self.assertEqual(Attendance.objects.count(), 1)

    def test_absent_twice_is_fine(self):
        url = self.attendance_url(self.ana.id)

        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_unknown_member(self):
        url = self.attendance_url(999999)

        self.assertEqual(self.client.put(url).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_unknown_shift(self):
        url = self.attendance_url(self.ana.id, shift="NIGHT")

        self.assertEqual(self.client.put(url).status_code, 404)


class MemberTest(ManagerTestCase):
    def add(self, **changes):
        return self.client.post("/api/manager/members", DINA | changes, content_type=JSON)

    def staff(self):
        return self.client.get("/api/manager/members").json()

    def test_add(self):
        team = Team.objects.create(name="Cuisine")

        response = self.add(team=team.id)

        self.assertEqual(response.status_code, 201)
        dina = self.staff()["members"][-1]
        self.assertEqual(
            dina,
            DINA
            | {
                "id": dina["id"],
                "first_name": "Dina",
                "team": team.id,
                "iban_end": "",
                "archived_on": None,
            },
        )
        self.assertIn("Dina Morel", self.get_names())

    def get_names(self):
        return [member["name"] for member in self.get_day()["stats"]["day"]["members"]]

    def test_bad_details(self):
        bad = [
            {"first_name": "   "},
            {"first_name": "x" * 81},
            {"last_name": ""},
            {"last_name": None},
            {"email": "dina"},
            {"start_date": None},
            {"start_date": "2026-02-30"},
            {"team": 999999},
            {"iban": "FR00"},
            {"iban": None},
        ]
        for changes in bad:
            with self.subTest(changes):
                self.assertEqual(self.add(**changes).status_code, 400)

        self.assertEqual(Member.objects.count(), 3)

    def test_iban_is_cleaned(self):
        self.add(iban=" fr76 9999 9000 0100 0000 0018 933 ")

        self.assertEqual(Member.objects.get(first_name="Dina").iban, IBAN)

    def test_iban_is_never_sent_back(self):
        added = self.add(iban=IBAN)
        listed = self.client.get("/api/manager/members")

        for response in [added, listed]:
            with self.subTest(response.request["REQUEST_METHOD"]):
                self.assertNotIn(IBAN, response.content.decode())

        # Enough to recognise it.
        self.assertEqual(self.staff()["members"][-1]["iban_end"], "8933")

    def test_edit_without_iban_keeps_it(self):
        # The form cannot show it, so an empty field means "no change".
        Member.objects.filter(id=self.ana.id).update(iban=IBAN)
        url = f"/api/manager/members/{self.ana.id}"

        self.assertEqual(self.client.put(url, DINA, content_type=JSON).status_code, 204)

        self.ana.refresh_from_db()
        self.assertEqual(self.ana.iban, IBAN)

    def test_email_is_optional(self):
        self.assertEqual(self.add(email="").status_code, 201)

    def test_edit(self):
        url = f"/api/manager/members/{self.ana.id}"

        self.assertEqual(self.client.put(url, DINA, content_type=JSON).status_code, 204)
        self.assertEqual(self.get_names(), ["Bob", "Chloé", "Dina Morel"])

        self.assertEqual(
            self.client.put(url, DINA | {"last_name": ""}, content_type=JSON).status_code, 400
        )
        unknown = self.client.put("/api/manager/members/999999", DINA, content_type=JSON)
        self.assertEqual(unknown.status_code, 404)

    def test_archived_member_keeps_past_share(self):
        self.add_tip(1000)
        self.set_present(self.ana, self.bob)

        response = self.client.delete(f"/api/manager/members/{self.ana.id}")

        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.shares(), {"Ana": 500, "Bob": 500})

        other_day = self.get_day(DAY + timedelta(days=1))["stats"]["day"]
        self.assertEqual([member["name"] for member in other_day["members"]], ["Bob", "Chloé"])

        self.assertEqual(
            [(member["first_name"], member["archived_on"]) for member in self.staff()["members"]],
            [("Ana", str(today())), ("Bob", None), ("Chloé", None)],
        )

    def test_editing_does_not_restore(self):
        url = f"/api/manager/members/{self.ana.id}"
        self.client.delete(url)

        self.client.put(url, DINA | {"archived_on": None}, content_type=JSON)

        self.assertFalse(Member.objects.get(id=self.ana.id).active)

    def test_archiving_twice_keeps_the_date(self):
        url = f"/api/manager/members/{self.ana.id}"
        self.client.delete(url)

        with patch("team.services.today", return_value=today() + timedelta(days=7)):
            self.assertEqual(self.client.delete(url).status_code, 204)

        self.ana.refresh_from_db()
        self.assertEqual(self.ana.archived_on, today())

    def test_archive_unknown(self):
        self.assertEqual(self.client.delete("/api/manager/members/999999").status_code, 404)


class TeamTest(ManagerTestCase):
    def add(self, name):
        return self.client.post("/api/manager/teams", {"name": name}, content_type=JSON)

    def test_add(self):
        self.assertEqual(self.add("Serveurs").status_code, 201)
        self.assertEqual(self.add(" Cuisine ").status_code, 201)

        teams = self.client.get("/api/manager/members").json()["teams"]
        self.assertEqual([team["name"] for team in teams], ["Cuisine", "Serveurs"])

    def test_same_name_is_the_same_team(self):
        first, second = self.add("Cuisine").json(), self.add("cuisine").json()

        self.assertEqual(first, second)
        self.assertEqual(Team.objects.count(), 1)

    def test_bad_names(self):
        for name in ["", "   ", "x" * 81, None]:
            with self.subTest(name):
                self.assertEqual(self.add(name).status_code, 400)

    def test_remove_only_when_empty(self):
        team = Team.objects.create(name="Cuisine")
        Member.objects.filter(id=self.ana.id).update(team=team)
        url = f"/api/manager/teams/{team.id}"

        self.assertEqual(self.client.delete(url).status_code, 409)

        # An archived person does not hold the team.
        self.client.delete(f"/api/manager/members/{self.ana.id}")
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertTrue(Member.objects.filter(id=self.ana.id, team=None).exists())

    def test_teams_do_not_change_shares(self):
        Member.objects.filter(id=self.ana.id).update(team=Team.objects.create(name="Cuisine"))
        Member.objects.filter(id=self.bob.id).update(team=Team.objects.create(name="Serveurs"))
        self.add_tip(1000)
        self.set_present(self.ana, self.bob, self.chloe)

        self.assertEqual(sorted(self.shares().values()), [333, 333, 334])


class AccessTest(ManagerTestCase):
    def setUp(self):
        super().setUp()
        self.team = Team.objects.create(name="Bar")

    def calls(self, client):
        attendance = self.attendance_url(self.ana.id)
        yield client.get(f"/api/manager/days/{DAY}")
        yield client.get("/api/manager/days/today")
        yield client.get("/api/manager/members")
        yield client.get("/api/manager/weeks/today")
        yield client.get(f"/api/manager/weeks/{DAY}")
        yield client.put(attendance)
        yield client.delete(attendance)
        yield client.post("/api/manager/members", DINA, content_type=JSON)
        yield client.put(f"/api/manager/members/{self.ana.id}", DINA, content_type=JSON)
        yield client.post("/api/manager/teams", {"name": "Cuisine"}, content_type=JSON)
        yield client.delete(f"/api/manager/teams/{self.team.id}")
        yield client.delete(f"/api/manager/members/{self.ana.id}")

    def assert_nothing_changed(self):
        self.assertEqual(Attendance.objects.count(), 0)
        self.assertEqual(Member.objects.filter(archived_on=None, last_name="").count(), 3)
        self.assertEqual(Team.objects.get(), self.team)

    def test_needs_login(self):
        for response in self.calls(Client()):
            with self.subTest(response.request["PATH_INFO"]):
                self.assertEqual(response.status_code, 403)

        self.assert_nothing_changed()

    def test_changes_need_csrf_token(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.manager)

        calls = list(self.calls(browser))
        reads = [call for call in calls if call.request["REQUEST_METHOD"] == "GET"]
        changes = [call for call in calls if call not in reads]

        self.assertEqual({read.status_code for read in reads}, {200})
        for response in changes:
            with self.subTest(response.request["PATH_INFO"]):
                self.assertEqual(response.status_code, 403)

        self.assert_nothing_changed()
