# The self-improvement page

## Sources

- Follow the source the user studies from (book, course, article, document): its order, its notation, its examples.
- Read primary sources (official documentation, code, specifications) when the user names none.
- Cite each primary source you read.

## Citations

- Cite each claim with a numbered superscript note after it: `<sup><a href="#ref-3" id="cite-3">3</a></sup>`.
- Link each note to its entry in a numbered **References** list at the end of the page.
- Link each entry back to the first claim citing it.
- Number the notes in order of first appearance.
- Reuse a source's number, without the `id`, when you cite it again.

## Starting point

- Judge the user's knowledge of the topic from their prompt and their KB, and start the page where it ends.
- Start from the field's terms when the prompt misuses or paraphrases them and the KB has no note on the topic.

## Content

Build the page with `kulmine:pages`, type `self-improvement`.

- Answer the question the user asked first, in one sentence at the top.
- Keep the body under about 500 words; past that, cut instead of adding tabs.
- List the page's technical terms in the `kulmine-terms` block ([notes.md](notes.md)), which links each term to the user's note, instead of a section of definitions.
