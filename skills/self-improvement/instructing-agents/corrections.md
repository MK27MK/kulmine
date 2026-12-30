# Corrections

A correction is a comment or a change of the user on your work. `kulmine corrections` prints the open ones: `--waiting` the comments alone, `--everywhere` those of every project, `--all` the treated ones too.

## Cause

Find the instruction whose fault or absence led to the text, with its [error type](#error-types). A chat message, or a change without a `reason`, may be about that text only. Look for the pattern across the corrections, the treated ones included, and in the earlier fixes in `git log --grep '(<error type>)'` of kulmine's checkout (where `~/.claude/skills/kulmine` points): an error that comes back after a rule against it shows that the rule doesn't work.

## Fix

Write a preference as the user stated it. Any other fix is a hypothesis: it changes the instructions only after it wins on a case built from the correction, by [measured-changes.md](../measured-changes.md), and it may also be the deletion of an instruction. Correct the text the user commented on at once, since that needs no test.

Fix in kulmine's checkout, on a branch of its own, a defect any user of kulmine would meet. Fix a way of working in the skill for it in the user's knowledge base (KB), by [kb-skill.md](../learning/kb-skill.md), and any other defect in the project's harness files. Describe the defect by its class, since the note or message behind it may be private. Leave the text the user changed as they left it.

Mark every change and chat message you read as treated: `kulmine corrections done <id> …`.

## Answer to a comment

Answer in one or two sentences, with the change or the reason for none: `kulmine corrections answer <id> "<answer>"`. Correct the text too, except in these cases:

| Comment | Action |
|---|---|
| Question | Answer it, and leave the text. |
| On a finished page | Leave the page, a record of its session. |
| `place` is `session <id>` | Find the reply by its `quote` in `~/.claude/projects/*/<id>.jsonl`. |
| On a note of the KB, or a page with `@kb/` | Correct its version in your branch of the KB. |
| `place` is `app/<screen>.html` | Correct kulmine itself. |

## Daily task

When the user asks for a daily answer to their comments, create a [scheduled task](../../config/scheduled-tasks.md). Its runs may only answer the comments, correct their texts and commit each fix on a branch of its own.

## Error types

The commit messages of kulmine name these types, so the history shows the errors that come back.

| Type | Error |
|---|---|
| Repetition | A fact, a rule or a function written twice |
| Context overfitting | A passing remark or one example taken for the request |
| Lack of generality | A fix of one case of a wider fault |
| Ignored sources | An answer from memory, with a source at hand |
| Verbosity | More words or structure than the content needs |
| Invented jargon | A label the reader never met |
| Sycophancy | Agreement without a check |
| Too much HITL (human in the loop) | A question the agent could settle |
| Self-grading | A verdict of the author on their own work |
