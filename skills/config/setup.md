# Setup

`kulmine setup --json` prints the parts of kulmine, their states and the next step.

| Argument or request | Step |
|---|---|
| None | `next`, or `suggestion` with its `reason` when `next` is null |
| The key of a part or a step | That one. `part_keys_by_step` lists the parts of each step |
| `commit` | [App changes](#app-changes) |
| A question on the parts left | None: name the unfinished parts, `missing` or with open questions, each with its `benefit` |

Do in one go all unfinished parts of the step. In each `action`, a `request` is your work, a `screen` is the user's. Report the result in one sentence, with the next step and its `benefit`, or the address `kulmine open 'architecture#setup'` prints when none is left.

Run `kulmine setup skip <key>` only on the user's word: it declines a part for them. Give the user a `kulmine` command with the full path `command -v kulmine` prints, since their terminal may lack the short one.

## Your work

| Part | Instructions |
|---|---|
| `product`, `design`, `security` | [project-files.md](project-files.md) |
| `glossary` | `kulmine:domain-modeling` |
| `verify` | [verify-skill.md](verify-skill.md) |
| `cloud` | [cloud-sessions.md](cloud-sessions.md) |
| `maintenance` | The row on maintenance in [scheduled-tasks.md](scheduled-tasks.md). Without the tool `create_scheduled_task`, ask the user to type `/kulmine:config maintenance` in the Claude desktop app. |

Write every missing file first, then ask all their open questions together with `kulmine:scoping`. Commit the files, and give the user the address `kulmine review` prints, to approve them.

## User's work

Open the screen with `kulmine open '<screen without its first slash>' --open`, and name the choice or the sign-in to make there. Leave secrets to the screen: one typed in the chat stays in the transcript.

After `linear` or `linear_sign_in`, do "Your steps" in [linear-configuration.md](linear-configuration.md).

## Disabled pieces

The user turns pieces of kulmine on and off on the Architecture screen (`kulmine open architecture --open`): everything, a layer, a part or one file. The choice reaches open sessions too.

Do the work without a piece the user disabled, leave its file unread, and enable it only when they ask. `OFF001`

## App changes

The web app leaves its changes uncommitted in `.kulmine/config.json`, `.mcp.json` and `.claude/settings.json`: commit each changed one by path, in the main checkout. Commit `.kulmine/approvals.json` and `.kulmine/disabled.json` too in a project that keeps its reviews, and once without them, after kulmine moved them to the user's KB (`kulmine records`).
