"""The way out to the payment provider. Another provider is another class here."""

import json
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from http import HTTPStatus
from http.client import HTTPException
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

from django.conf import settings

TIMEOUT_SECONDS = 5

# Past this, the provider has stopped retrying its webhook: the app asks instead.
# The simulator's last try comes about 40 s after the payment.
WEBHOOK_DEADLINE = timedelta(minutes=1)


class ProviderError(Exception):
    """The provider did not accept the request. Asking again is safe."""


class NoAnswer(ProviderError):
    """Sent, but no answer came back: the provider may have it. Ask it later."""


class ProviderStatus(StrEnum):
    """Same values as a tip's or a payout's status."""

    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    REFUSED = "REFUSED"


@dataclass(frozen=True)
class Report:
    """What the provider says about one reference."""

    status: ProviderStatus
    amount_cents: int


class PaymentProvider(Protocol):
    def request_payment(self, reference: UUID, amount_cents: int, token: str) -> None:
        """Charge the card behind a token. The result comes later, by webhook."""

    def request_payout(self, reference: UUID, amount_cents: int, iban: str) -> None:
        """Send money to an account. The result comes later, by webhook."""

    def payment_status(self, reference: UUID) -> Report | None:
        """Ask for a result whose webhook never came. None if the provider never got it."""

    def payout_status(self, reference: UUID) -> Report | None:
        """Same, for a payout."""


class SimulatedProvider:
    def __init__(self, url):
        self._url = url

    def request_payment(self, reference, amount_cents, token):
        self._post(
            "/payments", {"reference": str(reference), "amount_cents": amount_cents, "token": token}
        )

    def request_payout(self, reference, amount_cents, iban):
        self._post(
            "/payouts", {"reference": str(reference), "amount_cents": amount_cents, "iban": iban}
        )

    def payment_status(self, reference):
        return self._get(f"/payments/{reference}")

    def payout_status(self, reference):
        return self._get(f"/payouts/{reference}")

    def _get(self, path):
        # urlopen raises on anything but 2xx. HTTPError first: it is an OSError.
        try:
            with urlopen(f"{self._url}{path}", timeout=TIMEOUT_SECONDS) as response:
                body = response.read()
        except HTTPError as error:
            if error.code != HTTPStatus.NOT_FOUND:
                raise ProviderError(str(error)) from error
            return None
        except (OSError, HTTPException) as error:
            raise ProviderError(str(error)) from error

        return _read_report(body)

    def _post(self, path, data):
        body = json.dumps(data).encode()
        request = Request(f"{self._url}{path}", body, {"Content-Type": "application/json"})

        # urlopen raises on anything but 2xx. It wraps in URLError only what
        # fails before the request is sent: then the provider has nothing.
        # Anything after, a timeout or a 5xx, may come after the charge.
        # HTTPError is a URLError, and both are OSErrors: order matters.
        try:
            with urlopen(request, timeout=TIMEOUT_SECONDS):
                return
        except HTTPError as error:
            if error.code < HTTPStatus.INTERNAL_SERVER_ERROR:
                raise ProviderError(str(error)) from error
            raise NoAnswer(str(error)) from error
        except URLError as error:
            raise ProviderError(str(error)) from error
        except (OSError, HTTPException) as error:
            raise NoAnswer(str(error)) from error


def _read_report(body):
    """Raises ProviderError on an answer we do not understand."""
    try:
        data = json.loads(body)
        status = ProviderStatus(data["status"])
        amount_cents = data["amount_cents"]
    except (ValueError, KeyError, TypeError) as error:
        raise ProviderError(f"unreadable answer: {error}") from error

    # type() and not isinstance(): True is an int in Python.
    if type(amount_cents) is not int:
        raise ProviderError("amount_cents is not an integer")

    return Report(status, amount_cents)


def payment_provider() -> PaymentProvider:
    return SimulatedProvider(settings.PSP_URL)
