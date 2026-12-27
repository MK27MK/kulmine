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

Creating the app or the key and pasting its secret are the user's steps, never yours. Ask the user to:

1. Open <https://linear.app/settings/api/applications/new> as a workspace admin.
2. Give the app the name the agent signs with.
3. Set its callback URL to `http://localhost`: kulmine never calls it.
4. Switch on client credentials tokens.
5. Run this command in a terminal in the project's folder:

   ```bash
   kulmine linear --agent
   ```

6. Paste the client ID, then the client secret.

When the user is not an admin, ask for `kulmine linear --me` and a personal API key (Linear → Settings → Account → Security & access).

The command checks that the credential reaches the team in `.kulmine/config.json` and keeps it in `~/.config/kulmine/linear.json`, outside every committed file. It writes `tracker.workspace`, the workspace's name, into the config, the server into `.mcp.json` (replacing any other Linear server there) and its approval into `.claude/settings.json`. The server's `headersHelper` reads the credential and renews the app's 30-day token.

## Your steps

- Commit `.mcp.json`, `.claude/settings.json` and `.kulmine/config.json`, unless git ignores them.
- After a switch of identity, ask the user to run `kulmine linear` in the workspace's other projects too.
- Merge the new `.mcp.json` into the open branches: the helper in an older one reads only a personal key.
- Ask the user to restart the session: the `mcp__linear-<workspace>__*` tools load when a session starts.
- Check the author with `GetCurrentUser`, which names the user the agent signs as.

## Cloud sessions

A cloud session starts without `~/.config/kulmine/linear.json` and skips the `headersHelper` of a repository. There the credential is a network secret of the session's cloud environment: Anthropic's proxy adds it to each request for Linear after the request leaves the session. The proxy sends one secret per host, so each workspace needs an environment of its own.

Saving the secret is the user's step. Ask the user to:

1. Open the project's cloud environment for editing at <https://claude.ai/code>, then **Network secrets** and **Add secret**.
2. Choose the type OAuth 2.0 client credentials for the agent's own user, or Bearer for a personal API key.
3. Allow the secret on `mcp.linear.app`.
4. For the agent's own user, enter the app's client ID and secret, the token address `https://api.linear.app/oauth/token` and the scopes `read,write`. Other scopes can make Linear revoke the token on the user's computer.
5. Start a new session: an open one keeps the servers it started with.

When git ignores `.mcp.json` and `.kulmine/config.json`:

- Have the environment's setup script write both in the folder above the clone, `/home/user`.
- Give the server its `type` and `url` alone.

## Session start

Every session says at its start which tools reach the project's workspace, or that `kulmine linear` is still to run. When the agent has its own user, kulmine marks as unreviewed an issue the app wrote and no person has edited since.
