# Agent's notes in the KB

The agent writes them for itself in its own branch of the user's knowledge base (KB).

## KB skills

A KB skill teaches an agent one kind of task: a folder in `skills/`, at the top of the KB, with a `SKILL.md` in the [Agent Skills format](https://agentskills.io/specification). Its reader starts the next such task for another client, and knows the field's common practice.

- `KB001` Name the folder in lowercase letters, digits and hyphens, with the words of a request for the task: `skills/create-website/SKILL.md`.
- `KB002` Repeat the folder's name in `name`.
- `KB003` Write in `description` one sentence of at most 30 words that opens with "Use when" and names the tasks: `Use when creating or redoing a website.`
- `KB004` Leave the content of the note out of the description.
- `KB005` Put any other field under `metadata`, as a string.
- `KB009` Link the KB notes the task needs, and only notes that exist.

## Resources

- `KB018` Describe the use of each resource in at most 12 words.

# User's branch of the KB

- `KB019` Leave the files and the git history of the user's branch to the user.

# Terms of a self-improvement page

- `KB020` List the page's technical terms in its `kulmine-terms` block.
- `KB021` Load `/terms.js` at the end of the page's body.
- `KB022` Write the math of a proposed note in Obsidian's notation: `$…$` in a sentence, `$$…$$` on lines of its own.
