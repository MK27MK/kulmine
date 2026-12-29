# One issue of a run

You implement one Todo issue while other agents implement others. The user is away and has asked for the actions at the top of [SKILL.md](SKILL.md). [issues.md](../config/issues.md) gives states, branch and comments.

- Touch only your own issue, its branch and its worktree: the starting agent takes the merge, the deploy and the push of the default branch.
- Work in a worktree under `.claude/worktrees/`, on the issue branch cut from the base your prompt names, or continued from an earlier run, and remove it at the end.
- Settle an open point with the most sensible default, and name your choices and an unmerged base branch in the result comment.
- Answer an RFC with a page of the options (`kulmine:pages`).
- Ask in a block comment, with your recommendation, for the decision on an RFC or on a point only the user can settle, and put the issue back in Todo.
- Commit your work, unfinished too, before you stop.
- Start each server on a free port, on test data in a folder of its own, and stop only the processes you started.
- Run all the project's tests once, on the final code, then start `kulmine:verifier` with the issue and your worktree path, unless the project config has `settings.verification` at `off`.

End with the issue ID, its branch or pull request, its result or its question for the user, and the issue you opened for each fault you left.
