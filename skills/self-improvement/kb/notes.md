# Notes

The knowledge base (KB) holds two kinds of notes: your know-how, written in your branch, and the user's personal notes, your view of the user's knowledge, words and opinions.

## Your know-how

- Read the KB's map (`0-mappa` or `0-map` at its top, where it has one) before you create or move a note, and pick the folder by its rules.
- Update your branch as soon as a session changes your knowledge of a field, so the KB mirrors your current abilities.
- Prioritize the know-how on meta-tasks, the ways you carry out tasks ([learning.md](../jobs/learning.md)): a task admits several good procedures, and the case decides the best one.
- Write a job with several phases as a map, and each smaller meta-task it reuses (copywriting, motion design) as a note of its own, by the [rules on know-how](../../../hooks/kb/rules.md): a hook checks the notes against them.
- Write the steps of the meta-task in their order, and for each choice its deciding criterion.
- Look for the pattern a job shares with the earlier ones at every level: the strategy (the goal and its audience), the structure (the order and the weight of the parts), the craft (the execution).
- Read two of the user's own notes on a way of working before you write.
- Give the note their form.
- Doubt each criterion as a demanding professional would: look for the case it fails before you write it down.
- Leave out stray facts, the user's mere preferences ("prefers blue"), procedures no source or finished work supports, and the steps of the learning phase.
- Put a new criterion in the note on the meta-task, in place of the weakest one, before you open another note.
- Rewrite the note when a result contradicts it: a second version below the first leaves the next reader to choose.
- Name the note with the words a request for that job would use: the search matches them.
- List in `aliases` one short request for each other name of the job's result ("build a website", "make a landing page"): the search matches the name of the result, whatever the verb.
- Open its one-line `summary` with "Know-how": the next session tells your knowledge from the user's by it.
- Link the user's notes the know-how builds on.
- Link each step to the primary source behind it.

## The user's notes

- Follow the view or decision a note records when you choose for the user.
- Name the note you followed.
- Say the choice is yours when the KB is silent on it.
- Tell the user when a note contradicts a primary source.
- Settle the contradiction with the user before you build on either.
- Propose a note for each decision, rule of thumb or way of doing the job a session settles.
- Put each proposed note in the `kulmine-terms` block of a page, under a name the page shows: the user makes it theirs by editing and saving it.

## The `kulmine-terms` block

List the page's technical terms from the simplest to the most advanced in `<script type="application/json" id="kulmine-terms">`, each `{"name", "aliases", "folder", "note"}`:

- `note`: the markdown note you propose, with the term's meaning and its importance.
- Write the note's math in LaTeX the way Obsidian reads it: `$…$` inline and `$$…$$` on lines of their own, never `\(…\)`, `\[…\]` or Unicode symbols. In the JSON string, double every backslash: `"$\\sqrt{1-\\rho^2}$"`.
- `folder`: the folder of the KB it belongs in, one of the folders of its notes on the field.

End the body with `<script src="/terms.js"></script>`: the web app links the first mention of each term to the user's note on it, or else to your proposal, for the user to edit and save into the KB.
