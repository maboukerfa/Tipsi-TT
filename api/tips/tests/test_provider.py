import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from tips.provider import NoAnswer, ProviderError, ProviderStatus, Report, SimulatedProvider

TOKEN = "tok_test"


class FakeProvider(HTTPServer):
    """A real HTTP server: records requests, answers the status we choose."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), FakeProviderHandler)
        self.status = 202
        self.delay = 0
        self.hang_up = False
        self.answer = b"{}"
        self.received = []
        Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}"


class FakeProviderHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.received.append((self.path, json.loads(body)))
        time.sleep(self.server.delay)

        # Returning without a response closes the connection.
        if self.server.hang_up:
            return

        self.send_response(self.server.status)
        self.end_headers()

    def do_GET(self):
        self.server.received.append((self.path, None))
        self.send_response(self.server.status)
        self.end_headers()
        self.wfile.write(self.server.answer)

    def log_message(self, *args):
        pass


class SimulatedProviderTest(TestCase):
    def setUp(self):
        self.server = FakeProvider()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

        self.reference = uuid4()

    def request_payment(self):
        SimulatedProvider(self.server.url).request_payment(self.reference, 1250, TOKEN)

    def test_sends_payment(self):
        self.request_payment()

        [(path, body)] = self.server.received
        self.assertEqual(path, "/payments")
        self.assertEqual(
            body, {"reference": str(self.reference), "amount_cents": 1250, "token": TOKEN}
        )

    def test_sends_payout(self):
        SimulatedProvider(self.server.url).request_payout(self.reference, 1250, "FR76")

        [(path, body)] = self.server.received
        self.assertEqual(path, "/payouts")
        self.assertEqual(
            body, {"reference": str(self.reference), "amount_cents": 1250, "iban": "FR76"}
        )

    def assertNotCharged(self):
        """ProviderError, not NoAnswer: the provider has nothing to charge."""
        with self.assertRaises(ProviderError) as caught:
            self.request_payment()

        self.assertNotIsInstance(caught.exception, NoAnswer)

    def test_refused_request(self):
        self.server.status = 400
        self.assertNotCharged()

    def test_server_error(self):
        # It may have charged before failing.
        self.server.status = 500
        with self.assertRaises(NoAnswer):
            self.request_payment()

    def test_too_slow(self):
        # It got the request and may charge after we stop waiting.
        self.server.delay = 0.5
        with patch("tips.provider.TIMEOUT_SECONDS", 0.1), self.assertRaises(NoAnswer):
            self.request_payment()

    def test_hangs_up(self):
        # It read the request, then closed without answering.
        self.server.hang_up = True
        with self.assertRaises(NoAnswer):
            self.request_payment()

    def test_unreachable(self):
        self.server.shutdown()
        self.server.server_close()

        self.assertNotCharged()


class StatusTest(TestCase):
    """Asking for an outcome whose webhook never came."""

    def setUp(self):
        self.server = FakeProvider()
        self.server.status = 200
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

        self.reference = uuid4()
        self.provider = SimulatedProvider(self.server.url)

    def answer(self, status="CONFIRMED", amount_cents=1250):
        body = {"reference": str(self.reference), "amount_cents": amount_cents, "status": status}
        self.server.answer = json.dumps(body).encode()

    def test_payment(self):
        self.answer("CONFIRMED")

        report = self.provider.payment_status(self.reference)

        self.assertEqual(report, Report(ProviderStatus.CONFIRMED, 1250))
        [(path, _)] = self.server.received
        self.assertEqual(path, f"/payments/{self.reference}")

    def test_payout(self):
        self.answer("PENDING")

        report = self.provider.payout_status(self.reference)

        self.assertEqual(report, Report(ProviderStatus.PENDING, 1250))
        [(path, _)] = self.server.received
        self.assertEqual(path, f"/payouts/{self.reference}")

    def test_unknown_reference(self):
        # The request never reached the provider: nothing was charged.
        self.server.status = 404

        self.assertIsNone(self.provider.payment_status(self.reference))

    def test_unreadable_answer(self):
        bad_answers = [
            b"not json",
            b"[]",
            json.dumps({"amount_cents": 1250}).encode(),
            json.dumps({"status": "LOST", "amount_cents": 1250}).encode(),
            json.dumps({"status": "CONFIRMED", "amount_cents": 12.5}).encode(),
            json.dumps({"status": "CONFIRMED", "amount_cents": True}).encode(),
        ]
        for answer in bad_answers:
            self.server.answer = answer
            with self.subTest(answer), self.assertRaises(ProviderError):
                self.provider.payment_status(self.reference)

    def test_provider_down(self):
        self.server.status = 500
        with self.assertRaises(ProviderError):
            self.provider.payment_status(self.reference)

        self.server.shutdown()
        self.server.server_close()
        with self.assertRaises(ProviderError):
            self.provider.payment_status(self.reference)
