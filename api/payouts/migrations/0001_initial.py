import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models

import team.fields


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("team", "0001_initial"),
        ("tips", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Payout",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("month", models.DateField()),
                ("amount_cents", models.PositiveIntegerField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DUE", "Due"),
                            ("PENDING", "Pending"),
                            ("CONFIRMED", "Confirmed"),
                            ("REFUSED", "Refused"),
                        ],
                        default="DUE",
                        max_length=10,
                    ),
                ),
                ("iban", team.fields.EncryptedField(blank=True)),
                ("reference", models.UUIDField(null=True, unique=True)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("settled_at", models.DateTimeField(null=True)),
                (
                    "member",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, to="team.member"
                    ),
                ),
                ("tips", models.ManyToManyField(to="tips.tip")),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(fields=("month", "member"), name="paid_once_a_month"),
                    models.CheckConstraint(
                        condition=models.Q(("amount_cents__gt", 0)), name="payout_not_empty"
                    ),
                ],
            },
        ),
    ]
