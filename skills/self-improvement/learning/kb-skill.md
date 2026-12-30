# KB skills

A KB skill teaches you one kind of task. It is a folder in `skills/`, at the top of your branch of the user's knowledge base (KB), with a `SKILL.md` in the [Agent Skills format](https://agentskills.io/specification). Its reader is you at the start of the next such task, for another client: you know the common practice of the field, and nothing of this session.

## Frontmatter

Name the folder with the words of a request for the task, in the KB language, since the user's requests find it by search. Use lowercase letters, digits and hyphens, as in `skills/create-website/SKILL.md`, and repeat the folder's name in `name`. `KB001`

Write in `description` one English sentence of at most 30 words that opens with "Use when" and names the tasks, not the content of the skill: `Use when creating or redoing a website.` `KB003`

Put any other field under `metadata`, as a string. `KB005`

In `metadata`, `aliases` holds a short request for each other name of the result: `aliases: "build a website, make a landing page"`. A skill the user wrote keeps their words and `author: user`.

## Content

The text below the frontmatter is yours to shape, in any length and form, with the cases, images and words that serve the next task. Correct a wrong fact at once. A change of its approach is a candidate, which replaces the skill after it wins a round ([training.md](training.md)): a skill that only looks better to its author can work worse than none.

Link the KB notes the task needs, such as its [skill notes](../kb/skill-notes.md), instead of copying them, and only notes that exist. `KB009`
