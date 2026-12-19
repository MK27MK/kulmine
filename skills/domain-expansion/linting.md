# Linting the notes on a field

- Run `kulmine vault lint FOLDER` for the field's folder (no folder: the whole vault): it lists the stubs, the links to missing notes, the orphan notes, the names several notes share and the notes without a summary.
- Start a branch for the fixes with `kulmine vault ai start lint FOLDER`: it prints the folder of the AI copy, a git worktree of the vault where you may write.
- Make every maintenance fix in the AI copy:
  - add a `summary` and `aliases` to a note's frontmatter;
  - link an orphan note from the notes on its subject;
  - rename each duplicate name to a unique one and update the links to it;
  - link two notes that contradict each other, each to the other, at the contradicting claim.
- Commit each fix separately, with the note's name in its subject.
- Leave the content to the user, who learns by writing it: expand each stub on a `domain-expansion` page ([page.md](page.md)), starting from the stub's own text.
- Propose a note for each link to a missing note, the most linked first.
- Tell the user that the branch waits on the Context screen of `kulmine open`, where they merge it whole or commit by commit, or discard it.
