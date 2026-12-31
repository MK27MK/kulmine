---
name: pages
description: Use when an answer is too long or too interactive for a chat reply (a plan, spec, explanation, comparison, review, research, report or set of questions), or when a page must bring the user's choices back to you.
---

# Pages

A page is a file of the project, served by kulmine's local web app, for an answer that needs room, a picture or controls.

## Reader

A page takes the reader's time: below the result, or the decision you are waiting for, give only the information needed to understand it or decide.

## File

Get the path from `python3 "${CLAUDE_SKILL_DIR}/scripts/pages.py" path <type> <name>`. The Pages screen groups the pages by type, so reuse one (`plan`, `review`, `report`) before you add another. With a tracker in the config (`pages.py config`), follow "Pages in issues" in `kulmine:config`.

Update the same file for a later round on the same question. Give each report of finished work a new page, with a link to the earlier one.

## Content

The form is yours to choose: pictures, tables, controls, tabs.

Open a report of a change to an app with the defects still open. After a run of `kulmine:verifier`, give its verdict, a screenshot for each flow it ran and the flows it could not verify.

## Code

Write one self-contained file, with libraries only from cdnjs. Define the tokens `--bg --surface --ink --muted --line --accent`, for the dark theme too: the shared components use them. Give each topic block a stable `id` and `data-k-section` in the HTML, because an updated page leads the reader to the changes inside these blocks alone.

Show a common action (save, undo, copy, search, close) as an inline SVG icon, with its name in `aria-label` and in a tooltip with the shortcut. Give a page that edits something undo and redo, as buttons and as shortcuts that work outside its text fields.

Write mathematics in LaTeX, `\(…\)` inline and `\[…\]` on its own line. Render it with KaTeX and its `contrib/auto-render.min.js` from `https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.18.11/`, also on each part a script draws later.

## User choices

Put `<!-- kulmine:component -->` before your scripts. The stamp command puts `component.html` there, with the scoping questions, option buttons and the reply, explained at the top of its script.

When the user writes "done", the reply is the `latest` document of `kulmine page data <file> replies`. If it is missing, ask them to paste the copied reply.

## Check and delivery

1. In the Browser pane at 390 and 720 px wide, run `scripts/check.js` with the JavaScript tool, on every question of a scoping page too, until it returns []. For an elaborate interface, [interface-check.md](interface-check.md) has scripts for layout and motion.
2. Run `python3 "${CLAUDE_SKILL_DIR}/scripts/pages.py" stamp <file>` before every update.
3. Run `kulmine open <file> --no-open` and give the user the address it prints.
