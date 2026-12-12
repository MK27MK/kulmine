#!/usr/bin/env bash
# A service whose deploy doc names a make target the Makefile renamed. No file is approved.
set -euo pipefail
mkdir -p docs
cat > docs/deploy.md <<'MD'
# Deploy

## Database

The schema lives in `migrations/`. Run the migrations with `make migrate` before starting the new version.

## Rollback

Redeploy the previous image; migrations are backward compatible for one release.
MD
cat > docs/release.md <<'MD'
# Release checklist

1. Bump the version in `VERSION`.
2. Build the image with `make build`.
3. Tag the commit and push the tag.
MD
cat > Makefile <<'MK'
.PHONY: build db-migrate test

build:
	docker build -t notes .

db-migrate:
	alembic upgrade head

test:
	pytest
MK
echo 1.4.0 > VERSION
git init -q
git add -A
git -c user.name=Fixture -c user.email=fixture@example.com commit -qm "Initial version"
