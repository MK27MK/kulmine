// The preview of a note of the user's KB, one for the whole page: `showNote` opens a note beside an element
// of the page, in a live-preview editor (note_editor.js). A click on the path opens a folder tree (folder_picker.js) to
// change the note's folder, and the toast about a move brings the note back. A click on a link to another note opens that
// note in the same preview, and Back returns to the one before it, where the user left it.
// A note the KB lacks is only proposed until the save button or ⌘S writes it; from then on every edit and every move
// of the note reaches the KB as it happens. A passage of the page opens under a title the user can change. When the
// KB has a note with that title, the passage goes at its end, and there too the user's save writes it.
import {iconHTML, rich, toolHTML} from "/actions.js";
import {addStyle, attach, closeOnEscape, post, showMark, toast} from "/shared.js";

// The editor stays out of `.k-ui`: the reset there would undo the editor's own styles.
addStyle(`
  .k-note-head { display: flex; align-items: center; margin: 0 -8px; }
  .k-note-head :focus-visible { outline-offset: -2px; }
  .k-note-path { flex: 0 1 auto; min-width: 0; min-height: 40px; display: flex; flex-wrap: wrap; align-items: center; gap: 0 4px;
    padding: 4px 8px; border: 0; border-radius: 8px; background: none; color: var(--k-muted); font-size: 12px; line-height: 16px;
    overflow-wrap: anywhere; cursor: pointer; }
  .k-note-path:disabled { cursor: default; }
  .k-note-path[aria-expanded="true"] { background: color-mix(in srgb, currentColor 8%, transparent); }
  .k-note-path svg { width: 16px; height: 16px; transform: rotate(90deg); }
  .k-note-file { color: var(--k-ink); font-weight: 600; }
  .k-note-new { flex: none; margin-left: 4px; padding: 0 4px; border: 1px solid var(--k-line); border-radius: 4px;
    color: var(--k-muted); font-size: 12px; line-height: 16px; }
  .k-note-tools { display: flex; align-items: center; margin-left: auto; padding-left: 8px; }
  .k-note-save { height: 32px; margin: 0 4px; padding: 0 12px; border: 0; border-radius: 8px; background: var(--k-ink); color: var(--k-bg); cursor: pointer; }
  .k-note-save:disabled { background: none; color: var(--k-muted); cursor: default; }
  @media (pointer: coarse) { .k-note-save { height: 44px; } }
  /* Its padding, taken back by the margin, keeps the words in line with the text below. */
  .k-note-title { display: block; width: calc(100% + 16px); margin: 0 -8px; padding: 4px 8px; border: 0; border-radius: 8px;
    background: none; font-size: 16px; font-weight: 600; line-height: 24px; field-sizing: content; resize: none; overflow: hidden; }
  /* Like the editor below, the field shows its focus with the cursor. */
  .k-note-title:focus { outline: none; }
  .k-note-title:focus:not(:read-only) { background: color-mix(in srgb, currentColor 6%, transparent); }
  @media (hover: hover) and (pointer: fine) {
    .k-note-path:hover:not(:disabled), .k-note-title:hover:not(:read-only, :focus) {
      background: color-mix(in srgb, currentColor 8%, transparent); transition: background-color var(--k-fast); }
  }
  @media (pointer: coarse) { .k-note-path { min-height: 44px; } }
  &.k-note-status { margin: 0; color: var(--k-muted); font-size: 12px; line-height: 16px; }
  /* The empty line stays in the page, without its gap, for screen readers to announce its changes. */
  &.k-note-status:empty { margin-top: -8px; }`, `
  .k-note { position: absolute; z-index: 50; width: min(440px, calc(100vw - 16px)); box-sizing: border-box; padding: 8px 12px 12px;
    display: grid; grid-template: auto minmax(0, 1fr) auto / minmax(0, 1fr); gap: 8px; min-height: 184px;
    background: var(--k-surface); color: var(--k-ink); border: 1px solid var(--k-line); border-radius: 12px;
    box-shadow: 0 8px 28px rgb(0 0 0 / .18); font: 14px/20px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    opacity: 0; transform: translateY(-4px); }
  .k-note[hidden] { display: none; }
  .k-note.k-open { opacity: 1; transform: none; transition: opacity 160ms var(--k-enter), transform 160ms var(--k-enter); }
  /* The preview takes the focus only to stay open and to keep its keys: its controls show their own ring. */
  .k-note:focus { outline: none; }
  .k-note-editor { min-height: 0; max-height: 50vh; display: grid; grid-template: minmax(0, 1fr) / minmax(0, 1fr); cursor: text; }
  .k-note-editor .cm-editor { min-height: 0; max-height: inherit; }
  /* The wheel at the end of the note leaves the page under it still. In a note as tall as its text the same rule would stop the wheel. */
  .k-note-editor .cm-scroller { overscroll-behavior: contain; }
  .k-note-editor textarea { width: 100%; box-sizing: border-box; height: 100%; min-height: 0; resize: none; margin: 0; padding: 8px;
    text-transform: none; letter-spacing: normal; box-shadow: none; border: 1px solid var(--k-field); border-radius: 8px; background: var(--k-bg); color: inherit;
    font: 13px/20px ui-monospace, SFMono-Regular, Menlo, monospace; }
  @media (pointer: coarse) { .k-note-editor textarea { font-size: 16px; } }
  @media (prefers-reduced-motion: reduce) { .k-note.k-open { transition: none; } }
  @media print { .k-note { display: none; } }`);

const preview = document.createElement("div");
preview.className = "k-note";
preview.hidden = true;
preview.tabIndex = -1;
preview.setAttribute("role", "dialog");
preview.innerHTML = `
<div class="k-ui">
  <div class="k-note-head">
    ${toolHTML("back", {key: "⌘["})}
    <button type="button" class="k-note-path" aria-haspopup="tree" aria-expanded="false" data-tip></button>
    <span class="k-note-new">new note</span>
    <div class="k-note-tools"><button type="button" class="k-note-save" data-act="save" data-tip="Save to My KB" data-key="⌘S">Save</button>${toolHTML("later")}${toolHTML("close")}</div>
  </div>
  <textarea class="k-note-title" rows="1" maxlength="120" aria-label="Title" placeholder="Title" spellcheck="false"></textarea>
</div>
<div class="k-note-editor"></div>
<p class="k-ui k-note-status" role="status"></p>`;
attach(preview);
const [pathButton, newLabel, titleField, editorBox, status] =
  ["path", "new", "title", "editor", "status"].map(name => preview.querySelector(`.k-note-${name}`));
const [backButton, laterButton, saveButton, closeButton] =
  ["back", "later", "save", "close"].map(name => preview.querySelector(`[data-act="${name}"]`));

// The connected KB. While there is none, `reason` tells the user why.
const kb = {name: "", folders: [], reason: ""};
const addedFolders = [];
// One note per path, so that a term and a link leading to the same note share its text.
const noteByPath = new Map();
// The terms of the page, each `{name, aliases, folder, note}`.
let terms = [];
let n_of_notes = 0;

let current = null;
// The element of the page the preview belongs to, its box on the page when the preview opened, and the side of it the
// preview opened on.
let anchor = null;
let anchorBox = null;
let side = "";
// The user closed the preview during the first save of its note.
let isClosing = false;
// The anchor, the page element beside the preview, of each passage the user opened and each note they typed in: when the
// preview closes, a toast gives back the last unsaved note.
const anchorByNote = new Map();
// The note the user closed unsaved last, with the function that hides the toast about it.
let unsaved = null;
// The notes the user came through, each with the place it was left at.
let trail = [];
// Whether the user has followed a link since the preview opened. Back then keeps its place to the end, so that one press too
// many lands on it: the path would come under the pointer, and open the folder tree.
let hasFollowedLink = false;
let lastRequest = 0;
// A message about something other than the shown note: a link that cannot open, another note that failed to save.
let notice = "";
// The page's marks for later, {isMarked, toggle} by a term's link, once offerMarks gives them.
let marks = null;
let hideTimer = 0;
let titleTimer = 0;
let picker = null;
let forgetEscape = null;

const AUTOSAVE_DELAY_MS = 600;
const TITLE_DELAY_MS = 300;
const SLOW_ANSWER_MS = 300;
const folderOf = path => path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
const fileOf = path => path.slice(path.lastIndexOf("/") + 1);
const partsOf = path => path.replace(/\.md$/, "").split("/");
const nameOf = note => note.title ?? note.breadcrumb.at(-1);
const hasEdits = note => note.draft !== note.loaded;
const isWritten = note => note.exists && !hasEdits(note) && !note.movedFrom;
const isUnsavedPassage = note => note.title !== null && note.isHeld;
// A title of signs alone names no file.
const isNameless = note => note.title !== null && !/[\p{L}\p{N}]/u.test(note.title);

// ---- The notes.
/** A note not yet looked up in the KB, with the text proposed for it. `loaded` is its text when it was last read or
 * written, `draft` the one in the editor; `links` are the page's links that lead to it. While it `isHeld`, it waits for
 * the save button. Only a passage of the page has a `title`. */
export function newNote(name, text = "", links = []) {
  return {id: ++n_of_notes, title: null, path: null, exists: false, isHeld: true, url: null, breadcrumb: [name], loaded: text,
    draft: text, links, movedFrom: null, undoneMove: "", message: "", timer: 0, isWriting: false, isWriteQueued: false};
}

/** Look each term `{name, aliases, folder, note}` of the page up in the KB and give its note the path it has there, or
 * would get. */
export async function placeNotes(entries) {
  terms = entries;
  try {
    const places = await findInKb(entries.map(({name, aliases, folder}) => ({name, aliases, folder})));
    places.forEach((found, index) => { entries[index].note = settle(entries[index].note, found); });
  } catch {
    kb.reason = "Open this page with `kulmine open` to save notes to My KB.";
  }
  render();
}

// The note of each `{name, aliases, folder}` in the KB, or the path it would get there; nothing without a KB.
async function findInKb(names) {
  const slow = setTimeout(() => { kb.reason = "Loading the KB…"; render(); }, SLOW_ANSWER_MS);
  const answer = await post("/api/kb/terms", {terms: names}).finally(() => { clearTimeout(slow); kb.reason = ""; });
  if (answer.kb === null) kb.reason = "No KB connected. Connect one on the KB screen to save notes.";
  else Object.assign(kb, {name: answer.name || "KB", folders: answer.folders || []});
  return answer.terms;
}

// Gives `note` the KB's answer `{path, exists, content, url, breadcrumb}`, and returns the page's one note at that
// path. Text still on its way to the KB stays, and so does a note with edits of its own.
function settle(note, found) {
  const known = noteByPath.get(found.path);
  if (known && known !== note && hasEdits(note)) return note;
  if (known && known !== note) known.links.push(...note.links);
  else {
    noteByPath.set(found.path, note);
    Object.assign(note, {path: found.path, breadcrumb: found.breadcrumb});
  }
  const kept = known || note;
  if (!hasEdits(kept) && !kept.movedFrom) {
    Object.assign(kept, {exists: found.exists, isHeld: !found.exists, url: found.url});
    if (found.exists) Object.assign(kept, {path: found.path, breadcrumb: found.breadcrumb, loaded: found.content, draft: found.content});
  }
  showLinks(kept);
  if (current === note || current === kept) {
    current = kept;
    if (editor) editor.replace(kept.draft);
  }
  return kept;
}

// Reads a note without edits again: the user may have changed it on the KB screen, or written a missing one in any folder.
async function reread(note) {
  if (!note.path || note.title !== null || hasEdits(note)) return;
  const {path, loaded, exists} = note;
  const target = exists ? `/${path.replace(/\.md$/, "")}` : nameOf(note);
  const found = await post("/api/kb/link", {target, note: path}).catch(() => ({}));
  if (!found.exists && found.path !== path || note.path !== path || note.loaded !== loaded) return;
  settle(note, found);
  render();
}

function showLinks(note) {
  for (const link of note.links) {
    link.dataset.exists = String(note.exists);
    // The note opens on the KB screen, in a tab of its own.
    if (note.exists) Object.assign(link, {href: note.url, target: "_blank", rel: "noopener"});
  }
}

// ---- A passage of the page as a note.
/** A passage as a note whose title and text the user can change: `proposed` is `{title, text, whole}`, as noteFrom of
 * page_markdown.js gives it. */
export const passageNote = proposed =>
  Object.assign(newNote(proposed.title, proposed.text), {title: proposed.title, proposed, folder: null, loaded: ""});

// The text the draft adds to the one in the KB.
const addedText = ({draft, loaded}) => draft.startsWith(loaded) ? draft.slice(loaded.length).replace(/^\n+/, "") : draft;
const isAsProposed = note => [note.proposed.text, note.proposed.whole].includes(addedText(note));

const FOLDER_KEY = "kulmine-folder";
let chosenFolder = null;

// The folder a passage goes in: the one of the term it is named after, else the last one the user chose on this page, else
// the usual one of the page's terms, else the last one chosen on any page of the project.
function folderFor(title) {
  const placedTerms = terms.filter(({note}) => note.path);
  const namesake = placedTerms.find(({name}) => name.toLowerCase() === title.toLowerCase());
  if (namesake) return folderOf(namesake.note.path);
  const folders = placedTerms.map(({note}) => folderOf(note.path));
  const n_of_terms_in = folder => folders.filter(other => other === folder).length;
  const [folderOfTerms] = folders.sort((first, second) => n_of_terms_in(second) - n_of_terms_in(first));
  return chosenFolder ?? folderOfTerms ?? localStorage.getItem(FOLDER_KEY) ?? "";
}

// Finds the place of a passage in the KB: the end of the note with its title, or a new note.
async function findPlace(note) {
  const {title, proposed} = note;
  note.folder ??= folderFor(title);
  const [[found]] = await Promise.all([findInKb([{name: title, folder: note.folder}]), editorReady]);
  // The user may have typed on meanwhile.
  if (!found || note.title !== title || !note.isHeld) return;
  // The title takes the name of the file, once the user is out of the field.
  const name = found.breadcrumb.at(-1);
  if (title === proposed.title) proposed.title = note.title = name;
  else if (document.activeElement !== titleField) note.title = name;
  const loaded = found.content ?? "";
  // The draft stays when it already follows this text, or holds the user's edits of it.
  if (found.path === note.path && (loaded === note.loaded || !note.draft.startsWith(note.loaded))) return;
  // In a note of another name the passage keeps its heading.
  const isElsewhere = found.exists && name.toLowerCase() !== proposed.title.toLowerCase();
  const added = !isAsProposed(note) ? addedText(note) : isElsewhere ? proposed.whole : proposed.text;
  const isInKb = found.exists && loaded.includes(added);
  const draft = isInKb ? loaded : loaded + (loaded && "\n\n".slice(/\n*$/.exec(loaded)[0].length)) + added;
  const isShown = draft === note.draft;
  Object.assign(note, {path: found.path, exists: found.exists, url: found.url, breadcrumb: found.breadcrumb, loaded, draft});
  if (!isShown && note === current) editor.show(note.id, draft, {at: draft.lastIndexOf(added)});
  if (!isInKb) return;
  note.message = "The note already has this passage.";
  enterKb(note, found);
}

// Finds the place again after a change of the title.
function refreshPlace(note) {
  clearTimeout(titleTimer);
  if (!isUnsavedPassage(note) || note.isWriting || isNameless(note)) return;
  note.message = "";
  findPlace(note).catch(error => { note.message = `Not saved. ${error.message}`; }).then(render);
}

// From its first save on a note is live, and a term of the page with that note shares it.
function enterKb(note, found) {
  note.isHeld = false;
  noteByPath.set(found.path, note);
  for (const term of terms) {
    const {path, exists} = term.note;
    const isSameNote = path === found.path || !exists && nameOf(term.note).toLowerCase() === nameOf(note).toLowerCase();
    if (isSameNote) term.note = settle(term.note, found);
  }
}

// ---- The editor: the live preview, or a plain textarea when its modules cannot load (offline, a blocked CDN).
let editor = null;
const editorReady = import("/note_editor.js").then(({createNoteEditor}) => createNoteEditor({
  parent: editorBox, label: "Note", onChange: typed, onLink: follow, onAddress: visit,
  // The KB serves the images a note embeds, found from the note's path as Obsidian finds them.
  resolveImage: target => current
    ? `/api/kb/file?note=${encodeURIComponent(current.path)}&target=${encodeURIComponent(target)}` : "",
})).catch(plainEditor).then(created => {
  editor = created;
  if (!current) return;
  editor.show(current.id, current.draft);
  // The preview chose its side while it was empty.
  if (!preview.hidden) placeAnew();
});

function plainEditor() {
  const textarea = document.createElement("textarea");
  textarea.setAttribute("aria-label", "Note");
  textarea.spellcheck = true;
  editorBox.append(textarea);
  textarea.addEventListener("input", () => typed(textarea.value));
  return {
    show(_, text, {at = 0} = {}) {
      textarea.value = text;
      if (at) textarea.scrollTop = textarea.scrollHeight;
      return true;
    },
    replace: text => { if (textarea.value !== text) textarea.value = text; },
    place: () => null,
    focus: () => textarea.focus(),
    refresh: () => {},
  };
}

function typed(text) {
  if (!current || current.draft === text) return;
  const note = current;
  note.draft = text;
  note.message = notice = "";
  anchorByNote.set(note, anchor);
  // An edit of a note in the KB is written after a short pause in the typing; a new note waits for the save button, and
  // an edit made during that save follows it.
  if (!note.isHeld || note.isWriting) {
    clearTimeout(note.timer);
    note.timer = setTimeout(() => { if (!note.isHeld || note.isWriting) write(note); }, AUTOSAVE_DELAY_MS);
  }
  render();
}

// ---- The preview's place and content.
function render() {
  if (!current) return;
  const {title, path, exists, isHeld} = current;
  preview.setAttribute("aria-label", `Note: ${nameOf(current)}`);
  // Above a title the path is the folder alone.
  const folder = path && (folderOf(path) || kb.name);
  const parts = title === null ? current.breadcrumb : folder ? partsOf(folder) : [];
  pathButton.replaceChildren(...parts.flatMap((part, index) => {
    const span = document.createElement("span");
    span.textContent = part;
    if (title === null && index === parts.length - 1) span.className = "k-note-file";
    if (index === 0) return [span];
    const separator = document.createElement("span");
    separator.textContent = "›";
    return [separator, span];
  }));
  pathButton.hidden = !parts.length;
  // A passage added to a note leaves the note in its folder.
  enable(pathButton, path && !(isHeld && exists));
  if (!pathButton.disabled) pathButton.insertAdjacentHTML("beforeend", iconHTML("next"));
  pathButton.dataset.tip = pathButton.disabled ? "" : "Change folder";
  pathButton.setAttribute("aria-label", !path ? parts.join(" › ") : `Folder: ${folder}${pathButton.disabled ? "" : ". Change folder"}`);
  newLabel.hidden = !path || exists;
  titleField.hidden = title === null;
  titleField.readOnly = !isHeld || current.isWriting;
  if (title !== null && titleField.value !== title) {
    titleField.value = title;
    if (document.activeElement === titleField) titleField.select();
  }
  backButton.hidden = !hasFollowedLink;
  enable(backButton, trail.length > 0);
  backButton.dataset.tip = trail.length ? `Back to ${nameOf(trail.at(-1).note)}` : "";
  backButton.setAttribute("aria-label", backButton.dataset.tip || "Back");
  // The mark is the term's: a note reached through a link has none.
  laterButton.hidden = !marks || trail.length > 0 || !anchor.matches("a.k-term");
  if (!laterButton.hidden) showMark(laterButton, marks.isMarked(anchor));
  // A note in the KB stays saved, because its edits are written as they happen.
  enable(saveButton, path && isHeld && !current.isWriting && !isNameless(current) && !isWritten(current));
  saveButton.hidden = !isHeld;
  status.innerHTML = rich(notice || stateOf(current));
}

// A disabled or hidden button loses the focus: the preview takes it.
function enable(button, isEnabled) {
  if (!isEnabled && button === document.activeElement) preview.focus({preventScroll: true});
  button.disabled = !isEnabled;
}

function stateOf(note) {
  if (note.isHeld && note.isWriting) return "Saving…";
  if (note.message || !note.path && kb.reason) return note.message || kb.reason;
  if (isNameless(note)) return "The note needs a title.";
  return note.isHeld && note.exists ? "My KB already has this note. Save to add the passage at its end." : "";
}

const GAP = 6;
const WINDOW_EDGE = 8;

function place() {
  const {left, top, bottom} = anchorBox;
  const lastLeft = document.documentElement.clientWidth - preview.offsetWidth - WINDOW_EDGE;
  preview.style.left = `${Math.min(Math.max(WINDOW_EDGE, left), lastLeft) + scrollX}px`;
  preview.style.top = `${side === "below" ? bottom + GAP : top - preview.offsetHeight - GAP}px`;
}

// The side is chosen once, when the preview opens, with its height kept inside the window: from then on the preview
// grows away from its element and never jumps to the other side of it.
function placeAnew() {
  preview.style.minHeight = preview.style.maxHeight = "";
  const {left, top, bottom} = anchor.getBoundingClientRect();
  anchorBox = {left, top: top + scrollY, bottom: bottom + scrollY};
  const height = preview.offsetHeight;
  const roomBelow = innerHeight - bottom - GAP - WINDOW_EDGE;
  const roomAbove = top - GAP - WINDOW_EDGE;
  side = height <= roomBelow || roomAbove < Math.min(height, roomBelow) ? "below" : "above";
  preview.style.maxHeight = `${side === "below" ? roomBelow : roomAbove}px`;
  place();
}

/** Open a note beside `element`. An unsaved passage takes the keyboard. */
export function showNote(asked, element) {
  // A note saved again from another passage is one with it.
  const note = hasEdits(asked) ? asked : noteByPath.get(asked.path) || asked;
  // Once saved, a passage opens like any other note.
  if (!note.isHeld) note.title = null;
  clearTimeout(hideTimer);
  if (unsaved?.note === note) unsaved.hideToast();
  if (preview.hidden) forgetEscape = closeOnEscape(hideAndReturn);
  else if (current !== note) offerReturn();
  if (anchor && anchor !== element) anchor.setAttribute("aria-expanded", "false");
  if (picker && current !== note) picker.close();
  anchor = element;
  current = note;
  trail = [];
  hasFollowedLink = false;
  notice = "";
  isClosing = false;
  preview.hidden = false;
  if (editor) editor.show(note.id, note.draft, {at: isUnsavedPassage(note) ? note.loaded.length : 0});
  render();
  placeAnew();
  element.setAttribute("aria-expanded", "true");
  requestAnimationFrame(() => preview.classList.add("k-open"));
  if (!isUnsavedPassage(note)) return reread(note);
  anchorByNote.set(note, anchor);
  refreshPlace(note);
  // On a touch screen the keyboard would cover half of the page.
  if (!matchMedia("(pointer: fine)").matches) return preview.focus({preventScroll: true});
  titleField.focus({preventScroll: true});
  titleField.select();
}

export function hideNote() {
  clearTimeout(hideTimer);
  if (preview.hidden) return;
  // The first save ends before the user loses sight of the note, so they see it fail.
  if (current.isHeld && current.isWriting) {
    isClosing = true;
    return;
  }
  forgetEscape();
  if (picker) picker.close();
  preview.classList.remove("k-open");
  preview.hidden = true;
  anchor.setAttribute("aria-expanded", "false");
  offerReturn();
}

const isLeftUnsaved = note => !note.isWriting && !isEditWaiting(note)
  && (isUnsavedPassage(note) ? !isAsProposed(note) || note.title !== note.proposed.title : hasEdits(note));

// A note the user edited and left unsaved can come back.
function offerReturn() {
  const [unsavedNote, noteAnchor] = [...anchorByNote].findLast(([note]) => isLeftUnsaved(note)) || [];
  if (!unsavedNote) return;
  anchorByNote.delete(unsavedNote);
  const reopen = () => {
    showNote(unsavedNote, noteAnchor);
    anchorByNote.set(unsavedNote, noteAnchor);
  };
  unsaved = {note: unsavedNote, hideToast: toast("Closed without saving", reopen)};
}

// The anchor takes the focus before the preview hides: a hidden preview has lost it, and a term focused from nowhere opens
// its note again.
function hideAndReturn() {
  if (isInUse()) anchor.focus({preventScroll: true});
  hideNote();
}

/** Lets the user mark a term for later from its note, and shows the marks as they are now: `offered` is
 * `{isMarked(link), toggle(link)}`. */
export function offerMarks(offered) {
  marks = offered;
  render();
}

export const isShownBeside = element => !preview.hidden && anchor === element;
/** Whether the user is working in the preview: it then stays open wherever the pointer goes. */
export const isInUse = () => !preview.hidden && (preview.contains(document.activeElement) || isUnsavedPassage(current));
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
  if (kb.reason) return say(kb.reason);
  const slow = setTimeout(() => say(`Opening ${target}…`), SLOW_ANSWER_MS);
  const answer = await post("/api/kb/link", {target, note: from.path})
    .catch(error => ({refused: `The link failed to open. ${error.message}`}));
  clearTimeout(slow);
  if (request !== lastRequest || current !== from || preview.hidden) return;
  if (answer.refused) return say(answer.refused);
  moveTo(!answer.exists && proposedFor(target) || settle(newNote(target), answer), byKey, {part});
}

// The note this page proposes under the name of a link the KB has no note for, in the folder the page chose for it.
function proposedFor(target) {
  const linkedName = target.split("/").at(-1).toLowerCase();
  const term = terms.find(({name, aliases, note}) => !note.exists
    && [name, ...(aliases || [])].some(termName => termName.toLowerCase() === linkedName));
  return term && term.note;
}

function moveTo(note, byKey, view) {
  trail.push({note: current, place: editor.place()});
  hasFollowedLink = true;
  turnTo(note, byKey, view);
}

function back(byKey) {
  const last = trail.pop();
  if (!last) return;
  turnTo(last.note, byKey, {place: last.place});
  reread(last.note);
}

function turnTo(note, byKey, view) {
  // The user's text is written before they leave the note, without waiting for the pause.
  if (isEditWaiting(current)) write(current);
  if (picker) picker.close();
  const isTypingKept = byKey && editorBox.contains(document.activeElement);
  preview.style.minHeight = `${preview.offsetHeight}px`;
  current = note;
  notice = "";
  if (!editor.show(note.id, note.draft, view)) notice = `This note has no section “${view.part.split("#").at(-1)}”.`;
  render();
  place();
  if (isTypingKept) editor.focus("cursor");
  else preview.focus({preventScroll: true});
}

function say(text) {
  notice = text;
  render();
}

// Opens the address of a link in a new tab. A browser opens no file from a web page, but a page of this project has an
// address in the web app too.
async function visit(address) {
  if (!address.startsWith("file:")) return open(address, "_blank", "noopener");
  const [, page] = address.split("/.kulmine/pages/");
  const response = page && await fetch(`/api/page-data?page=${page}`).catch(() => null);
  if (response?.ok && (await response.json()).file === address) return open(`/pages/${page}`, "_blank", "noopener");
  say("The browser blocks a web page from opening a local file.");
}

// ---- Saving.
// ⌘S on a note in the KB writes the pending edit at once.
function save() {
  if (!current || current.isHeld && saveButton.disabled) return;
  write(current);
  render();
}

const isEditWaiting = note => Boolean(note.timer) && !note.isHeld;
const writeRequest = note => ({path: note.path, content: note.draft, base: note.exists ? note.loaded : null, from: note.movedFrom || ""});

// One write at a time per note: an edit made while a write is under way goes out when it ends, against the content that
// write left, so the KB's check for changes made elsewhere never trips on the page's own writes.
async function write(note) {
  clearTimeout(note.timer);
  note.timer = 0;
  if (note.isWriting) { note.isWriteQueued = true; return; }
  if (!note.path || isWritten(note)) return;
  const {movedFrom, isHeld, loaded} = note;
  note.isWriting = true;
  try {
    // The KB may have changed since the user opened the passage: they see its note before the passage goes in.
    if (isUnsavedPassage(note)) await findPlace(note);
    if (note.isHeld && note.exists && note.loaded !== loaded) {
      throw new Error("My KB already has this note. Save again to add the passage at its end.");
    }
    if (!isWritten(note)) {
      const noteRequest = writeRequest(note), answer = await post("/api/kb/note", noteRequest);
      if (movedFrom) noteByPath.delete(movedFrom);
      Object.assign(note, {exists: true, url: answer.url, path: answer.path, breadcrumb: answer.breadcrumb,
        loaded: answer.content, movedFrom: null});
      // The KB gives a new note its id: the draft takes it too, unless the user typed on during the save.
      if (note.draft === noteRequest.content) {
        note.draft = answer.content;
        if (note === current) editor.replace(note.draft);
      }
      enterKb(note, answer);
      if (note === current && movedFrom) editor.refresh();
      // A write that goes through clears the error of an earlier one.
      note.message = isHeld ? "Saved in My KB" : "";
      if (movedFrom) tellMove(note, movedFrom);
    }
  } catch (error) {
    note.message = `Not saved. ${error.message}`;
    // The user may have moved on to another note by now.
    if (note !== current) notice = `${nameOf(note)} not saved. ${error.message}`;
    note.isWriteQueued = false;
  }
  note.isWriting = false;
  if (note.isWriteQueued) {
    note.isWriteQueued = false;
    write(note);
  }
  if (isClosing && note === current) {
    isClosing = false;
    if (!note.isHeld) hideNote();
  }
  // The save of the last edit may fail after the user closed the preview.
  if (preview.hidden) offerReturn();
  render();
}

// Leaving the page writes the edits still waiting for the pause.
addEventListener("pagehide", () => {
  for (const note of new Set(noteByPath.values())) {
    if (!isEditWaiting(note) || note.isWriting || isWritten(note)) continue;
    clearTimeout(note.timer);
    post("/api/kb/note", writeRequest(note), {keepalive: true});
  }
});

// ---- The folder of the note, and the folder tree behind the path.
// `undoneMove` tells the move that this change takes back.
function changeFolder(note, folder, undoneMove = "") {
  const path = folder ? `${folder}/${fileOf(note.path)}` : fileOf(note.path);
  if (note.title !== null) {
    note.folder = chosenFolder = folder;
    localStorage.setItem(FOLDER_KEY, folder);
  }
  if (path === note.path) return;
  // An existing note moves when it is saved; an unsaved one just goes elsewhere.
  if (note.exists) {
    const original = note.movedFrom || note.path;
    note.movedFrom = path === original ? null : original;
  }
  if (!isUnsavedPassage(note)) noteByPath.set(path, note);
  Object.assign(note, {path, breadcrumb: partsOf(path), message: "", undoneMove});
  // The note's images are found from its folder, the new one now.
  if (note === current) editor.refresh();
  // A note in the KB moves at once, like its edits.
  if (note.exists) write(note);
  render();
}

// Tells the user that a note has moved, with the undo that brings it back.
function tellMove(note, movedFrom) {
  if (note.undoneMove) return toast(`Undone: ${note.undoneMove}`);
  const move = `Moved ${nameOf(note)} to ${folderOf(note.path) || kb.name}`;
  toast(move, () => {
    // The button of the toast leaves the page with the focus: the open preview takes it.
    if (!preview.hidden && !preview.contains(document.activeElement)) preview.focus({preventScroll: true});
    changeFolder(note, folderOf(movedFrom), move);
  });
}

async function openPicker(animate) {
  if (!current || !current.path || picker) return;
  const note = current;
  const {openFolderPicker} = await import("/folder_picker.js");
  if (current !== note || preview.hidden) return;
  pathButton.setAttribute("aria-expanded", "true");
  picker = openFolderPicker({
    container: preview, top: pathButton.offsetTop + pathButton.offsetHeight + 4, animate,
    folders: kb.folders, added: addedFolders, current: folderOf(note.path), kbName: kb.name,
    onChoose: folder => changeFolder(note, folder),
    onClose: () => {
      picker = null;
      pathButton.setAttribute("aria-expanded", "false");
      if (!preview.hidden) pathButton.focus({preventScroll: true});
    },
  });
}

// ---- Events.
// The toast tells of the preview's own changes: its Undo leaves the preview open.
const isNear = target => target instanceof Node
  && (preview.contains(target) || Boolean(anchor) && anchor.contains(target) || Boolean(target.closest?.(".k-ui-toast")));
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
// ⌘S saves. ⌘[ goes back, by the key's place too, for the keyboards that have no `[` there. It never leaves the page: with
// no note to go back to it is the editor's own key, which takes one indent away.
preview.addEventListener("keydown", event => {
  if (!(event.metaKey || event.ctrlKey) || event.altKey) return;
  const isBack = event.key === "[" || event.code === "BracketLeft";
  if (!isBack && event.key.toLowerCase() !== "s" || isBack && !trail.length && editorBox.contains(event.target)) return;
  event.preventDefault();
  event.stopPropagation();
  if (isBack) back(true);
  else save();
}, {capture: true});
titleField.addEventListener("input", () => {
  if (titleField.value.includes("\n")) titleField.value = titleField.value.replace(/\s*\n\s*/g, " ");
  const note = current;
  Object.assign(note, {title: titleField.value, message: ""});
  notice = "";
  clearTimeout(titleTimer);
  titleTimer = setTimeout(() => refreshPlace(note), TITLE_DELAY_MS);
  render();
});
titleField.addEventListener("blur", () => refreshPlace(current));
titleField.addEventListener("keydown", event => {
  if (event.key !== "Enter" || event.isComposing) return;
  event.preventDefault();
  editor?.focus("cursor");
});
// A click from the keyboard has no pointer behind it (`detail` 0).
backButton.addEventListener("click", event => {
  const byKey = event.detail === 0;
  back(byKey);
  if (byKey && trail.length) backButton.focus();
});
closeButton.addEventListener("click", hideAndReturn);
laterButton.addEventListener("click", () => marks.toggle(anchor));
saveButton.addEventListener("click", event => {
  // In Safari the click has moved the focus to the preview, and with the focus inside it stays open.
  if (event.detail) document.activeElement.blur();
  save();
});
// The tree a key opens shows at once, unanimated.
pathButton.addEventListener("click", event => picker ? picker.close() : openPicker(event.detail > 0));
addEventListener("resize", () => { if (!preview.hidden) placeAnew(); });
// A preview above its element grows upwards: an image that arrives late or a longer text never covers the element.
new ResizeObserver(() => { if (!preview.hidden && side === "above") place(); }).observe(preview);
