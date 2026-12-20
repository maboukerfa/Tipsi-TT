from uuid import uuid4

from django.db import models
from django.db.models import Q
from django.utils import timezone

from team.fields import EncryptedField
from team.models import Member
from tips.models import Tip


class PayoutStatus(models.TextChoices):
    """
    DUE --> PENDING --> CONFIRMED
              ^ |
    try again | v
            REFUSED
    """

    DUE = "DUE"
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    REFUSED = "REFUSED"


class PayoutQuerySet(models.QuerySet):
    def start(self, payout_id, iban):
        """Get a payout ready to send. Returns False if it is sent already.

        One UPDATE checks and writes: two clicks at once cannot both start it.
        """
        updated = self.filter(
            id=payout_id, status__in=[PayoutStatus.DUE, PayoutStatus.REFUSED]
        ).update(status=PayoutStatus.PENDING, reference=uuid4(), iban=iban, settled_at=None)
        return updated == 1

    def settle(self, reference, status):
        """Settle a pending payout. Returns False if it was settled already."""
        updated = self.filter(reference=reference, status=PayoutStatus.PENDING).update(
            status=status, settled_at=timezone.now()
        )
        return updated == 1


class Payout(models.Model):
    """What one person is paid for one month. The amount never changes."""

    month = models.DateField()
    member = models.ForeignKey(Member, on_delete=models.PROTECT)
    amount_cents = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=PayoutStatus, default=PayoutStatus.DUE)

    # The account used. The member may change bank later.
    iban = EncryptedField(blank=True)

    # What the provider knows it by. New at each try, because a refusal is final there.
    reference = models.UUIDField(null=True, unique=True)

    # The tips this person has a share of. A tip is in several payouts: one for
    # each person on its shift.
    tips = models.ManyToManyField(Tip)

    created_at = models.DateTimeField(default=timezone.now)
    settled_at = models.DateTimeField(null=True)

    objects = PayoutQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["month", "member"], name="paid_once_a_month"),
            models.CheckConstraint(condition=Q(amount_cents__gt=0), name="payout_not_empty"),
        ]

    @property
    def account(self):
        """The account used, or the one the next try will use."""
        if self.status in (PayoutStatus.PENDING, PayoutStatus.CONFIRMED):
            return self.iban

        return self.member.iban
