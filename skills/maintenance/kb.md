# The KB

Each run leaves the knowledge base (KB) easier for an agent to search and free of repetition, in its structure and in its notes. You work in your own branch, and the user brings every change into their notes with one click.

## The work

- Run `kulmine kb ai path` to bring the user's latest notes into your branch.
- Use the folder it prints, the AI copy: your branch's checkout.
- Make every change in the AI copy.
- Start from the notes changed since `refs/kulmine/maintenance` in the KB's repository, the last commit a run of any project checked, or from every note without that reference.
- Continue with the part of the KB that sends a search astray the most.
- Leave an ordered part as it is: each change the user finds in their notes has to earn its place.
- Make one commit per change, with the note's or the folder's name in its subject.
- End with `git -C <the AI copy> update-ref refs/kulmine/maintenance ai`.

## Structure

- Restructure on any run, as much as the KB needs.
- Give each subject one note, in the folder of its field.
- Keep the know-how on every meta-task in `meta-task/`, at the top of the KB: several fields use the same one.
- Merge the notes that repeat each other.
- Keep each fact, opinion and link of the user's in the merged note, in the user's words.
- Split a note on several subjects.
- Name each note and folder with the words of a search on its subject.
- Give each field one folder.
- Update the links to each note you move, rename or merge.

## Notes

- Bring your know-how up to your current abilities, by the rules of [notes.md](../self-improvement/notes.md).
- Delete from your own notes the content those rules leave out.
- Write the missing one-line summary of each note: the search reads it.
- Add the `0-resources` note a field lacks, by [resources.md](../self-improvement/resources.md).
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
- Link each orphan at the sentence of a naming note that speaks of that orphan.
- Skip a naming note where the name is a common word with another meaning.
- Remove an alias that is a keyword: the lint shows it when it names an orphan only through that alias.
- Leave a shared alias only on the note it names.
- Point a link to a missing note at the existing note that covers its concept, if there is one.
- Rename each duplicate name to a unique one, except the standard names of a field's notes (`0-TODO`, `0-resources`).
- Delete an empty untitled note (`Untitled`, `.`).
- Propose a note for each link to a missing note that no existing note covers, the most linked first.

## The user's ok

- Give each kind of change one line on the page, with the number of notes it touches.
- Link the KB screen, `/kb`, below those lines.
- Name its button, **Copy all to My KB**: one click brings in every change, and Undo takes them all back.
