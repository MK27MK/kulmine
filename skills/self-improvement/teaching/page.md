# Self-improvement page

## Sources

- Follow the source the user studies from (book, course, article, document): its order, its notation, its examples.
- Read primary sources (official documentation, code, specifications) when the user names none.
- Cite each primary source you read.

## Citations

- Cite each claim with a numbered superscript note after it: `<sup><a href="#ref-3" id="cite-3">3</a></sup>`.
- Link each note to its entry in a numbered **References** list at the end of the page, and the entry back to its first claim.

## Content

Build the page with `kulmine:pages`, type `self-improvement`.

- Answer the question the user asked first, in one sentence at the top.
- Start where the user's knowledge ends, as their prompt and their notes show it.
- Keep the body under about 500 words; past that, cut instead of adding tabs.
- List the page's technical terms in the `kulmine-terms` block instead of a section of definitions.

## `kulmine-terms` block

A page proposes its notes and lists its technical terms, from the simplest to the most advanced, in `<script type="application/json" id="kulmine-terms">`, each `{"name", "aliases", "folder", "note"}`:

- `note`: the markdown note you propose, on the meaning and the importance of the term, with every backslash of its math doubled: `"$\\sqrt{1-\\rho^2}$"`.
- `folder`: the KB folder with its notes on the field.

`<script src="/terms.js"></script>` at the end of the body links each term to the user's note on it, or to your proposal.
