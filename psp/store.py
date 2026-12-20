"""Payments on disk, so a restart loses none."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from enum import StrEnum

SCHEMA = """
CREATE TABLE IF NOT EXISTS payment (
    reference    TEXT PRIMARY KEY,
    amount_cents INTEGER NOT NULL,
    outcome      TEXT NOT NULL,
    due_at       INTEGER NOT NULL,            -- milliseconds
    attempts     INTEGER NOT NULL DEFAULT 0,
    delivered_at INTEGER                      -- milliseconds
)
"""

# Same columns, same order as Payment.
SELECT = "SELECT reference, amount_cents, outcome, due_at, attempts FROM payment"

# What the provider answers while the outcome is not known yet.
PENDING = "PENDING"


class Outcome(StrEnum):
    CONFIRMED = "CONFIRMED"
    REFUSED = "REFUSED"


@dataclass(frozen=True)
class Payment:
    reference: str
    amount_cents: int
    outcome: str
    due_at: int
    attempts: int = 0

    def status(self, now):
        """PENDING until due, then the outcome, as a real provider answers.

        A failed webhook moves due_at later, not the outcome: an attempt is
        only made once the payment is due, so any attempt means it is settled.
        """
        if self.attempts > 0 or self.due_at <= now:
            return self.outcome

        return PENDING


class Store:
    def __init__(self, path):
        self._path = path
        self._write(SCHEMA)

    def add(self, payment):
        """Same reference twice: the first payment wins, nobody pays twice."""
        self._write(
            "INSERT OR IGNORE INTO payment (reference, amount_cents, outcome, due_at)"
            " VALUES (?, ?, ?, ?)",
            payment.reference,
            payment.amount_cents,
            payment.outcome,
            payment.due_at,
        )

    def due(self, now, max_attempts):
        with closing(self._connect()) as db:
            rows = db.execute(
                f"{SELECT} WHERE delivered_at IS NULL AND due_at <= ? AND attempts < ?"
                " ORDER BY due_at",
                (now, max_attempts),
            ).fetchall()

        return [Payment(*row) for row in rows]

    def find(self, reference):
        """None if this reference was never asked for."""
        with closing(self._connect()) as db:
            row = db.execute(f"{SELECT} WHERE reference = ?", (reference,)).fetchone()

        return Payment(*row) if row else None

    def mark_delivered(self, reference, now):
        self._write("UPDATE payment SET delivered_at = ? WHERE reference = ?", now, reference)

    def postpone(self, reference, due_at):
        self._write(
            "UPDATE payment SET attempts = attempts + 1, due_at = ? WHERE reference = ?",
            due_at,
            reference,
        )

    def _connect(self):
        # One connection per call: the HTTP threads and the delivery loop share the file.
        return sqlite3.connect(self._path)

    def _write(self, sql, *values):
        with closing(self._connect()) as db, db:
            db.execute(sql, values)
