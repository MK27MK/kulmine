// Undo and Redo of the user's changes on Pages, Context, Architecture and Settings, with the question about the reason of each
// change, and the watch that shows the agent's changes to the files under review as they happen.
import {askReason} from "/reason_menu.js";
import {isInTextField, read, tellFailure, toast} from "/shared.js";

const POLL_MS = 3000;

/** The user's changes. `openPath()` is the path of the open file, `open(path, {key})` opens another at the section or the term
 * `key`, and `refresh()` reads the open one again after a change that failed. */
export class Changes {
  constructor({undoButton, redoButton, openPath, open, refresh}) {
    Object.assign(this, {undoButton, redoButton, openPath, open, refresh, done: [], undone: [], running: Promise.resolve()});
    undoButton.addEventListener("click", () => this.undo());
    redoButton.addEventListener("click", () => this.redo());
    addEventListener("keydown", event => this.onKey(event));
  }

  /** Makes a change of the user's: `run` makes it, now and on a redo, `takeBack` undoes it, `label` tells it. Both run with the
   * file at `path` open, at its changed section or term `key`. `run` returns the server's response, whose `correction` is the id of the correction the change makes, or
   * false when it changed nothing. `placeOf()` gives the box of the changed point, null once it is off the screen: the question
   * about the reason shows there, or at the place of the user's action. */
  make({label, run, takeBack, placeOf = () => null, path = this.openPath(), key = ""}) {
    const change = {label, run, takeBack, path, key};
    return this.runNext(async () => {
      const responseToChange = await run();
      if (responseToChange === false) return;
      this.keep(change);
      askReason(responseToChange?.correction, placeOf() && placeOf);
    });
  }

  /** Adds to the history a change the screen has already made, such as a sent comment. */
  keep(change) {
    this.done.push(change);
    this.undone.length = 0;
    toast(change.label, () => this.undo());
    this.drawButtons();
  }

  undo() { return this.step(this.done, this.undone, change => change.takeBack(), change => `Undone: ${change.label}`); }

  redo() { return this.step(this.undone, this.done, change => change.run(), change => `Redone: ${change.label}`); }

  /** Moves the last of `fromChanges` to `toChanges`, once `act` has made it or taken it back. A change whose `act` returns false
   * is final and leaves the history: its own toast has told why. */
  step(fromChanges, toChanges, act, labelOf) {
    return this.runNext(async () => {
      const change = fromChanges.at(-1), pressedButton = [this.undoButton, this.redoButton].find(button => button === document.activeElement);
      if (!change) return;
      if (change.path && change.path !== this.openPath()) await this.open(change.path, {key: change.key});
      const isFinal = await act(change) === false;
      // The file that opens takes the focus, and a second press belongs to the same button.
      pressedButton?.focus({preventScroll: true});
      fromChanges.pop();
      if (isFinal) return;
      toChanges.push(change);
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
    if (isInTextField(event)) return;
    event.preventDefault();
    if (pressedKey === "y" || event.shiftKey) this.redo();
    else this.undo();
  }
}

/** Runs `onChange` when the files, their approvals or their comments are no longer those of `version()`, while the page shows and
 * `isBusy()` is false. While `hasFailed()` says that the screen shows an error, it runs as soon as the server answers again. */
export function watchReview({version, isBusy = () => false, hasFailed, onChange}) {
  let isReading = false;
  setInterval(async () => {
    if (document.visibilityState !== "visible" || isReading || isBusy()) return;
    isReading = true;
    try {
      const {version: currentVersion} = await read("/api/review/version");
      if ((hasFailed() || currentVersion !== version()) && !isBusy()) await onChange();
    } catch { /* The server restarts: the next reading finds it. */ } finally { isReading = false; }
  }, POLL_MS);
}

/** Runs `retry` as soon as the server answers again, on a screen that shows an error while `hasFailed()` is true. */
export function watchFailure({hasFailed, retry}) {
  watchReview({version: () => "", isBusy: () => !hasFailed(), hasFailed, onChange: retry});
}
