"""Client of the Kardo API, the payment provider."""
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

ATTEMPTS = 3
PAGE_SIZE = 100
SIGNATURE_TOLERANCE_SECONDS = 300
ZERO_DECIMAL_CURRENCIES = {"JPY", "KRW"}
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


def to_minor_units(amount, currency):
    return int(amount.scaleb(decimals_of(currency)))


def from_minor_units(units, currency):
    return Decimal(units).scaleb(-decimals_of(currency))


class KardoClient:
    def __init__(self, api_key, url, timeout_seconds=10, pause=time.sleep):
        self.api_key = api_key
        self.url = url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.pause = pause

    def refund(self, payment_id, amount, currency):
        """Refunds an amount, a Decimal in the currency's own unit. Returns the Refund."""
        body = {"payment": payment_id, "amount": to_minor_units(amount, currency), "currency": currency.lower()}
        return self._refund_of(self._call("POST", "/refunds", body))

    def refunds_since(self, day):
        """Every refund created on that day or later, the newest first."""
        query = {"limit": PAGE_SIZE, "created[gte]": int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())}
        refunds = []
        while True:
            page = self._call("GET", f"/refunds?{urllib.parse.urlencode(query)}")
            refunds += [self._refund_of(entry) for entry in page["data"]]
            if not page["has_more"]:
                return refunds
            query["starting_after"] = page["data"][-1]["id"]

    def _refund_of(self, entry):
        currency = entry["currency"].upper()
        return Refund(
            id=entry["id"],
            payment_id=entry["payment"],
            amount=from_minor_units(entry["amount"], currency),
            currency=currency,
            created_at=datetime.fromtimestamp(entry["created"], timezone.utc),
        )

    def _call(self, method, path, body=None):
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        if method == "POST":
            # The same key at each attempt: Kardo makes one refund.
            headers["Idempotency-Key"] = str(uuid.uuid4())
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(1, ATTEMPTS + 1):
            request = urllib.request.Request(self.url + path, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                if error.code < 500 or attempt == ATTEMPTS:
                    raise KardoError(self._message_of(error)) from error
            except (urllib.error.URLError, TimeoutError) as error:
                if attempt == ATTEMPTS:
                    raise KardoError(f"no answer from Kardo: {error}") from error
            self.pause(attempt)

    @staticmethod
    def _message_of(error):
        try:
            return json.load(error)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            return f"Kardo answered {error.code}"


def is_from_kardo(secret, headers, body, now=None):
    """True when the webhook call is signed by Kardo and recent. `headers` is a dict, `body` the raw bytes."""
    now = time.time() if now is None else now
    signature_header = {name.lower(): text for name, text in headers.items()}.get("kardo-signature", "")
    parts = dict(part.split("=", 1) for part in signature_header.split(",") if "=" in part)
    if not parts.get("t", "").isdigit() or abs(now - int(parts["t"])) > SIGNATURE_TOLERANCE_SECONDS:
        return False
    expected = hmac.new(secret.encode(), f"{parts['t']}.".encode() + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts.get("v1", ""))
