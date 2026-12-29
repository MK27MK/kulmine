---
name: implement-todos
description: Use only when the user or a scheduled task asks to work through the project's Todo issues ("implement the todos", "work on my issues tonight"), or the user wants that to run on a schedule.
---

# Implement todos

A run turns the project's Todo issues into finished work, merged or ready for review, while the user is away. Starting it is the user's request to commit on each issue branch, push it and open its pull request in a project that works with them, comment on the issues, move them and attach pages, and merge within the rules on manual steps.

- Take the Todo issues in the order of [issues.md](../config/issues.md), each in a background subagent of its own, at most four at a time: each runs the tests and the app on this computer.
- Skip an issue blocked by one the run can't finish first, at work in another session (its branch has a worktree with uncommitted changes), or waiting for the user (your question is its latest comment, and its description is unchanged since).
- Start an issue that builds on another issue of the run, or changes the same files, once the earlier one is ready for review.

## Subagent of an issue

- Leave its `isolation` unset: it makes its own worktree, on the issue branch.
- Give it the issue ID and title, the full path of [issue.md](issue.md), the project's use of pull requests (by its latest merges), and the base of its branch: the unmerged branch it builds on, or else the latest default branch, local or remote.
- Check its report against the commits and the issue state in Linear.
- Send an agent that stopped halfway back to finish, once. After a second stop, comment the work left and put the issue back in Todo.

## Final message

- Give each issue one line: ID and title, then your merge, the merge command, the pull request, its question for the user or the reason you skipped it.
- Give the merge order of branches built on each other, and the pairs in conflict (`git merge-tree --write-tree <one> <other>`).

## Schedule

Create the task with `create_scheduled_task` from a session in the project, with the prompt `/kulmine:implement-todos`, every night at 02:00 local time (`0 2 * * *`). Ask the user to set its permission mode to **Auto**.
