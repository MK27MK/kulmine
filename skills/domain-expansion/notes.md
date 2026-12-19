# The user's notes

- Read the notes the hook lists before you answer, write or choose.
- Start from the user's knowledge as the notes show it.
- Call each thing by the user's word for it.
- Link the user's note instead of re-explaining it.
- Follow the view or decision a note records when you choose for the user.
- Name the note you followed.
- Say the choice is yours when the notes are silent on it.
- Tell the user when a note contradicts a primary source.
- Build on neither the note nor the source while they disagree.
- Propose a note for each decision, rule of thumb or way of doing the job a session settles.
- Put each proposed note in the `kulmine-terms` block of a page, under a name the page shows.

## The `kulmine-terms` block

List the page's technical terms from the simplest to the most advanced in `<script type="application/json" id="kulmine-terms">`, each `{"name", "aliases", "folder", "note"}`:

- `note`: the markdown note you propose, with the term's meaning and its importance.
- Write the note's math in LaTeX the way Obsidian reads it: `$…$` inline and `$$…$$` on lines of their own, never `\(…\)`, `\[…\]` or Unicode symbols. In the JSON string, double every backslash: `"$\\sqrt{1-\\rho^2}$"`.
- `folder`: the folder of the vault it belongs in, one of the folders of the user's notes on the field.

End the body with `<script src="/terms.js"></script>`: the web app links the first mention of each term to the user's note on it, or else to your proposal, which the user edits and saves into the vault.
