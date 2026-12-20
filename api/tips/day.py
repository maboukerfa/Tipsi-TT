from datetime import time, timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

# A service ends after midnight: the day changes at 05:00, Paris time.
MORNING_START = time(5)
DAY_START = timedelta(hours=MORNING_START.hour)


class Shift(models.TextChoices):
    MORNING = "MORNING"
    EVENING = "EVENING"


def business_day(moment):
    """The day a tip belongs to. Example: 18/12 at 00:30 -> 17/12."""
    return (timezone.localtime(moment) - DAY_START).date()


def today():
    return business_day(timezone.now())


def shifts():
    """The shifts of this restaurant. Without an evening start, a day is one shift."""
    return [Shift.MORNING, Shift.EVENING] if settings.EVENING_START else [Shift.MORNING]


def shift_at(moment):
    """The shift a tip belongs to.

    05:00          17:00          05:00
      |  MORNING     |  EVENING     |
    """
    if settings.EVENING_START is None:
        return Shift.MORNING

    clock = timezone.localtime(moment).time()
    return Shift.MORNING if MORNING_START <= clock < settings.EVENING_START else Shift.EVENING


def week_of(day):
    """Monday and Sunday."""
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)
