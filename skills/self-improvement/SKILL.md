---
name: self-improvement
description: Explains ideas to the user from their knowledge base (KB), teaches the agent a skill while the user gets its result, and keeps the project's texts and the agent's instructions right. Load it before you answer a question on a definition, a reason, a comparison of methods, the name of an idea, or a field's tools, guides, examples, communities or people, even when you know the answer, and when the user misuses a term; before the first question of a task with several phases, such as a website, and to resume it; when the user asks to learn or master something together; when a session settles a decision they will need again or a better way to do a task; when they mention comments they left, want them answered, or want you to learn from their edits or examples; to review, approve or see the status of docs, decisions or harness files; to audit or tidy CLAUDE.md, AGENTS.md, skills or rules; to tidy their KB; and, only when the user or a scheduled task asks, for the project's maintenance (docs, issues, branches).
allowed-tools: Bash(kulmine review *)
---

# Self-improvement

Each session leaves the user and you better than before: the user's new knowledge stays in their notes in their own words, your skills in your branch of the knowledge base (KB), and the fix of each mistake in the instruction behind it.

## Knowledge in `kb/`

Hooks list the skill notes of the KB, the skills you keep there, when a session starts and the notes each message calls for; in a subagent, find them with `kulmine kb search` and the subject's words.

- **Notes**: when your way to carry out a task changes or the user would learn from a note: [notes.md](kb/notes.md).
- **Page**: explain a topic on a `self-improvement` page: [page.md](kb/page.md).
- **Resources**: when the work or a page enters a field that lacks a `0-resources` note, when a resource proves useful or dead, and when the user asks for a field's tools, guides, examples, communities or people: [resources.md](kb/resources.md).
- **KB upkeep**: when the user asks to lint, review or restructure their KB, or to turn their notes into skill notes: [upkeep.md](kb/upkeep.md).
- **Glossary**: put the project's own terms in `GLOSSARY.md` with `kulmine:domain-modeling`.

## Skill notes in `skill-notes/`

- **Run**: when a task has several phases, such as creating a website, at its start and each time a session resumes it: [run.md](skill-notes/run.md).
- **Learning phase**: when the user asks to learn a skill together, until its result convinces them: [learning.md](skill-notes/learning.md).
- **Examples**: when the user has a bad and a good version of the same work for you to learn from: [examples.md](skill-notes/examples.md).

## Mistakes and reviews in `review/`

Name each mistake by its error type, a heading of kulmine's common AI errors (`rules/common-errors.md`, loaded in every session): the type leads to its other cases and to its earlier fixes.

- **Corrections**: when the user left comments on your work, or edited it and wants you to learn from the edits: [corrections.md](review/corrections.md).
- **Context review**: when the user asks to review, approve or see the status of docs, decisions or harness files: [context.md](review/context.md).
- **Harness review**: when the user asks to review, audit or tidy the project's agent instructions: [harness.md](review/harness.md).

## Maintenance in `maintenance/`

- **Maintenance**: when the user or a scheduled task asks for the project's maintenance, or the user wants it to run by itself: [maintenance.md](maintenance/maintenance.md). It deletes branches and edits many files, so only the user or a scheduled task starts it.
