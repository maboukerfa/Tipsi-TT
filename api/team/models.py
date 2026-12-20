from django.db import models
from django.db.models import Q

from team.fields import EncryptedField
from tips.day import Shift


class Team(models.Model):
    """ "Serveurs", "Cuisine"... Sorts people on screen, never changes a share."""

    name = models.CharField(max_length=80, unique=True)


class Member(models.Model):
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    email = models.EmailField(blank=True)
    start_date = models.DateField(null=True)
    team = models.ForeignKey(Team, null=True, on_delete=models.SET_NULL)

    # Where their share is paid. Empty = cannot be paid yet.
    iban = EncryptedField(blank=True)

    # Archived, never deleted: past days keep their shares.
    # This is the last day the person can be planned. Empty = still in the team.
    archived_on = models.DateField(null=True)

    class Meta:
        ordering = ["first_name", "last_name", "id"]

    @property
    def name(self):
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def active(self):
        return self.archived_on is None


class ClosedMonth(models.Model):
    """The team was paid for this month, so its planning no longer changes."""

    first_day = models.DateField(unique=True)


class Attendance(models.Model):
    """One row = this person is on that shift, so shares its tips."""

    member = models.ForeignKey(Member, on_delete=models.PROTECT)
    day = models.DateField()
    shift = models.CharField(max_length=10, choices=Shift)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["day", "shift", "member"], name="present_once_a_shift"),
            models.CheckConstraint(
                condition=Q(shift__in=Shift.values), name="attendance_shift_known"
            ),
        ]
