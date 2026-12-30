# Harness review

This review reads the whole set of harness files (`kulmine harness` lists it), against the rules on [harness files](../../../rules/harness-files.md), for the faults visible only across files.

Keep an instruction only if it is a preference of the user, a fact the agent can't find by itself, such as a command or a format, a protection of data and people, or a way of working that won a test ([measured-changes.md](../measured-changes.md)). Delete the others, because each one takes a choice from the agent. Look also for passages of two files that give the same instruction, for prose a hook, a test or a type could enforce, and for paths, commands and fields the code contradicts.

Report on a page (`kulmine:pages`) each fix in one line with its error type, and each fault you left with its issue and the reason.

## Rules kulmine already gives

`kulmine harness given` prints the rules project sessions get from kulmine. Delete a project rule when a session with kulmine would act the same without it. A different rule, or one with a command, a name or an exception, overrides kulmine's and stays. Keep the texts kulmine skills ask for, such as a path rule or the verify skill, and the rules of a skill or a subagent the project ships. In kulmine's own repository the printed rules are the source, and the log of the tests (`evals/log.md`) says which ones won.

## CLAUDE.md

`kulmine harness claude-md` lists each `CLAUDE.md` with more than the import of its `AGENTS.md`, and `--move` moves the rest there. Merge the moved text into the sections of `AGENTS.md`, and correct its relative paths and the references to it.
