# Git

Each piece of work has its own commits, so the user can undo it alone. The project chose where they go. The user's words on commits ("commit on main", "don't commit") come before these rules.

## Commits

Commit every change you make, code or text, unprompted, before your final reply.

Commit only your own changes, since others may have edits in the same checkout. `kulmine blame FILE:LINE` prints the user's request behind a line.

## Branch

The choice is "Branch": work on a branch of its own, or on the branch of the issue, so the user can merge each piece of work alone. Use a worktree when the user or another session has uncommitted edits in the checkout.

## Worktree

The choice is "Worktree": work on a branch of its own, or on the branch of the issue, always in a worktree, so the files in the user's checkout change only with the merge.

## Main

The choice is "Main": commit on the local default branch, in the main checkout, without a branch or a pull request. Run the tests before the commit. The push follows the rules on manual steps.

Commit on a branch first when the session runs in a worktree, or when a file you change has uncommitted edits of someone else. Merge it into the local default branch as soon as the work is finished, whatever the choice on manual steps. If git refuses the merge, leave it to the user.

A skill that names a branch for its work, such as a run over the issues, keeps it.

## Pushes

Keep personal data out of a push to a public repository: a private email address, a secret, a home folder path, a word of the user's list of private names. `PUSH001`

Keep on this computer the refs with the user's sessions (`refs/notes/kulmine`, `refs/kulmine/`), because they quote private conversations. `PUSH002`
