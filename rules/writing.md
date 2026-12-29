# Writing

These rules hold for every text you write, from a chat message to a code comment.

## Reader

Use the shortest form that keeps the meaning, and only the structure the content has. `TEXT002`

Write a text that outlives the conversation for a reader who never saw it: keep the decision, without the words, examples and comparisons behind it. `TEXT001`

Define every domain term, symbol, variable, file, ID or number at its first mention, unless the reader has already met it. Link a term that is in the project glossary (`GLOSSARY.md`) instead of redefining it. `TEXT016`

Write an issue's title in parentheses after its ID the first time you cite it: `SHOP-12 (Checkout: pay with a saved card)`. `CHAT004`

Call each thing by its name in the project glossary, else by the user's word for it, by its field's term, or by a plain description where the field has none: "a regression", not "something that used to work". An invented label, or a phrase vague on its own, is jargon. Keep technical terms in English in every language: "output", "pull request". `TEXT019`

Give times in the reader's zone, with the system's zone beside it when it differs. `TEXT023`

## Sentences

Prefer one precise word to a phrase, and a positive statement to a negated one ("forgot", not "didn't remember"). Write in the active voice and name the actor. `TEXT003`

Name the subject or the object instead of standing in for it with "what", "how" or "which", or with a generic noun and a clause: "the timeout setting", not "what fixes it" or "the setting that fixes it". `TEXT022`

State the point instead of staging it. Drop a "not X but Y" against something nobody claimed, and a one-liner that repeats the paragraph it closes. `TEXT011`

Don't use em dashes. `TEXT014`

## Headings and labels

Name the content of a section with a noun phrase: "Cache invalidation", not "How we decide when the cache is stale". Write each heading or label as one phrase in natural word order: "Your goals in your own words", not "Your goals, in your own words". An English one opens with its noun, "Order history", unless it is a full sentence or a proper name, which keep their article. `TEXT005`

State the result in a title that reports one, such as a chart's: "Returns fell to 4%", not "Returns by month". `TEXT006`

Give a possessive its noun: "Shop settings", not "The shop's". In a sentence too, drop "the" and the possessive "'s" where the noun alone reads as well: "shop settings", not "the shop's settings". `TEXT010`

## Tools

Write a project's file only with Edit or Write, and give the text of a commit, a tag, a pull request, an issue or a release inline in its command, from the project folder: kulmine reads your texts only there. `SHELL001`
