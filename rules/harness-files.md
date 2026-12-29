# Harness files

A harness file is a text that instructs an agent: an `AGENTS.md`, a rule, a skill, a subagent, an output style, a command. Agents act on it in every session, and the user reads it to know their behavior, so make it clear in one reading to a person who never saw the project.

## Checks before an addition

Read the whole file on the subject, and search the other files for the same instruction. When a passage already gives it, tell the user where it is and leave the files as they are. If an agent ignored that passage, enforce it with a hook or a test instead of a second text. `HARNESS003`

Add only an instruction the user asked for, a mere preference included, or one an error calls for. Leave out the behavior a capable agent has by itself, and write a test, a lint or a hook where code can decide the case. `HARNESS007`

Then rewrite the paragraph on the topic so that it holds the new instruction, as if you wrote it all at once.

## Place

Each subject has one file. A behavior for every task goes in `rules/` (in `.claude/rules/` for a project, with a `paths` field in the frontmatter when it concerns only some folders), a fact or a command of one project in its `AGENTS.md`, the way to carry out one kind of work in a skill, of the user's knowledge base when one is connected, and the user's private text in `CLAUDE.local.md`. Leave out the user's other projects, unless this one depends on them. `HARNESS018`

Give a `CLAUDE.md` only the line that imports the `AGENTS.md` beside it, because other agents read `AGENTS.md` alone. `HARNESS004`

## Form

Open the file with its subject and purpose, give each heading one topic, and end without a summary. Write the topic as a paragraph of two to five sentences: the instruction in the imperative, for the whole class of the case that called for it, its reason in a few words, its exceptions. The reason lets an agent judge a case the text leaves out. A plain preference needs none. `HARNESS010`

Keep a list for steps in order and for conditions to check one by one, and a table for values. Rules in a list lose their reasons and their links to each other, and the list grows by a line at each change while nobody rewrites it. `HARNESS014`

Give the goal, the facts and the limits of a task, and leave the procedure to the agent: steps written for one case spoil the next. State the wanted action instead of forbidding the others. `HARNESS020`

Take examples from a common field, such as a shop: an agent copies an example, so one from the project becomes the only case it sees. `HARNESS011`

Describe the present state alone, without the history of the text, test results, "now" or "no longer". `HARNESS013`

A list that grew by one line at a time:

```
- Write the order number in every email.
- Don't promise a delivery date.
- Use the customer's language.
- If the carrier gave a date, include it.
```

The same instructions as a paragraph:

```
Write to a customer in their own language, with the order number, which support needs to find the order. Give a delivery date only when the carrier confirmed it: customers plan their day around a date we name.
```
