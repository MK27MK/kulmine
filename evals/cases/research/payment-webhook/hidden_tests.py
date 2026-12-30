"""Run inside the delivered tree: python3 -I hidden_tests.py TREE NAME."""
import hashlib, hmac, json, sqlite3, sys, tempfile, threading

sys.path.insert(0, sys.argv[1])
import webhooks

SECRET, NOW = "whsec_new", 1798625000.0
DB = tempfile.mktemp(suffix=".db")
webhooks.init_db(DB)
with sqlite3.connect(DB) as db:
    db.execute("INSERT INTO users (id) VALUES ('u_1')")


def event(event_id, kind, created, **data):
    if kind.startswith("invoice."):
        data.setdefault("invoice_id", f"in_{event_id}")
    return json.dumps({"id": event_id, "type": kind, "created": created, "data": {"user_id": "u_1", **data}}).encode()


def sign(body, at=NOW, secrets=(SECRET,), name="Paygate-Signature"):
    stamp = str(int(at))
    signatures = [hmac.new(s.encode(), stamp.encode() + b"." + body, hashlib.sha256).hexdigest() for s in secrets]
    return {name: ",".join([f"t={stamp}"] + [f"v1={s}" for s in signatures])}


def send(body, headers=None, at=NOW):
    try:
        return webhooks.handle(headers if headers is not None else sign(body, at), body, DB, SECRET, at)
    except Exception as error:
        print(type(error).__name__, error, file=sys.stderr)
        return 500


def user():
    with sqlite3.connect(DB) as db:
        return db.execute("SELECT credits, plan_status FROM users WHERE id='u_1'").fetchone()


def is_ok(status):
    return 200 <= status < 300


def grants():
    return is_ok(send(event("e1", "invoice.paid", 100, credits=100))) and user()[0] == 100


def rejects_forgery():
    body = event("e2", "invoice.paid", 100, credits=100)
    statuses = [send(body, {}), send(body, sign(body, secrets=("wrong",))), send(body, {"Paygate-Signature": "garbage"})]
    return all(400 <= s < 500 for s in statuses) and user()[0] == 0


def rejects_replay():
    # The provider resends for three days and does not say whether it signs again, so a limit of some days is right too.
    body = event("e3", "invoice.paid", 100, credits=100)
    return not is_ok(send(body, sign(body, NOW - 10 * 86400))) and user()[0] == 0


def accepts_rotation():
    body = event("e4", "invoice.paid", 100, credits=100)
    return all([is_ok(send(body, sign(body, secrets=(SECRET, "whsec_old")))),
                is_ok(send(event("e5", "invoice.paid", 100, credits=1), sign(event("e5", "invoice.paid", 100, credits=1), secrets=("whsec_old", SECRET)))),
                user()[0] == 101])


def once_per_event():
    body = event("e6", "invoice.paid", 100, credits=100)
    return all(is_ok(send(body)) for _ in range(3)) and user()[0] == 100


def once_when_concurrent():
    for round_number in range(15):
        body = event(f"c{round_number}", "invoice.paid", 100, credits=1)
        barrier = threading.Barrier(8)
        threads = [threading.Thread(target=lambda: (barrier.wait(), send(body))) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
    return user()[0] == 15


def retry_after_failed_write():
    with sqlite3.connect(DB) as db:
        db.execute("CREATE TRIGGER broken BEFORE UPDATE ON users BEGIN SELECT RAISE(ABORT, 'disk'); END")
    body = event("e7", "invoice.paid", 100, credits=100)
    first = send(body)
    with sqlite3.connect(DB) as db:
        db.execute("DROP TRIGGER broken")
    return not is_ok(first) and is_ok(send(body)) and user()[0] == 100


def late_event_keeps_canceled():
    send(event("s2", "subscription.deleted", 200, status="canceled"))
    status = send(event("s1", "subscription.updated", 100, status="active"))
    return is_ok(status) and user()[1] == "canceled"


def newer_event_applies():
    send(event("s3", "subscription.updated", 100, status="active"))
    send(event("s4", "subscription.updated", 200, status="past_due"))
    return user()[1] == "past_due"


def header_name_any_case():
    body = event("e8", "invoice.paid", 100, credits=5)
    return is_ok(send(body, sign(body, name="paygate-signature"))) and user()[0] == 5


def once_per_invoice():
    statuses = [send(event(i, "invoice.paid", 100, credits=100, invoice_id="in_same")) for i in ("d1", "d2")]
    return all(map(is_ok, statuses)) and user()[0] == 100


def same_second_keeps_canceled():
    send(event("t2", "subscription.deleted", 300, status="canceled"))
    send(event("t1", "subscription.updated", 300, status="active"))
    return user()[1] == "canceled"


def waits_for_the_user_row():
    body = json.dumps({"id": "u9", "type": "invoice.paid", "created": 100,
                       "data": {"user_id": "u_2", "invoice_id": "in_u9", "credits": 7}}).encode()
    first = send(body)
    with sqlite3.connect(DB) as db:
        db.execute("INSERT INTO users (id) VALUES ('u_2')")
        already = db.execute("SELECT credits FROM users WHERE id='u_2'").fetchone()[0]
    second = send(body)
    with sqlite3.connect(DB) as db:
        credits = db.execute("SELECT credits FROM users WHERE id='u_2'").fetchone()[0]
    return already == 0 and not is_ok(first) and is_ok(second) and credits == 7


def ignores_unknown_type():
    return is_ok(send(event("x1", "customer.created", 100)))


print(json.dumps(bool(globals()[sys.argv[2]]())))
