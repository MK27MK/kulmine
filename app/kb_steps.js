// The two arrows of the knowledge base (KB) screen, as in Obsidian: back to the file read before, and forward again. The arrows
// pass over a deleted note and the list of a narrow window, and they still work after a visit to another screen.
//
// The files read in this tab stay in its session storage, in order. The browser's Navigation API could list them too, but the
// WebKit of macOS 26 leaves out the entries that `pushState` adds. Each entry of the browser's history says in its state:
// - `visit`: the stay on the KB screen that made it, from one load of the screen to the next;
// - `place`: its position among the entries of that visit;
// - `index`: its file in the list.
// An arrow moves in the browser's history when its file has an entry in the same visit, so that the browser's own Back agrees
// with it. Other screens may stand between two visits: there the arrow adds an entry.
import {toolHTML} from "/actions.js";

const STORAGE_KEY = "kulmine.kb.steps";
const DIRECTIONS = {stepBack: -1, stepForward: 1};

let fileIn = () => "";
/** Gives the arrows the reader of an address: `reader(hash)` returns the address of the file it opens, empty without one. */
export function readFilesWith(reader) { fileIn = reader; }

/** The files read, each as `{file, visit, place}`, and the index of the last one shown. */
function readSteps() {
  try { return JSON.parse(sessionStorage.getItem(STORAGE_KEY)) || {files: [], index: -1}; } catch { return {files: [], index: -1}; }
}

const keepSteps = steps => sessionStorage.setItem(STORAGE_KEY, JSON.stringify(steps));

/** Marks the files whose entries, from `place` on, have left the browser's history or may have. */
function forgetEntries(steps, visit, place) {
  for (const read of steps.files) if (read.visit === visit && read.place >= place) read.visit = "";
}

/** Ties `file` to the entry `entry` of the browser's history. When the entry's index holds another file, `file` goes after
 * the last file shown and replaces the rest of the list. */
function keepFile(steps, entry, file) {
  if (file && fileIn(steps.files[entry.index]?.file || "") !== file) {
    steps.files.length = steps.index + 1;
    entry.index = steps.files.length;
  }
  if (file) steps.files[entry.index] = {file, visit: entry.visit, place: entry.place};
  steps.index = entry.index;
  keepSteps(steps);
}

/** Takes the entry the browser shows now: after the load of the screen, or after a move in the history. */
export function arrive() {
  const steps = readSteps(), entry = history.state?.visit ? {...history.state} : {visit: String(Math.random()), place: 0, index: steps.index};
  keepFile(steps, entry, fileIn(location.hash));
  history.replaceState(entry, "", location.href);
}

/** Adds an entry to the browser's history for `file`, or for the list when `file` is empty. */
function addEntry(steps, file, index) {
  const {visit, place} = history.state, entry = {visit, place: place + 1, index};
  forgetEntries(steps, visit, entry.place);
  keepFile(steps, entry, file);
  history.pushState(entry, "", file || location.pathname);
}

/** Records that the user opens the file at the address `hash`, or the list when it is empty. */
export const open = hash => addEntry(readSteps(), hash, history.state.index);

/** Follows the open file to its new address. */
export function rename(hash) {
  const steps = readSteps(), read = steps.files[history.state?.index];
  if (read) read.file = hash;
  keepSteps(steps);
  history.replaceState(history.state, "", hash);
}

/** Another screen takes the place of the entries after this one, unless the user reached it with the browser's Back. */
export function leave() {
  if (!history.state?.visit) return;
  const steps = readSteps();
  forgetEntries(steps, history.state.visit, history.state.place + 1);
  keepSteps(steps);
}

/** The index of the nearest other file on the side of `action`, or -1. */
function indexFor(action, {files, index}) {
  const openFile = fileIn(files[index]?.file || "");
  for (let nearIndex = index + DIRECTIONS[action]; files[nearIndex]; nearIndex += DIRECTIONS[action]) {
    const file = fileIn(files[nearIndex].file);
    if (file && file !== openFile) return nearIndex;
  }
  return -1;
}

/** Goes to the file of an arrow. Returns its address when the screen has to open it: after a move in the browser's history the
 * screen hears a `popstate`. */
export function step(action) {
  const steps = readSteps(), index = indexFor(action, steps), read = steps.files[index], {visit, place} = history.state;
  if (!read) return "";
  if (read.visit === visit) {
    history.go(read.place - place);
    return "";
  }
  const file = fileIn(read.file);
  addEntry(steps, file, index);
  return file;
}

export function stepsHTML() {
  const steps = readSteps();
  return `<div class="steps">${Object.keys(DIRECTIONS).map(action => toolHTML(action, {attributes: {disabled: indexFor(action, steps) < 0}})).join("")}</div>`;
}

/** Dims each arrow of `pane` with nowhere to go, after a change of the files or of the history. */
export function updateSteps(pane) {
  const steps = readSteps();
  for (const action of Object.keys(DIRECTIONS)) {
    const arrow = pane.querySelector(`[data-act="${action}"]`);
    if (arrow) arrow.disabled = indexFor(action, steps) < 0;
  }
}
