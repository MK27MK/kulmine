# Project connection to a Linear workspace

kulmine gives each project its own MCP server, `linear-<workspace>`, since the claude.ai Linear connector holds one workspace for every project. The credential decides the author Linear shows, and neither takes a paid seat:

- **Agent's own user** (default): an OAuth app only a workspace admin can create, for the public teams.
- **User** (`--me`): a personal API key, for the user's teams.

## User's steps

The user creates the credential in a form. Open it for them:

- `kulmine open 'architecture#setup/linear' --open` connects the project to a team.
- `kulmine open 'architecture#setup/linear_sign_in' --open` signs this computer in to the project's workspace, as `kulmine linear` does in a terminal.

## Your steps

- Commit the files by "App changes" in [setup.md](setup.md), unless git ignores them.
- After a switch of identity, ask the user to run `kulmine linear` in the workspace's other projects too.
- Merge the new `.mcp.json` into the open branches: an old one reads only a personal key.
- Ask the user to restart the session last, since the `mcp__linear-<workspace>__*` tools load at its start, then check the identity with `GetCurrentUser`.
