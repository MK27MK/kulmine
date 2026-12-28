---
name: implement-todos
description: Implements the project's Todo issues in Linear one after the other, without the user present, and leaves each on its own branch for review. Use it only when the user or a scheduled task asks to work through the Todo issues ("implement the todos", "clear the Todo column", "work on my issues tonight"), or the user wants that to run on a schedule. For one issue, or for advice on the next one, use the config skill.
argument-hint: "[project folder]"
---

# Implement todos

A run turns the project's Todo issues into finished work, ready for the user's review. The project is the folder in the arguments, or the current one.

The user is away, and starting this skill is their request for these actions:

- Edit, test and commit on each issue's own branch.
- Push those branches and open their pull requests, in a project that works with pull requests.
- Comment on the issues, move them and attach pages to them.

Merges, releases and deploys stay with the user.

## The run

- Follow `issues.md` of `kulmine:config` for the tracker, the order of the issues, their states, branches and comments.
- List every issue in Todo before you start the first.
- Finish one issue before you start the next, so a run that stops early leaves finished work behind.
- Go on until each issue in the list is ready for review or waits for the user.

## Issues to skip

- An issue blocked by an open one.
- An issue another session works on: its branch has a worktree with uncommitted changes.
- An issue that waits for the user: your question is its latest comment and its description is the same since.

## Each issue

- Work in a worktree under `.claude/worktrees/`: the user may have the main checkout open.
- Cut the issue's branch from the latest default branch, or from another issue's unmerged branch when the work builds on it.
- Settle an open point with the most sensible default.
- Name in the result comment each choice you made and the unmerged branch the work builds on.
- When a point changes the result and only the user can settle it, post the question as a block comment.
- Put an issue that waits for the user back in Todo.
- Answer an RFC with a page of the options and your recommendation, and ask for the decision in a block comment.
- Run the project's tests before you call the work ready.
- Start `kulmine:verifier` with the issue's title and description as the request, unless the project's config has `settings.verification` at `off`.
- In a project without pull requests, move the issue to In Review after the result comment, or leave it In Progress in a team that lacks that state.
- Remove the worktree once its work is committed.

## The final message

- Give each issue one line: its ID and title, then its result with the command that merges it or its pull request, or the question it waits on.
- With no issue to work on, say so in one line.

## The schedule

When the user wants the skill to run by itself:

- Create a task with `create_scheduled_task`, with the prompt `/kulmine:implement-todos <the project's main checkout>`.
- Set it for every night at 02:00 in the user's time zone (`0 2 * * *`), unless they name another time.
- Ask the user to set the task's permission mode to **Auto**: a permission prompt would stop each run until they answer it.
