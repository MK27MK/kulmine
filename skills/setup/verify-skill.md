# The verify skill of a project

`.claude/skills/verify/SKILL.md` is the recipe the verifier follows after a code change to use the app as the user would.

- Give the commands that start and stop the app without touching the user's data.
- List every screen, or every command of a command-line program, with the content it shows when it works.
- Write the main flows step by step, each under the name of its screen, so the verifier finds the ones a change touches.
- Add a smoke script that opens every screen and fails on each of these faults: a console error, a failed request, a loading state longer than 30 s, an empty chart or table where data exists, text that overflows its box.
- Compare the old and the new output on a sample, for a change to data.
- Tell the agent to add a flow for every bug the user finds after a delivery.
- Follow the recipe once from start to end, and fix it until it works.
