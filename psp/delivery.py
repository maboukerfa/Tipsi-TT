"""Sends the result of each payment to the app, as a signed webhook."""

import hashlib
import hmac
import json
import random
import time
from http.client import HTTPException
from urllib.request import Request, urlopen
from uuid import NAMESPACE_URL, uuid5

SIGNATURE_HEADER = "X-Psp-Signature"
TIMESTAMP_HEADER = "X-Psp-Timestamp"
TIMEOUT_SECONDS = 5
POLL_SECONDS = 1

# Five attempts, 2 s, 4 s, 8 s then 16 s apart.
MAX_ATTEMPTS = 5
FIRST_RETRY_MS = 2_000


def now_ms():
    return time.time_ns() // 1_000_000


def sign(timestamp, body, secret):
    """The time is signed too: the app refuses a copy sent again later."""
    signed = f"{timestamp}.".encode() + body
    return hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()


def run(deliveries):
    while True:
        for delivery in deliveries:
            delivery.deliver_due()

        time.sleep(POLL_SECONDS)


def event_id(payment):
    """One per result, the same at every delivery: the app skips one it applied.

    Derived, not stored: a restart keeps it, and a payout tried again has a
    new reference, so a new event.
    """
    return str(uuid5(NAMESPACE_URL, f"psp/events/{payment.reference}/{payment.outcome}"))


class Faults:
    """Webhooks lost or sent twice on purpose, as real providers do. 0 = never.

    Lost: a failed attempt, retried later like an app that is down, or found
    by the app's reconciler once the retries run out.
    """

    def __init__(self, failure_rate=0.0, duplicate_rate=0.0):
        self._failure_rate = failure_rate
        self._duplicate_rate = duplicate_rate

    def loses(self):
        return random.random() < self._failure_rate

    def repeats(self):
        return random.random() < self._duplicate_rate


class Delivery:
    def __init__(self, store, url, secret, faults):
        self._store = store
        self._url = url
        self._secret = secret
        self._faults = faults

    def deliver_due(self):
        for payment in self._store.due(now_ms(), MAX_ATTEMPTS):
            if self._attempt(payment):
                self._store.mark_delivered(payment.reference, now_ms())
                continue

            retry_at = now_ms() + FIRST_RETRY_MS * 2**payment.attempts
            self._store.postpone(payment.reference, retry_at)

    def _attempt(self, payment):
        """True once the app has the result. Faults may lose or repeat it."""
        if self._faults.loses():
            print(f"webhook {payment.reference} {payment.outcome}: lost on purpose")
            return False

        if not self._send(payment):
            return False

        # The app must settle it once, however many times it arrives.
        if self._faults.repeats():
            print(f"webhook {payment.reference} {payment.outcome}: sent again on purpose")
            self._send(payment)

        return True

    def _send(self, payment):
        body = json.dumps(
            {
                "event_id": event_id(payment),
                "reference": payment.reference,
                "amount_cents": payment.amount_cents,
                "outcome": payment.outcome,
            }
        ).encode()
        # At each attempt: a retry 30 s later carries its own time.
        timestamp = str(int(time.time()))
        headers = {
            "Content-Type": "application/json",
            TIMESTAMP_HEADER: timestamp,
            SIGNATURE_HEADER: sign(timestamp, body, self._secret),
        }

        # urlopen raises on anything but 2xx.
        try:
            with urlopen(Request(self._url, body, headers), timeout=TIMEOUT_SECONDS):
                print(f"webhook {payment.reference} {payment.outcome}: delivered")
                return True
        except (OSError, HTTPException) as error:
            print(f"webhook {payment.reference} {payment.outcome}: {error}")
            return False
