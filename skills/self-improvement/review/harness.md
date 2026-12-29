# Harness review

A hook checks each edit of a harness file against `hooks/instructions/rules.md` of kulmine. This review reads all of them (`kulmine harness` lists them) for the faults visible only across files.

- Look for one error type at a time, above all a rule in two files, prose a hook, a test or a type could enforce, and a procedure the model would follow anyway.
- Check each path, command and field against the code.
- Report on a page (`kulmine:pages`) each fix in one line with its error type, and each fault you left with its issue and the reason.

## Rules kulmine already gives

`kulmine harness given` prints the rules project sessions get from kulmine.

- Delete a project rule when a session with kulmine would act the same without it: a different rule, or one with a command, a name or an exception, overrides kulmine's and stays.
- Keep the texts kulmine skills ask for, such as a path rule or the verify skill, and the rules of a skill or a subagent the project ships.
- Keep every printed rule in kulmine's own repository: it is the source.

## CLAUDE.md

`kulmine harness claude-md` lists each `CLAUDE.md` with more than the import of its `AGENTS.md`, and `--move` moves the rest there. Merge the moved text into the sections of `AGENTS.md`, and correct its relative paths and the references to it.
