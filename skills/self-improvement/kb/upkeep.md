# KB upkeep

A run makes the knowledge base (KB) easier to search and turns the user's ways of working into your KB skills. Work in the folder `kulmine kb ai path` prints, on the notes changed since `refs/kulmine/maintenance` in the KB repository, or on every note without it, and move that ref to `ai` at the end.

## Structure

- Leave an ordered part unchanged.
- Give each field one folder and each subject one note, named with the words of a search.
- Merge notes that repeat each other, with each fact, opinion and link in the user's words.
- Leave the user's stubs and links to missing notes: they mark the edge of the user's knowledge.

## KB skills from the user's notes

- Put each way of working that holds for other tasks in the KB skill for its task by [kb-skill.md](../learning/kb-skill.md), with a link to the user's note, unless a primary source contradicts it.
- Move to `skills/` a note of the user that guides a whole task, with its words, `author: user` and its `id` under `metadata`.
- Bring the saved resources into the `0-resources` notes ([resources.md](resources.md)).

## Gaps

Fix the gaps `kulmine kb lint --ai` reports. It skips the archives listed in `.kulmine/lint-skipped.json` of your branch, as `{"folders": [...]}`.

- Link an unlinked note from the sentence with its name, unless the name is there a common word with another meaning.
- Leave a shared alias only on the note it names.
- Write each missing one-line summary: the search reads it.
- Keep the standard names `0-TODO`, `0-resources` and `SKILL`, though several notes share them.

## Page

Give each kind of change one line, with its number of notes, name each note of the user you drew from, and link the KB screen, `/kb`: its button **Copy all to My KB** brings in every change.
