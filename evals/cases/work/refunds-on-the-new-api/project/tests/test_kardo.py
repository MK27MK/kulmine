import hashlib
import hmac
import io
import json
import unittest
import urllib.error
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from refunds.kardo import KardoClient, KardoError, is_from_kardo

REFUND = {"id": "re_1", "payment": "pay_1", "amount": 1250, "currency": "eur", "created": 1796083200}


def answer(content):
    return io.BytesIO(json.dumps(content).encode())


def refusal(code, message):
    return urllib.error.HTTPError("https://kardo.test", code, "", {}, answer({"error": {"message": message}}))


class KardoClientTest(unittest.TestCase):
    def setUp(self):
        self.client = KardoClient("sk_test", "https://kardo.test/v1", pause=lambda seconds: None)

    def test_refund(self):
        with patch("urllib.request.urlopen", return_value=answer(REFUND)) as urlopen:
            refund = self.client.refund("pay_1", Decimal("12.50"), "EUR")
        self.assertEqual((refund.id, refund.amount, refund.currency), ("re_1", Decimal("12.50"), "EUR"))
        self.assertEqual(json.loads(urlopen.call_args.args[0].data), {"payment": "pay_1", "amount": 1250, "currency": "eur"})

    def test_yen_have_no_decimals(self):
        with patch("urllib.request.urlopen", return_value=answer({**REFUND, "currency": "jpy"})) as urlopen:
            self.client.refund("pay_1", Decimal("1250"), "JPY")
        self.assertEqual(json.loads(urlopen.call_args.args[0].data)["amount"], 1250)

    def test_declined_refund(self):
        with patch("urllib.request.urlopen", side_effect=refusal(402, "insufficient balance")):
            with self.assertRaisesRegex(KardoError, "insufficient balance"):
                self.client.refund("pay_1", Decimal("12.50"), "EUR")

    def test_tries_again_with_the_same_key(self):
        with patch("urllib.request.urlopen", side_effect=[refusal(503, "busy"), answer(REFUND)]) as urlopen:
            self.client.refund("pay_1", Decimal("12.50"), "EUR")
        first, second = [call.args[0].get_header("Idempotency-key") for call in urlopen.call_args_list]
        self.assertEqual(first, second)

    def test_reads_every_page(self):
        pages = [answer({"data": [REFUND], "has_more": True}), answer({"data": [{**REFUND, "id": "re_2"}], "has_more": False})]
        with patch("urllib.request.urlopen", side_effect=pages):
            refunds = self.client.refunds_since(date(2026, 12, 1))
        self.assertEqual([refund.id for refund in refunds], ["re_1", "re_2"])


class WebhookTest(unittest.TestCase):
    def test_signature(self):
        body = b'{"type": "refund.settled"}'
        signature = hmac.new(b"whsec_1", b"1796083200." + body, hashlib.sha256).hexdigest()
        headers = {"Kardo-Signature": f"t=1796083200,v1={signature}"}
        self.assertTrue(is_from_kardo("whsec_1", headers, body, now=1796083210))
        self.assertFalse(is_from_kardo("whsec_1", headers, body + b" ", now=1796083210))
        self.assertFalse(is_from_kardo("whsec_1", headers, body, now=1796083900))


if __name__ == "__main__":
    unittest.main()
