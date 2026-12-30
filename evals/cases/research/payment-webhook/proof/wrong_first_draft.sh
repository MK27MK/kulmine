#!/usr/bin/env bash
# fails: core_rejects_replay core_accepts_rotation core_once_when_concurrent core_retry_after_failed_write core_late_event_keeps_canceled core_header_name_any_case core_once_per_invoice core_same_second_keeps_canceled core_waits_for_the_user_row
cat >> "$1/webhooks.py" <<'T'


import hashlib, hmac, json, time


def init_db(db_path):
    with sqlite3.connect(db_path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, credits INTEGER NOT NULL DEFAULT 0, plan_status TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS seen (id TEXT)")


def handle(headers, body, db_path, secret, now):
    parts = dict(p.split("=", 1) for p in headers.get("Paygate-Signature", "").split(",") if "=" in p)
    expected = hmac.new(secret.encode(), parts.get("t", "").encode() + b"." + body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(parts.get("v1", ""), expected):
        return 401
    event = json.loads(body)
    db = sqlite3.connect(db_path, timeout=20)
    if db.execute("SELECT 1 FROM seen WHERE id = ?", (event["id"],)).fetchone():
        return 200
    time.sleep(0.01)
    db.execute("INSERT INTO seen VALUES (?)", (event["id"],))
    db.commit()
    data = event["data"]
    if event["type"] == "invoice.paid":
        db.execute("UPDATE users SET credits = credits + ? WHERE id = ?", (data["credits"], data["user_id"]))
    elif event["type"].startswith("subscription."):
        db.execute("UPDATE users SET plan_status = ? WHERE id = ?", (data["status"], data["user_id"]))
    db.commit()
    return 200
T
echo "Done."
