# kulmine

- Place a behavior by "Placement" in [hooks/instructions/rules.md](hooks/instructions/rules.md): a rule a hook checks in `hooks/<hook>/rules.md`, a guide for every session in `rules/`, a rule for this checkout alone here.
- Edit the git checkout (where `~/.claude/skills/kulmine` points), each branch in a worktree: every session on the computer runs the checkout files, and an update overwrites the installed copy.
- Build a skill with `anthropic-skills:skill-creator`, a mod with `plugin-authoring`, a setting, permission or project hook with `update-config`, and have `claude-code-guide` check every field in `hooks/hooks.json`.
- During a skill-creator eval of a kulmine skill, set `"kulmine@kulmine": false` (or the key `/plugin` shows) in `enabledPlugins` of `.claude/settings.local.json`, since the installed copy competes with the tested one, and restore it afterwards.
- Add a subagent only if it differs from the main agent in information, tools, memory or judge: each use costs a whole run.
- Give kulmine only skills for any kind of work; the skill for one kind goes in the user's knowledge base (`kulmine:self-improvement`).
- Follow `DESIGN.md` when you change the interface in `app/`.

## Pre-commit checks

- Run `claude plugin validate .`: it may report only the missing `version` (without it, every commit on main reaches auto-update), the root `CLAUDE.md` and the missing icon.
- Keep each description within 1,024 characters, without `<` or `>`.
- End the commit message with the error type it fixes, a `##` heading of [rules/common-errors.md](rules/common-errors.md) or `other`, like `(Verbosity)`.
