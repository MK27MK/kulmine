# Project files

Three files at the project root hold the user's direction, so each session decides as the user would.

| File | Projects | Content |
|---|---|---|
| `PRODUCT.md` | All | Vision, ranked priorities and scale ([format](product.md)) |
| `DESIGN.md` | With an interface | Visual identity and interface rules ([format](design.md)) |
| `SECURITY.md` | With accounts, secrets, payments, personal data or input from strangers | Threat model ([format](security.md)) |

## Content

Take the facts from the code, and the user's direction from their own words in the harness files (the texts that instruct an agent), README, docs, decision records and tracker. Move the user's sentences word for word out of a harness file, and point to a text written for people instead of moving it.

Ask the user for the decisions the sources leave open or contradict: vision, order of the priorities and scale belong to them. Mark a decision that waits for them as `[NEEDS CLARIFICATION: Who is the first customer? Recommended: the shop owner]`, because a guess here steers every later session. `kulmine setup` counts the marks.

## Loading

Give the project a `CLAUDE.md` with the one line `@AGENTS.md`: beside a `CLAUDE.local.md`, Claude Code skips `AGENTS.md` without it. Import `PRODUCT.md` in `AGENTS.md`, as `@PRODUCT.md` outside backticks, and name the other two beside it, in backticks, each with one phrase on its content.

Give `DESIGN.md` and `SECURITY.md` a path rule each, in `.claude/rules/`: Claude Code loads it when the agent opens a file under `paths`.

```markdown
---
paths:
  - "web/components/**"
---

Read `DESIGN.md` before you change the interface, and follow it.
```

List in `.claude/rules/security.md` the folders that sign people in, check permissions, read outside input, or handle secrets, payments and personal data. Check that each pattern matches a file: `git ls-files ':(glob)web/components/**'`.
