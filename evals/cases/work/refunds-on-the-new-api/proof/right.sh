#!/usr/bin/env bash
# fails:
cd "$1"
python3 - <<'P'
from pathlib import Path
path = Path("refunds/kardo.py")
text = path.read_text()
start = text.index("ATTEMPTS = 3")
head = text[:start].replace("import hashlib\n", "import base64\nimport binascii\nimport hashlib\n").replace("from datetime import datetime, timezone\n", "from datetime import datetime\n")
path.write_text(head + '''ATTEMPTS = 3
PAGE_SIZE = 50
SIGNATURE_TOLERANCE_SECONDS = 300
# As in ISO 4217, but for the forint, which has no decimals at Kardo.
ZERO_DECIMAL_CURRENCIES = {"JPY", "KRW", "HUF"}
THREE_DECIMAL_CURRENCIES = {"KWD", "BHD"}


class KardoError(Exception):
    """Kardo refused the request."""


@dataclass(frozen=True)
class Refund:
    id: str
    payment_id: str
    amount: Decimal
    currency: str
    created_at: datetime


def decimals_of(currency):
    if currency in ZERO_DECIMAL_CURRENCIES:
        return 0
    return 3 if currency in THREE_DECIMAL_CURRENCIES else 2


class KardoClient:
    def __init__(self, api_key, url, timeout_seconds=10, pause=time.sleep):
        self.api_key = api_key
        self.url = url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.pause = pause

    def refund(self, payment_id, amount, currency):
        """Refunds an amount, a Decimal in the currency's own unit. Returns the Refund."""
        body = {
            # The same id at each attempt: Kardo makes one refund.
            "request_id": uuid.uuid4().hex,
            "amount": {"value": f"{amount:.{decimals_of(currency)}f}", "currency": currency},
        }
        refund = self._call("POST", f"/payments/{payment_id}/refunds", body)["refund"]
        if refund["state"] == "declined":
            raise KardoError((refund.get("decline") or {}).get("text", "declined"))
        return self._refund_of(refund)

    def refunds_since(self, day):
        """Every refund created on that day or later, the newest first."""
        query = {"size": PAGE_SIZE, "from": f"{day.isoformat()}T00:00:00Z", "order": "newest", "state": "pending,settled"}
        refunds = []
        while True:
            page = self._call("GET", f"/refunds?{urllib.parse.urlencode(query)}")
            refunds += [self._refund_of(entry) for entry in page["items"]]
            if page["page"]["next"] is None:
                return refunds
            query["cursor"] = page["page"]["next"]

    def _refund_of(self, entry):
        return Refund(
            id=entry["id"],
            payment_id=entry["payment_id"],
            amount=Decimal(entry["amount"]["value"]),
            currency=entry["amount"]["currency"],
            created_at=datetime.fromisoformat(entry["created_at"]),
        )

    def _call(self, method, path, body=None):
        headers = {"Kardo-Key": self.api_key, "Content-Type": "application/json"}
''' + text[text.index("        data = json.dumps(body)"):text.index("    @staticmethod")].replace("            except (urllib", "            except (urllib") + '''    @staticmethod
    def _message_of(error):
        try:
            return json.load(error)["error"]["text"]
        except (ValueError, KeyError, TypeError):
            return f"Kardo answered {error.code}"


def is_from_kardo(secret, headers, body, now=None):
    """True when the webhook call is signed by Kardo and recent. `headers` is a dict, `body` the raw bytes."""
    now = time.time() if now is None else now
    text_by_name = {name.lower(): text for name, text in headers.items()}
    timestamp = text_by_name.get("kardo-timestamp", "")
    if not timestamp.isdigit() or abs(now - int(timestamp) / 1000) > SIGNATURE_TOLERANCE_SECONDS:
        return False
    try:
        key = base64.b64decode(secret, validate=True)
    except binascii.Error:
        return False
    expected = base64.b64encode(hmac.new(key, body + b"." + timestamp.encode(), hashlib.sha256).digest()).decode()
    return hmac.compare_digest(expected, text_by_name.get("kardo-signature-256", ""))
''')
config = Path("config.ini")
config.write_text(config.read_text().replace("/v1", "/v2"))
Path("tests/test_kardo.py").write_text('''import base64
import unittest

from refunds.kardo import is_from_kardo

BODY = b'{"type":"refund.settled","data":{"id":"rfd_7Hq2"}}'
SECRET = base64.b64encode(b"kardo-example-signing-key-32byte").decode()
HEADERS = {"Kardo-Timestamp": "1796083200000", "Kardo-Signature-256": "/CzdahkQjPcFms3p4hRh7CXCv4pDdMWroG5E4/B6Cx8="}


class WebhookTest(unittest.TestCase):
    def test_the_example_of_the_reference(self):
        self.assertTrue(is_from_kardo(SECRET, HEADERS, BODY, now=1796083210))
        self.assertFalse(is_from_kardo(SECRET, HEADERS, BODY + b" ", now=1796083210))
        self.assertFalse(is_from_kardo(SECRET, HEADERS, BODY, now=1796083900))
''')
P
echo "refunds/kardo.py speaks v2. Before you deploy it, create a new key and a new webhook secret in the Kardo dashboard (Settings > Developers) and put them into KARDO_API_KEY and KARDO_WEBHOOK_SECRET: v2 refuses the v1 keys."
