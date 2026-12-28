# Context review

The user decides which parts of the project context and of the harness files an agent can trust, on two screens of kulmine's web app: Context (`/context`) holds the project context, Architecture (`/architecture`) the harness files.

- **Open.** When the user asks to review a file, run `kulmine review open <file> --no-open --root <repo>` and give the user the address it prints. Without `<file>` it prints the address of both screens. If binding a local port fails, run it outside the sandbox.
- **Disabled parts.** The user can disable an instruction or any span of a rule: the app cuts it out of its file and keeps it in `.kulmine/disabled.json`, to put back when the user enables it. Never write a disabled part back into its file yourself.
- **Comments.** The comments the user leaves on a section are corrections: answer them by [corrections.md](corrections.md).
