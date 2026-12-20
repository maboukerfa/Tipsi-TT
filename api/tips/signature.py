import hashlib
import hmac
import time

from django.conf import settings

SIGNATURE_HEADER = "X-Psp-Signature"
TIMESTAMP_HEADER = "X-Psp-Timestamp"

# A captured webhook is refused after this. Ahead too: a skewed clock is as wrong.
MAX_AGE_SECONDS = 5 * 60


def is_signed(body, timestamp, signature):
    """Check that the provider sent exactly these bytes, less than 5 minutes ago.

    It signs "<unix seconds>.<body>", so the time cannot be changed either.
    """
    # ASCII digits only: "²".isdigit() is True, but int("²") raises.
    if not (timestamp.isascii() and timestamp.isdigit()):
        return False
    if abs(time.time() - int(timestamp)) > MAX_AGE_SECONDS:
        return False

    signed = f"{timestamp}.".encode() + body
    expected = hmac.new(settings.PSP_WEBHOOK_SECRET.encode(), signed, hashlib.sha256).hexdigest()

    # Takes the same time wherever the first difference is, so it leaks nothing.
    return hmac.compare_digest(expected.encode(), signature.encode())
