# Agent's notes in the KB

The agent writes them for itself in its own branch of the user's knowledge base (KB).

## Skill notes

A skill note teaches an agent one kind of task: a folder in `skills/`, at the top of the KB, with a `SKILL.md` in the [Agent Skills format](https://agentskills.io/specification). Its reader starts the next such task for another client, and knows the field's common practice.

- `KB001` Name the folder in lowercase letters, digits and hyphens, with the words of a request for the task: `skills/create-website/SKILL.md`.
- `KB002` Repeat the folder's name in `name`.
- `KB003` Write in `description` one sentence of at most 30 words that opens with "Use when" and names the tasks: `Use when creating or redoing a website.`
- `KB004` Leave the content of the note out of the description.
- `KB005` Put any other field under `metadata`, as a string.
- `KB006` Generalize each criterion from its original task: leave out the client, the material, the votes and the defects, and keep a number only as a threshold for every task.
- `KB009` Link the KB notes the task needs, and only notes that exist.
- `KB010` Keep a skill note without phases within 400 words.

### Phases

The skill note of a task with several phases has a numbered heading for each phase, like `## 2. Structure`.

- `KB011` Open each phase with six bullets, each with a bold label in the KB language: questions, output, finishing condition, user decisions, links to the smaller skill notes it reuses, and the earlier phases it can reopen, each with the finding that reopens the phase.
- `KB012` Give every phase the same six labels, in the same order, with "none" in an empty one.
- `KB017` Keep each phase within 150 words, and the text outside the phases within 200.

## Resources

- `KB018` Describe the use of each resource in at most 12 words.

# User's branch of the KB

- `KB019` Leave the files and the git history of the user's branch to the user.

# Terms of a self-improvement page

- `KB020` List the page's technical terms in its `kulmine-terms` block.
- `KB021` Load `/terms.js` at the end of the page's body.
- `KB022` Write the math of a proposed note in Obsidian's notation: `$…$` in a sentence, `$$…$$` on lines of its own.
