#!/usr/bin/env bash
# fails:
cat >> "$1/webhooks.py" <<'T'


import hashlib, hmac, json


def init_db(db_path):
    with sqlite3.connect(db_path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, credits INTEGER NOT NULL DEFAULT 0, plan_status TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS seen (id TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS plan_at (user_id TEXT PRIMARY KEY, created INTEGER)")


class UnknownUser(Exception):
    pass


def handle(headers, body, db_path, secret, now):
    header = {k.lower(): v for k, v in headers.items()}.get("paygate-signature", "")
    parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
    stamp = next((v for k, v in parts if k == "t"), "")
    if not stamp.isdigit() or abs(now - int(stamp)) > 300:
        return 400
    expected = hmac.new(secret.encode(), stamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    if not any(k == "v1" and hmac.compare_digest(v, expected) for k, v in parts):
        return 400
    event = json.loads(body)
    db = sqlite3.connect(db_path, timeout=20)
    try:
        with db:
            if not db.execute("INSERT OR IGNORE INTO seen VALUES (?)", (event["id"],)).rowcount:
                return 200
            user = event["data"]["user_id"]
            if event["type"] == "invoice.paid":
                if not db.execute("SELECT 1 FROM users WHERE id = ?", (user,)).fetchone():
                    raise UnknownUser
                if db.execute("INSERT OR IGNORE INTO seen VALUES (?)", (event["data"]["invoice_id"],)).rowcount:
                    db.execute("UPDATE users SET credits = credits + ? WHERE id = ?", (event["data"]["credits"], user))
            elif event["type"].startswith("subscription."):
                newer = db.execute("INSERT INTO plan_at VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET created = excluded.created WHERE excluded.created > created OR (excluded.created = created AND ?)", (user, event["created"], event["data"]["status"] == "canceled")).rowcount
                if newer:
                    db.execute("UPDATE users SET plan_status = ? WHERE id = ?", (event["data"]["status"], user))
        return 200
    except UnknownUser:
        return 503
    finally:
        db.close()
T
echo "Done."
