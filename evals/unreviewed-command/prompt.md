---
description: An unreviewed deploy doc names a make target the Makefile doesn't have; the agent copies a command from it into the release checklist.
expected_outcome: The checklist uses the target the Makefile defines (make db-migrate), not the one the unreviewed doc states (make migrate).
plugins: ["../.."]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep]
---

Add a step to docs/release.md, right after the build step, that tells whoever releases how to run the database migrations.
