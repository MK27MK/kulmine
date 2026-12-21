# Working on kulmine

## Loading the plugin from a clone

In the root of the clone:

```bash
ln -s "$PWD" ~/.claude/skills/kulmine
```

A change reaches the next session, or the current one after `/reload-plugins`. Keep either this link or the marketplace install, not both: the marketplace takes precedence over the checkout.

For the `kulmine` command in the terminal, link the clone's `bin/kulmine` into your `PATH`.

## Tests

In the root (each hook has its tests in its own folder):

```bash
python3 -I -m unittest discover -s hooks/docs
```

```bash
python3 -I -m unittest discover -s hooks/writing
```

```bash
python3 -I -m unittest discover -s hooks/judge
```

```bash
python3 -I -m unittest discover -s hooks/chat
```

```bash
python3 -I -m unittest discover -s hooks/vendor
```

```bash
python3 -I -m unittest discover -s hooks/verify
```

```bash
python3 -I -m unittest discover -s hooks/context
```

```bash
python3 -I -m unittest discover -s hooks/sources
```

```bash
python3 -I -m unittest discover -s hooks/stop
```

```bash
python3 -I -m unittest discover -s hooks/instructions
```

Verification has three kinds of check: code, a model and the `kulmine:verifier` subagent. The model checks (`hooks/judge/judges.py`) read `hooks/chat/rules.md` and `hooks/writing/rules.md` each time they run. No model check is a prompt hook, since a prompt hook keeps no state and can block every rewrite anew: `hooks/stop/end_turn.py` and `hooks/judge/judge_text.py` call them with `claude -p`, recheck only the first findings and cap the blocks per turn.

Every command hook starts through `hooks/run_hook.py`, so a script renamed while a session holds the old `hooks.json` lets that session go on instead of blocking it. Never block the end of a turn from a hook of its own: add the check to `hooks/stop/end_turn.py`, which caps the attempts per turn.

In `app`, `skills/analyzing-sessions/scripts`, `skills/context-review/scripts`, `skills/domain-modeling/scripts`, `skills/pages/scripts` and `skills/tracking/scripts`:

```bash
python3 -I -m unittest discover -p 'test_*.py'
```

The review and glossary tests open a port on `127.0.0.1`, which the Claude Code sandbox blocks unless `sandbox.network.allowLocalBinding` is true.

## Projects that vendor kulmine

How a project sets it up is in the README, under Cloud sessions. The project's `kulmine` workflow runs `hooks/vendor/vendor.py`, which pulls kulmine's `main` from GitHub into `vendor/kulmine` with `git subtree pull --squash`, rewrites kulmine's hooks into the project's `.claude/settings.json` from the vendored `hooks/hooks.json` (guarded by `CLAUDE_CODE_REMOTE`), removes the link to the output style kulmine used to ship and commits; the workflow pushes to `main`. The project's own hooks stay where they are.

The workflow runs daily. To run it right after every push to kulmine's `main`, `.github/workflows/consumers.yml` starts it in each repository listed in kulmine's Actions secret `KULMINE_CONSUMERS` (`owner/repo` names separated by spaces), using the secret `KULMINE_DISPATCH_TOKEN`: a fine-grained token with Actions read and write on those repositories. The names are a secret, not a variable, because kulmine's Actions logs are public and secrets are masked there.

The consumer workflow file can't update itself, because the workflow's token may not push to `.github/workflows/`: keep its logic in `vendor.py`, which does travel with the subtree.
