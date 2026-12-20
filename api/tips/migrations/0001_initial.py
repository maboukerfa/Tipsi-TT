import uuid

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="ReceivedEvent",
            fields=[
                ("id", models.UUIDField(primary_key=True, serialize=False)),
                ("received_at", models.DateTimeField(default=django.utils.timezone.now)),
            ],
        ),
        migrations.CreateModel(
            name="Tip",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, primary_key=True, serialize=False)),
                ("idempotency_key", models.UUIDField(default=uuid.uuid4, unique=True)),
                ("amount_cents", models.PositiveIntegerField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PENDING", "Pending"),
                            ("CONFIRMED", "Confirmed"),
                            ("REFUSED", "Refused"),
                        ],
                        default="PENDING",
                        max_length=10,
                    ),
                ),
                ("day", models.DateField(db_index=True)),
                (
                    "shift",
                    models.CharField(
                        choices=[("MORNING", "Morning"), ("EVENING", "Evening")], max_length=10
                    ),
                ),
                ("created_at", models.DateTimeField()),
                ("settled_at", models.DateTimeField(null=True)),
                ("requested_at", models.DateTimeField(default=django.utils.timezone.now)),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            ("amount_cents__gte", 100), ("amount_cents__lte", 50000)
                        ),
                        name="tip_amount_in_range",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("shift__in", ["MORNING", "EVENING"])),
                        name="tip_shift_known",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="TipEvent",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("REQUESTED", "Requested"),
                            ("UNREACHABLE", "Unreachable"),
                            ("WEBHOOK", "Webhook"),
                            ("DUPLICATE", "Duplicate"),
                            ("CONFLICT", "Conflict"),
                            ("RECONCILED", "Reconciled"),
                            ("UNKNOWN", "Unknown"),
                        ],
                        max_length=12,
                    ),
                ),
                (
                    "outcome",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("PENDING", "Pending"),
                            ("CONFIRMED", "Confirmed"),
                            ("REFUSED", "Refused"),
                        ],
                        max_length=10,
                    ),
                ),
                ("at", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "tip",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="events",
                        to="tips.tip",
                    ),
                ),
            ],
            options={
                "indexes": [
                    models.Index(fields=["tip", "at"], name="tips_tipeve_tip_id_a55863_idx")
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "kind__in",
                                [
                                    "REQUESTED",
                                    "UNREACHABLE",
                                    "WEBHOOK",
                                    "DUPLICATE",
                                    "CONFLICT",
                                    "RECONCILED",
                                    "UNKNOWN",
                                ],
                            )
                        ),
                        name="tip_event_kind_known",
                    )
                ],
            },
        ),
    ]
