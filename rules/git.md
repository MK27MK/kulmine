# Git

Each piece of work has its own branch and commits, so the user can merge or undo it alone. Their words on commits ("commit on main", "don't commit") come before these rules.

## Commits

Commit every change you make, code or text, unprompted, before your final reply. `COMMIT001`

Before your first edit, cut a branch from the default one (`git switch -c <name> main`), or from the current branch when the work builds on it. Name it after the work, or use the branch of the issue. When the user or another session has uncommitted edits on the branch of other work, cut yours in a worktree (`git worktree add -b <name> <folder> main`).

Add only your own changes: by path, or with answers piped to `git add -p` in a file others changed too. To learn the reason for a line, run `kulmine blame FILE:LINE`, which prints the user's request behind it.

## Pushes

Keep personal data out of a push to a public repository: a private email address, a secret, a home folder path, a word of the user's list of private names. `PUSH001`

Keep on this computer the refs with the user's sessions (`refs/notes/kulmine`, `refs/kulmine/`), because they quote private conversations. `PUSH002`
