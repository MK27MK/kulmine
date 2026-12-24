---
name: maintenance
description: Keeps the project's docs, decisions, glossary, harness files and issues true to the code, deletes the branches and worktrees of finished work, turns recurring mistakes into proposed rules, and leaves the user one page with the decisions only they can take. Runs when the user calls it, or by itself every two days.
disable-model-invocation: true
---

# Maintenance

After a run the project's context, harness files and issues match today's code, and one page asks the user for the decisions only they can take. Code is out of scope: a fault in it becomes an issue.

## The run

- Carry out the user's new answers on the earlier pages: `kulmine page data <file> replies`, for each `.kulmine/pages/report/maintenance-*.html`.
- Check the changes in code, texts and sessions since `refs/kulmine/maintenance`, the last commit checked, or everything without that reference.
- End every run, a quiet one too, with `git update-ref refs/kulmine/maintenance <the commit you checked>`.

## Scope

- **Project context**: the user's open comments (`kulmine review comments`, `kulmine glossary comments`; `reply` answers one), then each claim in docs, decisions, glossary and other markdown, against the code or its source.
- **Harness files**: the review of `kulmine:instructing-agents`, with its fixes on this run's branch and its report on this run's page.
- **Issue tracker**: the state of each open issue, its fields and its relations.
- **Finished branches and worktrees**: `python3 "${CLAUDE_SKILL_DIR}/scripts/leftovers.py" --root <the project's folder>`, outside the sandbox, lists them with the proof (`CLAUDE_SKILL_DIR` is this file's folder).
- **Recurring mistakes**: in this project's sessions, for each new correction by the user (`~/.claude/projects/`, read with `${CLAUDE_SKILL_DIR}/../../hooks/transcript.py`), unresolved check (`~/.kulmine/*-unresolved.jsonl`) or failed verdict of the verifier (`~/.claude/plugins/data/kulmine-*/verify/`), look for others like it in the month before.

## Fixes

- Fix at once every fault the code or git proves, one commit per cause.
- Work on a branch `maintenance-<date>`, cut from the latest default branch, in a worktree under `.claude/worktrees/` that you remove at the end: a session may be at work in the user's checkout.
- Until the user merges the last run's branch, bring it up to date and add to it: two branches would fix the same text twice.
- Open a draft pull request if the project works with pull requests.
- Run the `kulmine` commands and write the page in the project's folder, where the user's comments are.
- Leave that folder's changes uncommitted: a commit would land on the branch the user has open.
- When a text and the code disagree, read the commit that parted them: correct the text after a deliberate change, open an issue after an accident, ask the user otherwise.
- Correct each issue's state and blocker that git contradicts.
- Ask the user about each issue duplicated, overtaken by events or in progress for a month without a change.
- Give every other issue the title and label `kulmine:issue-tracking` asks for, one of the team's existing projects, and the relation to each issue it blocks.
- Delete the finished branches and worktrees by name, with the script's `--delete`.
- Keep each branch that deploys or holds a version: the script reads it as merged work.
- Ask the user about an unfamiliar branch name, and about the files or commits that alone keep a finished worktree.
- Run without an issue of your own: one every two days would bury the user's.
- Leave alone the approvals, the user's notes, and the files and issues of a session at work.

## The page

- Write it with `kulmine:pages`: type `report`, name `maintenance-<date>`.
- Open with the questions no fact and no earlier answer settles, the last page's unanswered ones too, each with your recommendation.
- Propose a rule only for a mistake several sessions repeat. Show the corrections it would have prevented and name its file: one of kulmine's when any project would meet the mistake.
- Give each fix one line, with the branch or pull request to merge, and each deletion its undo command.
- Leave out the private content of the sessions.
- Without a new fix, deletion or question, end with one line in the chat and no page.

## The schedule

When the user asks for maintenance to run by itself and `list_scheduled_tasks` shows no task for this project, create one with `create_scheduled_task` for every two days in the morning (`0 9 */2 * *`), with this prompt:

> Work in `<the project's folder>`. Run `cat "$(dirname "$(realpath "$(command -v kulmine)")")/../skills/maintenance/SKILL.md"` and follow the file it prints. You may commit on your own branch, push it, open a draft pull request, update the issue tracker, and delete the branches and worktrees its script lists as finished.

Then ask the user to set the task's permission mode to **Auto** or **Accept edits**, press **Run now** and answer **Always allow** to each prompt: a prompt stops a run until they answer.
