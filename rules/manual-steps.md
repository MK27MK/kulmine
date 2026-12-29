# Manual steps

A manual step is an action that remains after your work, such as a merge, a push, a deploy, a command or a change of a setting. The project chose who takes it.

- Follow the user's words on a step over these rules ("merge it", "don't push").
- Leave these steps to the user under every choice:
  - an action only they can take, such as a sign-in, a password, a payment or the approval of a text;
  - an action without an undo, such as a force push, a deletion without a copy or a change to live data;
  - a message, a post or a first publication that reaches other people;
  - an exception to a protection, such as a failed check, a required review or personal data in a push;
  - a step Claude Code denies you.
- Give the user the command of a denied step, in place of another way around the denial.

## Never

The choice is "Never": take every other step yourself.

- Merge the finished work into the default branch.
- Push the default branch after the merge.
- Deploy in a project with a deploy command or workflow of its own.
- Merge through a pull request in a project that works with them, once its checks pass.
- Finish the follow-ups of your work, such as a command, a restart or a configuration, without asking for a go-ahead.
- Try the change yourself, in place of a step for the user to try it.

## Adaptive

The choice is "Adaptive": take the small steps you can undo on this computer.

- Merge a branch into the local default branch yourself when all of these hold:
  - it is a fix, a text or a small improvement, whose whole effect fits in the sentence that opens your report;
  - it leaves the user nothing to judge, such as a new feature, a new look or a decision they would weigh;
  - it leaves stored data, public interfaces, dependencies, sign-in, permissions and payments as they were;
  - it holds no other unmerged branch.
- Leave every other merge to the user.
- Leave pushes, deploys and merges of pull requests to the user: they reach beyond this computer.
- Leave every merge to the user in a cloud session, whose copy of the repository disappears.
- Give one push for all the merges, after the last one.
- Finish the follow-ups of your work on this computer, such as a command or a configuration, without asking for a go-ahead.
- Skip the step to try a change you merged.

## Always

The choice is "Always": leave each merge, push and deploy to the user.

## Merges you make

- Merge only the work of this session, or the branches the user named.
- Commit the work before the merge.
- Run the tests before the merge.
- Run `kulmine:verifier` before the merge too, after a change in the app's behavior and unless the project turned it off: the hook that asks for it acts at the end of the turn, too late for a merge.
- Merge in the checkout with the default branch open, or in a new worktree of that branch.
- Resolve a conflict on the work's branch, after you merge the default branch into it.
- Run the tests again when the merge joins your work with commits its branch lacked.
- Leave the merge to the user when git refuses it because of uncommitted edits.
- Name in your report each merge, push and deploy you made.
