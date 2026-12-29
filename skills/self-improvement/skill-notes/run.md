# Run of a skill note

A run carries out a task with several phases, such as creating a website, by its skill note, or by [learning.md](learning.md) without one. A state file in the project records its decisions, so another session resumes it from there.

- Look for the run in `.kulmine/runs/`, or copy [run-state.md](run-state.md) there under the name of the result, like `bakery-website.md`, in the project language.
- Record in it the decisions already in the project files, the tracker or the user's notes, and commit it before you ask the user anything.
- Ask the user only the decisions the skill note or the state file assigns to them, in the phase that needs them, each with your recommendation, and report yours at the end of the phase.
- Correct the skill note after each phase by [notes.md](../kb/notes.md).

## State file

- Keep `skill:` and `status: open` in its frontmatter until every phase meets its finishing condition: a hook lists the open runs by them.
- Update it in the commit of the work each decision leads to.
- Name `user` as author only of a decision the user stated or accepted.
- When a decision changes, keep its ID, move the decisions that depend on it to "Decisions to review", and set their phases to `reopened`.
