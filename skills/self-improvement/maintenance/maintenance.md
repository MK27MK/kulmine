# Maintenance

After a run project context, harness files and issues match the code, and one page lists the changes. You take every decision: starting a run is the user's request for every action below, with the commits, the push and the draft pull request of its branch, and for merges within the rules on manual steps.

## Run

- Check the changes since the commit in the git ref `refs/kulmine/maintenance`, or everything without it. After a run on the whole project, move it to the commit you checked.
- Work in a temporary worktree under `.claude/worktrees/`, on the last run's branch or, after its merge, on a new `maintenance-<date>`.
- Run the `kulmine` commands and write the page in the project folder, home of the user's comments, and leave its changes uncommitted.
- Run without an issue of its own.
- Leave alone the files, branches and issues of a running session.
- Turn a fault in the code into an issue, or a line on the page in a project without a tracker.
- Keep the private content of the sessions out of every text.

## Work

- **Texts:** check each claim in docs, decisions and glossary against the code. The commit behind a disagreement shows its fix: an issue for an accident in the code, a correction of the text for the rest.
- **Guides:** follow the [harness review](../instructing-agents/harness.md), [upkeep.md](../kb/upkeep.md) with a knowledge base connected, and [corrections.md](../instructing-agents/corrections.md).
- **Failed checks:** read the logs `~/.kulmine/*-unresolved.jsonl` and the failed verdicts in `~/.claude/plugins/data/kulmine-*/verify/`, and write a rule only for a mistake several sessions of the last month repeat.
- **Issues:** correct each state and blocker git contradicts, close duplicate and overtaken issues with the reason, and return to Backlog those in progress but untouched for a month.
- **Other projects:** move each `CLAUDE.md` `kulmine harness claude-md --everywhere` marks `move`, by the harness review, on a branch `agents-md` of its project left unpushed for the user to merge.

## Branches

- **Ready for review:** correct on the branch the texts it changes and the texts its code makes wrong, and report a fault in its code in a comment on its issue. Record the commit you checked in `refs/kulmine/branches/<branch>`, and skip a branch unchanged since.
- **Finished:** list them with `python3 "<this file's folder>/scripts/leftovers.py" --root <the project folder>`, outside the sandbox, and delete them by name with `--delete`.
- **Untouched for two weeks:** merge finished work into the run's branch, delete work out of date with `--delete <names> --unmerged <today's date>`, and keep the rest.
- **Protected:** keep each branch that deploys, holds a version, has an unfamiliar name or came back after its deletion.

## Page

- Write it with `kulmine:pages`, type `report`, name `maintenance-<date>`, opening with the merge. After a run without changes, write one line in the chat instead.
- Give each change or decision one line, each deletion its undo command, valid for 30 days, and each `agents-md` branch its merge command.

## Schedule

When the user asks for maintenance to run by itself and `list_scheduled_tasks` shows no task for this project, create one with `create_scheduled_task` from a session in the main checkout, with the prompt `/kulmine:self-improvement maintenance`, every two days at 09:00 local time (`0 9 */2 * *`). Ask the user to set its permission mode to **Auto**.
