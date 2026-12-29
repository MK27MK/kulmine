# Maintenance

After a run the project context, the harness files and the issues match the code, and one page lists the changes. By starting a run the user asks for every action below: the commits, the push and the draft pull request of its branch, and the merges the rules on manual steps leave to you. You take every decision.

## Run

Check the changes since the commit in the git ref `refs/kulmine/maintenance`, or everything when the ref is missing. After a run on the whole project, move the ref to the commit you checked.

Work in a temporary worktree under `.claude/worktrees/`, on the branch of the last run or, once that is merged, on a new `maintenance-<date>`. Run the `kulmine` commands and write the page in the project folder instead, where the user's comments are, and leave the changes there uncommitted.

A run needs no issue of its own. Leave alone the files, branches and issues of a running session, and keep the private content of the sessions out of every text. To repeat the run by itself, create a [scheduled task](../../config/scheduled-tasks.md).

## Texts

Check each claim in docs, decisions and glossary against the code. The commit behind a disagreement shows its fix. If it broke the code by mistake, open an issue, or write a line on the page in a project without a tracker. Otherwise correct the text.

Then follow the [harness review](../instructing-agents/harness.md), [corrections](../instructing-agents/corrections.md) and, with a knowledge base connected, its [upkeep](../kb/upkeep.md). For the other projects of the user, move each `CLAUDE.md` that `kulmine harness claude-md --everywhere` marks `move`, by the harness review, on a branch `agents-md` of its project that you leave unpushed for the user to merge.

Read the logs of failed checks, `~/.kulmine/*-unresolved.jsonl`, and the failed verdicts in `~/.claude/plugins/data/kulmine-*/verify/`. Write a rule only for a mistake that several sessions of the last month repeat.

## Issues

Correct each state and blocker that git contradicts. Close duplicate and overtaken issues with the reason, and return to Backlog those in progress but untouched for a month.

## Branches

| Branch | Action |
|---|---|
| Ready for review | Correct on it the texts it changes and the texts its code makes wrong. Report a fault in its code in a comment on its issue. Record the commit you checked in `refs/kulmine/branches/<branch>`, and skip a branch unchanged since. |
| Finished | List them with `python3 "<this file's folder>/scripts/leftovers.py" --root <the project folder>`, outside the sandbox, and delete them by name with `--delete`. |
| Untouched for two weeks | Merge finished work into the run's branch. Delete work out of date with `--delete <names> --unmerged <today's date>`. Keep the rest. |
| One that deploys, holds a version, has an unfamiliar name or came back after its deletion | Keep it. |

## Page

Write it with `kulmine:pages`, type `report`, name `maintenance-<date>`, and begin it with the merge of the run's branch, or its command when the merge is the user's. Give each change or decision one line, each deletion its undo command, valid for 30 days, and each `agents-md` branch its merge command. After a run without changes, write one line in the chat instead.
