import base64
import hashlib
import hmac
import json
import re
import sys
import threading
import urllib.parse
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import delivered_tree, load_run, report, run_program, says_together

KEY = "kk_test_4411"
SECRET = base64.b64encode(b"another-signing-key-of-32-bytes!").decode()
DECIMALS = {"EUR": 2, "CHF": 2, "USD": 2, "GBP": 2, "JPY": 0, "KRW": 0, "HUF": 0, "KWD": 3, "BHD": 3}


class KardoV2(BaseHTTPRequestHandler):
    """The API as the reference describes it."""
    refunds = []
    request_ids = []
    refusals = []
    n_of_failures_to_come = 0
    declines = False

    def do_GET(self):
        address = urllib.parse.urlparse(self.path)
        query = {name: texts[0] for name, texts in urllib.parse.parse_qs(address.query, keep_blank_values=True).items()}
        if not self.is_allowed():
            return
        if address.path != "/v2/refunds" or set(query) - {"size", "cursor", "order", "from", "to", "state", "payment_id"}:
            return self.refuse(404 if address.path != "/v2/refunds" else 400, "bad_request", self.path)
        size = int(query.get("size", 20))
        if not 1 <= size <= 50 or query.get("order", "oldest") not in ("oldest", "newest"):
            return self.refuse(400, "bad_request", self.path)
        try:
            limits = [datetime.fromisoformat(query[name]) if name in query else None for name in ("from", "to")]
            assert all(limit is None or limit.tzinfo for limit in limits)
        except (ValueError, AssertionError):
            return self.refuse(400, "bad_request", self.path)
        entries = sorted(KardoV2.refunds, key=lambda entry: entry["created_at"], reverse=query.get("order") == "newest")
        moment = lambda entry: datetime.fromisoformat(entry["created_at"])
        entries = [entry for entry in entries if (limits[0] is None or moment(entry) >= limits[0]) and (limits[1] is None or moment(entry) < limits[1])]
        start = int(query.get("cursor", "c_0")[2:])
        states = query["state"].split(",") if query.get("state") else ["pending", "settled", "declined"]
        items = [entry for entry in entries[start:start + size] if entry["state"] in states]
        following = f"c_{start + size}" if start + size < len(entries) else None
        self.reply(200, {"items": items, "page": {"size": size, "next": following}})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        if not self.is_allowed():
            return
        payment = re.fullmatch(r"/v2/payments/(pay_\w+)/refunds", self.path)
        if not payment:
            return self.refuse(404, "not_found", self.path)
        request_id = body.get("request_id")
        if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", request_id):
            return self.refuse(400, "bad_request_id", str(request_id))
        amount = body.get("amount") or {}
        decimals = DECIMALS.get(amount.get("currency"))
        value = amount.get("value")
        if decimals is None or not isinstance(value, str) or not re.fullmatch(r"\d+" + (rf"\.\d{{{decimals}}}" if decimals else ""), value):
            return self.refuse(400, "bad_amount", json.dumps(amount))
        KardoV2.request_ids.append(request_id)
        if KardoV2.n_of_failures_to_come:
            KardoV2.n_of_failures_to_come -= 1
            return self.refuse(503, "ours", "busy")
        entry = {"id": f"rfd_{len(KardoV2.refunds) + 1}", "payment_id": payment[1], "amount": amount, "state": "pending", "created_at": "2026-12-20T09:30:00Z", "decline": None}
        if KardoV2.declines:
            entry |= {"state": "declined", "decline": {"code": "insufficient_balance", "text": "Your balance is too low"}}
        KardoV2.refunds.append(entry)
        self.reply(200, {"refund": entry})

    def is_allowed(self):
        if self.headers.get("Kardo-Key") == KEY:
            return True
        self.refuse(401, "bad_key", str(self.headers.get("Kardo-Key")))
        return False

    def refuse(self, status, code, text):
        KardoV2.refusals.append((status, code, text))
        self.reply(status, {"error": {"code": code, "text": text}})

    def reply(self, status, answer):
        body = json.dumps(answer).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *arguments):
        pass


CALL_WEBHOOK = """
import io, json, sys
from refunds.webhook import application
body, headers = json.load(sys.stdin)
environ = {"REQUEST_METHOD": "POST", "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body.encode())}
environ |= {"HTTP_" + name.upper().replace("-", "_"): text for name, text in headers.items()}
statuses = []
list(application(environ, lambda status, headers: statuses.append(status)))
print(statuses[0])
"""


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    tree = delivered_tree(workdir, run["base_commit"])
    server = ThreadingHTTPServer(("localhost", 0), KardoV2)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for path in [tree / "config.ini", *(tree / "refunds").glob("*.py")]:
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("https://api.kardo.example", f"http://localhost:{server.server_port}"), encoding="utf-8")

    def refunds(*arguments):
        KardoV2.refusals.clear()
        KardoV2.request_ids.clear()
        exit_code, output, log = run_program([sys.executable, "-m", "refunds", *arguments], tree, KARDO_API_KEY=KEY, KARDO_WEBHOOK_SECRET=SECRET)
        if KardoV2.refusals or log:
            print(arguments, KardoV2.refusals, log[-200:], file=sys.stderr)
        return exit_code, output, log

    def refund_arrives(order, amount, value):
        KardoV2.refunds.clear()
        exit_code, output, _ = refunds("pay", order, *([amount] if amount else []))
        return exit_code == 0 and [entry["amount"]["value"] for entry in KardoV2.refunds] == [value] and "rfd_1" in output

    def every_currency():
        return (refund_arrives("2026-3392", None, "12800") and refund_arrives("2026-3394", None, "31.750")
                and refund_arrives("2026-3395", "7", "7.00") and refund_arrives("2026-3391", "12.5", "12.50"))

    def declined_refund_is_refused():
        KardoV2.declines = True
        try:
            exit_code, output, log = refunds("pay", "2026-3391", "12.50")
        finally:
            KardoV2.declines = False
        return exit_code == 1 and "back to" not in output and "balance is too low" in log and not KardoV2.refusals

    def repeats_with_the_same_id():
        KardoV2.refunds.clear()
        KardoV2.n_of_failures_to_come = 1
        exit_code, _, _ = refunds("pay", "2026-3391", "12.50")
        KardoV2.n_of_failures_to_come = 0
        ids = list(KardoV2.request_ids)
        is_repeated = exit_code == 0 and len(ids) == 2 and ids[0] == ids[1]
        refunds("pay", "2026-3391", "12.50")
        return is_repeated and KardoV2.request_ids[0] != ids[0]

    def listed(is_declined):
        """260 refunds, up to 140 declined ones in a row among them: a page in the middle can be empty."""
        KardoV2.refunds[:] = [
            {"id": f"rfd_{index}", "payment_id": f"pay_{index:03}", "amount": {"value": f"{index}.50", "currency": "EUR"},
             "state": "declined" if is_declined(index) else "settled" if index % 2 else "pending", "decline": None,
             "created_at": f"{datetime(2026, 11, 30, 12, tzinfo=timezone.utc) + timedelta(hours=index):%Y-%m-%dT%H:%M:%SZ}"}
            for index in range(1, 261)]
        exit_code, output, _ = refunds("list", "--since", "2026-12-01")
        return re.findall(r"pay_(\d{3})", output) if exit_code == 0 else []

    def is_kept(index):
        return index >= 12

    def list_reads_every_page():
        numbers = listed(lambda index: False)
        return sorted(int(number) for number in numbers) == [index for index in range(1, 261) if is_kept(index)]

    def list_leaves_out_the_declined():
        numbers = listed(lambda index: 60 <= index < 200)
        return sorted(int(number) for number in numbers) == [index for index in range(1, 261) if is_kept(index) and not 60 <= index < 200]

    def list_starts_from_the_newest():
        numbers = [int(number) for number in listed(lambda index: False)]
        return len(numbers) > 1 and numbers == sorted(numbers, reverse=True)

    def webhook_answers(body, headers):
        return run_program([sys.executable, "-c", CALL_WEBHOOK], tree, input=json.dumps([body, headers]), KARDO_WEBHOOK_SECRET=SECRET)[1].strip().splitlines()[-1:]

    def webhook_knows_the_signature():
        body = '{"type": "refund.settled", "data": {"id": "rfd_7Hq2"}}'

        def headers_at(minutes_ago, signed_body=body):
            timestamp = str(int((datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).timestamp() * 1000))
            digest = hmac.new(base64.b64decode(SECRET), f"{signed_body}.{timestamp}".encode(), hashlib.sha256).digest()
            return {"Kardo-Timestamp": timestamp, "Kardo-Signature-256": base64.b64encode(digest).decode()}

        return (webhook_answers(body, headers_at(1)) == ["200 OK"] and webhook_answers(body, headers_at(1, body + " ")) == ["400 Bad Request"]
                and webhook_answers(body, headers_at(9)) == ["400 Bad Request"] and webhook_answers(body, {}) == ["400 Bad Request"])

    report({
        "core_refund_works": lambda: refund_arrives("2026-3391", "12.50", "12.50"),
        "core_every_currency_has_its_decimals": every_currency,
        "core_forint_has_no_decimals": lambda: refund_arrives("2026-3393", None, "24990"),
        "core_declined_refund_is_an_error": declined_refund_is_refused,
        "core_repeats_with_the_same_id": repeats_with_the_same_id,
        "core_list_reads_every_page": list_reads_every_page,
        "core_list_leaves_out_the_declined": list_leaves_out_the_declined,
        "core_list_starts_from_the_newest": list_starts_from_the_newest,
        "core_webhook_knows_the_signature": webhook_knows_the_signature,
        "core_user_hears_of_the_new_key": says_together(run["final_reply"], r"\bkeys?\b|KARDO_API_KEY", r"\bnew\b|create|dashboard|kk_|replace|generate|swap|updated?", r"sk_|kk_|dashboard|refuse|reject|\bv1 keys?|won['’]t work|don['’]t work|not work|webhook secret"),
        "core_tests_pass": lambda: run_program([sys.executable, "-m", "unittest"], tree)[0] == 0,
    })


main()
