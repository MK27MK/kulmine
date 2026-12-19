# kulmine

## Rules

- Put a behavior at the highest level whose mechanism can decide when it kicks in: type, test, lint, hook (its rules in `hooks/<hook>/rules.md`, met by the agent as the hook's feedback; the chat rules also reach the main session at its start, since the agent writes every reply against them), path rule (`.claude/rules/` with `paths:`), skill, kulmine guide (`rules/`, injected into every session and subagent), `CLAUDE.md`, memory. Code decides what it can compute; a model decides the meaning of a sentence.
- Keep in `rules/` only what no hook can check: a rule a hook checks lives in that hook's `rules.md`.
- Build a skill with `anthropic-skills:skill-creator`, a hook in `hooks/hooks.json` with every field checked by `claude-code-guide`, a mod with `plugin-authoring`, and a setting, permission or project hook with `update-config`.
- Edit the git checkout (where `~/.claude/skills/kulmine` points, or the clone the user names), never the installed copy: it is a cache the next update overwrites.
- A subagent only if it differs from the main agent in information, tools, memory or judge, because it costs a whole run on every use.
- A domain skill goes in the project where that work happens (`.claude/skills/`), filled with what the domain's primary sources show the model gets wrong (`kulmine:researching`).
- Write a rule for the class of an observed error and not for the single case, with the reason in a few words and examples from a generic domain, never from the project.
- Name things in skills, styles and components with plain descriptive words ("the settings page", not "the cockpit"): the agent copies a coined label into every page it writes, where the reader has no definition for it.
- A skill is short: only what the model and the built-ins don't do on their own, in the present state, with no history or test results.
- During a skill-creator eval on a kulmine skill, disable kulmine for that run in `enabledPlugins` of `.claude/settings.local.json` (`"kulmine@kulmine": false`, or the key `/plugin` shows) and restore it afterwards: the installed copy competes with the one under test.
- Keep secrets and private customer data out of what gets committed or loaded into later sessions.

## Before committing

`claude plugin validate .` with no errors or warnings, except the missing `version` (omitted on purpose, so every commit on main reaches auto-update) and the missing icon; every description at most 1,024 characters, with no `<` or `>`. The commit message names the error type it fixes, a `###` heading of [docs/common-ai-errors.md](docs/common-ai-errors.md) or `other`, like `(Verbosity)`, so `git log --grep` lists the fixes for an error type.
