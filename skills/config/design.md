# DESIGN.md

The file follows the open format of Google Labs: YAML front matter with the design tokens (named colors, fonts, sizes), then `##` sections with the reasons and the rules.

- Read [the specification](https://raw.githubusercontent.com/google-labs-code/design.md/main/docs/spec.md) before you write, for the names and the order of the sections: the format is in alpha and changes.
- Give the front matter a `name` and a one-line `description`.
- Leave out the sections the project has no rule for.
- Write each rule under its subject: the words of the interface under `Voice & Content Strategy`, a control under `Components`, a rule for every screen under `Overview` or `Do's and Don'ts`.

## Tokens

- When the code already defines the tokens, point to their file from the section on them, in backticks with an `@`, and leave the values out: a copy drifts from the code.

  ```markdown
  ## Colors

  Every color comes from `@web/styles/tokens.css`. The accent marks the one main action of a screen.
  ```

- Write the path from the project's root, the folder of `DESIGN.md`: the format refuses a path that leaves that folder.
- Without tokens in the code, write the values the user chose in the front matter, for the code to take from there.

## Rules

- Take the look from the interface's code and from the running app.
- Ask the user which parts of that look are intended: a color used once may be a mistake.
- Write rules an agent can apply to a new screen: "one filled button per screen, for the main action", never "clean and modern".
- Check the file with `npx @google/design.md lint DESIGN.md`, the format's own linter.
