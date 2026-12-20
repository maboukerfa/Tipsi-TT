"""Cards swapped for tokens, so the app pays without ever seeing a card."""

import secrets
import sqlite3
from contextlib import closing

from delivery import now_ms

SCHEMA = """
CREATE TABLE IF NOT EXISTS token (
    token      TEXT PRIMARY KEY,
    card       TEXT NOT NULL,
    created_at INTEGER NOT NULL             -- milliseconds
)
"""

# Tells a token from a card at a glance, as real providers do.
TOKEN_PREFIX = "tok_"

# 128 random bits: nobody guesses a token issued to someone else.
TOKEN_BYTES = 16


class TokenStore:
    def __init__(self, path):
        self._path = path
        self._write(SCHEMA)

    def create(self, card):
        token = TOKEN_PREFIX + secrets.token_urlsafe(TOKEN_BYTES)
        self._write(
            "INSERT INTO token (token, card, created_at) VALUES (?, ?, ?)", token, card, now_ms()
        )
        return token

    def card_of(self, token):
        """None if this token was never issued."""
        with closing(self._connect()) as db:
            row = db.execute("SELECT card FROM token WHERE token = ?", (token,)).fetchone()

        return row[0] if row else None

    def _connect(self):
        # One connection per call: the HTTP threads of both ports share the file.
        return sqlite3.connect(self._path)

    def _write(self, sql, *values):
        with closing(self._connect()) as db, db:
            db.execute(sql, values)
