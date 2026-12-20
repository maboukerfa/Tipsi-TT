from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase, override_settings

from tips.day import Shift, business_day, shift_at, shifts, week_of

PARIS = ZoneInfo("Europe/Paris")


class BusinessDayTest(SimpleTestCase):
    def test_changes_at_five_in_paris(self):
        cases = [
            (datetime(2026, 12, 17, 12, 0, tzinfo=PARIS), date(2026, 12, 17)),
            (datetime(2026, 12, 18, 0, 30, tzinfo=PARIS), date(2026, 12, 17)),
            (datetime(2026, 12, 18, 4, 59, tzinfo=PARIS), date(2026, 12, 17)),
            (datetime(2026, 12, 18, 5, 0, tzinfo=PARIS), date(2026, 12, 18)),
            # 04:30 UTC is 05:30 in Paris in winter.
            (datetime(2026, 12, 18, 4, 30, tzinfo=UTC), date(2026, 12, 18)),
            # Nights when the clocks change.
            (datetime(2026, 3, 29, 4, 59, tzinfo=PARIS), date(2026, 3, 28)),
            (datetime(2026, 3, 29, 5, 0, tzinfo=PARIS), date(2026, 3, 29)),
            (datetime(2026, 10, 25, 4, 59, tzinfo=PARIS), date(2026, 10, 24)),
            (datetime(2026, 10, 25, 5, 0, tzinfo=PARIS), date(2026, 10, 25)),
        ]
        for moment, day in cases:
            with self.subTest(moment):
                self.assertEqual(business_day(moment), day)


@override_settings(EVENING_START=time(17))
class ShiftTest(SimpleTestCase):
    def test_changes_at_five_and_at_the_evening_start(self):
        cases = [
            (datetime(2026, 12, 17, 5, 0, tzinfo=PARIS), Shift.MORNING),
            (datetime(2026, 12, 17, 16, 59, 59, tzinfo=PARIS), Shift.MORNING),
            (datetime(2026, 12, 17, 17, 0, tzinfo=PARIS), Shift.EVENING),
            (datetime(2026, 12, 17, 23, 59, tzinfo=PARIS), Shift.EVENING),
            (datetime(2026, 12, 18, 0, 30, tzinfo=PARIS), Shift.EVENING),
            (datetime(2026, 12, 18, 4, 59, tzinfo=PARIS), Shift.EVENING),
            # 15:30 UTC is 16:30 in Paris in winter, 17:30 in summer.
            (datetime(2026, 12, 17, 15, 30, tzinfo=UTC), Shift.MORNING),
            (datetime(2026, 7, 17, 15, 30, tzinfo=UTC), Shift.EVENING),
        ]
        for moment, shift in cases:
            with self.subTest(moment):
                self.assertEqual(shift_at(moment), shift)

    @override_settings(EVENING_START=None)
    def test_without_shifts(self):
        self.assertEqual(shifts(), [Shift.MORNING])
        self.assertEqual(shift_at(datetime(2026, 12, 18, 0, 30, tzinfo=PARIS)), Shift.MORNING)

    def test_week(self):
        week = (date(2026, 12, 28), date(2027, 1, 3))
        for day in [*week, date(2027, 1, 1)]:
            self.assertEqual(week_of(day), week)
