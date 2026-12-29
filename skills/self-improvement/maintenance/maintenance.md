# Maintenance

After a run the project's context, harness files and issues match today's code, the user's knowledge base (KB) is easier to search, and one page lists the changes. The user stays out of the run: you take every decision, and the user reviews the result on the page and on the branches left to merge. Code is out of scope: a fault in it becomes an issue, or a line on the page in a project without a tracker.

## Permissions

The user who starts a run, by hand or with a scheduled task, asks for these actions:

- Commit on the run's own branch, push it and open a draft pull request.
- Commit fixes of texts on the branches of issues ready for review, and push those with a remote copy.
- Update the issue tracker.
- Delete the branches and worktrees the script lists as finished.
- Restructure your own branch of the KB.
- Commit on the branch `agents-md` of the user's other projects.
- Delete the unmerged branches whose work is out of date.
- Merge finished branches into the run's branch.
- Merge the run's branch into the default one, within the rules on manual steps.
- Fix the causes of the user's corrections and of the failed checks: a cause in kulmine on a branch of its own in kulmine's checkout.

## Run

- Settle each doubt yourself with the evidence in the code, git, the issues and the user's notes.
- Between two answers with equal evidence, take the one that is easier to undo.
- Check the changes in code, texts and sessions since `refs/kulmine/maintenance`, the last commit checked, or everything without that reference.
- Fix at once each fault of a text or an issue proven by the code or git, one commit per cause.
- Work on the last run's branch, brought up to date, or after its merge on a new `maintenance-<date>`, cut from the latest default branch.
- Keep the branch in a worktree under `.claude/worktrees/`: a session may be at work in the user's checkout.
- Remove that worktree at the end of the run.
- Open a draft pull request if the project works with pull requests.
- Run the `kulmine` commands and write the page in the project's folder, where the user's comments are.
- Leave that folder's changes uncommitted, even when a check asks for a commit: it would land on the branch the user has open.
- Leave alone the files and issues of a session at work.
- Keep the private content of the sessions out of the page, commits, the pull request, issues and rules: other people read them.
- End every run on the whole project, a quiet one too, with `git update-ref refs/kulmine/maintenance <the commit you checked>`.
- Leave that reference where it is after a run the user limits to one part, such as a folder or a skill: the next full run would skip the unchecked rest.

## Docs and harness files

- Check each claim in docs, decisions, glossary and other markdown against the code or its source.
- Look in each of these texts for the common AI errors (`rules/common-errors.md` in kulmine's checkout) and fix them.
- When a text and the code disagree, read the commit that parted them: correct the text after a deliberate change, open an issue after an accident, and correct the text to the code's behavior otherwise.
- Do the [harness review](../review/harness.md) on every harness file, on this run's branch and page: kulmine's rules change too, so an unchanged file may repeat one.

## Branches ready for review

The work of an issue waits for the user's merge on a branch of its own, like the work the Todo run (`kulmine:implement-todos`) leaves each night. Checked there, it reaches the default branch with its texts already right.

- Take each branch with commits the default one lacks whose issue is In Review, or has a result comment that calls the work ready in a team without that state.
- Skip a branch whose latest commit is the one in `refs/kulmine/branches/<branch>`: an earlier run checked it.
- Leave a branch where an agent is still at work to the next run.
- Check by "Docs and harness files" the texts the branch changes and the texts its code makes wrong, from `git diff <default>...<branch>`.
- Commit each fix on that branch, in a worktree you remove afterwards.
- Fix a fault the default branch has too on this run's branch.
- When a branch builds on another, commit the fix on the first one with the fault.
- Report a fault in the branch's code in a comment on its issue.
- After the check, run `git update-ref refs/kulmine/branches/<branch> <its latest commit>`.
- Delete the reference of a branch that is gone, with `git update-ref -d`.

## User's other projects

- Limit the work in these projects to the text of each `CLAUDE.md`.
- Run `kulmine harness claude-md --everywhere`: it prints each `CLAUDE.md` with text in the projects of the app's sidebar, with `move` and the branch to start from, or `leave` and the reason.
- Pass over the lines of this run's project: the harness review covers it.
- Work on the branch `agents-md` of each project with a `move` line, cut from the branch in that line or brought up to date with it.
- Keep that branch in a worktree under the project's `.claude/worktrees/`.
- Settle a conflict in a `CLAUDE.md` with the import alone in it and the later change (a line added, rewritten or deleted) in its `AGENTS.md`.
- Move there the files of the `move` lines, named after `--move`, by "CLAUDE.md" in the [harness review](../review/harness.md).
- Remove the worktree after the commit.
- Leave `agents-md` unpushed, for the user to merge.

## KB

With a KB connected (`kulmine kb show`), restructure and tidy it in your own branch of it, and bring the ways of working and the resources in the user's notes into your own notes there: [upkeep.md](../kb/upkeep.md).

## Issues

- Correct each state and blocker git contradicts.
- Move a duplicated issue to Duplicate, with the relation to the other one.
- Move an issue overtaken by events to Canceled, with the reason in a comment.
- Move an issue in progress for a month without a change to Backlog.
- Give every other issue the title and label [issues.md](../../config/issues.md) asks for, one of the team's existing projects, and the relation to each issue it blocks.
- Run without an issue of your own: one every two days would bury the user's.

## Branches and worktrees

- List the finished ones with `python3 "<this file's folder>/scripts/leftovers.py" --root <the project's folder>`, outside the sandbox.
- Delete them by name, with `--delete`.
- Keep each branch that deploys or holds a version: the script reads it as merged work.
- Keep a branch with an unfamiliar name.
- Put a commit or an uncommitted change that alone keeps a finished worktree on a branch of its own.
- Leave a worktree kept by a file outside git, such as local settings or a secret.
- Judge each other branch with commits the default one lacks, once it has stood still for two weeks: merge finished work, delete work out of date, keep the rest.
- Leave alone a branch that came back after its deletion: somebody needs it.
- Merge finished work into this run's branch, with its code as it stands: a fault in it becomes an issue too.
- Delete work out of date, with its remote copy and its worktree, with `--delete <names> --unmerged <today's date>`.

## User's corrections

- Read the user's open comments, changes and chat messages (`kulmine corrections`), and fix their causes by [corrections.md](../review/corrections.md).
- Put the fixes of the project's harness files on this run's branch.

## Failed checks

- For each unresolved check (`~/.kulmine/*-unresolved.jsonl`) and failed verdict of the verifier (`~/.claude/plugins/data/kulmine-*/verify/`) since the last run, look for others of its error type in the month before.
- Write a rule only for a mistake several sessions repeat, in one of kulmine's files when any project would meet the mistake.
- Write it by "Fix" in [corrections.md](../review/corrections.md).

## Page

- Write it with `kulmine:pages`: type `report`, name `maintenance-<date>`.
- Open with your merge, or with the branch or pull request to merge.
- Give each change one line, a decision of yours included: it is a change like the others, with its reason in a few words.
- Leave out questions, and any section that sets your decisions apart.
- Give each deletion its undo command, valid for 30 days.
- Name the branch beside each fix made on the branch of an issue.
- Give each branch `agents-md` of another project that waits for the user its merge command.
- Name the error type most frequent in the corrections and failed checks since the last run, with the fix against it.
- Without a new fix, deletion, change of the KB or fault in the code, end with one line in the chat and no page.

## Schedule

When the user asks for maintenance to run by itself and `list_scheduled_tasks` shows no task for this project:

- Create one with `create_scheduled_task`, with the prompt `/kulmine:self-improvement maintenance`.
- Create it from a session in the project's main checkout: the task keeps the session's folder.
- Set it for every two days at 09:00 in the user's time zone (`0 9 */2 * *`), unless they name another time.
- Ask the user to set the task's permission mode to **Auto**: a permission prompt would stop each run until they answer.
