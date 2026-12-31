---
version: alpha
name: kulmine
description: A quiet, document-first web app in black, white and grey.
omitted:
  - section: colors
    reason: "`app/workspace.css` defines them."
  - section: typography
    reason: "`app/workspace.css` defines it."
  - section: spacing
    reason: "`app/workspace.css` defines it."
  - section: rounded
    reason: "`app/workspace.css` defines them."
  - section: motion
    reason: "`app/shared.js` defines it."
  - section: components
    reason: "`app/workspace.css` and `app/shared.js` define them."
---

# Design of kulmine's web app

## Overview

The user comes to read, approve and correct their own files, so the text of a file is the largest thing on the screen and every control stays beside the text it acts on.

- Show a markdown file as one formatted document, never as a card per section.
- Draw markdown for reading with `@app/note_document.js` and for writing with `@app/note_editor.js`: both follow the same rules.
- Start each screen from the next thing to do: "To review" comes before "All".
- Give each screen a loading, an empty and an error state. A screen that fails to load says the cause and offers "Try again"; a change that fails says the cause in the toast.

## Colors

Every colour comes from the variables at the top of `@app/workspace.css`, each with its light and its dark value.

- Keep the controls black, white and grey.
- Use a colour for a link, for a kind of file on the Architecture screen, and for the owner of a text on the KB screen: blue for the user, orange for the agent.
- Tell a state by a shape or a word, and add a colour only on top of them.

## Layout

- Keep one order in a title row: Undo, Redo, the tools of the screen, Comments.
- Browse files in one tree at the left, with the open file beside it, on every screen that manages files. Over each tree put the same controls: the Files and Search tabs with Collapse all beside them, the search field, the filter.
- Keep the dock in the middle of the window, and the button of the projects at the top left.
- Use rows on a phone where a wide window has cards, and one pane at a time where it has two.
- Leave room for the dock, `--dock-room`, under the last line of a page.

## Motion

- Animate only the changed element, for at most 200 ms. The map of the Architecture screen takes up to 400 ms to turn into another drawing.
- Drop every animation under `prefers-reduced-motion`.

## Voice & Content Strategy

The texts follow `@rules/writing.md`.

- Label a button with its verb and its object, as in "Approve all".
- Start the description of a part of kulmine with a verb, as in "Uses your app in place of you, on request."
- Use one word for one thing on every screen: "to review", "My KB" for the user's knowledge base, "AI KB" for the agent's.
- Call a note or a folder "renamed" when its name changes, "moved" when its parent folder does, and both when both do. Show the old name or folder and the new one, and count a folder as one difference.
- Leave out a subtitle that repeats the title.

## Components

`@app/actions.js` holds the icon, the name and the key of every action, and `app/test_actions.py` refuses an icon or a tool drawn in another file. The place of an action decides its form:

| Place | Form | Code |
|---|---|---|
| Beside the thing it acts on | Icon alone, with the name and the key in the tooltip | `toolHTML`, or `data-tool` in HTML |
| In a menu | Icon and name | `menuRowHTML` |
| At the end of a task, like Save, or for many things at once, like Approve all | Name alone | `.btn` |

- Name in `label` the thing a tool acts on, as in "Delete Cart": a screen reader reads the tools without the rows around them.
- Take the controls from `@app/workspace.css`, and the toast, the tooltip and the side panel from `@app/shared.js`. The pages under `/pages/` use the second file too.
- Draw a choice between on and off as a switch, `.switch`, and one with more options as a button with the name of the current one, `.state`, whose press goes to the next. The card of `@app/architecture_switches.js` beside them describes each option and says from when a press counts. It opens under the pointer, with the focus, or at the first tap of a finger, which changes nothing.
- Give every change an Undo, with `Changes` of `@app/changes.js`, in place of a question before it.
- Draw the HTML of a markdown file as GitHub draws it. Show a hidden comment or a script, too, as one muted, expandable line: GitHub hides them, and an agent reads them.

The user approves a file under review as a whole, by section, or by element of a section (a paragraph, a list item, a table row). `@app/context_gutter.js` places these controls:

- Put approvals at the left of the text and every other tool at the right, so the eye scans one column to see the work left.
- Give a ring one shape for each state: empty, a dash for a part approved, a check for all approved. A press approves the rest, and on a check takes the approval back.
- Keep the ring of each heading always in view, and show the ring and the tools of an element under the pointer, with the focus or after a tap: a ring beside each line would bury the text.
- Draw the gutter line only along the text still to review, and darken it along all the text a ring under the pointer or with the focus approves.
- Place the controls over the page, so the text stays still when they show.
- Count sections alone: a long list is one thing to review.
- Move with J and K to the next and the previous text to review. From a ring, → goes to its first element, ← to the node around it, ↑ and ↓ to the ones beside it. A approves and C comments on the current one.

## Do's and Don'ts

- Keep the focus on the same thing after a redraw, and give it back to the opener when a panel closes.
- Make every action reachable with the keyboard, and at least 44 px wide on a touch screen.
- Give each action one key throughout the app: ⌘K and / open the search, ⌘F finds in the open note, ⇧⌘F searches the text of all the notes, ⌘Z takes back the last change. Where the user types, a single letter is text, so the key there has modifiers: Comment is C on Context and ⌥⌘M on the KB screen.
- Check a change in light and in dark, at 1440 px and at 390 px.
