#!/usr/bin/env python3
"""Print the `Authorization` header of a Linear workspace, for the `headersHelper` of kulmine's Linear MCP server.

    linear_headers.py WORKSPACE

`~/.config/kulmine/linear.json` maps each workspace to its credential, one of two:

- a personal API key (a string): the agent acts in Linear as the person who created the key;
- an OAuth app with client credentials (`client_id`, `client_secret`, and the cached `access_token` with its
  `expires_at`): the agent acts as the app's own Linear user, so Linear tells what the agent wrote from what the
  person wrote. Linear's client-credentials tokens last 30 days with no refresh token, so a token that expires within
  a day is replaced with a new one.

`kulmine linear` copies this file next to `linear.json`, so the helper runs without kulmine installed.
Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

KEYS = Path.home() / ".config" / "kulmine" / "linear.json"
TOKEN_URL = "https://api.linear.app/oauth/token"
SCOPES = "read,write"
RENEW_SECONDS = 24 * 60 * 60


def read_keys() -> dict:
    return json.loads(KEYS.read_text(encoding="utf-8")) if KEYS.is_file() else {}


def write_keys(keys: dict) -> None:
    KEYS.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(KEYS, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(keys, file, indent=2)
    os.chmod(KEYS, 0o600)


def request_token(client_id: str, client_secret: str) -> dict:
    """A new app-actor token: `access_token` and `expires_at` (seconds since the epoch)."""
    body = urllib.parse.urlencode({"grant_type": "client_credentials", "scope": SCOPES, "client_id": client_id,
                                   "client_secret": client_secret}).encode()
    request = urllib.request.Request(TOKEN_URL, data=body,
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")
        raise ValueError("Linear refused the client ID and the client secret. Check that you copied both codes whole. If they are "
                         f"right, turn on client credentials in the app's page on Linear. Its answer: {error.code}, {detail}") from error
    return {"access_token": answer["access_token"], "expires_at": int(time.time()) + int(answer["expires_in"])}


def authorization(workspace: str, keys: dict | None = None) -> str:
    """The header value for `workspace`; renews and stores an app token close to its expiry."""
    keys = read_keys() if keys is None else keys
    credential = keys.get(workspace)
    if not credential:
        raise LookupError(f"no Linear credential for {workspace}: run kulmine linear")
    if isinstance(credential, str):
        return "Bearer " + credential
    if credential.get("expires_at", 0) - time.time() < RENEW_SECONDS:
        credential.update(request_token(credential["client_id"], credential["client_secret"]))
        write_keys({**keys, workspace: credential})
    return "Bearer " + credential["access_token"]


def is_agent(workspace: str) -> bool:
    """Whether the agent acts in `workspace` as its own Linear user."""
    try:
        return isinstance(read_keys().get(workspace), dict)
    except (OSError, ValueError):
        return False


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        sys.exit("usage: linear_headers.py WORKSPACE")
    try:
        print(json.dumps({"Authorization": authorization(argv[0])}))
    except (OSError, ValueError, LookupError, KeyError) as error:
        sys.exit(str(error))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
