---
name: implement-todos
description: Implements the project's Todo issues in Linear, several at the same time, without the user present, and leaves each merged or on its own branch for review. Use it only when the user or a scheduled task asks to work through the Todo issues ("implement the todos", "clear the Todo column", "work on my issues tonight"), or the user wants that to run on a schedule. For one issue, or for advice on the next one, use the config skill.
---

# Implement todos

A run turns the project's Todo issues into finished work, merged or ready for the user's review.

The user is away, and starting this skill is their request for these actions:

- Edit, test and commit on each issue's own branch.
- Push those branches and open their pull requests, in a project that works with pull requests.
- Comment on the issues, move them and attach pages to them.
- Take the manual steps of the finished issues, such as the merges, within the rules on manual steps.

## Run

- Tell whether the project works with pull requests from its latest merges on the default branch.
- Follow `issues.md` of `kulmine:config` for the tracker and the order of the issues.
- List every issue in Todo before you start the first.
- Give each issue to a background subagent of its own.
- Keep only the coordination for yourself.
- Run at most four of them at a time: each one runs the project's tests and app on the same computer.
- Start the next issue as soon as one finishes, without waiting for the others.
- Go on until no issue is left to start and no subagent is at work.

## Issues to skip

- An issue blocked by an open one, unless the run makes the blocking issue ready for review first.
- An issue another session works on: its branch has a worktree with uncommitted changes.
- An issue that waits for the user: your question is its latest comment and its description is the same since.

## Issues in sequence

Two agents that change the same lines at the same time leave the user a merge conflict.

- Look in the code for the files each issue will change before you start it.
- Start an issue that builds on another one of the run, or changes the same files, once the earlier issue is ready for review.
- When the earlier issue ends without finished work, start the later one only if it can do without that work.

## Subagent of an issue

- Leave its `isolation` unset: it makes its own worktree, on the issue's branch.
- Give it in its prompt:
  - the issue's ID and title;
  - the full path of [issue.md](issue.md), to read first and follow;
  - whether the project works with pull requests;
  - the base of its branch: the unmerged branch it builds on or shares files with, or else the latest default branch, the local one when it is ahead of the remote.
- Check its report against the branch's commits and the issue's state in Linear.
- Send an agent that stopped halfway back to finish, once.
- When it stops again, post the result comment yourself, with the work left.
- Put its issue back in Todo, where the next run finds it.

## Final message

- Give each issue one line: its ID and title, then its result with your merge, the merge command or the pull request, or its question for the user.
- Give each issue you skipped or never started one line with the reason.
- List the branches of a sequence in the order to merge them.
- Name the pairs of finished branches that conflict, found with `git merge-tree --write-tree <one> <other>`.
- With no issue to work on, say so in one line.

## Schedule

When the user wants the skill to run by itself:

- Create a task with `create_scheduled_task` from a session in the project, whose folder the task keeps, with the prompt `/kulmine:implement-todos`.
- Set it for every night at 02:00 in the user's time zone (`0 2 * * *`), unless they name another time.
- Ask the user to set the task's permission mode to **Auto**: a permission prompt would stop each run until they answer it.
