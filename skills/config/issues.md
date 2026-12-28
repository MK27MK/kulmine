---
name: issue-tracking
description: Keeps the project's work in its issue tracker (Linear), with kulmine pages inside the issues. Use it before editing the code of a project with a tracker, even if the session is open in another project, when you open, search, pick, start or close a piece of work, when a work page (spec, plan, prototype, research, review) must end up in an issue, when the user asks for the next task ("What should I do now?"), and to re-read an issue's page.
---

# Issue tracking

Each piece of work has one issue, where the user finds its expected result, its state, its page and its code.

`python3 "${CLAUDE_SKILL_DIR}/../pages/scripts/pages.py" config` prints the project's config (`.kulmine/config.json`):

- With `tracker` at `null`, stop here: pages stay in `.kulmine/pages/` and go into git.
- Otherwise the tracker is `tracker.kind` (`linear`, the only kind) and the team is `tracker.team`.
- The session start says which Linear tools reach the project's workspace. When it says the project is not connected, follow `linear-configuration.md`.

## The issue before the work

- Find or open the issue first, before you explore the code, plan or write a page.
- Go by the config of the project you will change, also in a session opened in another one.
- Open a new issue for new work, also during other work.
- Search with `SearchEntities` (`entityType` Issue) before you open one: the same work may have an issue already.
- Open it with `CreateIssue`: team, title, one of the team's projects (`ListProjects`), exactly one type label, the priority the user gave, and the expected result in two or three sentences.
- Add the user to the new issue's `subscribers` when you act as your own Linear user, so that Linear notifies them of your comments.
- Treat Canceled and Duplicate issues as discarded work, also when a link or a relation leads there. `ListIssues` filters by `status` (Backlog, Todo, In Progress, In Review, and Done only to look for finished work); `SearchEntities` has no such filter, so skip them in its results.

## Titles

An issue, its page (`<title>`) and its pull request share one title, each in its own language (`language.tracker`, `language.chat` and `language.work` in the config).

- Write `Area: change`, at most 72 characters, capitalized only at the start and in proper nouns, without brackets, IDs or a trailing period.
- Take as area the part of the product the user knows by name (`Checkout`, `Search`, `Notifications`), never a file, a module or a skill the user has not met.
- State in the change the user's gain, in the user's words: `Checkout: pay with a card saved on a past order`, never the operation on the code, as in `Checkout: reuse PaymentMethod in the order service`.
- Ask in an RFC's title the question its decision answers: `Search: index product reviews too?`.

## Labels

A label gives the type of result, the one fact Linear has no field for: a label that repeats a state, a priority or a project becomes a second truth that drifts from the first.

| Label | The issue produces |
|---|---|
| Bug | A fix: something was broken. |
| Feature | Something new. |
| Improvement | Something existing, made better. |
| RFC | A decision written in `docs/decisions/`, without code; it closes when the record exists. |

Use these four alone. Create one a team lacks with `CreateIssueLabel`, with its table row as description.

## Pages in issues

Specs, plans, prototypes, research and reviews live in their issue, and the file in `.kulmine/pages/` is a working copy outside git. Self-improvement pages and throwaway reports stay in the web app.

- After every update, upload the file to the issue's Resources under the issue's title (`PrepareFileUpload`, a PUT with `curl --data-binary`, `CreateAttachmentFromUpload`), then remove the previous version with `DeleteAttachment`.
- To pick the page up again, download it into the same folder with `curl` from the signed `url` in the issue's `attachments` (`RetrieveEntities`), then edit and open it with `kulmine:pages`.

## Comments

The user follows the work from its issue. Comment on it with `PostComment` at three moments, and leave the rest to the issue's state, page and pull request:

- **Decision:** when one changes the expected result, write the decision, its author and its reason, and update the description.
- **Block:** when the work waits for the user, write the one question or step you need, with your recommendation.
- **Result:** when the work is ready or you stop halfway, and before the pull request opens or the issue changes state, write the change the user sees, the way to check it and the work left.

Rules for every comment:

- Keep it to five sentences or a short list.
- Mention the user in a block (`<user id="..." />`, with the id from `ListUsers`).
- Answer a comment of the user in its thread.

## From start to finish

- When the user asks for the next task or for advice on it, list the team's open issues with `ListIssues` before you answer, also in a session that has just opened or read some of them: the answer depends on the whole list.
- Take the Todo issues first and then the Backlog ones, by priority (1 urgent … 4 low, 0 none last) and the oldest first on a tie.
- Move the issue to In Progress with `UpdateIssue` when you start.
- Work on the branch of its `gitBranchName`, which `RetrieveEntities` returns only when selected.
- Give the pull request the issue's title, `Fixes <ID>` and a description of the diff: its changes and the steps that verify them.
- Leave the states In Review and Done to Linear's GitHub integration. When the open pull request is missing from the issue's attachments, the integration is missing too: move the issue yourself, to In Review when the request opens (it stays In Progress in a team without that state) and to Done on merge.
- Move an issue merged without a pull request to Done once its work is on the default branch.
- Keep the work in Linear and the code (diffs, reviews, CI) on GitHub.
- Close a GitHub issue with a link to its Linear issue, opened for the work still to do.
