# Notes

The knowledge base (KB) holds your skill notes, in your branch, and the user's knowledge notes. Its map, `0-mappa` or `0-map` at the top, gives each note its folder.

## Skill notes

- Follow the [rules on skill notes](../../../hooks/kb/rules.md): a hook checks the notes against them.
- Give each choice of the task its deciding criterion, with its limits and a link to the primary source or the finished work behind it.
- Leave out stray facts, mere preferences of the user ("prefers blue") and the steps of the learning phase.
- Rewrite the note when a result contradicts it.
- Write the name in the KB language, for the search, and the description in English.
- List in `aliases`, under `metadata`, a short request for each other name of the result: `aliases: "build a website, make a landing page"`.
- Keep `author: user` and the user's words in a skill note they wrote.

## Knowledge notes

- Choose for the user by the view or decision their notes record, and name the note.
- Settle with the user a contradiction between a note and a primary source before you build on either.
- Propose a note for each decision, rule of thumb or way of working a session settles: the user makes it theirs by editing and saving it.

## `kulmine-terms` block

A page proposes its notes and lists its technical terms, from the simplest to the most advanced, in `<script type="application/json" id="kulmine-terms">`, each `{"name", "aliases", "folder", "note"}`:

- `note`: the markdown note you propose, on the meaning and the importance of the term, with every backslash of its math doubled: `"$\\sqrt{1-\\rho^2}$"`.
- `folder`: the KB folder with its notes on the field.

`<script src="/terms.js"></script>` at the end of the body links each term to the user's note on it, or to your proposal.
