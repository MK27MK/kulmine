# Cloud sessions

The user approves one button, fills in one form and reads one result; the rest is yours. Give them one step per message, and fix each missing item the `kulmine cloud` commands report (`kulmine cloud --help`).

1. **Copy of kulmine:** without the folder `vendor/kulmine`, follow "Cloud sessions" in [the README](../../README.md) on a new branch. After its merge and push, by the rules on manual steps, start the workflow that registers the hooks (`gh workflow run kulmine`).
2. **Environment:** start a cloud session (`start_session` with `target: "cloud"`) in the environment `list_start_targets` shows with the repository name, or in a new one, with the output of `kulmine cloud brief --language <the user's language>` as prompt. Without those tools, give the user the prompt to paste at <https://claude.ai/code>.
3. **Knowledge base:** when the command says the sessions get none, ask the user whether to name it in the project config: everyone with access to the repository would read the name.
4. **Linear credential:** give the user `kulmine cloud secret --root <the project folder>`, which needs their keyboard. With their personal key, ask them to delete the old secret for `mcp.linear.app` first: the proxy sends one secret per host.
5. **Check:** start a new cloud session there with the output of `kulmine cloud test`, with the same option, as prompt, and read its answer yourself.
