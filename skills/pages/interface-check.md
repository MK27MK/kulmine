# Checking an interface

The eye misses 1-3 px errors and motion that runs on every keystroke; `scripts/layout.js` and `scripts/motion.js` measure both.

1. **States.**
   - Show the Browser pane: a hidden page delays its frames.
   - Open the interface at 390, 720 and 1280 px.
   - Put it in each state: rest, open, empty, full, error, loading, long text.
   - When the pane drops the emulated width, load the page in a same-origin iframe of that width and run the scripts inside it.
2. **Layout.**
   - In each state run `scripts/layout.js` with the JavaScript tool, after `globalThis.uiRoot = '<selector>'` to audit one component.
   - Fix until it returns [].
   - Mark a deliberate exception with `data-ui-ignore="<rule>"` and a comment beside it with the reason.
3. **Motion.**
   - Run `scripts/motion.js` once per load.
   - Run `uiMotion.lint()`.
   - Wrap each open and close in `await uiMotion.pair(open, close)`.
   - Wrap each key the interface handles, each typing, hover and state change in `await uiMotion.record(trigger)`.
   - Fix every finding.
4. **Hover**, on each scroll position.
   - Take a screenshot.
   - Run `uiMotion.watch({ root: <the component>, frameWidth: <its coordinate-frame width> })` to get the path.
   - Hover every point of the path in order with the `computer` tool, in batches, waiting the seconds each point carries.
   - Run `uiMotion.stop()`.
   - Fix every flicker, jitter, shift, look (one element with two hover states) and stray (a hover state the pointer gives it from outside, such as from the gap between cells) it returns.
   - Add points only for a hover the path misses, such as one bound in JavaScript.
5. **Frames**, for each entrance and exit.
   - Run `await uiMotion.freeze(trigger, ms)` at 0, 25, 50 and 100 % of its duration and screenshot each frame.
   - Run `uiMotion.release()`.
   - Look for clipped content, a wrong state flashing and two things leading at once.
6. **Drag**, for every draggable object.
   - Run `uiMotion.watchDrag(<the object>)`.
   - Drag it with the `computer` tool's `left_click_drag` in each direction it moves and past its bounds.
   - Run `uiMotion.stopDrag()` and fix every drift it returns.
7. **Zoom** (`computer` zoom) at 2x into every container's corners and every row of controls, for the defects the scripts can't measure: an icon's optical weight, a crowded corner, a stray line, the contrast of text over an image or a gradient.
8. **Weakest point.** Name the weakest thing on screen in one sentence; if fixing it changes the feel of the interface, fix it and go back to step 2.
