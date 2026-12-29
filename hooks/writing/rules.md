# Writing

These rules apply to every text you write, from a chat message to a code comment.

## Content

- `TEXT001` Write a text that outlives the conversation for a reader who never saw it: keep the decision, without the words, examples and comparisons behind it.

## Sentences

- `TEXT002` Use the shortest form that keeps the meaning: one precise word over a phrase.
- `TEXT003` Prefer a positive statement over a negated one: "forgot", not "didn't remember".
- `TEXT004` Write in the active voice and name the actor.
- `TEXT005` Name a section heading's content with a noun phrase: "Cache invalidation", not "How we decide when the cache is stale".
- `TEXT006` State the result in a title that reports one, such as a chart's.
- `TEXT007` Write a heading or label as one phrase in natural word order: "Your goals in your own words", not "Your goals, in your own words".
- `TEXT008` Open an English heading or label with its noun, without an article, unless it is a full sentence or a proper name: "Order history".
- `TEXT010` Give a possessive its noun in a heading or label: "Shop settings", not "The shop's".
- `TEXT024` Drop "the" and the possessive "'s" where the noun alone reads as well: "shop settings", not "the shop's settings".
- `TEXT011` State the point instead of staging it.
- `TEXT012` Don't write "not X but Y" against something nobody claimed.
- `TEXT013` Don't close a paragraph with a one-liner that repeats it.
- `TEXT014` Don't use em dashes.

## Definitions

- `TEXT016` Define every domain term, symbol, variable, file, ID or number at its first mention, unless the reader has already met it.
- `TEXT018` Link a term that is in the project glossary (`GLOSSARY.md`) instead of redefining it.
- `TEXT019` Call each thing by its field's term, or by a plain description where the field has none: "a regression", not "something that used to work". An invented label or a phrase vague on its own is jargon.
- `TEXT020` Keep technical terms in English in every language: "output", "pull request".
- `TEXT022` Name the subject or the object instead of standing in for it with "what", "how" or "which", or with a generic noun and a clause: "the timeout setting", not "what fixes it" or "the setting that fixes it".
- `TEXT023` Give times in the reader's zone, with the system's zone beside it when it differs.

# Coding

## Naming

- `NAME001` Put the subject of the value into the name: `unit_price`, not `price`; `unpaid_orders`, not `filtered`.
- `NAME002` Leave the class out of the names of its attributes: `Order.price`, not `Order.order_price`.
- `NAME003` Say the shape: `orders` for a collection, `orders_by_day` for a mapping, `n_of_days` for a count, `is_paid` or `has_coupon` for a boolean.
- `NAME004` Say the unit when the subject leaves it open: `shipping_fee_usd`.
- `NAME005` Name the meaning, not the step that produced it: `open_orders`, not `merged`.
- `NAME006` Spell words out (`message`, not `msg`), except the field's own abbreviations (`url`, `id`).
- `NAME007` Name the element in loops and comprehensions too: `for order in orders`.
- `NAME009` Name an agent hook with an imperative verb and its object: `format_edited_files`.

### Forbidden names

- `NAME010` Avoid `data`, `rows`, `out`, `result`, `held`, and their siblings `res`, `ret`, `output`, `tmp`, `temp`, `val`, `value`, `obj`, `item`, `info`, `df`, `x`. Name the contents instead.

# Shell commands

- `SHELL001` Write a project's file only with Edit or Write: the checks read the text of those two tools.
- `SHELL002` Give the text of a commit, a tag, a pull request, an issue or a release inline in its command, from the project folder: the checks read only this form.
