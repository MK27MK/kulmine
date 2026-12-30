# kulmine

kulmine is a plugin for Claude Code: hooks, rules, skills and a local web app. Every session on this computer runs the files of the git checkout (where `~/.claude/skills/kulmine` points), so edit that checkout, each branch in a worktree. Leave alone the copy `/plugin` installed, which an update overwrites.

## Harness files

Write each harness file by [rules/harness-files.md](rules/harness-files.md). A rule for every project goes in `rules/`, one for this checkout alone here, since git leaves its `.claude/` folder out.

Add to kulmine only skills that serve every kind of work. Add a subagent only if it has other information, tools or memory than the main agent, or judges its work, because each use costs a whole run.

## Tools for each change

| Change | Tool |
|---|---|
| Skill | `anthropic-skills:skill-creator` |
| Mod, a change to the interface of Claude Code | `plugin-authoring` |
| Setting, permission or project hook | `update-config` |
| Field in `hooks/hooks.json` | `claude-code-guide`, which checks it against the documentation |
| Interface in `app/` | [DESIGN.md](DESIGN.md) |

Change a rule, a hook or a skill only by the method of [measured changes](skills/self-improvement/measured-changes.md), which tests it on the cases in [evals/](evals/README.md) before the merge. A preference of the user and a protection need no test.

## Commit checks

Run `claude plugin validate .`. It may report only the root `CLAUDE.md`, the missing icon and the missing `version`: without a version, every commit on main reaches auto-update. Keep the `description` of each skill, subagent and command within 1,024 characters, without `<` or `>`.

End the commit message with the error type it fixes, one of the [error types](skills/self-improvement/instructing-agents/corrections.md#error-types) or `other`, like `(Verbosity)`.
