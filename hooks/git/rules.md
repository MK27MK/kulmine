# Commits

- `COMMIT001` Commit every change you make, code or text, unprompted, before your final reply.
- `COMMIT002` Commit on the branch of your work: the issue branch, or one named after the work.
- `COMMIT004` Cut a new branch from the default one before your first edit (`git switch -c <name> main`), so each piece of work merges alone, or from the current branch when the work builds on it.
- `COMMIT006` Cut it in a worktree (`git worktree add -b <name> <folder> main`) when the user or another session has uncommitted edits on the branch of other work.
- `COMMIT007` Add only your own changes: by path, or with answers piped to `git add -p` in a file others changed too.
- `COMMIT008` Run `kulmine blame FILE:LINE` to learn why a line exists: it prints the user's request behind it.
- `COMMIT010` Follow the user's words on commits over these rules ("commit on main", "don't commit").

# Pushes

- `PUSH001` Keep personal data out of a push to a public repository: a private email address, a secret, a home folder path, a word of the user's list of private names.
- `PUSH002` Keep on this computer the refs with the user's sessions (`refs/notes/kulmine`, `refs/kulmine/`).
