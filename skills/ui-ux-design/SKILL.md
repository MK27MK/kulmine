---
name: ui-ux-design
description: Rules for the spacing, alignment, type and motion of an interface, with browser scripts that measure them, so defects are found by measurement instead of by eye. Use when designing, building, reviewing or polishing an interface, a component, an animation or a page with controls, and when implementing a prototype in the app; kulmine:pages uses it for every page.
---

# UI and UX design

The eye misses 1-3 px errors and motion that runs on every keystroke; the scripts in `scripts/` measure both.

## Scope

- Make a new interface simple, lovable and complete: every feature its core job needs, nothing beyond it, each finished to the level of the rest.
- Give each fact its own place (a column, a labelled field, a line of its own) or drop it; never chain facts into one line with `·`, `•` or `|`, because the reader must work out which fact is which.

## System

- Take spacing, radius, type sizes, durations and curves from the project's tokens when it has them; otherwise define them as CSS variables at the top of the file, before the first component.
- Space on a 4 px scale (4, 8, 12, 16, 20, 24, 32, 40, 48, 64); use smaller steps only for hairlines (1-2 px) and for the optical corrections below.
- Use at most 5 type sizes and one family of radii.
- Name every duration and curve as a variable and use only those.

## Spacing and alignment

- Give one relationship one value everywhere: the same gap under every section header, the same padding and height on every row of a kind.
- Make the gap between groups at least twice the gap inside a group, so grouping needs no divider.
- Start every text in a container on one left edge: a row's text, the section label above it and the input's text share one x.
- Align an icon button to the content edge by its glyph, not by its hit area.
- Center text by its ink: the space above the capitals equals the space below the baseline. In a control set `line-height: 1` and size it with padding or height, because line height and font ascent add space you can't see.
- Center an icon on the cap height of the text beside it, not on the line box.
- Give the icon side of a button with an icon and a label 2-3 px less padding, and move a play triangle 2 px toward its point; mark each with `data-ui-ignore="grid inset"`, because equal numbers look unequal there.
- Fix an asymmetric icon in its SVG, not with padding.
- Nest corners concentrically: inner radius = outer radius - inset.
- Treat two edges or values 1-3 px apart as a bug: make them equal, make the difference deliberate (8 px or more), or make it one of the optical corrections above.
- Give a surface one depth cue: a border, a shadow or a step in fill, not several.
- Make every target at least 40×40 px with a pointer and 44×44 px on touch, enlarging a small visual with a centered pseudo-element (`width: max(100%, 44px)`), never the visual itself.
- Shrink two hit areas that would overlap equally, never below 24 px.
- Give images, skeletons and content that loads later fixed dimensions or an `aspect-ratio`, and reserve the space of a message before it appears, so nothing below it jumps.
- Resolve the state before the first render: never render a default and correct it a moment later (a bookmark icon that turns from empty to filled when the fetch lands).

## Motion

- Animate nothing triggered from the keyboard or by typing (an arrow-key highlight, a list resizing as you type, a tab switch): the new state shows on the next frame.
- Keep hover and press feedback at 100-150 ms, on the pointer rule only, so the same highlight stays instant from the keys.
- Keep durations in range: tooltip 125 ms, dropdown 150-250 ms, modal, drawer and toast 200-300 ms, a move across the screen 300-400 ms.
- Run an exit 20-30 % shorter than its entrance, as a fade with at most a small move back toward its origin.
- Send an element whose arrival is the point (a drawer, a sheet, a swiped card) out the way it came, all the way past its edge, instead of fading it: a drawer 280 ms in and 200 ms out.
- Enter with ease-out `cubic-bezier(0.32, 0.72, 0, 1)`, exit with ease-in `cubic-bezier(0.55, 0, 1, 0.45)`, and move what is already on screen with ease-in-out `cubic-bezier(0.77, 0, 0.175, 1)`.
- Never use the bare `ease-out` or `ease-in-out` keywords on motion that moves or scales.
- Use `linear` only where the motion is time itself (a spinner, a countdown).
- Use springs without bounce for interface motion; bounce only an object that is thrown, dropped or caught.
- Enter from `scale(0.95)`-`scale(0.97)` and `opacity: 0`, scaling from the trigger; never from `scale(0)`.
- Animate only `transform` and `opacity`, plus `grid-template-rows` for an expander. A container whose size follows its content resizes instantly.
- Open an expander with the rows of a one-cell grid, `grid-template-rows: 0fr` to `1fr`, ease-in-out, 250 ms open and 190 ms closed, with its content `inert` while closed.
- Use transitions, not keyframes, for any state that can be toggled, so a reversal turns around from where it is.
- Move the content of a moving container with it, in one piece: no stagger inside a modal or a drawer.
- Stagger copies of one element 30-50 ms apart and only the first 6, and distinct pieces of a section (heading, copy, actions) 80-100 ms apart.
- Lead with one motion at a time, and give paired parts (a modal and its backdrop) one duration and one curve.
- Replace an element in place (a label becoming a spinner, a copy icon becoming a check) by animating the old and the new one at once, stacked in one grid cell.
- Swap icons from `scale(0.3)` to 1 with opacity and a blur from 3 px to 0, on a spring without bounce of 0.35 s.
- Delay and animate only the first tooltip of a group; while one is open, show its neighbour at once, with no delay and no animation.
- Disable the trigger of an action that waits for the server (a submit, a payment) on the frame it is pressed.
- Show a pending spinner only after 300 ms and keep it at least 500 ms once shown.
- Stack an async button's label, spinner and check in one grid cell, so its width never changes, and announce the result in an `aria-live` region.
- Shake a field rejected on submit (`translateX` 0, -10, 10, -6, 6, -3, 0 px over 360 ms), focus it and show the message beside it; never on blur.
- Switch the theme with a class on the root that sets `transition: none !important` for the frame of the switch, removed after two `requestAnimationFrame`.
- Gate hover motion with `@media (hover: hover) and (pointer: fine)`.
- Press buttons and chips to `scale(0.96)`; change the background of rows and wide surfaces instead.
- Make an element kept mounted for its exit `inert` with `pointer-events: none` while closed.
- Turn motion off under `prefers-reduced-motion: reduce`, with the same end states.
- Keep spinners and progress bars moving under `prefers-reduced-motion: reduce`: a frozen spinner reads as a hang.
- Play no entrance for what is on screen when the page loads.

## Dragging

- Keep a dragged object under the pointer, at the point where it was grabbed, along the axes it can move and within its bounds: people move objects by grabbing them, not by telekinesis.
- Write a dragged object's position as `transform` on every `pointermove`, with pointer capture, no transition or easing, and outside framework state, so it keeps up with a fast drag.
- Carry the release velocity into a spring.
- Snap a click on a track to the nearest step (10 % on a slider).
- Past a bound, after a 12 px dead zone, stretch with diminishing returns toward a 64 px ceiling.

## Materials and type

- Make glass see-through: a translucent fill and a few px of blur, so what is behind stays readable; no heavy frost, and no scrim that dims or blurs the page behind it.
- Keep text at a contrast of at least 4.5:1, and large text (24 px, or 18.7 px bold) and icons at least 3:1, against the background actually behind them.
- Keep a visible focus ring on every control, in a neutral color, never the brand accent.
- Change color, never `font-weight`, on hover and selection: weight reflows the text.
- Set `font-variant-numeric: tabular-nums` on numbers that change.
- Set `text-wrap: balance` on headings and `text-wrap: pretty` on body text.
- Keep body text at 45-75 characters a line.
- Track uppercase text +0.08em, text of 28-47 px -0.01em, and text from 48 px -0.022em.

## Implementing a prototype

- Reproduce an approved prototype 1:1: every element, state, value, text and motion.
- Differ from it only to fix a defect of the prototype or where the user asked, and list each difference with its reason in the report.
- Before writing code, list every element and state of the prototype, and check each one off in the app before calling the work done.
- Port the prototype's values as they are; when the design system lacks one, add it to the design system instead of rounding to the nearest token.
- Open the app and the prototype side by side at the same width and in the same state, compare their screenshots and the computed styles of matching elements (size, padding, font, color, radius, timing), and fix every difference.

## Check

1. Show the Browser pane (a hidden page delays its frames), open the interface at 390, 720 and 1280 px, and put it in each state: rest, open, empty, full, error, loading, long text. When the pane drops the emulated width, load the page in a same-origin iframe of that width and run the scripts inside it.
2. In each state run `scripts/layout.js` with the JavaScript tool, after `globalThis.uiRoot = '<selector>'` to audit one component; fix until it returns []. Mark a deliberate exception with `data-ui-ignore="<rule>"` and a comment beside it with the reason.
3. Run `scripts/motion.js` once per load, then `uiMotion.lint()`, `await uiMotion.pair(open, close)` and `await uiMotion.record(trigger)` around every interaction: each key the interface handles, typing, hover, each state change. Fix every finding.
4. Run the hover test on each scroll position: take a screenshot, then `uiMotion.watch({ root: <the component>, frameWidth: <its coordinate-frame width> })` returns the path; hover every point of it in order with the `computer` tool, in batches, waiting the seconds a point carries, then `uiMotion.stop()`; fix every flicker, jitter, shift, look (one element with two hover states) and stray (a hover state the pointer gives it from outside, such as from the gap between cells) it returns. Add points only for a hover the path misses, such as one bound in JavaScript.
5. For each entrance and exit run `await uiMotion.freeze(trigger, ms)` at 0, 25, 50 and 100 % of its duration, screenshot each frame, then `uiMotion.release()`; look for clipped content, a wrong state flashing and two things leading at once.
6. For every draggable object run `uiMotion.watchDrag(<the object>)`, drag it with the `computer` tool's `left_click_drag` in each direction it moves and past its bounds, then `uiMotion.stopDrag()`; fix every drift it returns.
7. Zoom (`computer` zoom) at 2x into every container's corners and every row of controls, for what the scripts can't measure: an icon's optical weight, a crowded corner, a stray line, the contrast of text over an image or a gradient.
8. Name the weakest thing on screen in one sentence; if fixing it changes how the interface feels, fix it and go back to step 2.
