# kulmine

## Rules

- Put a behavior at the highest level whose mechanism can decide when it kicks in: type, test, lint, hook (its rules in `hooks/<hook>/rules.md`, met by the agent as the hook's feedback; the chat and commit rules also reach the main session at its start, since the agent writes every reply and commit against them), path rule (`.claude/rules/` with `paths:`), skill, kulmine guide (`rules/`, injected into every session and subagent), `CLAUDE.md`, memory. Code decides what it can compute; a model decides the meaning of a sentence.
- Keep in `rules/` only what no hook can check: a rule a hook checks lives in that hook's `rules.md`.
- Build a skill with `anthropic-skills:skill-creator`, a hook in `hooks/hooks.json` with every field checked by `claude-code-guide`, a mod with `plugin-authoring`, and a setting, permission or project hook with `update-config`.
- Edit the git checkout (where `~/.claude/skills/kulmine` points, or the clone the user names), never the installed copy: it is a cache the next update overwrites.
- Read `DESIGN.md`, the rules of the web app's interface, before you change the HTML, the CSS or the scripts in `app/`, and follow it.
- Keep each branch of that checkout in a worktree: every session on the computer runs the checkout's files.
- A subagent only if it differs from the main agent in information, tools, memory or judge, because it costs a whole run on every use.
- Give kulmine only the skills that serve any kind of work: the skill for one kind of work goes in the user's KB, as a skill note (`kulmine:self-improvement`).
- During a skill-creator eval on a kulmine skill, disable kulmine for that run in `enabledPlugins` of `.claude/settings.local.json` (`"kulmine@kulmine": false`, or the key `/plugin` shows) and restore it afterwards: the installed copy competes with the one under test.
- Keep secrets and private customer data out of what gets committed or loaded into later sessions.

## Before committing

`claude plugin validate .` with no errors or warnings, except the missing `version` (omitted on purpose, so every commit on main reaches auto-update), the root `CLAUDE.md` (it instructs the sessions of this checkout) and the missing icon; every description at most 1,024 characters, with no `<` or `>`. The commit message names the error type it fixes, a `##` heading of [rules/common-errors.md](rules/common-errors.md) or `other`, like `(Verbosity)`, so `git log --grep` lists the fixes for an error type.
