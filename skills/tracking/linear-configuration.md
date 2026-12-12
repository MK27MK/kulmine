# Connecting a project's Linear workspace

The claude.ai Linear connector, and any OAuth sign-in to `https://mcp.linear.app/mcp`, hold one workspace for every project. kulmine gives each project its own MCP server, `linear-<workspace>`, authenticated with a personal API key of that workspace. Projects in different workspaces stay independent, and their worktrees and clones get the server too.

1. **Ask the user to run, in a terminal in the project's folder:**

   ```bash
   kulmine linear
   ```

   The first time for a workspace it asks for a personal API key (Linear → Settings → Account → Security & access → Personal API keys), checks that it reaches the team in `.kulmine/config.json`, and keeps it in `~/.config/kulmine/linear.json`. It then writes `tracker.workspace` into the config, the server into `.mcp.json` (replacing any other Linear server there) and its approval into `.claude/settings.json`. The key never enters a committed file: the server reads it through `headersHelper`. Creating the key and pasting it are the user's steps, never yours.

   With `kulmine linear --agent` the agent gets its own Linear user instead: the user creates an OAuth app in the workspace (Linear → Settings → API → OAuth applications, client credentials tokens switched on; a workspace admin installs it) and pastes its client ID and secret. Issues and comments the agent writes then carry the app's name, and kulmine marks an issue the app wrote, and no person has edited since, as unreviewed when the agent reads it. `kulmine linear --me` goes back to a personal API key. After switching a workspace, run `kulmine linear` again in its other projects.

2. **Commit** `.mcp.json`, `.claude/settings.json` and `.kulmine/config.json`.

3. **Restart.** The `mcp__linear-<workspace>__*` tools exist only in sessions started afterwards.

Every session then says, at its start, which tools reach the project's workspace, or that `kulmine linear` is still to run.
