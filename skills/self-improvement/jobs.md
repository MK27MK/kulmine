# Jobs

A job is work with several phases, such as creating a website. A meta-task is the procedure for carrying out a task, and the one for a job is a map: a note in `meta-task/`, at the top of the knowledge base (KB), with the phases of the job, the questions and the output of each, and links to the smaller meta-tasks the phase reuses. Each time you carry out the job, one state file in the project records its decisions, so another session or agent resumes it from there.

## Before the first question

- Find the job's map in the list of procedures at the start of the session, or with `kulmine kb search --agents` and the job's name.
- Read the whole map.
- Learn a job without a map by [learning.md](learning.md).
- Give it a state file all the same.
- Look for the job's state file in the project's `.kulmine/jobs/`.
- When it is missing, copy [job-state.md](job-state.md) to `.kulmine/jobs/` under the name of the result, like `bakery-website.md`.
- Write it in the project's language, headings included.
- Keep `job:` and `status: open` in its frontmatter: a hook lists the open jobs by them at each session start.
- Record each decision already in the project's files, its tracker or the user's notes, with its author and its source as the reason.
- Record an idea still to compare with others as an open decision.
- List the open decisions of the first phase to work on.
- Commit the state file before you ask the user anything.

## During the job

- Read the state file and the map at the start of each session.
- Take the next step from them.
- Read a smaller meta-task when you enter a phase that links it.
- Ask the user only the decisions the map or the state file assigns to them, in the phase that needs them, each with your recommendation.
- Put two or more questions through `kulmine:interviewing`.
- Assign a decision the map leaves out to the user only when another answer would change the result they get.
- Take every other decision yourself.
- Report the decisions you took at the end of the phase, one line each.
- Treat a decision under "Decisions taken" as settled.
- Work ahead on the parts an open decision leaves untouched.
- Go back to an earlier phase when a later one shows a fault in its output.

## The state file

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

## The map after each phase

- Compare your work with the map: a missing question, a step in the wrong phase, a decision assigned to the wrong person.
- Look for a pattern shared with other jobs at each level: the strategy (the goal and its audience), the structure (the order and the weight of the parts), the craft (the execution).
- Put a pattern two jobs share in a smaller meta-task, linked from both maps.
- Update the map by the rules of [notes.md](notes.md).
