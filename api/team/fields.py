"""Columns a database dump cannot read.

    Python        "FR7699999000010000000018933"
    PostgreSQL    "gAAAAABn..."   Fernet: AES, signed with HMAC

The key is ENCRYPTION_KEY, outside the database. The app still holds it: this
protects a dump or a backup, not a compromised app.
"""

import base64

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings
from django.db import models

# Fernet takes 32 bytes: 16 to sign, 16 to encrypt.
_KEY_BYTES = 32


def _fernet():
    # Any text works as ENCRYPTION_KEY: HKDF turns it into the bytes Fernet needs.
    secret = settings.ENCRYPTION_KEY.encode()
    key = HKDF(algorithm=SHA256(), length=_KEY_BYTES, salt=None, info=b"pourboire").derive(secret)
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(text):
    # "" stays "", so "no IBAN" is still a plain query.
    if not text:
        return text

    return _fernet().encrypt(text.encode()).decode()


def decrypt(token):
    """Raises InvalidToken with another key."""
    if not token:
        return token

    return _fernet().decrypt(token.encode()).decode()


class EncryptedField(models.TextField):
    """Plain text in Python, encrypted in the database.

    Each value is encrypted with a new random IV: only "" can be looked up.
    """

    def get_prep_value(self, value):
        return encrypt(super().get_prep_value(value))

    def from_db_value(self, value, expression, connection):
        return decrypt(value)
