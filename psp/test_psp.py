import json
import tempfile
import time
import unittest
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID

from delivery import (
    MAX_ATTEMPTS,
    SIGNATURE_HEADER,
    TIMESTAMP_HEADER,
    Delivery,
    Faults,
    event_id,
    now_ms,
    sign,
)
from server import (
    REFUSED_IBAN,
    TEST_CARDS,
    Handler,
    TokenHandler,
    parse_payment,
    parse_payout,
    read_rate,
    read_secret,
)
from store import PENDING, Outcome, Payment, Store
from tokens import TOKEN_PREFIX, TokenStore

SECRET = "secret"
FAR_FUTURE = 10**15


class FakeApp(HTTPServer):
    """Stands in for the app: records webhooks, answers the status we choose."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), FakeAppHandler)
        self.status = 200
        self.received = []
        Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}/"


class FakeAppHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.received.append(
            (body, self.headers[TIMESTAMP_HEADER], self.headers[SIGNATURE_HEADER])
        )
        self.send_response(self.server.status)
        self.end_headers()

    def log_message(self, *args):
        pass


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "payments.sqlite3"
        self.store = Store(self.path)

        self.app = FakeApp()
        self.addCleanup(self.app.server_close)
        self.addCleanup(self.app.shutdown)

    def deliver(self, store=None, faults=None):
        Delivery(store or self.store, self.app.url, SECRET, faults or Faults()).deliver_due()

    def test_sends_signed_result_once(self):
        self.store.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=0))

        self.deliver()
        self.deliver()

        [(body, timestamp, signature)] = self.app.received
        self.assertEqual(
            json.loads(body),
            {
                "event_id": event_id(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=0)),
                "reference": "tip-1",
                "amount_cents": 1250,
                "outcome": "CONFIRMED",
            },
        )

        # Signed with the time of sending, so the app can refuse an old copy.
        self.assertLess(abs(int(timestamp) - time.time()), 5)
        self.assertEqual(signature, sign(timestamp, body, SECRET))

    def test_waits_until_due(self):
        self.store.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=now_ms() + 60_000))

        self.deliver()

        self.assertEqual(self.app.received, [])

    def test_restart_loses_nothing(self):
        self.store.add(Payment("tip-1", 1250, Outcome.REFUSED, due_at=0))

        self.deliver(Store(self.path))

        self.assertEqual(len(self.app.received), 1)

    def test_failure_is_retried_later(self):
        self.app.status = 500
        self.store.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=0))

        self.deliver()

        [payment] = self.store.due(FAR_FUTURE, MAX_ATTEMPTS)
        self.assertEqual(payment.attempts, 1)
        self.assertGreater(payment.due_at, now_ms())

    def test_wait_doubles(self):
        self.app.status = 500
        clock = now_ms()
        self.store.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=clock))
        waits = []

        # Each attempt is made exactly when due, on a frozen clock.
        for _ in range(MAX_ATTEMPTS - 1):
            with patch("delivery.now_ms", return_value=clock):
                self.deliver()

            [payment] = self.store.due(FAR_FUTURE, MAX_ATTEMPTS)
            waits.append(payment.due_at - clock)
            clock = payment.due_at

        self.assertEqual(waits, [2_000, 4_000, 8_000, 16_000])

    def test_gives_up_after_max_attempts(self):
        self.store.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=0))

        for _ in range(MAX_ATTEMPTS):
            self.store.postpone("tip-1", due_at=0)

        self.assertEqual(self.store.due(FAR_FUTURE, MAX_ATTEMPTS), [])

    def test_drops_on_purpose(self):
        # As if the app were down: retried later, or found by its reconciler.
        self.store.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=0))

        self.deliver(faults=Faults(failure_rate=1))

        self.assertEqual(self.app.received, [])
        [payment] = self.store.due(FAR_FUTURE, MAX_ATTEMPTS)
        self.assertEqual(payment.attempts, 1)

    def test_sends_twice_on_purpose(self):
        # The app must settle it once.
        self.store.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=0))

        self.deliver(faults=Faults(duplicate_rate=1))
        self.deliver(faults=Faults(duplicate_rate=1))

        [first, second] = self.app.received
        self.assertEqual(first[0], second[0])
        self.assertEqual(self.store.due(FAR_FUTURE, MAX_ATTEMPTS), [])

    def test_one_event_id_per_result(self):
        # The same at every delivery of a result: the app skips one it applied.
        self.store.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=0))
        self.store.add(Payment("tip-2", 1250, Outcome.CONFIRMED, due_at=0))

        self.deliver(faults=Faults(duplicate_rate=1))

        ids = [json.loads(body)["event_id"] for body, _, _ in self.app.received]
        self.assertEqual(len(ids), 4)
        self.assertEqual(ids[0], ids[1])
        self.assertEqual(ids[2], ids[3])
        self.assertNotEqual(ids[0], ids[2])
        self.assertEqual(str(UUID(ids[0])), ids[0])

    def test_no_faults_by_default(self):
        self.store.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=0))

        self.deliver()

        self.assertEqual(len(self.app.received), 1)

    def test_same_reference_is_one_payment(self):
        self.store.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=0))
        self.store.add(Payment("tip-1", 1250, Outcome.REFUSED, due_at=0))

        [payment] = self.store.due(FAR_FUTURE, MAX_ATTEMPTS)
        self.assertEqual(payment.outcome, Outcome.CONFIRMED)


class StatusTest(unittest.TestCase):
    """The app asks for an outcome whose webhook it never got."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.payments = Store(Path(folder.name) / "payments.sqlite3")
        self.payouts = Store(Path(folder.name) / "payouts.sqlite3")
        tokens = TokenStore(Path(folder.name) / "payments.sqlite3")

        QuietHandler.routes = {
            "/payments": (partial(parse_payment, tokens), self.payments),
            "/payouts": (parse_payout, self.payouts),
        }
        server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def get(self, path):
        """(status code, JSON body), errors included."""
        try:
            with urlopen(f"{self.url}{path}") as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    def test_pending_until_due(self):
        self.payments.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=now_ms() + 60_000))

        self.assertEqual(
            self.get("/payments/tip-1"),
            (200, {"reference": "tip-1", "amount_cents": 1250, "status": PENDING}),
        )

    def test_outcome_once_due(self):
        self.payments.add(Payment("tip-1", 1250, Outcome.REFUSED, due_at=0))

        _, body = self.get("/payments/tip-1")

        self.assertEqual(body["status"], Outcome.REFUSED)

    def test_failed_webhook_stays_settled(self):
        # A failed webhook moves due_at later. The payment itself is settled.
        self.payments.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=0))
        self.payments.postpone("tip-1", due_at=now_ms() + 60_000)

        _, body = self.get("/payments/tip-1")

        self.assertEqual(body["status"], Outcome.CONFIRMED)

    def test_payout(self):
        self.payouts.add(Payment("payout-1", 1250, Outcome.CONFIRMED, due_at=0))

        _, body = self.get("/payouts/payout-1")

        self.assertEqual(body["status"], Outcome.CONFIRMED)

    def test_unknown_reference(self):
        # A payment is not a payout: two files, two sets of references.
        self.payments.add(Payment("tip-1", 1250, Outcome.CONFIRMED, due_at=0))

        for path in ["/payments/tip-2", "/payouts/tip-1", "/payments/", "/other/tip-1"]:
            with self.subTest(path):
                status, _ = self.get(path)
                self.assertEqual(status, 404)

    def test_health(self):
        self.assertEqual(self.get("/health"), (200, {"status": "ok"}))


class QuietHandler(Handler):
    def log_message(self, *args):
        pass


class TokenTest(unittest.TestCase):
    """The customer's browser swaps a card for a token, on the public port."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tokens = TokenStore(Path(folder.name) / "payments.sqlite3")

        QuietTokenHandler.tokens = self.tokens
        server = ThreadingHTTPServer(("127.0.0.1", 0), QuietTokenHandler)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def send(self, method, path, body=None):
        """(status code, headers, raw body), errors included."""
        headers = {"Content-Type": "application/json"}
        try:
            with urlopen(Request(f"{self.url}{path}", body, headers, method=method)) as response:
                return response.status, response.headers, response.read()
        except HTTPError as error:
            with error:
                return error.code, error.headers, error.read()

    def post(self, data, path="/tokens"):
        """(status code, JSON body) of a POST."""
        status, _, body = self.send("POST", path, json.dumps(data).encode())
        return status, json.loads(body)

    def test_token_per_card(self):
        for card in TEST_CARDS:
            with self.subTest(card):
                status, body = self.post({"card": card})

                self.assertEqual(status, 201)
                self.assertTrue(body["token"].startswith(TOKEN_PREFIX))
                self.assertEqual(self.tokens.card_of(body["token"]), card)

    def test_refuses_unknown_card(self):
        for data in [{"card": "card_other"}, {"card": []}, {}, []]:
            with self.subTest(data):
                self.assertEqual(self.post(data), (400, {"error": "unknown test card"}))

    def test_refuses_bad_json(self):
        status, _, body = self.send("POST", "/tokens", b"not json")

        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(body))

    def test_any_origin_may_read(self):
        # Errors too: else the page cannot tell the customer what went wrong.
        for card in ["card_ok", "card_other"]:
            with self.subTest(card):
                _, headers, _ = self.send("POST", "/tokens", json.dumps({"card": card}).encode())
                self.assertEqual(headers["Access-Control-Allow-Origin"], "*")

    def test_preflight(self):
        status, headers, _ = self.send("OPTIONS", "/tokens")

        self.assertEqual(status, 204)
        self.assertEqual(headers["Access-Control-Allow-Origin"], "*")
        self.assertEqual(headers["Access-Control-Allow-Methods"], "POST")
        self.assertEqual(headers["Access-Control-Allow-Headers"], "Content-Type")

    def test_no_payments(self):
        # Paying takes the internal port: a browser holding a token cannot charge it.
        token = self.tokens.create("card_ok")
        data = {"reference": "tip-1", "amount_cents": 1250, "token": token}

        self.assertEqual(self.post(data, path="/payments"), (404, {"error": "not found"}))
        self.assertEqual(self.send("GET", "/payments/tip-1")[0], 404)


class QuietTokenHandler(TokenHandler):
    def log_message(self, *args):
        pass


class ParsePaymentTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tokens = TokenStore(Path(folder.name) / "payments.sqlite3")

    def parse(self, **changes):
        token = self.tokens.create("card_ok")
        data = {"reference": "tip-1", "amount_cents": 1250, "token": token} | changes
        return parse_payment(self.tokens, json.dumps(data))

    def test_token_decides_outcome(self):
        ok = self.tokens.create("card_ok")
        refused = self.tokens.create("card_refused")

        self.assertEqual(self.parse(token=ok).outcome, Outcome.CONFIRMED)
        self.assertEqual(self.parse(token=refused).outcome, Outcome.REFUSED)

    def test_refuses_unknown_token(self):
        # A card is not a token: the app never pays with one.
        for token in ["tok_unknown", "card_ok", None, []]:
            with self.subTest(token), self.assertRaises(ValueError):
                self.parse(token=token)

    def test_refuses_bad_input(self):
        bad_values = [
            {"amount_cents": 12.5},
            {"amount_cents": 1250.0},
            {"amount_cents": "1250"},
            {"amount_cents": True},
            {"amount_cents": 0},
            {"reference": ""},
        ]
        for changes in bad_values:
            with self.subTest(changes), self.assertRaises(ValueError):
                self.parse(**changes)

        for body in ["[]", "not json"]:
            with self.subTest(body), self.assertRaises(ValueError):
                parse_payment(self.tokens, body)


class ParsePayoutTest(unittest.TestCase):
    def parse(self, **changes):
        data = {"reference": "payout-1", "amount_cents": 1250, "iban": "FR76"} | changes
        return parse_payout(json.dumps(data))

    def test_account_decides_outcome(self):
        self.assertEqual(self.parse().outcome, Outcome.CONFIRMED)
        self.assertEqual(self.parse(iban=REFUSED_IBAN).outcome, Outcome.REFUSED)

    def test_refuses_bad_input(self):
        for changes in [{"iban": ""}, {"iban": None}, {"amount_cents": 0}, {"reference": ""}]:
            with self.subTest(changes), self.assertRaises(ValueError):
                self.parse(**changes)


if __name__ == "__main__":
    unittest.main()


class ReadRateTest(unittest.TestCase):
    def test_reads_a_share(self):
        for text, rate in [("0", 0.0), ("0.3", 0.3), ("1", 1.0)]:
            with self.subTest(text):
                self.assertEqual(read_rate({"RATE": text}, "RATE"), rate)

    def test_missing_means_none(self):
        self.assertEqual(read_rate({}, "RATE"), 0.0)

    def test_refuses_bad_values(self):
        # A typo must stop the simulator, not quietly turn faults off.
        for text in ["30%", "-0.1", "1.5", "nan", ""]:
            with self.subTest(text), self.assertRaises(ValueError):
                read_rate({"RATE": text}, "RATE")


class ReadSecretTest(unittest.TestCase):
    def test_reads_it(self):
        for demo in [{}, {"DEMO": "1"}]:
            with self.subTest(demo):
                self.assertEqual(read_secret({"KEY": "real"} | demo, "KEY", "demo"), "real")

    def test_demo_fills_in(self):
        self.assertEqual(read_secret({"DEMO": "1"}, "KEY", "demo"), "demo")

    def test_refuses_missing(self):
        # The demo value is in a public repo: never used unless asked for.
        for env in [{}, {"KEY": ""}, {"DEMO": "0"}]:
            with self.subTest(env), self.assertRaisesRegex(ValueError, "KEY is not set.*DEMO=1"):
                read_secret(env, "KEY", "demo")
