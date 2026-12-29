# Notes

The knowledge base (KB) holds two kinds of notes: your skill notes, written in your branch, and the user notes, your view of the user's knowledge, words and opinions. A skill note teaches an agent to carry out one kind of task, in the open Agent Skills format.

## Skill notes

- Read the KB's map (`0-mappa` or `0-map` at its top, where it has one) before you create or move a note, and pick the folder by its rules.
- Follow the [rules on skill notes](../../../hooks/kb/rules.md) for the folder, the frontmatter, the length and the phases: a hook checks the notes against them.
- Run `kulmine kb ai skills` first in a KB with a `meta-task/` folder, the old place of these notes: it moves them ([upkeep.md](upkeep.md)).
- Write each smaller task that a task with several phases reuses (copywriting, motion design) as a skill note of its own.
- Write the steps of the task in their order, and for each choice its deciding criterion.
- Look for the pattern a task shares with the earlier ones at every level: the strategy (the goal and its audience), the structure (the order and the weight of the parts), the craft (the execution).
- Read two of the user's own notes on a way of working before you write.
- Give the note their form.
- Doubt each criterion as a demanding professional would: look for the case it fails before you write it down.
- Leave out stray facts, the user's mere preferences ("prefers blue"), steps no source or finished work supports, and the steps of the learning phase.
- Put a new criterion in the skill note for the task, in place of the weakest one, before you open another note.
- Rewrite the note when a result contradicts it: a second version below the first leaves the next reader to choose.
- Write the name in the language of the KB: the search matches it with the user's request.
- Write the description in English, after "Use when": sessions in every language read it.
- List in `aliases`, under `metadata`, one short request for each other name of the task's result, separated by commas (`aliases: "build a website, make a landing page"`): the search matches the name of the result, whatever the verb.
- Keep `author: user` in the `metadata` of a skill note the user wrote, and the user's words in it.
- Link the user notes the skill note builds on.
- Link each step to the primary source behind it.

## User notes

- Follow the view or decision a note records when you choose for the user.
- Name the note you followed.
- Say the choice is yours when no note covers it.
- Tell the user when a note contradicts a primary source.
- Settle the contradiction with the user before you build on either.
- Propose a note for each decision, rule of thumb or way of working a session settles.
- Put each proposed note in the `kulmine-terms` block of a page, under a name the page shows: the user makes it theirs by editing and saving it.

## `kulmine-terms` block

List the page's technical terms from the simplest to the most advanced in `<script type="application/json" id="kulmine-terms">`, each `{"name", "aliases", "folder", "note"}`:

- `note`: the markdown note you propose, with the term's meaning and its importance.
- Write the note's math in LaTeX the way Obsidian reads it: `$…$` inline and `$$…$$` on lines of their own, never `\(…\)`, `\[…\]` or Unicode symbols. In the JSON string, double every backslash: `"$\\sqrt{1-\\rho^2}$"`.
- `folder`: the folder of the KB it belongs in, one of the folders of its notes on the field.

End the body with `<script src="/terms.js"></script>`: the web app links the first mention of each term to the user's note on it, or else to your proposal, for the user to edit and save into the KB.
