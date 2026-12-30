# KB skills

A KB skill teaches you one kind of task. It is a folder in `skills/`, at the top of your branch of the user's knowledge base (KB), with a `SKILL.md` in the [Agent Skills format](https://agentskills.io/specification). Its reader is you at the start of the next such task, for another client: you know the common practice of the field, and nothing of this session.

## Frontmatter

Name the folder in English after the task, as in `skills/creating-websites/SKILL.md` or `skills/copywriting/SKILL.md`, in lowercase letters, digits and hyphens, and repeat the folder's name in `name`.

Write in `description` one English sentence of at most 30 words that opens with "Use when" and names the tasks, not the content of the skill: `Use when creating or redoing a website.`

Put any other field under `metadata`, as a string.

In `metadata`, `aliases` holds short requests for the task in the user's language and in English, since their requests find the skill by search: `aliases: "build a website, make a landing page"`. A skill the user wrote keeps their words and `author: user`.

## Content

The text below the frontmatter is yours to shape, in any length and form, with the cases, images and words that serve the next task. Correct a wrong fact at once. A change of its approach is a candidate, which replaces the skill after it wins a round ([training.md](training.md)): a skill that only looks better to its author can work worse than none.

Link the KB notes the task needs, such as its [skill notes](../kb/skill-notes.md), instead of copying them, and only notes that exist.
