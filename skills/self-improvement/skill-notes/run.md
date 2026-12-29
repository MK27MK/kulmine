# Run of a skill note

The skill note of a task with several phases, such as creating a website, gives the questions and the output of each phase, and links the smaller skill notes the phase reuses. A run is one time you carry out such a task: one state file in the project records its decisions, so another session or agent resumes it from there.

## Before the first question

- Find the skill note in the list at the start of the session, or with `kulmine kb search --agents` and the name of the task.
- Read the whole note.
- Learn a task without a skill note by [learning.md](learning.md).
- Give it a state file all the same.
- Look for the run's state file in the project's `.kulmine/runs/`.
- When it is missing, copy [run-state.md](run-state.md) to `.kulmine/runs/` under the name of the result, like `bakery-website.md`.
- Write it in the project's language, headings included.
- Keep `skill:` and `status: open` in its frontmatter: a hook lists the open runs by them at each session start.
- Record each decision already in the project's files, its tracker or the user's notes, with its author and its source as the reason.
- Record an idea still to compare with others as an open decision.
- List the open decisions of the first phase to work on.
- Commit the state file before you ask the user anything.

## During the run

- Read the state file and the skill note at the start of each session.
- Take the next step from them.
- Read a smaller skill note when you enter a phase that links it.
- Ask the user only the decisions the skill note or the state file assigns to them, in the phase that needs them, each with your recommendation.
- Assign a decision the skill note leaves out to the user only when another answer would change the result they get.
- Report the decisions you took at the end of the phase, one line each.
- Treat a decision under "Decisions taken" as settled.
- Work ahead on the parts an open decision leaves untouched.
- Go back to an earlier phase when a later one shows a fault in its output.

## State file

- Update it with each decision, in the commit of the work that follows from the decision.
- Name `user` as the author only of a decision the user stated or accepted, and `agent` for the others.
- List in "Depends on" the IDs of the decisions a decision rests on.
- Rewrite the row of a decision that changes, under the same ID: git keeps the earlier text.
- Move to "Decisions to review" each decision that depends on the changed decision, directly or through another, with the ID of the changed decision.
- Set the phases of those decisions to `reopened`.
- Review your own decisions yourself.
- Take a decision of the user back to them only when the change makes it wrong, with the reason.
- Move each reviewed decision back to "Decisions taken".
- Link each phase's output (a file, a page, an address) in its row.
- Keep secrets and customers' private data out of the file.
- Set `status: done` in its frontmatter once every phase meets its finishing condition.

## Skill note after each phase

- Compare your work with the skill note: a missing question, a step in the wrong phase, a decision assigned to the wrong person.
- Update the note by the rules of [notes.md](../kb/notes.md).
