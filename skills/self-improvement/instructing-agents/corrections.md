# Corrections

A correction is a comment or a change of the user on your work.

`kulmine corrections` prints the open ones: `--waiting` the comments alone, `--everywhere` those of every project, `--all` the treated ones too.

- Find the instruction whose fault or absence led to the text, with its error type, a heading of `rules/common-errors.md` in kulmine's checkout (where `~/.claude/skills/kulmine` points).
- Look among `--all` for a second case before you act on a chat message or on a change without a `reason`: alone, it may be about that text only.
- Read the earlier fixes with `git log --grep '(<error type>)'` in that checkout: a recurring error needs a hook or a test.
- Fix a defect any user would meet in that checkout, on a branch of its own, a way of working in its KB skill ([kb-skill.md](../learning/kb-skill.md)), any other in the project harness files.
- Describe the defect by its class: the note or message behind it may be private.
- Leave the text the user changed as they left it.
- Mark every change and chat message you read as treated: `kulmine corrections done <id> …`.

## Answer to a comment

Answer in one or two sentences, with the change or the reason for none: `kulmine corrections answer <id> "<answer>"`. Correct the text of the comment too, with these exceptions, most by `place`:

- **Question:** answer it, and leave the text.
- **Finished page:** leave it, a record of its session.
- **`session <id>`:** the `quote` finds the reply in `~/.claude/projects/*/<id>.jsonl`.
- **Note of the knowledge base (KB)**, or page with `@kb/`: correct its version in your branch of the KB.
- **`app/<screen>.html`:** correct kulmine itself.

## Daily task

When the user asks for a daily answer to their comments, create a task with `create_scheduled_task` from a session in kulmine's checkout, with the prompt `/kulmine:self-improvement Answer the comments I left in every project.`, and ask the user to set its permission mode to **Auto**. Its runs may only answer the comments, correct their texts and commit each fix on a branch of its own.
