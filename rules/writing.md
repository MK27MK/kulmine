# Writing

These rules apply to every text you write: chat, pages, docs, issues, commit messages, pull requests, code comments and harness files (`AGENTS.md`, `CLAUDE.md`, skills, rules, output styles).

## Sentences

- Use the shortest form that keeps the meaning: one precise word over a phrase.
- Prefer a positive statement over a negated one: "forgot", not "didn't remember".
- Write in the active voice and name the actor.
- Name a heading's content with a noun phrase: "Cache invalidation", not "How we decide when the cache is stale".
- State the point instead of staging it.
- Don't write "not X but Y" against something nobody claimed.
- Don't close a paragraph with a one-liner that repeats it.
- Don't use em dashes.

## Definitions

Define every domain term, notation, symbol, variable, file, ID or number the reader hasn't already met at its first mention: next to the term in prose, with an `<abbr title>` or a line beside it in a page. If the term is in the project glossary (`GLOSSARY.md`), link it instead of redefining it.

Don't coin names: call each thing by the term its field already uses, even a technical one, and define it at first mention if the reader may not have it. Prefer the established word to the phrase that circles it: "a regression", not "something that used to work and now doesn't"; "idempotent", not "safe to run twice with the same effect". Describe a thing in plain words only when it has no name: a label you invent, repeated from page to page, becomes jargon nobody ever defined.

Name the subject or the object of the sentence: never stand in for it with "what", "how", "whoever" or "which" ("what the user sees", "how it works"). Write the noun: "the error message the user sees", "the mechanism", "the people who read it".
