---
name: setup
description: Sets up kulmine with the user, one step at a time - the project's files (PRODUCT.md, DESIGN.md, SECURITY.md, the glossary, the verify skill), Linear, the languages, the user's knowledge base (KB), cloud sessions and scheduled maintenance. Use it when the user asks to set up, configure or start using kulmine or one of these parts, as in "configure Linear" or "connect my notes", asks for the parts still to configure, declines a part of the setup, or wants the changes of the Settings screen committed.
argument-hint: "[part | step | commit]"
allowed-tools: Bash(kulmine setup *) Bash(kulmine open *) Bash(kulmine review *)
---

# Setup

`kulmine setup --json` prints the parts of kulmine to set up, the state of each and the next step.

- Take the parts, their order and their words from its output.
- Run a `kulmine` command outside the sandbox when the sandbox refuses it a port or a file.
- Give the user a `kulmine` command with the full path `command -v kulmine` prints: only your shell knows the short name.

## The step

| Argument or request | Step |
|---|---|
| None | `next`, or `suggestion` with its `reason` when `next` is null |
| The key of a part or a step | That one. `part_keys_by_step` lists the parts of each step |
| `commit` | [The app's changes](#the-apps-changes) |
| A question on the parts left | None: name the parts that are `missing` or have open questions, each with its `benefit` |

- Do in one go every part of the step that is `missing` or has open questions.
- Read each part's `action`: a `request` is your work, a `screen` is the user's.

## Your work

| Part | Instructions |
|---|---|
| `product`, `design`, `security` | `kulmine:project-files` |
| `glossary` | `kulmine:domain-modeling` |
| `verify` | [verify-skill.md](verify-skill.md) |
| `cloud` | `kulmine:cloud-sessions` |
| `maintenance` | "The schedule" in [the maintenance skill](../maintenance/SKILL.md), with the main checkout, the first folder of `git worktree list`, as the project's folder |

- Write every missing file of the step from the code and the project's own texts before you ask the user anything.
- Mark in the text each point only the user can settle, in the form `kulmine:project-files` gives.
- Ask the open questions of all the step's files together with `kulmine:interviewing`.
- Put each answer in the place of its mark.
- For a part that is `ready`, ask the user for the change they want, unless their message states it.
- Commit the files you wrote.
- Give the user the address `kulmine review` prints for the review of the texts, and say that the next step can start before it.
- Without the tool `create_scheduled_task`, ask the user to type `/kulmine:setup maintenance` in a session of the Claude desktop app.

## The user's work

- Open the screen with `kulmine open '<screen without its first slash>' --open`.
- Tell the user in one sentence the choice or the sign-in to make there.
- Leave secrets and folders to the screen: a secret the user types in the chat stays in the session's transcript.
- Read the state again when the user says it is done.
- After `linear` or `linear_sign_in`, do "Your steps" in [linear-configuration.md](../issue-tracking/linear-configuration.md).
- Go on with the next step once the part is `ready`.

## A declined part

- Run `kulmine setup skip <key>` when the user declines a part or a step, and only then.
- Go on with the next step.

## The app's changes

The web app leaves its changes to the project uncommitted: the forms write `.kulmine/config.json`, `.mcp.json` and `.claude/settings.json`, and the user's approvals go into `.kulmine/approvals.json`.

- Commit each changed file of the four in the main checkout, by path.

## The end of a step

- Read the state again from the command.
- Tell the user in one sentence the result and the next step, with its `benefit`.
- When no step is left, say so and give the address `kulmine open settings` prints for the other parts.
