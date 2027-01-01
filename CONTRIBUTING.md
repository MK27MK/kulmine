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

The rules are in `rules/`, in the skill for one kind of work and in `agents/`, and [rules/harness-files.md](rules/harness-files.md) is the guide to their form and place. A rule that a hook enforces ends with its id, like the code of a lint rule: a paragraph or a table row, as in "Keep personal data out of a push. `PUSH001`". The hook names the broken rule by its id in its feedback, and the app lists the rules with an id, under Rules on the Architecture screen. When a script starts to enforce a rule:

- Give the rule the next number of its group.
- Keep the id when you reword or move the rule, and leave the number of a deleted rule unused: old feedback cites it.
- Cite the id in the message of the script. From the citation the app knows that code checks it.

`hooks/hook_rules.py` reads the ids, and `hooks/test_hook_rules.py` finds a misplaced or repeated id, an id without its check and a hook that blocks without naming a rule.

Every command hook starts through `hooks/run_hook.py`, so a script renamed while a session holds the old `hooks.json` lets that session go on instead of blocking it.

Claude Code shows the agent only the beginning of a hook's text past 10,000 characters. Share a longer one between several hooks, as `hooks/guides/inject_guides.py` does, or cut it. `hooks/guides/test_guides.py` measures every text of `SessionStart` and `SubagentStart`.

`hooks/git/note_commits.py` runs after every shell command, so it starts git only when a reflog changed while the command ran: `hooks/repository.py` finds the checkouts and their reflogs without git.

`hooks/git/check_push.py` is a git hook, not a Claude Code hook: git runs it before each push, through the lines `hooks/git/install_push_check.py` writes into the repository's `pre-push` hook at `SessionStart`. It checks kulmine's own pushes too, so put the invented addresses and secrets of a test together at run time (`"@".join(...)`), or use `example.com`.

A project can disable every file of [the map](#map-of-kulmine), so the code that uses one asks `hooks/switches.py` whether it is on: `run_hook.py` skips a disabled script, `hooks/guides/inject_guides.py` leaves out a guide, `hooks/disabled/block_disabled_pieces.py` holds back a skill, a subagent or a file inside a skill, and `hooks/row/row_state.py` tells the mods. A new kind of file needs its own way to stop. An agent told to do without a file goes on without it, so `inject_guides.py` also tells an open or a resumed session each guide, skill, subagent or file that goes off or comes back, once. An option with more than on and off, such as `manual_steps`, is an entry of `SETTINGS` in `hooks/settings.py`, which puts it in the row above the prompt too, and its guide has a section for each choice.

## Map of kulmine

The app's Architecture screen draws `app/architecture.json`: the layers, the parts of each, and one line on the job of each file that acts on the agent: a hook, a guide, a skill, a subagent or a mod. A new one needs an entry there, and so does a new section with an id, in the `rules` of its hook: `app/test_architecture.py` names the ones still missing. Leave out the moments and tools of a hook, the files of a skill and the state of a switch: `app/architecture.py` reads them from the plugin.

Each entry has a switch, which `hooks/switches.py` reads from the same file. A project keeps its choices under the `key` of a layer or a part, or under the path of a file: leave the keys as they are, and rename a file knowing that it comes back on where a project disabled it. These fields change a switch:

| Field | Use |
|---|---|
| `protects` | A guard of the user's data or approvals, which stays on when a group goes off |
| `also` | The files of other parts that serve this part, and go off with it |
| `always_on` | The reason why a file has no switch |
| `off` | The loss to the user while the file is off. A guide, a skill or a subagent without it takes the words for its kind from the `off` block |
| `effect` | The time from which a change counts, where it differs from the one of its kind: an id of the `effects` block |

The layer "Your project" holds the harness files of the open project. `hooks/instructions/harness_files.py` finds them and gives the mechanism of each, and the `project` block of `architecture.json` holds the words for each mechanism and for the way it loads. Where the open project is kulmine, its harness files stay at their place in kulmine's layers.

## User's records

`app/records.py` says where the approvals, comments, disabled parts, corrections and replies of the user are: in their KB, or in the project and the app's own folder without one. Read and write such a file only through it, `page_data.stored_record` and `page_data.changed_record`, inside `records.LOCK`: the end of the block commits and sends the change. Its files are JSON, since `records.merged` joins the changes of two computers by key and by `id`.

A test puts the KB, `page_data.HOME` and the project in temporary folders: records never cross between those and the user's own.

## App interface

[DESIGN.md](DESIGN.md) holds the rules of the app's screens: the form of each action, the states of a screen, the words, and the files with the shared pieces.

## Tests

Each hook, skill script and app module has its tests beside it. In the root, this runs them all, several at a time:

```bash
python3 run_tests.py
```

For one folder or file:

```bash
python3 run_tests.py hooks/kb app/test_kb_api.py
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
