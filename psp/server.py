"""Simulated payment provider. Plain Python, no link with the app's code.

browser -- POST /tokens --> 201 token          public port: the app never sees the card
app -- POST /payments --> 202 at once          a customer pays the restaurant, by token
app -- POST /payouts ---> 202 at once          the restaurant pays its team
app <-- signed webhook -- 2 to 5 seconds later; may be lost or sent twice on purpose
app -- GET /payments/<reference> --> PENDING until then, then the outcome. Same for payouts.
"""

import json
import os
import random
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from delivery import Delivery, Faults, now_ms, run
from store import Outcome, Payment, Store
from tokens import TokenStore

PORT = 8001

# Where the customer's browser sends the card. The app talks to PORT only.
PUBLIC_PORT = 8011

# The delivery loop adds up to one second.
MIN_DELAY_MS = 2_000
MAX_DELAY_MS = 4_000

# The card decides the result, so a demo is predictable.
TEST_CARDS = {
    "card_ok": Outcome.CONFIRMED,
    "card_refused": Outcome.REFUSED,
}

# The bank refuses this account. It accepts any other.
REFUSED_IBAN = "FR7699999000010000000099928"


def parse_payment(tokens, body):
    """Turn a request body into a payment. Raises ValueError if it is not valid."""
    data = _parse(body)

    # The token stands for a card the browser sent us. A card itself is refused.
    token = data.get("token")
    card = tokens.card_of(token) if isinstance(token, str) else None
    if card not in TEST_CARDS:
        raise ValueError("unknown token")

    return Payment(data["reference"], data["amount_cents"], TEST_CARDS[card], _due_at())


def parse_payout(body):
    """Same as a payment, but an account receives the money."""
    data = _parse(body)

    iban = data.get("iban")
    if not isinstance(iban, str) or not iban:
        raise ValueError("iban is required")

    outcome = Outcome.REFUSED if iban == REFUSED_IBAN else Outcome.CONFIRMED
    return Payment(data["reference"], data["amount_cents"], outcome, _due_at())


def _parse(body):
    """What both requests have: a reference and an amount."""
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("expected an object")

    reference = data.get("reference")
    if not isinstance(reference, str) or not reference:
        raise ValueError("reference is required")

    # type() and not isinstance(): True is an int in Python.
    amount_cents = data.get("amount_cents")
    if type(amount_cents) is not int or amount_cents <= 0:
        raise ValueError("amount_cents must be a positive integer")

    return data


def read_rate(env, name):
    """A share of webhooks, between 0 and 1. Missing = 0.

    Raises ValueError otherwise: a typo must stop the simulator, not quietly
    turn its faults off.
    """
    text = env.get(name)
    if text is None:
        return 0.0

    # float() raises on "30%" and "". NaN fails the range check.
    rate = float(text)
    if not 0 <= rate <= 1:
        raise ValueError(f"{name} must be between 0 and 1, not {text}")

    return rate


def read_secret(env, name, demo_value):
    """The demo value only with DEMO=1: it is in a public repo.

    Raises ValueError otherwise, so a forgotten secret stops the simulator.
    """
    value = env.get(name, "")
    if value:
        return value

    if env.get("DEMO") != "1":
        raise ValueError(
            f"{name} is not set. Put it in .env, or run the demo: DEMO=1 docker compose up"
        )

    return demo_value


def _parse_card(body):
    """The test card of a token request. Raises ValueError if it is not valid."""
    data = json.loads(body)
    card = data.get("card") if isinstance(data, dict) else None
    if not isinstance(card, str) or card not in TEST_CARDS:
        raise ValueError("unknown test card")

    return card


def _due_at():
    return now_ms() + random.randint(MIN_DELAY_MS, MAX_DELAY_MS)


class Handler(BaseHTTPRequestHandler):
    # {path: (how to read the request, where to keep it)}
    routes = {}

    def do_GET(self):
        if self.path == "/health":
            self._reply(HTTPStatus.OK, {"status": "ok"})
            return

        # "/payouts/abc" -> ("/payouts", "abc")
        route, _, reference = self.path.rpartition("/")
        if route not in self.routes:
            self._reply(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return

        _, store = self.routes[route]
        payment = store.find(reference)
        if payment is None:
            self._reply(HTTPStatus.NOT_FOUND, {"error": "unknown reference"})
            return

        status = payment.status(now_ms())
        self._reply(
            HTTPStatus.OK,
            {"reference": reference, "amount_cents": payment.amount_cents, "status": status},
        )

    def do_POST(self):
        if self.path not in self.routes:
            self._reply(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return

        parse, store = self.routes[self.path]
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            payment = parse(body)
        except ValueError as error:
            self._reply(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return

        store.add(payment)
        self._reply(HTTPStatus.ACCEPTED, {"reference": payment.reference})

    def _reply(self, status, body):
        payload = json.dumps(body).encode()

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class TokenHandler(BaseHTTPRequestHandler):
    """Public port: the customer's browser swaps a card for a token.

    CORS * is fine here: no cookie, no secret, and a token alone pays nothing.
    Charging takes the merchant API on the internal port, like a provider's
    publishable key.
    """

    # Set by main(), like Handler.routes.
    tokens = None

    # Same JSON answer as Handler. end_headers() adds the CORS header.
    _reply = Handler._reply

    def do_OPTIONS(self):
        if self.path != "/tokens":
            self._reply(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return

        # Preflight: the browser asks first, since it sends JSON from another origin.
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Methods", "POST")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        self._reply(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self):
        if self.path != "/tokens":
            self._reply(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return

        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            card = _parse_card(body)
        except ValueError as error:
            self._reply(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return

        self._reply(HTTPStatus.CREATED, {"token": self.tokens.create(card)})

    def end_headers(self):
        # On every answer, errors too: without it the browser hides the answer from the page.
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()


def main():
    secret = read_secret(os.environ, "PSP_WEBHOOK_SECRET", "demo-only-webhook-secret")
    webhook_url = os.environ.get("WEBHOOK_URL", "http://127.0.0.1:8000/api/webhooks/payments")
    payout_webhook_url = os.environ.get(
        "PAYOUT_WEBHOOK_URL", "http://127.0.0.1:8000/api/webhooks/payouts"
    )

    # Two files, so money in and money out never share a reference.
    payments_path = os.environ.get("PSP_DB", "payments.sqlite3")
    payments = Store(payments_path)
    payouts = Store(os.environ.get("PSP_PAYOUT_DB", "payouts.sqlite3"))

    # Next to the payments: a token is only ever spent on one.
    tokens = TokenStore(payments_path)

    Handler.routes = {
        "/payments": (partial(parse_payment, tokens), payments),
        "/payouts": (parse_payout, payouts),
    }
    server = ThreadingHTTPServer(("", PORT), Handler)
    Thread(target=server.serve_forever, daemon=True).start()

    TokenHandler.tokens = tokens
    public = ThreadingHTTPServer(("", PUBLIC_PORT), TokenHandler)
    Thread(target=public.serve_forever, daemon=True).start()

    # 0 unless set: tests and a plain run deliver every webhook once.
    faults = Faults(
        failure_rate=read_rate(os.environ, "PSP_FAILURE_RATE"),
        duplicate_rate=read_rate(os.environ, "PSP_DUPLICATE_RATE"),
    )

    # Main thread on purpose: if deliveries crash, the process stops and Docker
    # restarts it, instead of accepting payments that never settle.
    run(
        [
            Delivery(payments, webhook_url, secret, faults),
            Delivery(payouts, payout_webhook_url, secret, faults),
        ]
    )


if __name__ == "__main__":
    main()
