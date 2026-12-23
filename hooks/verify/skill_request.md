Write this project's verify skill in `.claude/skills/verify/SKILL.md`: the recipe a separate agent follows after a code change to use the app as I would. Put in it:

- the way to start and stop the app without touching my data;
- every screen to open on each run, or every command of a command-line program;
- the main flows, step by step;
- a smoke script that opens every screen and fails on a console error, a failed request, a loading state longer than 30 s, an empty chart or table where data exists, or text that overflows its box;
- for a change to data, a check that compares the old and the new output on a sample;
- the rule that every bug I find after a delivery becomes one more flow.

Then follow the recipe once from start to end, and fix it until it works.
