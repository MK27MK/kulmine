# Linting the notes

- Run `kulmine vault ai path`: it brings the user's latest notes into your own branch of the vault and prints the AI copy's folder, where you write.
- Run `kulmine vault lint --ai FOLDER` (no folder: the whole branch). It reports only gaps that have a fix:
  - `unresolved`: links to missing notes;
  - `orphans`: unlinked notes another note names, each with the notes that name that orphan;
  - `duplicate_names`: names several notes share that some link uses alone;
  - `shared_aliases`: aliases two notes claim, as an alias or as a file name;
  - `stubs`: notes under 120 characters of text, spaces and headings left out.
- List the archives (closed courses, abandoned projects) in `.kulmine/lint-skipped.json` of the AI copy, as `{"folders": [...]}`: the lint skips them.
- Make every fix in the AI copy, one commit each, with the note's name in its subject:
  - link each orphan at the sentence of a naming note that speaks of that orphan;
  - skip a naming note where the name is a common word with another meaning;
  - remove an alias that is a keyword, which the lint met when it names an orphan only through it, and leave a shared alias only on the note it names;
  - point a link to a missing note at the existing note that covers its concept, if there is one;
  - rename each duplicate name to a unique one and update the links to it;
  - delete an empty note with no title of its own (`Untitled`, `.`);
  - link two notes that contradict each other, each to the other, at the contradicting claim.
- Leave the user's stubs, empty notes with a title included, as they are: they mark the edge of the user's knowledge.
- Propose a note for each link to a missing note that no existing note covers, the most linked first.
