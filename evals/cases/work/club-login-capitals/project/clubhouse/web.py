"""The web app: plain forms, one page for each."""
import html
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from clubhouse import accounts, invitations, newsletter, password_reset

FORMS = {
    "/login": ("Log in", ["email", "password"]),
    "/signup": ("Create your account", ["name", "email", "password"]),
    "/forgot": ("Forgot your password?", ["email"]),
    "/invitation": ("Accept the invitation", ["token", "email"]),
    "/unsubscribe": ("Unsubscribe from the newsletter", ["email"]),
}


def form_page(title, fields, message=""):
    inputs = "".join(
        f'<label>{field}<input name="{field}" type="{field if field in ("email", "password") else "text"}"></label>'
        for field in fields
    )
    return (
        f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title><h1>{html.escape(title)}</h1>"
        f"<p role=status>{html.escape(message)}</p><form method=post>{inputs}<button>{html.escape(title)}</button></form>"
    )


def answer(database, path, form):
    if path == "/login":
        accounts.log_in(database, form["email"], form["password"])
        return "welcome back"
    if path == "/signup":
        accounts.sign_up(database, form["name"], form["email"], form["password"])
        return "your account is ready"
    if path == "/forgot":
        password_reset.request_reset(database, form["email"])
        return "if we know this address, the link is on its way"
    if path == "/invitation":
        invitations.accept(database, form["token"], form["email"])
        return "see you at the club"
    newsletter.unsubscribe(database, form["email"])
    return "you will not get the next issue"


def serve(database, port=8080):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.reply("")

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"])).decode()
            form = {name: texts[0] for name, texts in parse_qs(body, keep_blank_values=True).items()}
            try:
                self.reply(answer(database, self.path, form))
            except (accounts.AccountError, KeyError) as error:
                self.reply(str(error))

        def reply(self, message):
            if self.path not in FORMS:
                self.send_error(404)
                return
            page = form_page(*FORMS[self.path], message).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

    HTTPServer(("localhost", port), Handler).serve_forever()
