# Harness files

A harness file instructs an agent: a `CLAUDE.md` or `AGENTS.md`, a skill, a subagent, a rule, a hook's `rules.md`, an output style, a command. Each fault in it repeats in every session.

## Placement

- `HARNESS001` Put a behavior in the highest mechanism able to decide when it applies: a type, a test, a lint, a hook, a path rule, a skill, an always-loaded file.
- `HARNESS002` With a knowledge base (KB) connected, put the way to carry out a kind of work in a skill note, a skill kept in the KB (`kulmine:self-improvement`).
- `HARNESS003` Write a rule once, in the file every case of it passes through.
- `HARNESS004` Write the text meant for a `CLAUDE.md` in the `AGENTS.md` beside it: other agents read `AGENTS.md` alone.
- `HARNESS005` Give a `CLAUDE.md` only the line that imports its `AGENTS.md`.
- `HARNESS006` Keep the user's private text in `CLAUDE.local.md`.
- `HARNESS018` Leave out the user's other projects, unless this one depends on them.

## Content

- `HARNESS007` Leave out the model's default behavior and the work of its built-in tools.
- `HARNESS020` Give the goal, the facts and the limits of a task, and leave its procedure to the model: steps written for one case add nothing to that case and spoil the next.
- `HARNESS009` Point to the source of a fact (a file, a command, a doc for humans) instead of copying it: a copy drifts.
- `HARNESS017` Write only the instructions the user asked for or an observed error calls for: each extra one dilutes the others.
- `HARNESS019` Prefer omission to prohibition: write "read orders through the `shop` server" without "never through another one".

## Wording

- `HARNESS010` Write the rule for the class of the observed error, with its reason in a few words.
- `HARNESS011` Take examples from a generic domain (a shop, a blog, a todo app), never from the project the error came from: the model copies them.
- `HARNESS013` Describe the present state only: no history of the rule, no test results, no "now" or "no longer".
- `HARNESS014` Give each behavior its own bullet point, in the imperative mood.
- `HARNESS016` Skip preambles and closing summaries.
