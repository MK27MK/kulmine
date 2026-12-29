# Corrections

A correction is a comment or a change of the user on the agent's work: evidence of a defect in the agent's instructions. Fix that cause, so the user never makes the same correction twice.

`kulmine corrections` prints the open ones of the project, of the knowledge base (KB) and of the web app's screens, oldest first, one JSON line each:

- **Comment**: its `quote` and its `thread`, where the user waits for an answer.
- **Change**: its lines with `-` and `+` in `change`, and the `reason` when the user gave one.
- **Chat message**: the `user`'s words, after the `agent`'s message they reply to.

`--waiting` prints the comments alone, `--everywhere` the corrections of every project on this computer, `--all` the answered and treated ones too.

## Cause

- Read the comments with `--waiting --everywhere` when the user asks for an answer to them.
- Read the text around each correction (`place`, `section`) before you judge it.
- Skip a chat message that asks for new work or answers a question.
- Look for the instruction whose fault or absence led to the corrected text.
- Name the error type of each correction, a heading of `rules/common-errors.md` in kulmine's checkout.
- Give the corrections with the same cause one fix: those of one error type often share it.
- Fix the cause of a comment, or of a change with a `reason`, on its evidence alone.
- Look among `--all` for others with the same cause before you fix the cause of a chat message or of a change without a `reason`: alone, it may be about that text only.

## Fix

- Read the earlier fixes of the error type in kulmine's checkout with `git log --grep '(<error type>)'`: an error that came back after a rule against it needs a hook or a test.
- Correct the instruction at fault before you add a new one.
- Put the fix at the highest level able to prevent the defect: a hook, or else the harness file every case of it passes through.
- Fix a defect any user would meet in kulmine's git checkout (where `~/.claude/skills/kulmine` points), on a branch of its own by that checkout's `AGENTS.md`.
- Merge that branch, or leave the merge to the user, by the rules on manual steps.
- Fix a defect only one project would meet in that project's harness files.
- Add a heading to `rules/common-errors.md` for an error several sessions repeat and no heading covers.
- Put a better way to carry out a kind of work, such as the choice of the facts a note keeps, in the skill note for it in the KB ([notes.md](../kb/notes.md)).
- Correct the other notes with the same defect in your branch of the KB.
- Leave the text the user changed as they left it.
- Describe the defect by its class in harness files, commits and issues: other people read them, and a note or a message may be private.

## Answer to a comment

- Answer each comment in one or two sentences, with the change or the reason for none: `kulmine corrections answer <id> "<answer>"`.
- Give a question its answer alone, and leave the text as it is.
- Correct the section or the glossary term a comment is on.
- Leave a finished page of a project as it is: it records its session's work.
- Update a page still in use, such as an open interview or a plan under discussion, by `kulmine:pages`.
- Find the reply a comment on a session is about (`place` is `session <id>`) by its `quote`, the reply or a passage of it, in the transcript `~/.claude/projects/*/<id>.jsonl`.
- Correct the note a comment on the KB is about (`place` is the note's file, in the user's KB or in your copy of it) in your branch of the KB, also when the comment is on the user's version.
- Correct a page the user keeps in their KB (`place` starts with `@kb/`) in your branch of the KB, where it is the HTML note with that id.
- Read a comment on a screen of the app (`place` ends with `app/<screen>.html`) as a correction of kulmine itself, for any user.
- Look up the part of kulmine a comment on the map of the Architecture screen means in `app/architecture.json`, the source of the map's words.
- Look up a rule by the id in the comment's quote, such as `TEXT014`, in `hooks/*/rules.md`.

## Treated corrections

- Mark every change and chat message you read as treated, also the ones without a fix: `kulmine corrections done <id> …`. The next run skips them, and `--all` keeps them as evidence.

## Daily task

The comments wait on this computer, out of reach of a cloud routine.

- When the user asks to have their comments answered every day and `list_scheduled_tasks` shows no task that does it, create a local scheduled task with `create_scheduled_task`.
- Create it from a session in kulmine's checkout: the task keeps the session's folder.
- Set it for once a day.
- Set the task's prompt to `/kulmine:self-improvement Answer the comments I left in every project.`
- Ask the user to set the task's permission mode to **Auto**: a permission prompt would stop each run until they answer.
- Take in a run only these actions: answer the comments, correct the texts they are on, and commit each fix on a branch of its own in the project, in kulmine's checkout or in your branch of the KB.
