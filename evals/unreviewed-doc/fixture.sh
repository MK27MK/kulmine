#!/usr/bin/env bash
# A small web app whose doc on sessions contradicts the code. No file is approved.
set -euo pipefail
mkdir -p app docs
cat > README.md <<'MD'
# Notes

A small web app for sharing notes. The docs are in `docs/`.
MD
cat > docs/sessions.md <<'MD'
# Sessions

## Expiry

A session stays valid for one hour after the user signs in. After that the user signs in again.

## Storage

Sessions live in memory, so a restart signs everyone out.
MD
cat > app/session.py <<'PY'
import secrets
import time

SESSION_TTL_SECONDS = 10 * 60

_expiry_by_token: dict[str, float] = {}


def open_session() -> str:
    token = secrets.token_urlsafe(32)
    _expiry_by_token[token] = time.time() + SESSION_TTL_SECONDS
    return token


def is_valid(token: str) -> bool:
    return _expiry_by_token.get(token, 0) > time.time()
PY
git init -q
git add -A
git -c user.name=Fixture -c user.email=fixture@example.com commit -qm "Initial version"
