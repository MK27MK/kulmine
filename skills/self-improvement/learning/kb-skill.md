# KB skills

A KB skill teaches you one kind of task. It is a folder in `skills/`, at the top of your branch of the user's knowledge base (KB), with a `SKILL.md` in the [Agent Skills format](https://agentskills.io/specification). Its reader is you at the start of the next such task, for another client: you know the common practice of the field, and nothing of this session.

## Frontmatter

Name the folder with the words of a request for the task, in the KB language, since the user's requests find it by search. Use lowercase letters, digits and hyphens, as in `skills/create-website/SKILL.md`, and repeat the folder's name in `name`. `KB001`

Write in `description` one English sentence of at most 30 words that opens with "Use when" and names the tasks, not the content of the skill: `Use when creating or redoing a website.` `KB003`

Put any other field under `metadata`, as a string. `KB005`

In `metadata`, `aliases` holds a short request for each other name of the result: `aliases: "build a website, make a landing page"`. A skill the user wrote keeps their words and `author: user`.

## Content

Give each choice of the task its deciding criterion, with its limits and a link to the primary source or the finished work behind it. When a result contradicts the skill, rewrite it.

Generalize each criterion from its original task. Leave out the client, the material, and the votes and defects of its versions, and keep a number only as a threshold for every task. Stray facts, mere preferences of the user ("prefers blue") and the steps of the learning phase stay out too. `KB006`

Link the KB notes the task needs, such as its [skill notes](../kb/skill-notes.md), instead of copying them, and only notes that exist. `KB009`

Keep a skill without phases within 400 words. `KB010`

## Phases

In the skill of a task with several phases, keep each phase within 150 words, and the text outside the phases within 200. `KB017`

Give each phase a numbered heading, like `## 2. Structure`, and open it with six bullets, each with a bold label in the KB language: questions, output, finishing condition, user decisions, links to the smaller KB skills it reuses, and earlier phases it can reopen, each with the finding that reopens it. Keep the order and the labels in every phase, with "none" in an empty bullet. `KB011`
