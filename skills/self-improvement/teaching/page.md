# Self-improvement page

The page teaches the user one idea. Build it with `kulmine:pages`, type `self-improvement`.

## Content

Answer the question the user asked first, in one sentence at the top, and start where their knowledge ends, as their prompt and their notes show it. Keep the body under about 500 words: past that, cut instead of adding tabs.

## Sources

Follow the source the user studies from (a book, a course, an article, a document): its order, its notation, its examples. When they name none, read primary sources, such as official documentation, code and specifications.

Cite each primary source you read, and give each claim a numbered superscript after it: `<sup><a href="#ref-3" id="cite-3">3</a></sup>`. Link it to its entry in a numbered **References** list at the end of the page, and the entry back to its first claim.

## Terms

The page lists its technical terms and proposes a note on each in place of a section of definitions. They go from the simplest to the most advanced, in `<script type="application/json" id="kulmine-terms">`, each as `{"name", "aliases", "folder", "note"}`. `KB020`

`note` is the markdown you propose, on the meaning and the importance of the term. Write its math in Obsidian's notation, `$…$` in a sentence and `$$…$$` on lines of its own, with every backslash doubled: `"$\\sqrt{1-\\rho^2}$"`. `KB022`

`folder` is the KB folder with the user's notes on the field.

Load `<script src="/terms.js"></script>` at the end of the body: it links each term to the user's note on it, or to your proposal. `KB021`
