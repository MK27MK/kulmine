# Rules live in one file per subject

Answers KMN-173, the user's request to make kulmine's harness files (the files that instruct an agent) short, free of repetitions and easy to read.

## Decision

- Each subject has one file in `rules/`: judgment, solutions, the user's knowledge base, Git, manual steps, replies, writing, names in code, harness files.
- A rule for one kind of work, such as a page or a scheduled task, is in the skill for that work.
- Each file reads like a text for a colleague: paragraphs with the reason of a rule beside it, a list only for parallel items, a table only for attributes.
- A passage a hook enforces ends with its id, such as `PUSH001`. The folders in `hooks/` hold only code.

## Options

| | One `rules.md` for each hook, one bullet for each rule | One file for each subject |
|---|---|---|
| A new instruction has one obvious place | No: by its check and by its subject | Yes |
| The reason stays beside the rule | No | Yes |
| Feedback of a hook names the broken rule | Yes | Yes |
| A person reads a subject whole | No: across several files | Yes |

The plan also weighed a linter for the texts, a format with a field for each part of a rule, and files a script generates from others. Each adds a tool to maintain, and the move to one file per subject solves the problem alone.

## Reasons

- With a list of bullets, an agent that receives a correction adds a bullet. With paragraphs, it rewrites the paragraph on that subject. In a trial with twelve corrections, agents added nine bullets to the earlier files and none to the new ones.
- The earlier files split a subject by its check: the rules on writing, on replies and on harness files each repeated a part of the others.

## Consequences

- `hooks/hook_rules.py` finds a rule by its id in `rules/`, `skills/` and `agents/`.
- Several ids became one where their rules said the same. The number of a joined id stays unused.
- kulmine counts `hooks/<hook>/rules.md` as a plain document in every project: a project keeps its rules in `.claude/rules/` or in a skill.
