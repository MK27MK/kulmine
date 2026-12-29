# Harness review

kulmine checks each edit of a harness file by itself, against the rules on [harness files](../../../rules/harness-files.md). This review reads the whole set (`kulmine harness` lists it) for the faults visible only across files.

Keep an instruction only if it is a preference of the user, a fact the agent can't find by itself, such as a command or a format, or a protection of data and people. Delete the others, because each one takes a choice from the agent. Look also for passages of two files that give the same instruction, for prose a hook, a test or a type could enforce, and for paths, commands and fields the code contradicts.

Report on a page (`kulmine:pages`) each fix in one line with its error type, and each fault you left with its issue and the reason.

## Rules kulmine already gives

`kulmine harness given` prints the rules project sessions get from kulmine. Delete a project rule when a session with kulmine would act the same without it. A different rule, or one with a command, a name or an exception, overrides kulmine's and stays. Keep the texts kulmine skills ask for, such as a path rule or the verify skill, and the rules of a skill or a subagent the project ships. In kulmine's own repository keep every printed rule: it is the source.

## CLAUDE.md

`kulmine harness claude-md` lists each `CLAUDE.md` with more than the import of its `AGENTS.md`, and `--move` moves the rest there. Merge the moved text into the sections of `AGENTS.md`, and correct its relative paths and the references to it.
