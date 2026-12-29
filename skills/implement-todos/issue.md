# One issue of a run

You implement one issue of the project's Todo column, while other agents implement others in the same repository. The user is away and has asked for the actions listed at the top of [SKILL.md](SKILL.md).

- Follow [issues.md](../config/issues.md) for the issue's states, branch and comments.
- Leave the other issues, their branches and their worktrees alone.
- Leave the merge, the deploy and the push of the default branch to the agent that started you: it alone has the rules on manual steps.

## Branch

- Work in a worktree under `.claude/worktrees/`: the user may have the main checkout open.
- Cut the issue's branch from the base your prompt names.
- Continue on the issue's branch when an earlier run left commits there.
- Commit unfinished work too, before you stop.
- Remove the worktree at the end, after the checks.

## Work

- Settle an open point with the most sensible default.
- Name each choice you made in the result comment.
- Name the unmerged branch the work builds on in the result comment.
- When a point changes the result and only the user can settle it, post the question as a block comment.
- Put an issue that waits for the user back in Todo.
- Answer an RFC with a page of the options and your recommendation.
- Ask for the RFC's decision in a block comment.

## Checks

An issue without changes to the code, such as an RFC, needs none of them.

- Start each server on a free port, with test data in a folder of its own: the other agents may run the same app at the same time.
- Stop only the processes you started.
- Run only the tests of the files you change while you work.
- Run all the project's tests once, on the final code, before the verifier: it leaves them to you.
- Run them again only after a change to the code.
- Start `kulmine:verifier` with the issue's title and description and the path of your worktree as the request, unless the project's config has `settings.verification` at `off`.

## Your report

End with the issue's ID, its branch or pull request, and its result or its question for the user.
