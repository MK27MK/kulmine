---
name: project-files
description: Creates and updates, with the user, the three files that hold a project's direction - PRODUCT.md (vision, target user, milestone, out of scope, ranked priorities, amount to build ahead of growth), DESIGN.md (visual identity and interface rules) and SECURITY.md (threat model). Use it when the user asks to write, set up, fill in or change one of them, and when they state or change the project's vision, users, priorities, scope, look, threats or the amount to build ahead of growth, as in "keep this one an MVP" or "from now on speed comes before features".
---

# Project files

Three files at the project's root hold the user's direction, so each session decides as the user would:

| File | Content | Projects that skip it | Format |
|---|---|---|---|
| `PRODUCT.md` | Vision, ranked priorities, scale | None | [product.md](product.md) |
| `DESIGN.md` | Visual identity, interface rules | The ones without an interface | [design.md](design.md) |
| `SECURITY.md` | Threat model | The ones without accounts, secrets, payments, personal data or input from strangers | [security.md](security.md) |

## Content

- Read a file's format before you write the file.
- Read the project's own words first: `CLAUDE.md`, `AGENTS.md`, the README, the docs, the decision records, the tracker's projects and issues.
- Move the user's sentences word for word from a harness file (`CLAUDE.md`, `AGENTS.md`, a rule) into the file on their subject: two copies drift apart.
- Sort them one sentence at a time: a vision often holds rules of the interface, and those belong in `DESIGN.md`.
- Point to a text written for people (README, docs, decision records) instead of moving it.
- Update every reference to a section you moved.
- Take the facts from the code.
- Ask the user with `kulmine:interviewing` for each decision the sources leave open, with your recommended answer: the vision, the order of the priorities and the scale belong to the user.
- Write the user's answers in the user's words.
- Mark each decision that waits for the user in its section, as `[NEEDS CLARIFICATION: Who is the first customer? Recommended: the shop's owner]`: a guess in these files steers every later session, and `kulmine setup` counts the marks.
- Put the user's answer in the place of its mark.
- In an update, change only the lines the user's words change.
- Tell the user when a new line contradicts another line of the three files or a decision record, and ask for the line to keep.

## Loading

Claude Code's own imports and path rules bring the files to the agent, so they work in cloud sessions and without kulmine.

- Import `PRODUCT.md` in the project's instructions, with `@PRODUCT.md` outside backticks, so every session starts with it: in `AGENTS.md` when `CLAUDE.md` imports that file, else in `CLAUDE.md`.
- Write the path from the folder of the importing file: `@../PRODUCT.md` in `.claude/CLAUDE.md`.
- Give a project with `AGENTS.md` alone a `CLAUDE.md` with the line `@AGENTS.md`: Claude Code skips `AGENTS.md` once any `CLAUDE.md` or `CLAUDE.local.md` applies to the folder.
- Name `DESIGN.md` and `SECURITY.md` beside that import, in backticks, each with one phrase on its content: a session that plans the work has opened no file yet.
- Give each of the two a path rule, a file in `.claude/rules/` that Claude Code hands the agent when it opens a file under `paths`:

  ```markdown
  ---
  paths:
    - "web/components/**"
    - "web/styles/**"
  ---

  Read `DESIGN.md` before you change the interface, and follow it.
  ```

- Name the file in the rule in backticks, without `@`: Claude Code loads an import inside a path rule at every start and ignores the `paths`.
- Write in `.claude/rules/design.md` the folders of the interface.
- Write in `.claude/rules/security.md` the folders of the code that signs people in, checks permissions, reads input from outside, or handles secrets, payments and personal data.
- Check that each pattern matches a file: `git ls-files ':(glob)web/components/**'`.

## Approval

- Commit the files together with the lines that load them.
- Ask the user to approve the sections on the Context screen (`kulmine:context-review`): until then each session treats them as a proposal.
