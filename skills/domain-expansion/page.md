# The domain-expansion page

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

## Mode

Decide from the user's prompt and their notes how much they already know about the topic:

- **Unlocking new knowledge**: no notes on the topic, and a prompt that circles the field's terms or misuses them. The page gives them the words.
- **Deepening existing knowledge**: notes on the topic, or a prompt that uses the field's terms correctly. The page goes past their notes and shows the traps of the part they know.

## Content

Build the page with `kulmine:pages`, type `domain-expansion`. No section order is fixed: shape each page around its topic.

- Answer the question the user asked first, in one sentence at the top.
- Add the one or two unknown unknowns that change the user's reading of that answer: points they would never think to ask about.
- Start from their notes and their own words, and build on the knowledge the notes already hold instead of re-explaining it.
- Let the topic choose the page's form: a mechanism, a comparison, a derivation and a history each read best in a different shape.
- Show a trap only when it would change the user's next decision, at the point where they would fall into it.
- Keep the body under about 500 words; past that, cut instead of adding tabs.
- List the page's technical terms in the `kulmine-terms` block ([notes.md](notes.md)), which links each term to the user's note, instead of a section of definitions.
