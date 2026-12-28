---
name: cloud-sessions
description: Sets up a project's Claude Code cloud environment step by step, so its cloud sessions work with kulmine, the project's Linear workspace and the user's knowledge base (KB). Use it when the user asks to configure, fix or check cloud sessions or a cloud environment for a project, when a cloud session answers without kulmine or can't reach Linear, and when the Linear credential of a cloud environment changes.
---

# Cloud sessions

The user approves one button, fills in one form and reads one result. The other steps are yours.

- Give the user one step per message, with its button or command ready.
- Wait for the user to say the step is done.
- Run the `kulmine cloud` commands in the project's folder, on the user's computer.
- Fix each missing item `kulmine cloud` reports, then run the command again.

## 1. The copy of kulmine

A cloud session loads kulmine from `vendor/kulmine` in the project's repository. A project with that folder skips this step.

- Run the two commands of "Cloud sessions" in [the README](../../README.md) on a branch cut from the project's default one.
- Commit the workflow file.
- Give the user the command that merges the branch into the default one.
- Give the user the command that pushes the default branch: a cloud session takes the code from GitHub.
- Start the workflow with `gh workflow run kulmine` after the push: its first run registers kulmine's hooks in the project's `.claude/settings.json`.

## 2. The environment

- Look for an environment named after the repository with `list_start_targets`.
- Start a cloud session (`start_session` with `target: "cloud"`), in that environment when it exists.
- Give the session the output of `kulmine cloud brief --language <the user's language>` as its prompt.
- Ask the user whether to name the KB in the project's configuration when the command says the sessions get no KB: everyone with access to the repository would read the name.
- Tell the user to open the session and approve the button. In a project with the user's personal Linear key, the session also opens the form of step 3.
- Without those tools, give the user the prompt to paste into a new session at <https://claude.ai/code>.

## 3. The Linear credential

The user saves the credential in the environment's network secrets. Anthropic's proxy adds it to each request for Linear outside the session, where no command of the session can read it. A project without Linear skips this step.

- Give the user this command. It names each field of the form and puts the field's text on the clipboard, with the secret hidden:

  ```bash
  kulmine cloud secret --root <the project's folder>
  ```

- Leave the command to the user: it needs their keyboard.
- In a project with the user's personal key, ask the user to delete the environment's old secret for `mcp.linear.app` first: the proxy sends one secret per host.
- Keep tokens out of the setup script and of the session's files: every command of the session could read them.

## 4. The check

- Start a new cloud session in the environment: an open session keeps the servers it started with.
- Give the session the output of `kulmine cloud test --language <the user's language>` as its prompt.
- Read the session's answer yourself.
- Give the user the result in one sentence.
- Find the cause of a failed check in <https://code.claude.com/docs/en/cloud-environments.md>.
- Fix the cause, then run the check again.
