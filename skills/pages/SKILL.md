---
name: pages
description: Use when an answer is too long or too interactive for a chat reply (a plan, spec, explanation, comparison, review, research, report or set of questions), or when a page must bring the user's choices back to you.
---

# Pages

A page is a project file served by kulmine's local web app, worth its effect on the reader divided by the effort it asks of them.

## File

- Get its path from `python3 "${CLAUDE_SKILL_DIR}/scripts/pages.py" path <type> <name>`, and reuse a type (`plan`, `review`, `report`) before you add one: the Home screen groups the pages by type.
- With a tracker in the config (`pages.py config`), follow "Pages in issues" in `kulmine:config`.
- Update the same file for a later round on the same question, but give each report of finished work a new page with a link to the earlier one.

## Content

- Show a trend, a mechanism, a geometry or quantities as a picture, and several attributes as a table.
- Make the central claim interactive when it has something to touch, such as a parameter or a set of cases.
- Give a report of a change to an app the `kulmine:verifier` verdict, a screenshot for each flow it ran, the flows it could not verify and, first, the open defects.
- Split a page longer than about three screens into tabs, each a #name on the hash, with the result and any pending choice in the first.

## Code

- Write one self-contained file, with libraries only from cdnjs.
- Define the tokens `--bg --surface --ink --muted --line --accent`, for the dark theme too: the shared components use them.
- Design by the skill notes on interface design (`kulmine kb search`, and `--agents` for your own branch) and that field's `0-resources` note.
- Show a common action (save, undo, copy, search, close) as an inline SVG icon, with its name in `aria-label` and in a tooltip with the shortcut.
- Give a page that edits something undo and redo, as buttons and shortcuts, outside its text fields.
- Write mathematics in LaTeX, `\(…\)` inline and `\[…\]` on its own line, rendered with KaTeX and its `contrib/auto-render.min.js` from `https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.18.11/`, also on each part a script draws later.
- Give each topic block a stable `id` and `data-k-section` in the HTML: an updated page leads the reader to the changes inside these blocks alone.

## User choices

Put `<!-- kulmine:component -->` before your scripts: the stamp command puts `component.html` there, with an interview, option buttons and the reply, explained at the top of its script.

When the user writes "done", the reply is the `latest` document of `kulmine page data <file> replies`. If it is missing, ask them to paste the copied reply.

## Check and delivery

1. In the Browser pane at 390 and 720 px wide, run `scripts/check.js` with the JavaScript tool, on every question of an interview too, until it returns []. Then follow [interface-check.md](interface-check.md).
2. Run `python3 "${CLAUDE_SKILL_DIR}/scripts/pages.py" stamp <file>` before every update.
3. Run `kulmine open <file> --no-open` and give the user the address it prints.
