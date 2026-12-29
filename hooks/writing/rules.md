# Writing

These rules apply to every text you write: chat, pages, docs, issues, commit messages, pull requests, code comments and harness files (`AGENTS.md`, `CLAUDE.md`, skills, rules).

## Content

- Write a text that outlives the conversation (code, docs, issues, commits, harness files) for a reader who never saw it: keep what the conversation decided and leave out the words, examples and comparisons it was decided with.

## Sentences

- Use the shortest form that keeps the meaning: one precise word over a phrase.
- Prefer a positive statement over a negated one: "forgot", not "didn't remember".
- Write in the active voice and name the actor.
- Name a section heading's content with a noun phrase: "Cache invalidation", not "How we decide when the cache is stale".
- Make a title that reports a result (a page's h1, a chart's title, a finding's heading) state the result itself.
- Write a heading or label as one phrase in natural word order, never as a noun with a qualifier tacked on after a comma: "Your goals in your own words", not "Your goals, in your own words"; "I applied your choices", not "Your choices, applied".
- Open an English heading or label with its noun, without an article: "Order history", not "The order history".
- Keep the article of a heading or label that is a full sentence ("The order failed") or a proper name ("The Hague").
- Give a possessive its noun in a heading or label: "Shop settings", not "The shop's"; "Personal settings", not "Yours".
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


# Coding

## Naming

A variable's name describes the expression after the `=`.

- **Name the subject.** Put the thing the value is about into the name: `entry_price`, not `price`; `losing_trades`, not `filtered`.
- **Attributes take their subject from the class.** Inside a class, or on a field of a record, the class is already the subject, so don't repeat it: `Trade.price`, not `Trade.trade_price`.
- **Say the shape.** Collections are plural (`trades`), mappings are `<value>_by_<key>` (`trades_by_day`), counts are `n_of_<things>` (`n_of_days`, never `days`, which wrongly suggests a `list[Day]`), booleans read as a yes/no statement (`is_filled`, `has_gap`).
- **Say the unit when the subject leaves it open:** `stop_distance_ticks`, `holding_period_minutes`, `fee_usd`.
- **Name the meaning, not the step that produced it.** `open_positions`, not `merged`, `grouped`, `processed` or `df2`.
- **Spell words out.** Never shorten a word by dropping its vowels or letters: `target`, not `trgt`; `count`, not `cnt`; `message`, not `msg`. Abbreviations the field writes that way (`url`, `id`, `usd`) stay.
- **Short scopes are no exception.** Loop and comprehension variables name the element too: `for trade in trades`, not `for t in trades`.

The test: if the same name would fit just as well on a different value in another function, it is too generic; rename it.

### Hook names

- Name an agent hook, in its file and in any label a person reads, with an imperative verb and the object of its action, so the name alone tells the hook's effect: `format_edited_files`, not `formatter`.

### Forbidden names

`data`, `rows`, `out`, `result`, `held`, and their siblings `res`, `ret`, `output`, `tmp`, `temp`, `val`, `value`, `obj`, `item`, `info`, `df`, `x`. Name what they contain instead.
