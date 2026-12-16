---
name: teaching
description: Teaches the user a topic, a domain, a concept or a piece of code with an HTML page that shows them what they don't know they don't know and gives them the words to ask for it. Use it when the user asks to understand, study or learn something, what a term or a passage means, or has to work in a field they don't know.
---

# Teaching

**Source.** If the user is studying from a source (book, course, article, document), follow it: its order, its notation, its examples, with the reference for every claim. Otherwise read primary sources (official documentation, code, specifications) and cite them. Mark as your own whatever doesn't come from a source.

**The user's notes.** Run `kulmine vault`: if it lists a role whose field covers the topic, read the notes `kulmine vault notes <role>` prints before writing. Start from what the notes show the user already knows, use their words, and link a note instead of re-explaining it.

**Page** (`kulmine:pages`, type `teaching`), in this order:

1. **Big picture**: the topic in 3-5 steps, before any detail.
2. **Technical terms**: no section of their own. List them from the simplest to the most advanced in `<script type="application/json" id="kulmine-terms">`, each `{"name", "aliases", "folder", "note"}`: `note` is the markdown note you propose (what the term means, why it matters), `folder` the role's folder it belongs in. End the body with `<script src="/terms.js"></script>`: the web app links every occurrence of a term to the user's note on it, or else to your proposal, which the user edits and saves into the vault.
3. **Try it**, when the topic has something to touch: a live object with controls on which the effect of each term shows.
4. **Pitfalls**: mistakes the user would have learned from the hard way, one card each with the sentence to add to the prompt.
5. **Professional prompt**: the user's request rewritten with the page's vocabulary, in the page's reply.

**Open** the page with `kulmine open <file>` and give the user its address instead of publishing an Artifact: only the web app reaches the vault.

The project's own terms go in `GLOSSARY.md` with `kulmine:domain-modeling`.
