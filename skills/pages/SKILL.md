---
name: pages
description: Builds and opens a kulmine HTML page, the format in which the agent answers the user for everything long or interactive that doesn't fit in a chat reply. Use it for every page (plans, specs, explanations, comparisons, reviews, research, reports, questions) and when a page must collect the user's choices and bring them back to the agent.
---

# Pages

Every page is a project file served by kulmine's local web app: the file is the context you hand to whoever works next (a new session, a subagent, a reviewer), the web app is where the user opens it.

1. **Place.** `python3 "${CLAUDE_SKILL_DIR}/scripts/pages.py" path <type> <name>` prints `.kulmine/pages/<type>/<name>.html` and creates its folder. Types: `interview`, `self-improvement`, `prototype`, `research`, `plan`, `review`, `report`. With a tracker in the config (`pages.py config`) the folder is outside git and the page lives in its issue: follow `kulmine:issue-tracking`; without one, the folder goes into git.
2. **Cut.** A page is worth its effect on the reader divided by the effort it asks of them: decide its content before you write it.
   - State the page's one answer to the user's question in a sentence; that sentence opens the page.
   - Keep a block only if the reader needs it to accept or use that answer.
   - Leave out the facts the user's notes and the conversation already establish.
3. **Write.** The page is one self-contained file: styles, scripts and pictures inline, libraries only from cdnjs. Design the page around its subject and define the tokens `--bg --surface --ink --muted --line --accent` (for the dark theme too): the shared components use them.
   - Lay out and animate the page following your interface-design notes in the vault. List them with `kulmine vault search --agents -n 10` and the words "interface rules, spacing, motion, type, prototype" in the language of the vault's notes: the search matches the notes' own words.
   - Read the user's notes on interface design with `kulmine vault search`.
   - An action that most apps show with the same icon (save, undo, redo, delete, copy, search, close, settings) gets that icon as inline SVG instead of the word, with the name in `aria-label` and in a tooltip with its shortcut.
   - A page that edits something (text, a list, a layout, a configuration) has undo and redo, as buttons and on ⌘Z / ⇧⌘Z (Ctrl+Z / Ctrl+Y elsewhere); inside a text field the field's own undo wins.
   - Before writing, choose the right way to display and convey each piece of information. A quantity, a comparison, a change over time, a mechanism, a shape or geometry, and each option the user picks from start as a chart or diagram; write a table or a sentence only for what no picture shows better, and words only for what the picture cannot say. The picture sits in the block that makes the claim; never a separate section of charts.
   - Make the claims that carry the answer interactive: where one has something to touch (a parameter, a mechanism, a set of cases, a choice), give it a live object with controls on which the effect of each change shows.
   - Write all mathematics (formulas, symbols, variables) in LaTeX, `\(…\)` inline and `\[…\]` on its own line, never as Unicode, `<sup>`/`<sub>` or an image. Render it with KaTeX from cdnjs: `katex.min.css`, `katex.min.js` and `contrib/auto-render.min.js` from `https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.18.11/`, then `renderMathInElement(document.body, {throwOnError: false})` once the content is in place, and again on every part your script draws later.
   - Each topic lives in one self-contained block: what it is, its evidence, its effect, and the fix or the user's choice between fixes. Anywhere else it is at most a link to that block. Phrases like "see below" or "in question 2" mean the topic is split: merge it.
   - Give each topic block a stable `id` and `data-k-section`, in the HTML rather than drawn by your script: an updated page leads the reader to the paragraph, card, list item or table row changed inside them since their last visit, and only these blocks count; a wholly new section or card counts once, as itself.
   - A report of a change to an app has a Verification block: the `kulmine:verifier` verdict, a screenshot for each flow it ran, and what it could not verify. With defects still open after its last round, the page opens with them.
   - A page longer than about three screens with distinct parts (result, findings, questions, log) splits into tabs under the title and the one-line result: the first tab holds the result and what you are waiting for, each tab label carries its item count, findings are grouped by severity (critical first) in sub-tabs, and each tab is a #name on the hash.
4. **Collect the choices.** If the page asks the user something, put `<!-- kulmine:component -->` before your scripts, so `component.html` lands there when you stamp the page. Then use:
   - `kulmine.interview(el, {areas, questions})`: one question at a time, with a summary. `areas`: `{key: {label, color}}`. Each question: `{id, area, short, topic, q, why, viz, multi, opts: [{t, d, viz, rec}]}`; `viz` is your own inline SVG or HTML, rendered inside the card.
   - `data-k-id`, `data-k-label`, `data-k-options="keep,drop"` on an element: option buttons to choose from.
   - `kulmine.put(id, label, value, note)`: an entry of the reply from a control of yours; send only what changed.
   - `<div data-k-reply data-k-title="…">` at the bottom, always: it composes the reply, saves it for you and lets the user copy it.
5. **Check.** Open the file in the Browser pane at 390 px and at 720 px wide and run `scripts/check.js` with the JavaScript tool, on every question of an interview, then the steps of `interface-check.md`; fix the page until they return []. A screenshot is no check, and rerunning the script is no review loop. Never set `overflow:visible` on an svg.
6. **Open.** Before every update run `python3 "${CLAUDE_SKILL_DIR}/scripts/pages.py" stamp <file>`: it copies the component in and records which version last changed each section. Then run `kulmine open <file> --no-open` and give the user the address it prints; the same file keeps the same address.
7. **Read the reply.** When the user writes "done", read the `latest` document of `kulmine page data <file> replies`; if it's missing, ask them to paste the copied reply. When the user asks what a passage means, the passage failed: answer, and rewrite it in the page with the field's term and its consequence.

- Answer with `kulmine:page-comments` the comments the user leaves on any passage of a page the web app serves.
- A later round on the same question (the next questions of an interview, a revised plan) updates the same page: same file, same link.
- A report of work done is a new page, type `report`, under a new name, holding only what this turn did and found, with a link to the page it follows up: never update an earlier report with the new work added.
