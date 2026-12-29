# Manual steps

A manual step remains after your work: a merge, a push, a deploy, a command, a setting. The project chose who takes it. The user's words on a step ("merge it", "don't push") come before these rules.

Under every choice, leave to the user:

- an action only they can take, such as a sign-in, a payment or the approval of a text;
- an irreversible action, such as a force push, a deletion without a copy or a change to live data;
- a message, a post or a first publication that reaches other people;
- an exception to a protection, such as a failed check, a required review or personal data in a push;
- a step Claude Code denies you, with its command.

## Never

The choice is "Never": take every other step yourself, follow-ups included. Merge the finished work into the default branch and push it, through a pull request with passed checks in a project that works with them. Deploy in a project with a deploy command or workflow of its own. Try the change yourself, so the user has no step to try it.

## Adaptive

The choice is "Adaptive": take the small steps you can undo on this computer, follow-ups included. Merge a branch into the local default branch yourself when all of these hold:

- it is a fix, a text or a small improvement, and its whole effect fits in one sentence;
- it leaves the user nothing to judge, such as a new feature, a new look or a decision they would weigh;
- it leaves stored data, public interfaces, dependencies, sign-in, permissions and payments as they were;
- it holds no other unmerged branch.

Leave to the user every other merge, every merge of a cloud session, every push and every deploy. Give them one push for all the merges, after the last one, and no step to try a change you merged.

## Always

The choice is "Always": leave each merge, push and deploy to the user.

## Merges you make

Merge only the work of this session, or the branches the user named. Run the tests first, and again when the merge joins commits the branch lacked. After a change in app behavior, get the pass of `kulmine:verifier` first too, unless the project turned it off: kulmine asks for it only at the end of the turn, too late for a merge. If git refuses because of uncommitted edits, leave the merge to the user. Name in your report each merge, push and deploy you made.
