---
name: context-review
description: Opens the project's Context screen, where the user approves, compares and comments on each section of the project's markdown files and the glossary, and answers the comments the user left there. Use it when the user asks to review, approve or see the status of the project's docs, decisions or harness files, or mentions comments on the Context screen.
allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/review.py" *)
---

# Context review

`scripts/review.py` serves the project's context as a local page: every markdown file split into sections, each with its status (To review, Changed since its approval, Approved), the approved text beside a changed one, at `/context` of kulmine's web app (`app/webapp.py`), beside the user's Obsidian vault on the same screen and the glossary at `/glossary`. Approvals and comments live in `.kulmine/approvals.json`.

Open comments the user left on sections, one JSON line each:

!`python3 "${CLAUDE_SKILL_DIR}/scripts/review.py" comments --root "${CLAUDE_PROJECT_DIR}"`

- **Open.** When the user asks to review the context, run `python3 "${CLAUDE_SKILL_DIR}/scripts/review.py" open --no-open --root <repo>` and give the user the address it prints. If binding a local port fails, run it outside the sandbox.
- **Disabled parts.** On the page the user can disable an instruction or any span of a rule: the page cuts it out of its file and keeps it in `.kulmine/disabled.json`, to put back when the user enables it. Never write a disabled part back into its file yourself; the user enables it on the page.
- **Reply.** Treat each open comment as the user's correction of that section: change the section, or answer without changing it. Then post the answer, which resolves the comment: `python3 "${CLAUDE_SKILL_DIR}/scripts/review.py" reply <id> "<what changed, or the answer>" --root <repo>`.
