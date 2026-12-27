// Undo and Redo of the user's changes on Home, Context, Architecture and Settings, with the question about the reason of each
// change, and the watch that shows the agent's changes to the files under review as they happen.
import {askReason} from "/reason_menu.js";
import {read, tellFailure, toast} from "/shared.js";

const POLL_MS = 3000;

/** The user's changes. `openPath()` is the path of the open file, `open(path)` opens another, and `refresh()` reads the open one
 * again after a change that failed. */
export class Changes {
  constructor({undoButton, redoButton, openPath, open, refresh}) {
    Object.assign(this, {undoButton, redoButton, openPath, open, refresh, done: [], undone: [], running: Promise.resolve()});
    undoButton.addEventListener("click", () => this.undo());
    redoButton.addEventListener("click", () => this.redo());
    addEventListener("keydown", event => this.onKey(event));
  }

  /** Makes a change of the user's: `run` makes it, now and on a redo, `takeBack` undoes it, `label` tells it. Both run with the
   * file at `path` open. `run` returns the server's response, whose `correction` is the id of the correction the change makes, or
   * false when it changed nothing. `placeOf()` gives the box of the changed point, null once it is off the screen: the question
   * about the reason shows there, or at the place of the user's action. */
  make({label, run, takeBack, placeOf = () => null, path = this.openPath()}) {
    const change = {label, run, takeBack, path};
    return this.runNext(async () => {
      const responseToChange = await run();
      if (responseToChange === false) return;
      this.done.push(change);
      this.undone.length = 0;
      toast(label, () => this.undo());
      askReason(responseToChange?.correction, placeOf() && placeOf);
    });
  }

  undo() { return this.step(this.done, this.undone, change => change.takeBack(), change => `Undone: ${change.label}`); }

  redo() { return this.step(this.undone, this.done, change => change.run(), change => `Redone: ${change.label}`); }

  /** Moves the last of `fromChanges` to `toChanges`, once `act` has made it or taken it back. */
  step(fromChanges, toChanges, act, labelOf) {
    return this.runNext(async () => {
      const change = fromChanges.at(-1);
      if (!change) return;
      if (change.path && change.path !== this.openPath()) await this.open(change.path);
      await act(change);
      toChanges.push(fromChanges.pop());
      toast(labelOf(change));
      askReason("");
    });
  }

  /** Runs one step after the ones before it. A step that fails says why and leaves the history as it was. */
  runNext(step) {
    this.running = this.running.then(step).catch(async error => {
      tellFailure(error);
      await this.refresh().catch(() => { /* The toast has told the reason. */ });
    }).then(() => this.drawButtons());
    return this.running;
  }

  /** Disables Undo and Redo when their stack is empty. The focus moves to the other button, since a disabled one loses it. */
  drawButtons() {
    const {undoButton, redoButton, done, undone} = this, focused = document.activeElement;
    undoButton.disabled = !done.length;
    redoButton.disabled = !undone.length;
    if (focused === undoButton && undoButton.disabled) redoButton.focus();
    else if (focused === redoButton && redoButton.disabled) undoButton.focus();
  }

  onKey(event) {
    const pressedKey = event.key.toLowerCase();
    if (event.isComposing || event.defaultPrevented || !(event.metaKey || event.ctrlKey) || !["z", "y"].includes(pressedKey)) return;
    // A text field undoes its own typing.
    if (event.target.closest?.("input:not([type=checkbox]), textarea, [contenteditable]")) return;
    event.preventDefault();
    if (pressedKey === "y" || event.shiftKey) this.redo();
    else this.undo();
  }
}

/** Runs `onChange` when the files, their approvals or their comments are no longer those of `version()`, while the page shows and
 * `isBusy()` is false. */
export function watchReview({version, isBusy = () => false, onChange}) {
  setInterval(async () => {
    if (document.visibilityState !== "visible" || isBusy()) return;
    try {
      const {version: currentVersion} = await read("/api/review/version");
      if (currentVersion !== version() && !isBusy()) await onChange();
    } catch { /* The server restarts: the next reading finds it. */ }
  }, POLL_MS);
}
