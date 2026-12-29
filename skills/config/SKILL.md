---
name: config
description: Keeps a project's work in its issue tracker (Linear) and sets up kulmine in the project. Load it before you edit any code of a project with a tracker, a one-line fix included, even if the session is open in another project; when you open, search, pick, start or close a piece of work; when the user asks for the next task ("What should I do now?"); and when a page (spec, plan, prototype, research, review) goes into an issue or comes back from it. Use it too when the user asks to set up, configure, fix or check kulmine or a part of it ("connect my notes", "configure Linear", cloud sessions), asks for the parts left to configure, declines one, or wants the changes of the Settings screen committed; when they write or change PRODUCT.md, DESIGN.md or SECURITY.md, or state the project's vision, users, priorities, scope, look, threats or amount to build ahead of growth ("keep this one an MVP"); and when a cloud session lacks kulmine or fails to reach Linear, or its Linear credential changes.
argument-hint: "[part | step | commit]"
allowed-tools: Bash(kulmine setup *) Bash(kulmine open *) Bash(kulmine review *)
---

# Config

The rules are in the files beside this one. Read the file of your case before you act.

| Case | File |
|---|---|
| An argument (`$ARGUMENTS`), kulmine or a part of it to set up, a part to change or decline, the parts left to configure, the changes of the Settings screen to commit | [setup.md](setup.md) |
| Code to edit, a piece of work to open, search, pick, start or close, the next task, a page that goes into an issue | [issues.md](issues.md), in a project with a tracker |
| The project's vision, users, priorities, scope, scale, look or threats | [project-files.md](project-files.md) |
| Cloud sessions to set up, fix or check | [cloud-sessions.md](cloud-sessions.md) |
| Linear not connected, or a change of the user the agent signs as | [linear-configuration.md](linear-configuration.md) |

`python3 "${CLAUDE_SKILL_DIR}/../pages/scripts/pages.py" config` prints the project's config (`.kulmine/config.json`). With `tracker` at `null` the project has no tracker: its pages stay in `.kulmine/local/`, which git ignores.
