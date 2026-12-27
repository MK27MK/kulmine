// The changes to the files under review, on the Context and the Architecture screens: the user's, one after the other with the
// way back from each, and the agent's, read as they happen.
import {read, toast} from "/shared.js";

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
   * file at `path` open. A `run` that answers false changed nothing. */
  make({label, run, takeBack, path = this.openPath()}) {
    const change = {label, run, takeBack, path};
    return this.runNext(async () => {
      if (await run() === false) return;
      this.done.push(change);
      this.undone.length = 0;
      toast(label, () => this.undo());
    });
  }

  undo() { return this.step(this.done, this.undone, change => change.takeBack(), change => `Undone: ${change.label}`); }

  redo() { return this.step(this.undone, this.done, change => change.run(), change => change.label); }

  /** Moves the last of `fromChanges` to `toChanges`, once `act` has made it or taken it back. */
  step(fromChanges, toChanges, act, labelOf) {
    return this.runNext(async () => {
      const change = fromChanges.at(-1);
      if (!change) return;
      if (change.path && change.path !== this.openPath()) await this.open(change.path);
      await act(change);
      toChanges.push(fromChanges.pop());
      toast(labelOf(change));
    });
  }

  /** Runs one step after the ones before it. A step that fails says why and leaves the history as it was. */
  runNext(step) {
    this.running = this.running.then(step).catch(async error => {
      toast(error.message);
      await this.refresh().catch(() => { /* The toast has told the reason. */ });
    }).then(() => {
      this.undoButton.disabled = !this.done.length;
      this.redoButton.disabled = !this.undone.length;
    });
    return this.running;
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
