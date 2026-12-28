---
name: instructing-agents
description: Reviews all of a project's harness files together (CLAUDE.md, AGENTS.md, skills, subagents, rules, hooks' rules.md) against kulmine's rules for instructing agents, and fixes the faults only a view of several files shows (a rule written twice, a rule in the wrong file or mechanism, a fix worded for one case). Use it when the user asks to review, audit, clean up or tidy the project's agent instructions, CLAUDE.md, skills or rules.
---

# Instructing agents

kulmine hands the agent its rules for harness files on the session's first edit of one, and a model check reads each edit against them. That check sees one edit at a time; this review reads every harness file at once.

The rules: `hooks/instructions/rules.md` in kulmine's checkout (where `~/.claude/skills/kulmine` points). The error types they name: `rules/common-errors.md` there.

The project's harness files, without the libraries copied into `vendor/`:

!`kulmine harness`

## Rules kulmine already gives

`kulmine harness given` prints kulmine's own files with the rules this project's sessions get (its guides, the rules of its hooks, its skills), then the rules it writes from the project's configuration and the Scale section of its `PRODUCT.md`, which reaches every session. A project's copy of one of them drifts from it, and every session reads both.

- Read the guides and the hooks' rules, then the skills on the subjects of the project's rules, such as delivery, issues, git and writing.
- Compare the project's sentences with them one at a time, by the behavior each asks for.
- Delete a sentence when a session with kulmine would act the same without it.
- Keep a sentence that differs from kulmine's rule or adds a fact to it: a command, a name, a person who decides, an exception. In its project it overrides kulmine's rule.
- Cut the repeated half of a sentence that does both only when each half is a rule of its own: a word less in a project's rule changes the rule and saves nothing.
- Keep the text a skill of kulmine has the project write, such as a path rule or the verify skill.
- Keep the rules of a skill or a subagent the project ships to other people: they may work without kulmine.
- Keep in kulmine's own repository the files `given` prints: they are the source.
- Name in the report, beside each deleted rule, the file of kulmine that holds the same rule.

## CLAUDE.md

A `CLAUDE.md` holds one line, the import of the `AGENTS.md` beside it, so every agent reads the same instructions.

- Run `kulmine harness claude-md` to list each `CLAUDE.md` with more than that line.
- Run `kulmine harness claude-md --move` to move the rest of each one into its `AGENTS.md`.
- Merge the moved text into the existing sections of `AGENTS.md`.
- Correct the relative paths in a text moved out of `.claude/`.
- Point each reference to the text of `CLAUDE.md` at `AGENTS.md`: `git grep -n 'CLAUDE\.md' ':!vendor'` finds them.
- Leave `CLAUDE.local.md`, the user's private file, as it is.

## Review

- Read the rules, then every listed file.
- Look for the faults no single edit shows: one rule in two files (Repetition), the same rule in different words across files (Lack of generality), a rule in a file its cases never pass through, a rule a hook, a test or a type could enforce left as prose (placement), and an example taken from the project itself (Context overfitting).
- Check each claim of a file about the code (a path, a command, a field) against the code: a stale claim misleads every session.
- Give the faults with one cause one fix: move the rule up to the file the cases share and delete its copies.
- Commit each fix on its own on a branch named for the review, with the error type in the commit message, for the user to review and merge.
- Report the fixes in a page (`kulmine:pages`), one line per fix with its error type, and the faults you left, with the reason.
