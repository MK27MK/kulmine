# Agent's notes in the KB

These rules apply to the notes the agent writes for itself in its own branch of the user's knowledge base (KB): the skill notes and the `0-resources` note (the list of resources) of a field.

## Skill notes

A skill note teaches an agent to carry out one kind of task, such as creating a website. It is a skill in the [Agent Skills format](https://agentskills.io/specification), kept in the KB: a folder in `skills/`, at the top of the KB, with a `SKILL.md` in it. The skills of kulmine's plugin are other files, with rules of their own.

The reader is an agent at the start of the next task of the same kind, for another client. It knows the field's common practice, and it reads the note among many others.

- `KB001` Name the folder in small letters, digits and hyphens, with the words of a request for the task: `skills/create-website/SKILL.md`.
- `KB002` Repeat the folder's name in `name`.
- `KB003` Write in `description` one sentence of at most 30 words that opens with "Use when" and says for which tasks to read the note: `Use when creating or redoing a website.`
- `KB004` Leave the content of the note out of the description.
- `KB005` Put any other field under `metadata`, as a string: the format has no other place for it.
- `KB006` State each criterion and each step in general terms, without the client, the material, the measurements, the votes and the defects of the task the lesson came from.
- `KB007` Keep a number only as a threshold for every task: "a subject line of at most 50 characters", never "the spring newsletter went from 31 to 44 opens".
- `KB008` Link the KB's notes the task needs instead of repeating them.
- `KB009` Link only notes that exist: write a smaller skill note before the link to it.
- `KB010` Keep a skill note without phases within 400 words: cut the line changing the fewest choices.

### Phases

The skill note of a task with several phases, such as creating a website, has a numbered heading for each phase, in the usual order, like `## 2. Structure`. The number names the phase, and any phase can reopen an earlier one.

- `KB011` Open each phase with six bullets, each with a bold label in the KB's language: its questions, its output, its finishing condition, the user's decisions, links to the smaller skill notes it reuses, and the earlier phases it can reopen.
- `KB012` Give every phase the same six labels, in the same order.
- `KB013` Write "none" in an empty bullet.
- `KB014` Name each phase to reopen by its number, with the finding that reopens it.
- `KB015` Keep a detail only in the phase that uses it.
- `KB016` Move the steps two phases or two tasks share to a skill note of their own.
- `KB017` Keep each phase within 150 words, and the text outside the phases within 200.

## Resources

- `KB018` Describe the use of each resource in at most 12 words.

# User's branch of the KB

- `KB019` Leave the files and the git history of the user's branch to the user.

# Terms of a self-improvement page

- `KB020` List the page's technical terms in its `kulmine-terms` block.
- `KB021` Load `/terms.js` at the end of the page's body.
- `KB022` Write the math of a proposed note in Obsidian's notation: `$…$` in a sentence, `$$…$$` on lines of its own.
