# KB upkeep

Each run leaves the knowledge base (KB) easier for an agent to search and free of repetition, in its structure and in its notes, and brings the ways of working in the user's notes into your skill notes.

## Work

- Run `kulmine kb ai path` to bring the user's latest notes into your branch.
- Use the folder it prints, the AI copy: your branch's checkout.
- Make every change in the AI copy.
- Start from the notes changed since `refs/kulmine/maintenance` in the KB's repository, the last commit a run of any project checked, or from every note without that reference.
- Continue with the part of the KB where a search finds the wrong notes most often.
- Leave an ordered part as it is: each change the user finds in their notes has to earn its place.
- Name the note or the folder in the subject of each commit.
- End with `git -C <the AI copy> update-ref refs/kulmine/maintenance ai`.

## Structure

- Restructure on any run, as much as the KB needs.
- Give each subject one note, in the folder the KB's map gives it ([notes.md](notes.md)), or in the folder of its field in a KB without a map.
- Merge the notes that repeat each other.
- Keep each fact, opinion and link of the user's in the merged note, in the user's words.
- Split a note on several subjects.
- Name each note and folder with the words of a search on its subject.
- Give each field one folder.
- Update the links to each note you move, rename or merge.

## Skill notes in the old folder

An earlier kulmine kept the skill notes in `meta-task/`, at the top of the KB, in a form of its own.

- Run `kulmine kb ai skills` when the AI copy has that folder: in one commit it moves each note to `skills/<name>/SKILL.md`, puts its frontmatter in the Agent Skills format and updates the links to it.
- Rewrite the `description` of each note it prints, by the [rules on skill notes](../../../hooks/kb/rules.md): the command writes a stand-in from the note's name.
- Correct the text of each note under `mention`, such as the KB's map, where it still names the old folder.
- Replace "meta-task" and "know-how" with "skill note" in the text of the moved notes.
- Give each note under `left` a free name, and run the command again.

## Skill notes from the user's notes

`kulmine kb ai path` brings each note in where the user keeps it, while a session that starts a task receives the skill notes first.

- Look in the user's notes for the ways of working that hold for other tasks too: the steps of a task, a deciding criterion, a rule of thumb, the choices behind a finished work.
- Take the notes changed since `refs/kulmine/skill-notes`, the last commit read for ways of working, or every note without that reference.
- Without that reference, choose by path and `summary` the notes to read in full.
- Pass over the explanation of a concept, a fact on one client or project, an idea nobody has tried and the archives.
- Put each way of working in the skill note for its task, by the rules of [notes.md](notes.md).
- Link there the user's note it comes from.
- Leave out a way of working your skill notes already hold.
- Leave out a way of working a primary source contradicts.
- Open a skill note for a task without one when the user's notes hold most of its steps.
- Move to `skills/`, as a skill note, a note of the user's that guides a whole task, instead of writing a second one.
- Keep the user's words in the moved note.
- Write `author: user` in the moved note's `metadata`: the note stays the user's.
- Keep its id, as `id` in the `metadata`: it ties the two versions of the note together.
- Add the steps the moved note lacks.
- Leave the passage you draw from in the user's other notes: it shows the user's knowledge.
- Revise a skill note when a user's note it links to has changed.
- Bring the resources in the user's notes into the `0-resources` note of their field, by [resources.md](resources.md).
- End with `git -C <the AI copy> update-ref refs/kulmine/skill-notes ai`.

## Notes

- Bring your skill notes up to your current abilities, by the rules of [notes.md](notes.md).
- Delete from your own notes the content those rules leave out.
- Write the missing one-line summary of each note: the search reads it.
- Add the `0-resources` note a field lacks, by [resources.md](resources.md).
- Open again each link of the `0-resources` note left unchanged the longest.
- Link two notes that contradict each other, each to the other, at the contradicting claim.
- Leave the user's stubs, empty notes with a title included, as they are: they mark the edge of the user's knowledge.

## Gaps

- Run `kulmine kb lint --ai FOLDER` (no folder: the whole branch). It reports only gaps that have a fix:
  - `unresolved`: links to missing notes;
  - `orphans`: unlinked notes another note names, each with the notes that name that orphan;
  - `duplicate_names`: names several notes share that some link uses alone;
  - `shared_aliases`: aliases two notes claim, as an alias or as a file name;
  - `stubs`: notes under 120 characters of text, spaces and headings left out;
  - `without_summary`: notes with no summary in their frontmatter.
- List the archives (closed courses, abandoned projects) in `.kulmine/lint-skipped.json` of the AI copy, as `{"folders": [...]}`: the lint skips them.
- Link each orphan from the sentence that names it in another note.
- Skip a sentence where the name is a common word with another meaning.
- Remove an alias that is a keyword: the lint shows it when it names an orphan only through that alias.
- Leave a shared alias only on the note it names.
- Point a link to a missing note at the existing note that covers its concept, if there is one.
- Rename each duplicate name to a unique one, except the standard names of a field's notes (`0-TODO`, `0-resources`, `SKILL`).
- Delete an empty untitled note (`Untitled`, `.`).
- Leave the other links to missing notes: they mark the edge of the user's knowledge.

## Page

- Give each kind of change one line on the page, with the number of notes it touches.
- Name the user's notes you drew from, each with the note of yours that took its content.
- Name each way of working you left out because a primary source contradicts it, with the source.
- Link the KB screen, `/kb`, below those lines.
- Name its button, **Copy all to My KB**: one click brings in every change, and Undo takes them all back.
