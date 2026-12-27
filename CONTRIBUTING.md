# Working on kulmine

## Loading the plugin from a clone

In the root of the clone:

```bash
ln -s "$PWD" ~/.claude/skills/kulmine
```

A change reaches the next session, or the current one after `/reload-plugins`. Keep either this link or the marketplace install, not both: the marketplace takes precedence over the checkout.

For the `kulmine` command in the terminal, link the clone's `bin/kulmine` into your `PATH`.

## Working on kulmine in a cloud session

A cloud session on this repository starts without kulmine, your tracker and your knowledge base (KB): `.claude/`, `.mcp.json` and `.kulmine/config.json` stay out of git. A committed `.mcp.json` would also give its server to everyone who installs the plugin, since the root of the repository is the root of the plugin. Create a cloud environment for this repository at [claude.ai/code](https://claude.ai/code), with this setup script and your own workspace, team and KB:

```bash
#!/bin/bash
set -eu
mkdir -p ~/.claude/skills /home/user/.kulmine
ln -sfn /home/user/kulmine ~/.claude/skills/kulmine
cat > /home/user/.kulmine/config.json <<'EOF'
{"tracker": {"kind": "linear", "team": "ENG", "workspace": "acme"}, "kb": {"repository": "you/notes"}}
EOF
cat > /home/user/.mcp.json <<'EOF'
{"mcpServers": {"linear-acme": {"type": "http", "url": "https://mcp.linear.app/mcp"}}}
EOF
```

The session loads kulmine from its own clone, so it runs the branch it works on. The two files go in the folder above the clone, where Claude Code and kulmine look for them after the clone itself. Then add the Linear credential to the environment, as [Cloud sessions](skills/issue-tracking/linear-configuration.md#cloud-sessions) explains.

## Hooks

Verification has three kinds of check: code, a model and the `kulmine:verifier` subagent. The model checks (`hooks/judge/judges.py`) read `hooks/chat/rules.md`, `hooks/writing/rules.md`, `hooks/instructions/rules.md` and `hooks/kb/rules.md` each time they run. One more question to a model, whether a change needs the verifier, is in `hooks/verify/require_verification.py`. No model check is a prompt hook, since a prompt hook keeps no state and can block every rewrite anew: `hooks/stop/end_turn.py`, `hooks/judge/judge_text.py` and `hooks/kb/check_agent_notes.py` call them with `claude -p`, recheck only the first findings and cap the blocks per turn.

Every command hook starts through `hooks/run_hook.py`, so a script renamed while a session holds the old `hooks.json` lets that session go on instead of blocking it. Never block the end of a turn from a hook of its own: add the check to `hooks/stop/end_turn.py`, which caps the attempts per turn.

Claude Code shows the agent only the beginning of a hook's text past 10,000 characters. Share a longer one between two hooks, as `hooks/guides/inject_guides.py` does, or cut it. `hooks/guides/test_guides.py` measures every text of `SessionStart` and `SubagentStart`.

Take the files a session changed from `written_by_session` in `hooks/transcript.py` (the module that reads the session's transcripts), as the verifier and the commit check (`hooks/git/require_commit.py`) do. `hooks/git/note_commits.py` runs after every shell command, so it starts git only when a reflog changed while the command ran: `hooks/repository.py` finds the checkouts and their reflogs without git.

Each part of kulmine a project can turn off is an entry of `SETTINGS` in `hooks/settings.py`, which the Settings screen lists. Name there the hook scripts and the guides (`rules/`) that serve only that part. While it is off, `run_hook.py` skips the scripts and the hook that injects the guides, `hooks/guides/inject_guides.py`, leaves them out.

## The map of kulmine

The app's Architecture screen draws `app/architecture.json`: the layers, the parts of each, and one line on the job of each file. A new file needs an entry there, and `app/test_architecture.py` names the ones still missing. Leave out the moments and tools of a hook, the files of a skill and the state of a setting: `app/architecture.py` reads them from the plugin.

The layer "Your project" holds the harness files of the open project. `hooks/instructions/harness_files.py` finds them and gives the mechanism of each, and the `project` block of `architecture.json` holds the words for each mechanism and for the way it loads. Where the open project is kulmine, its harness files stay at their place in kulmine's layers.

## The interface of the app

`app/actions.js` holds the icon, the name and the key of every action, and `app/test_actions.py` refuses an icon or a tool drawn in another file. The place of an action decides its form:

| Place | Form | Code |
|---|---|---|
| Beside the thing it acts on | Icon alone, with the name and the key in the tooltip | `toolHTML`, or `data-tool` in HTML |
| In a menu | Icon and name | `menuRowHTML` |
| At the end of a task, like Save, or for many things at once, like Approve all | Name alone | `.btn` |

- Name in `label` the thing a tool acts on, as in "Delete Cart": a screen reader reads the tools without the rows around them.
- Keep one order in a title row: Undo, Redo, the tools of the screen, Comments. "To review" comes before "All".
- Tell a state by a shape or a word, and by colour only on top of them.
- Take colours and controls from `app/workspace.css`, and the toast, the tooltip and the side panel from `app/shared.js`. The pages under `/pages/` use the second file too.
- Draw markdown for reading with `app/note_document.js` and for writing with `app/note_editor.js`: both follow the same rules.
- Give each screen a loading, an empty and an error state, and keep the focus where it was after a redraw.

## Tests

Each hook, skill script and app module has its tests beside it. In the root, this finds and runs them all:

```bash
git ls-files -co --exclude-standard '*/test_*.py' | xargs -n 1 dirname | sort -u | xargs -P 8 -I {} python3 -I -m unittest discover -s {}
```

For one folder:

```bash
python3 -I -m unittest discover -s hooks/verify
```

The tests of the code that draws in Claude Code itself (`*.test.tsx`) run from the root too:

```bash
claude plugin test .
```

The app, review and glossary tests open a port on `127.0.0.1`, which the Claude Code sandbox blocks unless `sandbox.network.allowLocalBinding` is true.

## Projects that vendor kulmine

The README gives the setup, under Cloud sessions. The project's `kulmine` workflow runs `hooks/vendor/vendor.py`, which pulls kulmine's `main` from GitHub into `vendor/kulmine` with `git subtree pull --squash`, rewrites kulmine's hooks into the project's `.claude/settings.json` from the vendored `hooks/hooks.json` (guarded by `CLAUDE_CODE_REMOTE`), removes the link to the output style kulmine used to ship and commits; the workflow pushes to `main`. The project's own hooks stay where they are.

The workflow runs daily. To run it right after every push to kulmine's `main`, `.github/workflows/consumers.yml` starts it in each repository listed in kulmine's Actions secret `KULMINE_CONSUMERS` (`owner/repo` names separated by spaces), using the secret `KULMINE_DISPATCH_TOKEN`: a fine-grained token with Actions read and write on those repositories. The names are a secret, not a variable, because kulmine's Actions logs are public and secrets are masked there.

The consumer workflow file can't update itself, because the workflow's token may not push to `.github/workflows/`: keep its logic in `vendor.py`, which does travel with the subtree.
