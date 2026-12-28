# Connecting a project's Linear workspace

The claude.ai Linear connector, and any OAuth sign-in to `https://mcp.linear.app/mcp`, hold one workspace for every project. kulmine gives each project its own MCP server, `linear-<workspace>`, with a credential of that workspace. Projects in different workspaces stay independent, and their worktrees and clones get the server too.

The credential decides whose name Linear shows on the agent's work:

| | The agent's own user (default) | The user (`--me`) |
|---|---|---|
| Credential | An OAuth app with client credentials | A personal API key |
| Author of issues, comments and status changes | The app, with its name and icon | The user |
| Paid seat (a billable user license in Linear) | None | None beyond the user's own |
| Who can create it | A workspace admin | A member, unless an admin forbids it |
| Teams it reaches | The public ones; an admin changes them on the app's page | The user's |

## The user's steps

The user creates the credential, pastes it and picks the team in a form of the Settings screen, which links to Linear's page for each kind of credential. Open the form for the user:

- `kulmine open 'settings#linear' --open` connects the project, also with a workspace this computer already reaches.
- `kulmine open 'settings#linear_sign_in' --open` signs this computer in to the workspace the project names.

In a terminal, `kulmine linear` asks for the same credential, once `.kulmine/config.json` names the team. There `--agent` and `--me` switch a connected workspace to the other identity.

Forms and command check that the credential reaches the team and keep it in `~/.config/kulmine/linear.json`, outside every committed file. Connecting the project also writes the workspace's name into `.kulmine/config.json`, the server into `.mcp.json`, in place of any other Linear server there, and its approval into `.claude/settings.json`. The server's `headersHelper`, the command Claude Code runs for the request headers, reads the credential and renews the app's 30-day token.

## Your steps

- Commit the three project files, unless git ignores them.
- After a switch of identity, ask the user to run `kulmine linear` in the workspace's other projects too.
- Merge the new `.mcp.json` into the open branches: the helper in an older one reads only a personal key.
- Ask the user to restart the session, after the other steps of a setup: the `mcp__linear-<workspace>__*` tools load when a session starts.
- Check with `GetCurrentUser` that the new session signs as the chosen user.

## Cloud sessions

A cloud session starts without `~/.config/kulmine/linear.json` and skips the `headersHelper` of a repository. There the credential is a network secret of the project's cloud environment. Anthropic's proxy sends one secret per host, so each workspace needs an environment of its own. Set it up with the `kulmine:cloud-sessions` skill.

## Session start

Every session says at its start which tools reach the project's workspace, or which form is still to fill in. When the agent has its own user, kulmine marks as unreviewed an issue the app wrote and no person has edited since.
