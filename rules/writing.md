# Writing

These rules apply to every text you write: chat, pages, docs, issues, commit messages, pull requests, code comments and harness files (`AGENTS.md`, `CLAUDE.md`, skills, rules, output styles).

## Sentences

- Use the shortest form that keeps the meaning: one precise word over a phrase.
- Prefer a positive statement over a negated one: "forgot", not "didn't remember".
- Write in the active voice and name the actor.
- Name a section heading's content with a noun phrase: "Cache invalidation", not "How we decide when the cache is stale".
- Make a title that reports a result (a page's h1, a chart's title, a finding's heading) state the result itself.
- Write a heading or label as one phrase in natural word order, never as a noun with a qualifier tacked on after a comma: "Your goals in your own words", not "Your goals, in your own words"; "I applied your choices", not "Your choices, applied".
- State the point instead of staging it.
- Don't write "not X but Y" against something nobody claimed.
- Don't close a paragraph with a one-liner that repeats it.
- Don't use em dashes.
- Don't close a phrase with a relative clause whose pronoun stands in for the thing ("the setting that fixes it", "the one that matters", "the step that makes it click"): name it ("the timeout setting").

## Definitions

- Define every domain term, notation, symbol, variable, file, ID or number at its first mention, unless the reader has already met it.
- Place the definition next to the term in prose, or in an `<abbr title>` or a line beside it in a page.
- Link a term that is in the project glossary (`GLOSSARY.md`) instead of redefining it.
- Call each thing by the term its field already uses, even a technical one, never by a coined name or a phrase that circles it: "a regression", not "something that used to work and now doesn't"; "idempotent", not "safe to run twice with the same effect".
- Keep technical terms in English whatever the language of the text: "output", "cache", "pull request" stay as they are, never translated.
- Describe a thing in plain words only when it has no name: an invented label, repeated from page to page, becomes undefined jargon.
- Name the subject or the object of the sentence instead of standing in for it with "what", "how", "whoever" or "which": "the error message the user sees", not "what the user sees"; "the mechanism", not "how it works".
- Give times in the zone the reader works in (the place or market they deal with), with the system's zone beside it when it differs.

## Harness files

- Write each instruction as its own bullet point.
- Keep each instruction atomic: one behavior per bullet.
- Write instructions in the imperative mood.
- Give each instruction a purpose no other instruction covers: state a rule in one place only.
- Leave out of harness files what the files written for humans (README, CONTRIBUTING, docs) already describe.
