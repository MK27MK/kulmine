# DESIGN.md

The file follows the open format of Google Labs: YAML front matter with a `name`, a one-line `description` and the design tokens (named colors, fonts, sizes), then `##` sections with the rules and their reasons. Read [the specification](https://raw.githubusercontent.com/google-labs-code/design.md/main/docs/spec.md) before you write, since the format is in alpha and changes, and check the file with `npx @google/design.md lint DESIGN.md`.

When the code defines the tokens, point to their file from the section on them, without the values: "Every color comes from `@web/styles/tokens.css`."

Ask the user which parts of the current look are intended. Write rules an agent can apply to a new screen: "one filled button per screen, for the main action".
