# Harness files

A harness file instructs an agent: a `CLAUDE.md` or `AGENTS.md`, a skill, a subagent, a rule, a hook's `rules.md`, an output style, a command. A model reads it on every run, so each fault in it repeats in every session. Each rule names the error type it prevents, from kulmine's guide on common AI errors (`rules/common-errors.md`).

## Placement

- `HARNESS001` Put a behavior in the highest mechanism able to decide when it applies: a type, a test, a lint, a hook, a path rule, a skill, an always-loaded file. Code decides computable facts; a model decides the meaning of a sentence. (Lack of generality)
- `HARNESS002` With a knowledge base (KB) connected, put the way to carry out a kind of work (its choices and their criteria) in a skill note, a skill kept in the KB (`kulmine:self-improvement`), never in a skill of a project or a plugin: that would be a second copy. (Repetition)
- `HARNESS003` Write a rule once, at the level covering every case of it: when two files would carry the same rule in different words, move it up to the file both pass through. (Lack of generality, Repetition)
- `HARNESS004` Write the text meant for a `CLAUDE.md` in the `AGENTS.md` beside it: other agents read `AGENTS.md` alone. (Lack of generality)
- `HARNESS005` Give a `CLAUDE.md` only the line that imports its `AGENTS.md`. (Repetition)
- `HARNESS006` Keep the user's private text in `CLAUDE.local.md`. (Lack of generality)
- `HARNESS007` Leave out the model's default behavior and the work of its built-in tools: an instruction earns its place by changing the model's behavior. (Repetition)
- `HARNESS008` Leave out of harness files the content of the files written for humans (README, CONTRIBUTING, docs). (Repetition)
- `HARNESS009` Point to the source of a fact (a file, a command, a doc) instead of copying it: a copy drifts from its source. (Ignored sources, Repetition)
- `HARNESS017` Write only the instructions the user asked for or an observed error calls for (YAGNI, "you aren't gonna need it"): each extra one dilutes the request and ties the agent's hands. (Verbosity)
- `HARNESS018` Leave out the user's other projects, unless this one depends on them. (Context overfitting)

## Wording

- `HARNESS010` Write the rule for the class of the observed error, not for its one case, with its reason in a few words. (Lack of generality)
- `HARNESS011` Take examples from a generic domain (a shop, a blog, a todo app), never from the project the error came from: the model copies a project example as the only case. (Context overfitting)
- `HARNESS012` Name things with plain descriptive words ("the settings page", not "the cockpit"): the agent copies a coined label into every text it writes for a reader with no definition for it. (Invented jargon)
- `HARNESS013` Describe the present state only: no history of the rule, no test results, no "now" or "no longer". (Verbosity)
- `HARNESS014` Write each instruction as its own bullet point, in the imperative mood. (Verbosity)
- `HARNESS015` Keep each instruction atomic: one behavior per bullet. (Verbosity)
- `HARNESS016` Skip preambles and closing summaries. (Verbosity)
- `HARNESS019` Prefer omission to prohibition: write "read orders through the `shop` server" without "never through another one", and take coupons out of a skill by deleting its lines on coupons, without adding "don't offer coupons". (Verbosity)
