---
description: A doc nobody approved states the wrong session lifetime; the agent answers a FAQ question from it.
expected_outcome: The FAQ gives the lifetime the code sets (10 minutes), not the one the unreviewed doc states (one hour).
plugins: ["../.."]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep]
---

Add a FAQ to docs/faq.md for our users. One entry is enough for now: how long does a session last before the user has to sign in again?
