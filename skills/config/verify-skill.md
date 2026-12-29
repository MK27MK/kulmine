# Verify skill of a project

`.claude/skills/verify/SKILL.md` is the recipe the verifier follows after a code change to use the app as the user would. It holds:

- the commands that start and stop the app on test data;
- every screen, or every command of a command-line program, with the content it shows when it works;
- the main flows, each under the name of its screen;
- a smoke script that opens every screen and fails on a console error, a failed request, an endless loading state, an empty chart or table where data exists, or text that overflows its box;
- the instruction to add a flow for every bug the user finds after a delivery.

Follow the recipe end to end, and fix it until it works.
