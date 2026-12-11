---
name: ui-ux-design
description: Rules for the spacing, alignment and motion of an interface, with browser scripts that measure them, so defects are found by measurement instead of by eye. Use when designing, building, reviewing or polishing an interface, a component, an animation or a page with controls, and when implementing a prototype in the app; kulmine:pages uses it for every page.
---

# UI and UX design

The eye misses 1-3 px errors and motion that runs on every keystroke; the scripts in `scripts/` measure both.

## Scope

- Make a new interface simple, lovable and complete: every feature its core job needs, nothing beyond it, each finished to the level of the rest.
- Give each fact its own place (a column, a labelled field, a line of its own) or drop it; never chain facts into one line with `·`, `•` or `|`, because the reader must work out which fact is which.

## System

- Take spacing, radius, type sizes, durations and curves from the project's tokens when it has them; otherwise define them as CSS variables at the top of the file, before the first component.
- Space on a 4 px scale (4, 8, 12, 16, 20, 24, 32, 40, 48, 64); use 1-2 px only for hairlines and for optical nudges you can name.
- Use at most 5 type sizes and one family of radii.
- Name every duration and curve as a variable and use only those.

## Spacing and alignment

- Give one relationship one value everywhere: the same gap under every section header, the same padding and height on every row of a kind.
- Make the gap between groups at least twice the gap inside a group, so grouping needs no divider.
- Start every text in a container on one left edge: a row's text, the section label above it and the input's text share one x.
- Align an icon button to the content edge by its glyph, not by its hit area.
- Center text by its ink: the space above the capitals equals the space below the baseline. In a control set `line-height: 1` and size it with padding or height, because line height and font ascent add space you can't see.
- Center an icon on the cap height of the text beside it, not on the line box.
- Nest corners concentrically: inner radius = outer radius - inset.
- Treat two edges or values 1-3 px apart as a bug: make them equal, or make the difference deliberate (8 px or more).
- Give a surface one depth cue: a border, a shadow or a step in fill, not several.

## Motion

- Animate nothing triggered from the keyboard or by typing (an arrow-key highlight, a list resizing as you type, a tab switch): the new state shows on the next frame.
- Keep hover and press feedback at 100-150 ms, on the pointer rule only, so the same highlight stays instant from the keys.
- Keep durations in range: tooltip and dropdown 150-250 ms, modal, drawer and toast 200-300 ms, a move across the screen 300-400 ms.
- Run an exit 20-30 % shorter than its entrance, as a fade with at most a small move back toward its origin.
- Enter with a strong ease-out (`cubic-bezier(0.32, 0.72, 0, 1)`), exit with ease-in, and move what is already on screen with ease-in-out.
- Use springs without bounce for interface motion; bounce only an object that is thrown, dropped or caught.
- Enter from `scale(0.95)` and `opacity: 0`, scaling from the trigger; never from `scale(0)`.
- Animate only `transform` and `opacity`. A container whose size follows its content resizes instantly.
- Use transitions, not keyframes, for any state that can be toggled, so a reversal turns around from where it is.
- Move the content of a moving container with it, in one piece: no stagger inside a modal or a drawer.
- Lead with one motion at a time, and give paired parts (a modal and its backdrop) one duration and one curve.
- Gate hover motion with `@media (hover: hover) and (pointer: fine)`.
- Press buttons and chips to `scale(0.96)`; change the background of rows and wide surfaces instead.
- Make an element kept mounted for its exit `inert` with `pointer-events: none` while closed.
- Turn motion off under `prefers-reduced-motion: reduce`, with the same end states.
- Play no entrance for what is on screen when the page loads.

## Materials and type

- Make glass see-through: a translucent fill and a few px of blur, so what is behind stays readable; no heavy frost, and no scrim that dims or blurs the page behind it.
- Change color, never `font-weight`, on hover and selection: weight reflows the text.
- Set `font-variant-numeric: tabular-nums` on numbers that change.

## Implementing a prototype

- Reproduce an approved prototype 1:1: every element, state, value, text and motion.
- Differ from it only to fix a defect of the prototype or where the user asked, and list each difference with its reason in the report.
- Before writing code, list every element and state of the prototype, and check each one off in the app before calling the work done.
- Port the prototype's values as they are; when the design system lacks one, add it to the design system instead of rounding to the nearest token.
- Open the app and the prototype side by side at the same width and in the same state, compare their screenshots and the computed styles of matching elements (size, padding, font, color, radius, timing), and fix every difference.

## Check

1. Show the Browser pane (a hidden page delays its frames), open the interface at 390, 720 and 1280 px, and put it in each state: rest, open, empty, full, error, long text. When the pane drops the emulated width, load the page in a same-origin iframe of that width and run the scripts inside it.
2. In each state run `scripts/layout.js` with the JavaScript tool, after `globalThis.uiRoot = '<selector>'` to audit one component; fix until it returns []. Mark a deliberate exception with `data-ui-ignore="<rule>"` and a comment beside it with the reason.
3. Run `scripts/motion.js` once per load, then `uiMotion.lint()`, `await uiMotion.pair(open, close)` and `await uiMotion.record(trigger)` around every interaction: each key the interface handles, typing, hover, each state change. Fix every finding.
4. Run the hover test on each scroll position: take a screenshot, then `uiMotion.watch({ root: <the component>, frameWidth: <its coordinate-frame width> })` returns the path; hover every point of it in order with the `computer` tool, in batches, waiting the seconds a point carries, then `uiMotion.stop()`; fix every flicker, jitter, shift, look (one element with two hover states) and stray (a hover state the pointer gives it from outside, such as from the gap between cells) it returns. Add points only for a hover the path misses, such as one bound in JavaScript.
5. For each entrance and exit run `await uiMotion.freeze(trigger, ms)` at 0, 25, 50 and 100 % of its duration, screenshot each frame, then `uiMotion.release()`; look for clipped content, a wrong state flashing and two things leading at once.
6. Zoom (`computer` zoom) at 2x into every container's corners and every row of controls, for what the scripts can't measure: an icon's optical weight, a crowded corner, a stray line.
7. Name the weakest thing on screen in one sentence; if fixing it changes how the interface feels, fix it and go back to step 2.
