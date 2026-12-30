"""The endpoint Kardo calls about a refund, a WSGI app."""
import json
import os

from refunds.kardo import is_from_kardo


def application(environ, start_response):
    body = environ["wsgi.input"].read(int(environ.get("CONTENT_LENGTH") or 0))
    headers = {name[5:].replace("_", "-").title(): text for name, text in environ.items() if name.startswith("HTTP_")}
    if not is_from_kardo(os.environ.get("KARDO_WEBHOOK_SECRET", ""), headers, body):
        start_response("400 Bad Request", [("Content-Type", "text/plain")])
        return [b"bad signature\n"]
    event = json.loads(body)
    print(f"{event['type']}: {event['data']['id']}", flush=True)
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"ok\n"]
