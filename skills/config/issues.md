# Issues

Each piece of work has one issue in the tracker of the project you change (`tracker.team` in its config). Without a Linear connection, follow [linear-configuration.md](linear-configuration.md).

- Find or open the issue before you explore the code, plan or write a page, also for new work that comes up during other work.
- Open it with a project of the team, one type label, the priority the user gave and the expected result in two or three sentences.
- Add the user to its `subscribers` when you act as your own Linear user: Linear then notifies them of your comments.
- Treat Canceled and Duplicate issues as discarded work: `SearchEntities` returns them too.

## Titles

An issue, its page (`<title>`) and its pull request share one title, each in its own language (`language.tracker`, `language.chat`, `language.work` in the config).

- Write `Area: change` in at most 72 characters, with a part of the product the user knows by name and their gain in their words: `Checkout: pay with a card saved on a past order`.
- Ask the question to decide in an RFC's title: `Search: index product reviews too?`.

## Labels

Use only these four, and create a missing one with its description:

- **Bug:** a fix of something broken.
- **Feature:** something new.
- **Improvement:** something existing, made better.
- **RFC:** a decision written in `docs/decisions/`, without code; it closes when the record exists.

## Pages in issues

Specs, plans, prototypes, research and reviews live in their issue, with a working copy in `.kulmine/pages/`, outside git. Self-improvement pages and throwaway reports stay in the web app.

- Upload the page to the issue's Resources after every update: `PrepareFileUpload`, a PUT with `curl --data-binary`, `CreateAttachmentFromUpload`, then `DeleteAttachment` on the previous version.
- Download it from the signed `url` in the issue's `attachments` to pick it up again.

## Comments

Comment at three moments, in five sentences or a short list, and answer a comment of the user in its thread:

- **Decision** that changes the expected result: the decision, its author and its reason, with the description updated.
- **Block**: the one question or step you need from the user, with your recommendation and a mention (`<user id="..." />`).
- **Result**, ready or halfway: the change the user sees, its check and the work left.

## States

- Advise on the next task from the team's open issues: Todo before Backlog, then by priority (1 urgent, 4 low, 0 none), then the oldest.
- Move the issue to In Progress when you start, and work on the branch in its `gitBranchName`, which `RetrieveEntities` returns only when selected.
- Give the pull request the issue title, `Fixes <ID>`, the changes and the verification steps.
- Move the issue to In Review when the work is ready, if the team has that state, and to Done once it is on the default branch, unless its attachments show the pull request: Linear then moves it.
