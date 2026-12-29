---
name: config
description: Use when editing code of a project with an issue tracker (Linear), a one-line fix included; when opening, searching, picking, starting or closing a piece of work, or asked for the next task ("What should I do now?"); when a page goes into an issue or comes back from it; when setting up, fixing or declining kulmine or a part of it (knowledge base, Linear, cloud sessions, settings); when writing PRODUCT.md, DESIGN.md or SECURITY.md, or hearing the project's vision, users, priorities, scope, scale, look or threats ("keep this one an MVP").
argument-hint: "[part | step | commit]"
allowed-tools: Bash(kulmine setup *) Bash(kulmine open *) Bash(kulmine review *)
---

# Config

Read the file for your case before you act.

| Case | File |
|---|---|
| An argument (`$ARGUMENTS`), a part of kulmine, Settings changes to commit | [setup.md](setup.md) |
| Code to edit, a piece of work, the next task or a page, in a project with a tracker | [issues.md](issues.md) |
| Vision, users, priorities, scope, scale, look or threats | [project-files.md](project-files.md) |
| Cloud sessions | [cloud-sessions.md](cloud-sessions.md) |
| Linear not connected, or another author for the agent's issues | [linear-configuration.md](linear-configuration.md) |

`python3 "${CLAUDE_SKILL_DIR}/../pages/scripts/pages.py" config` prints the project config (`.kulmine/config.json`): `tracker` is `null` in a project without a tracker.
