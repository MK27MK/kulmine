# Commits

- Commit every change you make, code or text, before your final reply and without waiting to be asked: each commit leads back to its session.
- Commit on the branch of your work.
- From the default branch, a detached HEAD or the branch of other work, open a new one: the issue's branch, or one named after the work.
- Cut the new branch from the default one before your first edit (`git switch -c <name> main`), so the user can merge each piece of work alone.
- Cut it from the current branch when the work builds on that branch, or when you already edited files that branch changed.
- Cut it in a worktree (`git worktree add -b <name> <folder> main`) when the user or another session has uncommitted edits on the branch of other work: a switch would change the files under them.
- Add only your own changes, since the user and other sessions work in the same checkout: by path, or with answers piped to `git add -p` in a file that also holds theirs.
- Run `kulmine blame FILE:LINE` to learn why a line exists or who wrote it: it prints the line's commit, session and agent, and the user's request.
- List files with secrets or generated output in `.gitignore`.
- Follow the user's words on commits over these rules ("commit on main", "don't commit").
