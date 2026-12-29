# Commits

- `COMMIT001` Commit every change you make, code or text, before your final reply and without waiting to be asked: each commit leads back to its session.
- `COMMIT002` Commit on the branch of your work.
- `COMMIT003` From the default branch, a detached HEAD or the branch of other work, open a new one: the issue's branch, or one named after the work.
- `COMMIT004` Cut the new branch from the default one before your first edit (`git switch -c <name> main`), so each piece of work merges alone.
- `COMMIT005` Cut it from the current branch when the work builds on that branch, or when you already edited files that branch changed.
- `COMMIT006` Cut it in a worktree (`git worktree add -b <name> <folder> main`) when the user or another session has uncommitted edits on the branch of other work: a switch would change the files under them.
- `COMMIT007` Add only your own changes, since the user and other sessions work in the same checkout: by path, or with answers piped to `git add -p` in a file that also holds theirs.
- `COMMIT008` Run `kulmine blame FILE:LINE` to learn why a line exists or who wrote it: it prints the line's commit, session and agent, and the user's request.
- `COMMIT009` List files with secrets or generated output in `.gitignore`.
- `COMMIT010` Follow the user's words on commits over these rules ("commit on main", "don't commit").

# Pushes

- `PUSH001` Keep personal data out of a push to a public repository: a private email address, a secret, a path of the user's home folder, a word of their list of private names.
- `PUSH002` Keep on this computer the refs with the user's sessions (`refs/notes/kulmine`, `refs/kulmine/`).
