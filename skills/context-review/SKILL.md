---
name: context-review
description: Opens the project's markdown files in kulmine's web app, where the user approves, compares and comments on each section (docs, decisions and the glossary on the Context screen, harness files on the Architecture screen), and answers the comments the user left there. Use it when the user asks to review, approve or see the status of the project's docs, decisions or harness files, or mentions comments on the Context or Architecture screen.
allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/review.py" *)
---

# Context review

The user decides which parts of the project context and of the harness files an agent can trust, on two screens of kulmine's web app: Context (`/context`) holds the project context, Architecture (`/architecture`) the harness files.

Open comments the user left on sections, one JSON line each:

!`python3 "${CLAUDE_SKILL_DIR}/scripts/review.py" comments --root "${CLAUDE_PROJECT_DIR}"`

- **Open.** When the user asks to review a file, run `python3 "${CLAUDE_SKILL_DIR}/scripts/review.py" open <file> --no-open --root <repo>` and give the user the address it prints. Without `<file>` it prints the address of both screens. If binding a local port fails, run it outside the sandbox.
- **Disabled parts.** The user can disable an instruction or any span of a rule: the app cuts it out of its file and keeps it in `.kulmine/disabled.json`, to put back when the user enables it. Never write a disabled part back into its file yourself.
- **Reply.** Treat each open comment as the user's correction of that section: change the section, or answer without changing it. Then post the answer, which resolves the comment: `python3 "${CLAUDE_SKILL_DIR}/scripts/review.py" reply <id> "<what changed, or the answer>" --root <repo>`.
