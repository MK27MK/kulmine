---
name: instructing-agents
description: Reviews all of a project's harness files together (CLAUDE.md, AGENTS.md, skills, subagents, rules, hooks' rules.md) against kulmine's rules for instructing agents, fixes the faults only a view of several files shows (a rule written twice, a rule in the wrong file or mechanism, a fix worded for one case), and sets up the weekly task that runs the review. Use it when the user asks to review, audit, clean up or tidy the project's agent instructions, CLAUDE.md, skills or rules, and when a scheduled task starts it.
---

# Instructing agents

kulmine hands the agent its rules for harness files on the session's first edit of one, and a model check reads each edit against them. That check sees one edit at a time; this review reads every harness file at once.

The rules: `hooks/instructions/rules.md` in kulmine's checkout (where `~/.claude/skills/kulmine` points). The error types they name: `docs/common-ai-errors.md` there.

The project's harness files:

!`kulmine harness`

## Review

- Read the rules, then every listed file.
- Look for the faults no single edit shows: one rule in two files (Repetition), the same rule in different words across files (Lack of generality), a rule in a file its cases never pass through, a rule a hook, a test or a type could enforce left as prose (placement), and an example taken from the project itself (Context overfitting).
- Check each claim of a file about the code (a path, a command, a field) against the code: a stale claim misleads every session.
- Give the faults with one cause one fix: move the rule up to the file the cases share and delete its copies.
- Commit each fix on its own on a branch named for the review, with the error type in the commit message, for the user to review and merge.
- Report the fixes in a page (`kulmine:pages`), one line per fix with its error type, and the faults you left, with the reason.

## The weekly task

- When the user asks for the review to run on its own and `list_scheduled_tasks` shows no task running this skill, create a local scheduled task with `create_scheduled_task`.
- Schedule the task once a week.
- Set the task's prompt to `/kulmine:instructing-agents`, run in the project's folder.
