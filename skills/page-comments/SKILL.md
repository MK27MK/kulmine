---
name: page-comments
description: Answers the comments the user left on kulmine pages and fixes their cause, in kulmine itself when any user would meet the same defect, in the agent's branch of the user's vault when it is this user's preference, and sets up the daily task that runs the page-comments skill. Use it when the user mentions comments on a page or asks to resolve them, and when a scheduled task starts it.
---

# Page comments

Every page kulmine's web app serves takes comments: the user selects a passage, writes a comment and replies in its thread. Each comment is the user's correction of the agent's work, so it is evidence of a defect in the harness or of a preference the agent lacked.

Threads waiting for you, on every page of every project, one JSON line each (`page`, `comment`, `quote`, `section`, `thread`):

!`kulmine page comments`

- Read the page around each quote before you judge the comment.
- Give comments with the same cause one fix.
- Fix a defect any user would meet in kulmine's git checkout (where `~/.claude/skills/kulmine` points).
- Put that fix on a branch of its own, following the `AGENTS.md` of kulmine's checkout, for the user to review and merge.
- Write a preference of this user as a note in your branch of the vault (`kulmine vault ai path`).
- Answer a question without changing anything.
- Answer each thread in one or two sentences, with the change or the reason for none: `kulmine page reply <page> <comment> "<answer>"`.
- Leave the page itself as it is: a page records its session's work.

## The daily task

Comments wait on this machine (the page store), out of reach of a cloud routine.

- When the user asks to have comments resolved on their own and `list_scheduled_tasks` shows no task running this skill, create a local scheduled task with `create_scheduled_task`.
- Schedule the task once a day.
- Set the task's prompt to `/kulmine:page-comments`, run in kulmine's checkout.
