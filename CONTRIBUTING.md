# Working on kulmine

## Loading the plugin from a clone

In the root of the clone:

```bash
ln -s "$PWD" ~/.claude/skills/kulmine
```

A change reaches the next session, or the current one after `/reload-plugins`. Keep either this link or the marketplace install, not both: the marketplace takes precedence over the checkout.

For the `kulmine` command in the terminal, link the clone's `bin/kulmine` into your `PATH`.

## Working on kulmine in a cloud session

A cloud session on this repository starts without kulmine, your tracker and your knowledge base (KB): `.claude/`, `.mcp.json` and `.kulmine/config.json` stay out of git. A committed `.mcp.json` would also give its server to everyone who installs the plugin, since the root of the repository is the root of the plugin. Ask Claude, in a session on your computer, to set up the cloud sessions of this repository: the `config` skill leads you through it.

The environment's setup script, which `kulmine cloud brief` writes from your configuration, links kulmine to the session's own clone, so the session runs the branch it works on. It puts `.kulmine/config.json` and `.mcp.json` in the folder above the clone, where Claude Code and kulmine look for them after the clone itself.

## Hooks

Verification has three kinds of check: code, a model and the `kulmine:verifier` subagent. The model checks (`hooks/judge/judges.py`) read their rules from `rules/` and from two skills each time they run. Two more questions go to a model: whether a change needs the verifier, in `hooks/verify/require_verification.py`, and whether the user asked for an opinion or an explanation, in `hooks/chat/check_final_message.py`. No model check is a prompt hook, since a prompt hook keeps no state and can block every rewrite anew: `hooks/stop/end_turn.py`, `hooks/judge/judge_text.py` and `hooks/kb/check_agent_notes.py` call them with `claude -p`, recheck only the first findings and cap the blocks per turn.

The rules are in `rules/`, in the skill for one kind of work and in `agents/`, and [rules/harness-files.md](rules/harness-files.md) is the guide to their form and place. A passage a check reads, a paragraph or a table row, ends with its id, like the code of a lint rule: "Don't use em dashes. `TEXT014`". Hooks and model checks name the broken rule by its id in their feedback, and the app lists the rules with an id, under Rules on the Architecture screen. Write a new rule in its file first, also when only code checks it:

- Give a passage that no check read before the next number of its group.
- Keep the id when you reword or move the rule, and leave the number of a deleted rule unused: old feedback and logs cite it.
- Cite the id in the message of the script that checks the rule. From the citation the app knows that code checks it.
- Add the id to `left_out` in `hooks/judge/judges.py` when a model check reads that file but leaves the rule to the code.

`hooks/hook_rules.py` reads the ids, and `hooks/test_hook_rules.py` finds a misplaced or repeated id and a hook that blocks without naming a rule.

Every command hook starts through `hooks/run_hook.py`, so a script renamed while a session holds the old `hooks.json` lets that session go on instead of blocking it. Never block the end of a turn from a hook of its own: add the check to `hooks/stop/end_turn.py`, which caps the attempts per turn.

Claude Code shows the agent only the beginning of a hook's text past 10,000 characters. Share a longer one between several hooks, as `hooks/guides/inject_guides.py` does, or cut it. `hooks/guides/test_guides.py` measures every text of `SessionStart` and `SubagentStart`.

Take the files a session changed from `written_by_session` in `hooks/transcript.py` (the module that reads the session's transcripts), as the verifier and the commit check (`hooks/git/require_commit.py`) do. `hooks/git/note_commits.py` runs after every shell command, so it starts git only when a reflog changed while the command ran: `hooks/repository.py` finds the checkouts and their reflogs without git.

`hooks/git/check_push.py` is a git hook, not a Claude Code hook: git runs it before each push, through the lines `hooks/git/install_push_check.py` writes into the repository's `pre-push` hook at `SessionStart`. It checks kulmine's own pushes too, so put the invented addresses and secrets of a test together at run time (`"@".join(...)`), or use `example.com`.

Each part of kulmine a project can turn off is an entry of `SETTINGS` in `hooks/settings.py`, which the Settings screen lists. Name there the hook scripts and the guides (`rules/`) that serve only that part. While it is off, `run_hook.py` skips the scripts and the hook that injects the guides, `hooks/guides/inject_guides.py`, leaves them out.

## Map of kulmine

The app's Architecture screen draws `app/architecture.json`: the layers, the parts of each, and one line on the job of each file that acts on the agent: a hook, a guide, a skill, a subagent or a mod. A new one needs an entry there, and so does a new section with an id, in the `rules` of its hook: `app/test_architecture.py` names the ones still missing. Leave out the moments and tools of a hook, the files of a skill and the state of a setting: `app/architecture.py` reads them from the plugin.

The layer "Your project" holds the harness files of the open project. `hooks/instructions/harness_files.py` finds them and gives the mechanism of each, and the `project` block of `architecture.json` holds the words for each mechanism and for the way it loads. Where the open project is kulmine, its harness files stay at their place in kulmine's layers.

## App interface

[DESIGN.md](DESIGN.md) holds the rules of the app's screens: the form of each action, the states of a screen, the words, and the files with the shared pieces.

## Tests

Each hook, skill script and app module has its tests beside it. In the root, this runs them all, several at a time:

```bash
python3 run_tests.py
```

For one folder or file:

```bash
python3 run_tests.py hooks/verify app/test_kb_api.py
```

A run skips the files that passed on the same content of the checkout, in any worktree: after a commit or a merge, run it freely. `--again` runs them all.

The tests of the code that draws in Claude Code itself (`*.test.tsx`) run from the root too:

```bash
claude plugin test .
```

The app, review and glossary tests open a port on `127.0.0.1`, which the Claude Code sandbox blocks unless `sandbox.network.allowLocalBinding` is true.

## Projects that vendor kulmine

The README gives the setup, under Cloud sessions. The project's `kulmine` workflow runs `hooks/vendor/vendor.py`, which pulls kulmine's `main` from GitHub into `vendor/kulmine` with `git subtree pull --squash`, rewrites kulmine's hooks into the project's `.claude/settings.json` from the vendored `hooks/hooks.json` (guarded by `CLAUDE_CODE_REMOTE`), removes the link to the output style kulmine used to ship and commits; the workflow pushes to `main`. The project's own hooks stay where they are.

The workflow runs daily. To run it right after every push to kulmine's `main`, `.github/workflows/consumers.yml` starts it in each repository listed in kulmine's Actions secret `KULMINE_CONSUMERS` (`owner/repo` names separated by spaces), using the secret `KULMINE_DISPATCH_TOKEN`: a fine-grained token with Actions read and write on those repositories. The names are a secret, not a variable, because kulmine's Actions logs are public and secrets are masked there.

The consumer workflow file can't update itself, because the workflow's token may not push to `.github/workflows/`: keep its logic in `vendor.py`, which does travel with the subtree.
