// The preview of a note of the user's Obsidian vault, one for the whole page: `showNote` opens a note beside an element
// of the page, in a live-preview editor (note_editor.js). A click on the path opens a folder tree (folder_picker.js) to
// change the note's folder. A click on a link to another note opens that note in the same preview, and Back returns to
// the one before it, where the user left it.
// A note the vault lacks is only proposed until the save button or ⌘S writes it; from then on every edit and every move
// of the note reaches the vault as it happens.
import {closeOnEscape, icon, post} from "/shared.js";

const style = document.createElement("style");
style.textContent = `
.k-note { --k-enter: 140ms; --k-exit: 100ms; --k-ease-out: cubic-bezier(0.32, 0.72, 0, 1); }
.k-note { position: absolute; z-index: 50; width: min(440px, calc(100vw - 16px)); box-sizing: border-box; padding: 8px 12px 12px;
  display: grid; grid-template-rows: auto minmax(0, 1fr) auto; gap: 8px; min-height: 184px; background: var(--surface, #fff); color: var(--ink, var(--fg, #141414));
  border: 1px solid var(--line, #ddd); border-radius: 10px; box-shadow: 0 8px 28px rgb(0 0 0 / .14);
  font: 14px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; opacity: 0; transform: translateY(-4px);
  transition: opacity var(--k-exit) cubic-bezier(0.55, 0, 1, 0.45), transform var(--k-exit) cubic-bezier(0.55, 0, 1, 0.45); }
.k-note[hidden] { display: none; }
.k-note.k-open { opacity: 1; transform: none;
  transition: opacity var(--k-enter) var(--k-ease-out), transform var(--k-enter) var(--k-ease-out); }
/* The preview takes the focus only to stay open and to keep its keys: its controls show their own ring. */
.k-note:focus { outline: none; }
.k-note-head { display: flex; align-items: center; gap: 8px; margin: 0 -8px 0 0; }
.k-note-path { flex: 0 1 auto; min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 2px 4px; min-height: 40px;
  padding: 4px 8px; margin-left: -8px; border: 0; border-radius: 6px; background: none; color: var(--muted, #6b6b6b);
  font: inherit; font-size: 12px; line-height: 1.2; text-align: left; cursor: pointer; }
.k-note-head .k-note-icon { flex: none; display: grid; place-items: center; width: 40px; height: 40px; padding: 0; border: 0;
  border-radius: 8px; background: none; color: var(--ink, var(--fg, #141414)); cursor: pointer; }
.k-note-head .k-note-icon[hidden] { display: none; }
.k-note-back { margin-left: -8px; }
@media (hover: hover) and (pointer: fine) {
  .k-note-head button:hover:not(:disabled) { background: color-mix(in srgb, currentColor 8%, transparent); transition: background-color 120ms; }
}
.k-note-path[aria-expanded="true"] { background: color-mix(in srgb, currentColor 8%, transparent); }
.k-note-head button:disabled { cursor: default; }
.k-note-head button:focus-visible { outline: 2px solid var(--muted, #8a8a8a); outline-offset: -2px; }
.k-note-path .k-note-file { color: var(--ink, var(--fg, #141414)); font-weight: 600; }
.k-note-path i { font-style: normal; }
.k-note-path svg { width: 12px; height: 12px; margin-left: 2px; fill: none; stroke: currentColor; stroke-width: 2; }
.k-note-new { flex: none; padding: 0 4px; border: 1px solid var(--line, #ddd); border-radius: 4px; color: var(--muted, #6b6b6b);
  font-size: 12px; line-height: 18px; }
.k-note-new[hidden] { display: none; }
.k-note-later, .k-note-later[hidden] + .k-note-save { margin-left: auto; }
.k-note-later:not([hidden]) + .k-note-save { margin-left: -8px; }
.k-note-icon:active:not(:disabled) { transform: scale(.96); }
.k-note-save:disabled:not([aria-pressed="true"]) { opacity: .4; }
.k-note-icon svg { width: 22px; height: 22px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round;
  stroke-linejoin: round; }
.k-note-save[aria-pressed="true"] svg { fill: currentColor; }
.k-note-later[aria-pressed="true"] svg { fill: currentColor; stroke: none; }
.k-note-editor { min-height: 0; max-height: 50vh; display: grid; grid-template-rows: minmax(0, 1fr); cursor: text; }
.k-note-editor .cm-editor { min-height: 0; max-height: inherit; }
.k-note textarea { width: 100%; box-sizing: border-box; height: 100%; min-height: 0; resize: none; padding: 8px;
  border: 1px solid var(--line, #ddd); border-radius: 6px; background: var(--bg, transparent); color: inherit;
  font: 13px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
.k-note-status { margin: 0; font-size: 12px; color: var(--muted, #6b6b6b); }
.k-note-status:empty { display: none; }
@media (pointer: coarse) { .k-note-path { min-height: 44px; } .k-note-head .k-note-icon { width: 44px; height: 44px; } }
@media (prefers-reduced-motion: reduce) { .k-note, .k-note.k-open { transition: none; } }`;
document.head.append(style);

const preview = document.createElement("div");
preview.className = "k-note";
preview.hidden = true;
preview.tabIndex = -1;
preview.setAttribute("role", "dialog");
preview.innerHTML = `
<div class="k-note-head">
  <button type="button" class="k-note-icon k-note-back" data-key="⌘[" hidden>
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 12H5m6-6-6 6 6 6"/></svg></button>
  <button type="button" class="k-note-path" aria-haspopup="tree" aria-expanded="false" data-tip="Change folder"></button>
  <span class="k-note-new" hidden>new note</span>
  <button type="button" class="k-note-icon k-note-later" aria-label="Mark for later" hidden></button>
  <button type="button" class="k-note-icon k-note-save" data-tip="Save to vault" data-key="⌘S">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3.5h12v17l-6-4.6-6 4.6z"/></svg></button>
</div>
<div class="k-note-editor"></div>
<p class="k-note-status" role="status"></p>`;
document.body.append(preview);
const [backButton, pathButton, newLabel, laterButton, saveButton, editorBox, status] =
  ["back", "path", "new", "later", "save", "editor", "status"].map(name => preview.querySelector(`.k-note-${name}`));

// The connected vault. While there is none, `reason` tells the user why.
const vault = {name: "", folders: [], reason: "Loading the vault…"};
const addedFolders = [];
// One note per path, so that a term and a link leading to the same note share its text.
const noteByPath = new Map();
let n_of_notes = 0;

let current = null;
// The element of the page the preview belongs to, and the side of it the preview opened on.
let anchor = null;
let side = "";
// The notes the user came through, each with the place it was left at.
let trail = [];
let lastRequest = 0;
// A message about something other than the shown note: a link that cannot open, another note that failed to save.
let notice = "";
// The page's marks for later, {isMarked, toggle} by a term's link, once offerMarks gives them.
let marks = null;
let hideTimer = 0;
let picker = null;
let forgetEscape = null;

const AUTOSAVE_DELAY_MS = 600;
const SLOW_ANSWER_MS = 300;
const folderOf = path => path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
const fileOf = path => path.slice(path.lastIndexOf("/") + 1);
const nameOf = note => note.breadcrumb.at(-1);
const hasEdits = note => note.draft !== note.loaded;
const isWritten = note => note.exists && !hasEdits(note) && !note.movedFrom;

// ---- The notes.
/** A note not yet looked up in the vault, with the text proposed for it. `loaded` is its text when it was last read or
 * written, `draft` the one in the editor; `links` are the page's links that lead to it. */
export function newNote(name, text = "", links = []) {
  return {id: ++n_of_notes, path: null, exists: false, url: null, breadcrumb: [name], loaded: text, draft: text, links,
    movedFrom: null, message: "", timer: 0, isWriting: false, isWriteQueued: false};
}

/** Look each `{name, aliases, folder, note}` up in the vault and give its note the path it has there, or would get. */
export async function placeNotes(entries) {
  try {
    const answer = await post("/api/vault/terms", {terms: entries.map(({name, aliases, folder}) => ({name, aliases, folder}))});
    if (answer.vault === null) vault.reason = "No Obsidian vault connected: connect one in kulmine's web app to save notes.";
    else {
      Object.assign(vault, {name: answer.name || "Vault", folders: answer.folders || [], reason: ""});
      answer.terms.forEach((found, index) => { entries[index].note = settle(entries[index].note, found); });
    }
  } catch {
    vault.reason = "Open this page with `kulmine open` to save notes to your Obsidian vault.";
  }
  render();
}

// Gives `note` the vault's answer `{path, exists, content, url, breadcrumb}`, and returns the page's one note at that
// path. Text still on its way to the vault stays.
function settle(note, found) {
  const known = noteByPath.get(found.path);
  if (known && known !== note) known.links.push(...note.links);
  else {
    noteByPath.set(found.path, note);
    Object.assign(note, {path: found.path, breadcrumb: found.breadcrumb});
  }
  const kept = known || note;
  if (!hasEdits(kept) && !kept.movedFrom) {
    Object.assign(kept, {exists: found.exists, url: found.url});
    if (found.exists) Object.assign(kept, {path: found.path, breadcrumb: found.breadcrumb, loaded: found.content, draft: found.content});
  }
  showLinks(kept);
  if (current === note || current === kept) {
    current = kept;
    if (editor) editor.replace(kept.draft);
  }
  return kept;
}

function showLinks(note) {
  for (const link of note.links) {
    link.dataset.exists = String(note.exists);
    if (note.exists) link.href = note.url;
  }
}

// ---- The editor: the live preview, or a plain textarea when its modules cannot load (offline, a blocked CDN).
let editor = null;
import("/note_editor.js").then(({createNoteEditor}) => createNoteEditor({
  parent: editorBox, label: "Note", onChange: typed, onSave: save, onLink: follow,
  // The vault serves the images a note embeds, found from the note's path as Obsidian finds them.
  resolveImage: target => current
    ? `/api/vault/file?note=${encodeURIComponent(current.path)}&target=${encodeURIComponent(target)}` : "",
})).catch(plainEditor).then(created => {
  editor = created;
  if (current) editor.show(current.id, current.draft);
});

function plainEditor() {
  const textarea = document.createElement("textarea");
  textarea.setAttribute("aria-label", "Note");
  textarea.spellcheck = true;
  editorBox.append(textarea);
  textarea.addEventListener("input", () => typed(textarea.value));
  textarea.addEventListener("keydown", event => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      save();
    }
  });
  return {
    show: (_, text) => { textarea.value = text; return true; },
    replace: text => { if (textarea.value !== text) textarea.value = text; },
    place: () => null,
    focus: () => textarea.focus(),
    refresh: () => {},
  };
}

function typed(text) {
  if (!current || current.draft === text) return;
  current.draft = text;
  current.message = notice = "";
  // An edit of a note in the vault is written after a short pause in the typing; a new note waits for the save button.
  if (current.exists) {
    const note = current;
    clearTimeout(note.timer);
    note.timer = setTimeout(() => write(note), AUTOSAVE_DELAY_MS);
  }
  render();
}

// ---- The preview's place and content.
function render() {
  if (!current) return;
  preview.setAttribute("aria-label", `Note: ${nameOf(current)}`);
  pathButton.replaceChildren(...current.breadcrumb.flatMap((part, index) => {
    const span = document.createElement("span");
    span.textContent = part;
    if (index === current.breadcrumb.length - 1) span.className = "k-note-file";
    if (index === 0) return [span];
    const separator = document.createElement("i");
    separator.textContent = "›";
    return [separator, span];
  }));
  if (current.path) pathButton.insertAdjacentHTML("beforeend", '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.5 6 7.5l3-3"/></svg>');
  pathButton.disabled = !current.path;
  pathButton.setAttribute("aria-label", current.path
    ? `Folder: ${folderOf(current.path) || vault.name}. Change folder` : current.breadcrumb.join(" › "));
  newLabel.hidden = !current.path || current.exists;
  backButton.hidden = !trail.length;
  if (trail.length) {
    backButton.dataset.tip = `Back to ${nameOf(trail.at(-1).note)}`;
    backButton.setAttribute("aria-label", backButton.dataset.tip);
  }
  // The mark is the term's: a note reached through a link has none.
  laterButton.hidden = !marks || trail.length > 0 || !anchor.matches("a.k-term");
  if (!laterButton.hidden) {
    const isMarked = marks.isMarked(anchor);
    laterButton.innerHTML = icon(isMarked ? "marked" : "later");
    laterButton.setAttribute("aria-pressed", String(isMarked));
    laterButton.dataset.tip = isMarked ? "Remove the mark" : "Mark for later";
  }
  // A note in the vault stays saved: its edits are written as they happen, so the button never asks for a save again.
  saveButton.setAttribute("aria-pressed", String(current.exists));
  saveButton.disabled = !current.path || current.exists;
  saveButton.setAttribute("aria-label", current.exists ? "Saved in the vault" : "Save to vault");
  status.textContent = notice || current.message || (current.path ? "" : vault.reason);
}

const GAP = 6;
const WINDOW_EDGE = 8;

function place() {
  const box = anchor.getBoundingClientRect();
  const left = Math.min(Math.max(WINDOW_EDGE, box.left), document.documentElement.clientWidth - preview.offsetWidth - WINDOW_EDGE);
  preview.style.left = `${left + scrollX}px`;
  preview.style.top = `${(side === "below" ? box.bottom + GAP : box.top - preview.offsetHeight - GAP) + scrollY}px`;
}

// The side is chosen once, when the preview opens, with its height kept inside the window: from then on the preview
// grows away from its element and never jumps to the other side of it.
function placeAnew() {
  preview.style.minHeight = preview.style.maxHeight = "";
  const box = anchor.getBoundingClientRect();
  const height = preview.offsetHeight;
  const roomBelow = innerHeight - box.bottom - GAP - WINDOW_EDGE;
  const roomAbove = box.top - GAP - WINDOW_EDGE;
  side = height <= roomBelow || roomAbove < Math.min(height, roomBelow) ? "below" : "above";
  preview.style.maxHeight = `${side === "below" ? roomBelow : roomAbove}px`;
  place();
}

/** Open `note` beside `element`. */
export function showNote(note, element) {
  clearTimeout(hideTimer);
  if (anchor && anchor !== element) anchor.setAttribute("aria-expanded", "false");
  if (picker && current !== note) picker.close();
  if (preview.hidden) forgetEscape = closeOnEscape(hideAndReturn);
  anchor = element;
  current = note;
  trail = [];
  notice = "";
  preview.hidden = false;
  if (editor) editor.show(note.id, note.draft);
  render();
  placeAnew();
  element.setAttribute("aria-expanded", "true");
  requestAnimationFrame(() => preview.classList.add("k-open"));
}

export function hideNote() {
  clearTimeout(hideTimer);
  if (preview.hidden) return;
  forgetEscape();
  if (picker) picker.close();
  preview.classList.remove("k-open");
  preview.hidden = true;
  anchor.setAttribute("aria-expanded", "false");
}

function hideAndReturn() {
  const wasInUse = isInUse();
  hideNote();
  if (wasInUse) anchor.focus({preventScroll: true});
}

/** Lets the user mark a term for later from its note, and shows the marks as they are now: `offered` is
 * `{isMarked(link), toggle(link)}`. */
export function offerMarks(offered) {
  marks = offered;
  render();
}

export const isShownBeside = element => !preview.hidden && anchor === element;
/** Whether the user is working in the preview: it then stays open wherever the pointer goes. */
export const isInUse = () => !preview.hidden && preview.contains(document.activeElement);
export const focusEditor = () => { if (editor) editor.focus(); };

// ---- From note to note.
// Opens the note of a link in the shown note. The preview keeps at least its size, so nothing moves under the pointer.
async function follow({target, part}, byKey) {
  const from = current;
  const request = ++lastRequest;
  // With the focus inside, the preview waits for a slow answer wherever the pointer goes.
  if (!byKey) preview.focus({preventScroll: true});
  // `[[#Heading]]` leads to a part of the note it is in.
  if (!target) return moveTo(from, byKey, {part});
  if (vault.reason) return say(vault.reason);
  const slow = setTimeout(() => say(`Opening ${target}…`), SLOW_ANSWER_MS);
  const answer = await post("/api/vault/link", {target, note: from.path})
    .catch(error => ({refused: `Not opened: ${error.message}`}));
  clearTimeout(slow);
  if (request !== lastRequest || current !== from || preview.hidden) return;
  if (answer.refused) return say(answer.refused);
  moveTo(settle(newNote(target), answer), byKey, {part});
}

function moveTo(note, byKey, view) {
  trail.push({note: current, place: editor.place()});
  turnTo(note, byKey, view);
}

function back(byKey) {
  const last = trail.pop();
  if (last) turnTo(last.note, byKey, {place: last.place});
}

function turnTo(note, byKey, view) {
  // The user's text is written before they leave the note, without waiting for the pause.
  if (current.timer) write(current);
  if (picker) picker.close();
  const isTypingKept = byKey && editorBox.contains(document.activeElement);
  preview.style.minHeight = `${preview.offsetHeight}px`;
  current = note;
  notice = "";
  if (!editor.show(note.id, note.draft, view)) notice = `This note has no “${view.part.split("#").at(-1)}”.`;
  render();
  place();
  if (isTypingKept) editor.focus("cursor");
  else preview.focus({preventScroll: true});
}

function say(text) {
  notice = text;
  render();
}

// ---- Saving.
// ⌘S on a note in the vault writes the pending edit at once.
function save() {
  const note = current;
  if (!note || !note.path) return;
  if (!note.exists) {
    if (note.isWriting) return;
    saveButton.disabled = true;
    status.textContent = "Saving…";
  }
  write(note);
}

const writeRequest = note => ({path: note.path, content: note.draft, base: note.exists ? note.loaded : null, from: note.movedFrom || ""});

// One write at a time per note: an edit made while a write is under way goes out when it ends, against the content that
// write left, so the vault's check for changes made elsewhere never trips on the page's own writes.
async function write(note) {
  clearTimeout(note.timer);
  note.timer = 0;
  if (note.isWriting) { note.isWriteQueued = true; return; }
  if (!note.path || isWritten(note)) return;
  const wasNew = !note.exists;
  const {movedFrom} = note;
  note.isWriting = true;
  try {
    const answer = await post("/api/vault/note", writeRequest(note));
    if (movedFrom) noteByPath.delete(movedFrom);
    noteByPath.set(answer.path, note);
    Object.assign(note, {exists: true, url: answer.url, path: answer.path, breadcrumb: answer.breadcrumb,
      loaded: answer.content, movedFrom: null});
    if (note === current && movedFrom) editor.refresh();
    showLinks(note);
    // A write that goes through clears the error of an earlier one.
    note.message = wasNew ? "Saved in the vault." : movedFrom ? "Moved in the vault." : "";
  } catch (error) {
    note.message = `Not saved: ${error.message}`;
    // The user may have moved on to another note by now.
    if (note !== current) notice = `${nameOf(note)} is not saved: ${error.message}`;
    note.isWriteQueued = false;
  }
  note.isWriting = false;
  if (note.isWriteQueued) {
    note.isWriteQueued = false;
    write(note);
  }
  render();
}

// Leaving the page writes the edits still waiting for the pause.
addEventListener("pagehide", () => {
  for (const note of new Set(noteByPath.values())) {
    if (!note.timer || note.isWriting || isWritten(note)) continue;
    clearTimeout(note.timer);
    post("/api/vault/note", writeRequest(note), {keepalive: true});
  }
});

// ---- The folder tree behind the path.
async function openPicker(animate) {
  if (!current || !current.path || picker) return;
  const note = current;
  const {openFolderPicker} = await import("/folder_picker.js");
  if (current !== note || preview.hidden) return;
  pathButton.setAttribute("aria-expanded", "true");
  picker = openFolderPicker({
    container: preview, top: pathButton.offsetTop + pathButton.offsetHeight + 4, animate,
    folders: vault.folders, added: addedFolders, current: folderOf(note.path), vaultName: vault.name,
    onChoose: folder => {
      const path = folder ? `${folder}/${fileOf(note.path)}` : fileOf(note.path);
      if (path === note.path) return;
      // An existing note moves when it is saved; an unsaved one just goes elsewhere.
      if (note.exists) {
        const original = note.movedFrom || note.path;
        note.movedFrom = path === original ? null : original;
      }
      noteByPath.set(path, note);
      Object.assign(note, {path, breadcrumb: path.replace(/\.md$/, "").split("/"), message: ""});
      // The note's images are found from its folder, the new one now.
      if (note === current) editor.refresh();
      // A note in the vault moves at once, like its edits.
      if (note.exists) write(note);
      render();
    },
    onClose: () => {
      picker = null;
      pathButton.setAttribute("aria-expanded", "false");
      if (!preview.hidden) pathButton.focus({preventScroll: true});
    },
  });
}

// ---- Events.
const isNear = target => target instanceof Node && (preview.contains(target) || Boolean(anchor) && anchor.contains(target));
document.addEventListener("pointerover", event => { if (isNear(event.target)) clearTimeout(hideTimer); });
document.addEventListener("pointerout", event => {
  if (event.pointerType !== "mouse" || preview.hidden || !isNear(event.target) || isNear(event.relatedTarget)) return;
  if (!isInUse()) hideTimer = setTimeout(hideNote, 300);
});
// The keyboard leaves the preview by going to another element of the page.
document.addEventListener("focusout", event => {
  if (isNear(event.target) && event.relatedTarget && !isNear(event.relatedTarget)) hideNote();
});
// Closing on pointerdown sees the target before the editor redraws it: a click on a formula swaps it for its source. A
// press on another element that opens the preview moves it there instead.
document.addEventListener("pointerdown", event => {
  if (!isNear(event.target) && !event.target.closest('[aria-haspopup="dialog"]')) hideNote();
});
// ⌘[ goes back, by the key's place too, for the keyboards that have no `[` there. It never leaves the page: with no note
// to go back to it is the editor's own key, which takes one indent away.
preview.addEventListener("keydown", event => {
  if (!(event.metaKey || event.ctrlKey) || event.altKey || event.key !== "[" && event.code !== "BracketLeft") return;
  if (!trail.length && editorBox.contains(event.target)) return;
  event.preventDefault();
  event.stopPropagation();
  back(true);
}, {capture: true});
// A click from the keyboard has no pointer behind it (`detail` 0).
backButton.addEventListener("click", event => {
  const byKey = event.detail === 0;
  back(byKey);
  if (byKey && trail.length) backButton.focus();
});
laterButton.addEventListener("click", () => marks.toggle(anchor));
saveButton.addEventListener("click", save);
// The tree a key opens shows at once, unanimated.
pathButton.addEventListener("click", event => picker ? picker.close() : openPicker(event.detail > 0));
addEventListener("resize", () => { if (!preview.hidden) placeAnew(); });
// A preview above its element grows upwards: an image that arrives late or a longer text never covers the element.
new ResizeObserver(() => { if (!preview.hidden && side === "above") place(); }).observe(preview);
