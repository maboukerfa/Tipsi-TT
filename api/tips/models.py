from uuid import uuid4

from django.db import IntegrityError, models, transaction
from django.db.models import Q
from django.utils import timezone

from tips.day import Shift

# €1 to €500, in cents.
MIN_CENTS = 100
MAX_CENTS = 50_000


class TipStatus(models.TextChoices):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    REFUSED = "REFUSED"

    # Confirmed by the provider for another amount: for a human to check. Final
    # here, in no pot, and it blocks no payout.
    HELD = "HELD"


class TipQuerySet(models.QuerySet):
    def mark_requested(self, tip_id):
        """Note a pending tip is sent to the provider now. Returns False if settled.

        One UPDATE checks and writes: the reconciler cannot refuse it in between.
        """
        updated = self.filter(id=tip_id, status=TipStatus.PENDING).update(
            requested_at=timezone.now()
        )
        return updated == 1

    def settle(self, tip_id, status):
        """Settle a pending tip. Returns False if it was settled already.

        One UPDATE checks and writes: two webhooks at once cannot both win.
        """
        updated = self.filter(id=tip_id, status=TipStatus.PENDING).update(
            status=status, settled_at=timezone.now()
        )
        return updated == 1


class Tip(models.Model):
    # Made here, never by the browser: it is also the provider's reference.
    id = models.UUIDField(primary_key=True, default=uuid4)

    # Sent by the browser in the Idempotency-Key header: a double click or a
    # retry finds the same tip. The default is for tips made outside the API.
    idempotency_key = models.UUIDField(unique=True, default=uuid4)
    amount_cents = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=TipStatus, default=TipStatus.PENDING)

    # Set once, from created_at. See day.py.
    day = models.DateField(db_index=True)
    shift = models.CharField(max_length=10, choices=Shift)
    created_at = models.DateTimeField()
    settled_at = models.DateTimeField(null=True)

    # Last sent to the provider. The reconciler waits a minute after it.
    requested_at = models.DateTimeField(default=timezone.now)

    objects = TipQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(amount_cents__gte=MIN_CENTS, amount_cents__lte=MAX_CENTS),
                name="tip_amount_in_range",
            ),
            models.CheckConstraint(condition=Q(shift__in=Shift.values), name="tip_shift_known"),
        ]


class ReceivedEventQuerySet(models.QuerySet):
    def first_time(self, event_id):
        """Note a provider event. Returns False if it was noted already.

        Call it in the transaction that applies the event: if applying fails,
        the note goes too, and the provider's retry gets through. The same
        event at the same moment waits on the key, then sees it.
        """
        try:
            with transaction.atomic():
                self.create(id=event_id)
        except IntegrityError:
            return False

        return True


class ReceivedEvent(models.Model):
    """A provider event already applied, for a tip or a payout."""

    id = models.UUIDField(primary_key=True)
    received_at = models.DateTimeField(default=timezone.now)

    objects = ReceivedEventQuerySet.as_manager()


class EventKind(models.TextChoices):
    REQUESTED = "REQUESTED"  # Payment asked of the provider. A retry adds one.
    UNREACHABLE = "UNREACHABLE"  # The provider never got that call, or refused it.
    UNANSWERED = "UNANSWERED"  # Sent, no answer: maybe charged, left pending.
    WEBHOOK = "WEBHOOK"  # The webhook settled the tip.
    DUPLICATE = "DUPLICATE"  # The same result again, ignored.
    CONFLICT = "CONFLICT"  # Another result once settled, ignored.
    RECONCILED = "RECONCILED"  # No webhook: the reconciler asked and settled it.
    UNKNOWN = "UNKNOWN"  # Unknown to the provider: refused, nobody charged.
    MISMATCH = "MISMATCH"  # Confirmed for another amount: held.


class TipEvent(models.Model):
    """What happened to a tip, for the manager. Only recorded: the status
    UPDATE decides, so a lost event never changes a settlement."""

    tip = models.ForeignKey(Tip, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=12, choices=EventKind)

    # The result that came with it. Empty for a payment call.
    outcome = models.CharField(max_length=10, choices=TipStatus, blank=True)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["tip", "at"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=EventKind.values), name="tip_event_kind_known"
            ),
        ]
