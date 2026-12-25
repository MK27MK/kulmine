// The knowledge base (KB) screen: one tree for the user's KB and the agent's on the left (`kb_tree.js`), the open file on the
// right (`kb_note.js`), its settings (`kb_settings.js`). This file keeps the user's choices, reads the KB again when it
// changes, and turns clicks, keys and drags into the operations of `/api/kb/change`.
import {closeOnEscape, escapeHtml, hideTip, post, toast} from "/shared.js";
import {openFolderPicker} from "/folder_picker.js";
import {DEFAULT_KINDS, ICON, KBModel, NAME, comparable, folderOf, isUnder, nameOf, otherSide, plural, sideHTML, titleOf} from "/kb_tree.js";
import {NotePane, folderPaneHTML, pagePaneHTML} from "/kb_note.js";
import {drawConnection, drawSettings} from "/kb_settings.js";
import {snippetExtension} from "/latex_snippets.js";

const POLL_MS = 3000;
const SEARCH_DELAY_MS = 200;
const DRAG_START_PX = 5;
const OPEN_ON_HOVER_MS = 600;
const NARROW_PX = 860;
const CHOICES_KEY = "kulmine.kb.choices";

const $ = (selector, element = document) => element.querySelector(selector);
const sidePane = $("#side"), notePane = $("#pane"), searchField = $("#search"), menu = $("#menu");

let model = null;
let projects = [];
let openNote = null;

// ---- The user's choices kept from one visit to the next. The address holds the open file.
const saved = (() => { try { return JSON.parse(localStorage.getItem(CHOICES_KEY)) || {}; } catch { return {}; } })();
const ui = {
  isOnlyDifferences: saved.isOnlyDifferences ?? true,
  kinds: new Set(saved.kinds || DEFAULT_KINDS),
  arrange: saved.arrange || "mine",
  isOpenByPath: saved.isOpenByPath || {},
  // The folder of the last page the user kept.
  pageFolder: saved.pageFolder || "",
  query: "", matches: [], isSearching: false, selected: null,
  /** Whether a folder of the tree shows its content: the user's choice, else every folder with a difference, and in the
   * whole KB only the ones around the open file. */
  isOpen(path, {isMoved, holdsSelected = false}) {
    return this.isOpenByPath[this.openingKey(path)] ?? (this.isOnlyDifferences ? !isMoved : holdsSelected);
  },
  openingKey(path) { return `${this.isOnlyDifferences ? "differences" : this.arrange}:${path}`; },
};

function keepChoices() {
  const {isOnlyDifferences, kinds, arrange, isOpenByPath, pageFolder} = ui;
  localStorage.setItem(CHOICES_KEY, JSON.stringify({isOnlyDifferences, kinds: [...kinds], arrange, isOpenByPath, pageFolder}));
}

async function read(path) {
  const response = await fetch(path, {cache: "no-store"});
  if (response.status === 204) return null;
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.error || response.statusText);
  return answer;
}

// ---- The left side and the bar above.
function drawSide() {
  const scrollTop = $(".scroll", sidePane)?.scrollTop ?? 0;
  const focused = sidePane.contains(document.activeElement) ? JSON.stringify({...document.activeElement.dataset}) : "";
  sidePane.innerHTML = sideHTML(model, ui, projects);
  $(".scroll", sidePane).scrollTop = scrollTop;
  if (focused) {
    [...sidePane.querySelectorAll("button, input")].find(control => JSON.stringify({...control.dataset}) === focused)
      ?.focus({preventScroll: true});
  }
}

function drawBar() {
  const {state} = model, n_of_differences = model.differences.filter(entry => model.differs(entry, ui.kinds)).length;
  $("#n-of-differences").textContent = n_of_differences;
  $("#only-differences").setAttribute("aria-pressed", ui.isOnlyDifferences);
  $("#all-notes").setAttribute("aria-pressed", !ui.isOnlyDifferences);
  $("#show").hidden = !state.has_agent;
  for (const [id, label] of [["undo", state.undo], ["redo", state.redo]]) {
    const button = $(`#${id}`), name = id === "undo" ? "Undo" : "Redo";
    button.disabled = !label;
    button.dataset.tip = label ? `${name}: ${label.replace(/\.$/, "")}` : name;
  }
}

function draw() {
  drawBar();
  drawSide();
}

// ---- The open file. Its key is in the address, so that Back returns to the file before and a link opens one.
const hashOf = selected => !selected ? "" : selected.page ? `#page=${encodeURIComponent(selected.page)}`
  : selected.isSettings ? "#settings" : `#${encodeURIComponent(selected.key)}`;

function selectedIn(hash) {
  const address = decodeURIComponent(hash.replace(/^#/, ""));
  if (!address || ["kb", "vault"].includes(address)) return null;
  if (address === "settings") return {isSettings: true};
  if (address.startsWith("page=")) return {page: address.slice(5)};
  // A page of the app links a note by its path.
  const entry = model.entryByKey.get(address) || model.files.find(({mine}) => mine === address);
  return entry ? {key: entry.key} : null;
}

const pane = new NotePane(notePane, {
  model: () => model, kinds: () => ui.kinds, snippets: () => snippets, follow, change, onSaved: () => refresh(),
});

async function select(selected, {view = null, part = "", isPushed = true, isTitleFocused = false} = {}) {
  hideTip();
  const isSameFile = selected?.key && selected.key === ui.selected?.key;
  if (isPushed && !isSameFile) history.pushState(null, "", hashOf(selected) || location.pathname);
  ui.selected = selected;
  document.body.classList.toggle("has-open", Boolean(selected));
  drawSide();
  await drawPane({view, part});
  notePane.scrollTop = part ? notePane.scrollTop : 0;
  if (isTitleFocused) pane.focusTitle();
}

let n_of_openings = 0;
/** Draws the pane of the selected file, in the given view, else side by side when its two versions differ on the ticked
 * kinds. One version shows alone when they match or the other KB lacks the note. */
async function drawPane({view = null, part = ""} = {}) {
  const opening = ++n_of_openings, {selected} = ui;
  const entry = model.entryByKey.get(selected?.key);
  const isLeaving = openNote && openNote !== entry?.key;
  if (!entry || entry.keys || isLeaving) pane.close();
  openNote = null;
  if (selected?.isSettings) return drawSettings(notePane, model.state, {read, refresh, reloadSnippets, reconnect: showConnection});
  if (selected?.page) {
    const project = projects.find(({pages}) => pages.some(({address}) => address === selected.page));
    if (project) notePane.innerHTML = pagePaneHTML(project.pages.find(({address}) => address === selected.page), project);
    else notePane.innerHTML = '<p class="empty">This page is no longer in its project.</p>';
    return;
  }
  if (!entry) { notePane.innerHTML = '<p class="empty">Pick a note on the left.</p>'; return; }
  if (entry.keys) { notePane.innerHTML = folderPaneHTML(model, entry, ui.kinds); return; }
  try {
    const note = await read(`/api/kb/note?key=${encodeURIComponent(entry.key)}`);
    if (opening !== n_of_openings) return;
    pane.open(entry, note, view || (!note.mine ? "ai" : note.ai && model.differs(entry, ui.kinds) ? "compare" : "mine"), {part});
    openNote = entry.key;
  } catch (error) { notePane.innerHTML = `<p class="empty">${escapeHtml(error.message)}</p>`; }
}

/** Reads the KB again. `isRedrawn` draws the open file anew, as after a change made with a button. */
async function refresh({isRedrawn = false} = {}) {
  const kbState = await read(`/api/kb/state?version=${isRedrawn ? "" : model?.state.version || ""}`);
  if (!kbState) return;
  if (!kbState.kb) return showConnection(kbState);
  model = new KBModel(kbState);
  draw();
  if (!openNote) {
    if (isRedrawn && !ui.selected?.isSettings) await drawPane();
    return;
  }
  const entry = model.entryByKey.get(openNote);
  if (!entry) return select(null, {isPushed: false});
  const {n_of_saves, view} = pane;
  const note = await read(`/api/kb/note?key=${encodeURIComponent(openNote)}`);
  if (openNote !== entry.key || pane.n_of_saves !== n_of_saves) return;
  if (isRedrawn) {
    const {scrollTop} = notePane;
    pane.open(entry, note, view);
    notePane.scrollTop = scrollTop;
  } else pane.receive(entry, note);
}

// ---- Changes. Each one waits for the one before, then its label shows with a button to undo it.
let running = Promise.resolve();
// These leave the text of a note as it is: its editor stays, with the cursor in it.
const TEXT_KEEPING_OPERATIONS = ["place", "leave", "create_folder"];

function change(operation, parameters = {}) {
  const next = running.then(() => runChange(operation, parameters));
  running = next.catch(() => null);
  return next;
}

async function runChange(operation, parameters) {
  await pane.flush();
  const isHistory = operation === "undo" || operation === "redo";
  let answer;
  try { answer = await post("/api/kb/change", {operation, ...parameters}); }
  catch (error) {
    toast(error.message);
    await refresh({isRedrawn: true});
    return null;
  }
  // A note without an id takes a new key with its new place.
  if (operation === "place" && openNote === parameters.key && answer.note && answer.note !== openNote) {
    ui.selected = {key: openNote = answer.note};
    history.replaceState(null, "", hashOf(ui.selected));
    pane.follow(answer.note);
  }
  await refresh({isRedrawn: !(openNote && TEXT_KEEPING_OPERATIONS.includes(operation))});
  if (isHistory && model.entryByKey.has(answer.note) && answer.note !== ui.selected?.key) await select({key: answer.note});
  if (isHistory) toast(`${operation === "undo" ? "Undone" : "Done again"}: ${answer.label}`);
  else if (answer.label) toast(answer.label, () => change("undo"));
  return answer;
}

/** Opens the note a link leads to. As in Obsidian, a link to a note that does not exist yet creates it. */
async function follow({target, part}, side, path) {
  if (!target) return select({key: ui.selected.key}, {view: side, part});
  const {key} = await read(`/api/kb/reached?${new URLSearchParams({side, note: path, target})}`);
  if (key) return select({key}, {view: model.entryByKey.get(key)?.kinds ? null : side, part});
  const folder = target.includes("/") ? folderOf(target) : folderOf(path);
  const answer = await change("create", {side, folder, name: nameOf(target)});
  if (answer) await select({key: answer.note}, {view: side});
}

async function createNote(side, folder) {
  const answer = await change("create", {side, folder});
  if (answer) await select({key: answer.note}, {view: side, isTitleFocused: true});
}

// ---- The search.
let searchTimer = 0;

/** Shows the files whose name matches at once, then the server's matches by words and by meaning. */
function searchFor(query) {
  ui.query = query;
  clearTimeout(searchTimer);
  const words = comparable(query).split(/\s+/).filter(Boolean);
  ui.isSearching = Boolean(words.length);
  ui.matches = !words.length ? [] : model.files.map(entry => ({key: entry.key, side: entry.mine ? "mine" : "ai", path: entry.mine || entry.ai, by: "name", snippet: ""}))
    .filter(({path}) => words.every(word => comparable(nameOf(path)).includes(word)))
    .sort((first, second) => nameOf(first.path).length - nameOf(second.path).length).slice(0, 40);
  drawSide();
  if (!words.length) return;
  searchTimer = setTimeout(async () => {
    const answer = await read(`/api/kb/search?q=${encodeURIComponent(query)}`).catch(error => { toast(error.message); return null; });
    if (ui.query !== query) return;
    ui.isSearching = false;
    if (answer) ui.matches = answer.matches;
    drawSide();
  }, SEARCH_DELAY_MS);
}

function clearSearch() {
  searchField.value = "";
  searchFor("");
}

// ---- Menus.
let menuOpener = null, menuTarget = null, forgetEscape = () => {};

function openMenu(opener, html) {
  closeMenu();
  menuOpener = opener;
  menu.innerHTML = html;
  menu.hidden = false;
  hideTip();
  opener.setAttribute("aria-expanded", "true");
  forgetEscape = closeOnEscape(() => closeMenu({isFocusReturned: true}));
  placeMenu();
  $("input, button", menu)?.focus();
  $("input", menu)?.select();
}

function placeMenu() {
  const button = menuOpener.getBoundingClientRect(), box = menu.getBoundingClientRect();
  menu.style.left = `${Math.max(8, Math.min(innerWidth - box.width - 8, button.left))}px`;
  menu.style.top = `${button.bottom + box.height + 12 > innerHeight ? Math.max(8, button.top - box.height - 4) : button.bottom + 4}px`;
}

function closeMenu({isFocusReturned = false} = {}) {
  if (menu.hidden) return;
  forgetEscape();
  menu.hidden = true;
  menu.className = "";
  menu.replaceChildren();
  menuOpener.setAttribute("aria-expanded", "false");
  if (isFocusReturned && menuOpener.isConnected) menuOpener.focus();
}

const menuItem = (action, icon, label) => `<button type="button" role="menuitem" data-menu-act="${action}">${icon}${label}</button>`;
const nameForm = (label, name) => `<form><label>${label}<input type="text" value="${escapeHtml(name)}" required autocomplete="off"></label>` +
  `<button class="btn primary" type="submit">Save</button></form>`;

function openActions(button) {
  const {menu: kind, entry: key, path, side} = button.dataset;
  menuTarget = {key, path, side};
  const isPrivate = model.state.private.includes(path), isInsidePrivate = model.state.private.some(folder => isUnder(path, folder));
  const items = kind === "folder"
    ? [menuItem("new-note", ICON.note, "New note"), menuItem("new-folder", ICON.folder, "New folder"), menuItem("rename", ICON.text, "Rename"),
      menuItem("move", ICON.place, "Move to…"),
      side === "mine" && (isPrivate || !isInsidePrivate) ? menuItem("private", ICON.lock, isPrivate ? "Let the agent read it" : "Make private") : "",
      menuItem("delete", ICON.trash, `Delete from ${side === "mine" ? "my KB" : "the agent's KB"}`)]
    : [menuItem("rename", ICON.text, "Rename"), menuItem("move", ICON.place, "Move to…"),
      menuItem("delete", ICON.trash, `Delete from ${side === "mine" ? "my KB" : "the agent's KB"}`)];
  openMenu(button, `<div role="menu">${items.join("")}</div>`);
}

function askName(label, name, onNamed) {
  openMenu(menuOpener, nameForm(label, name));
  $("form", menu).addEventListener("submit", event => {
    event.preventDefault();
    const typedName = $("input", menu).value.trim();
    closeMenu({isFocusReturned: true});
    if (typedName) onNamed(typedName);
  });
}

function askFolder(opener, side, current, onChosen) {
  openMenu(opener, "");
  menu.className = "picking";
  const folders = model.state.folders[side], added = new Set();
  openFolderPicker({container: menu, top: 0, animate: false, folders, added, current, kbName: model.state.name,
    onChoose: folder => { closeMenu(); onChosen(folder); }, onClose: () => closeMenu({isFocusReturned: true})});
  placeMenu();
}

async function runMenuAction(action) {
  const {key, path, side} = menuTarget, opener = menuOpener;
  const entry = model.entryByKey.get(key), target = key || `folder:${path}`;
  const currentPath = entry ? entry[side] : path;
  if (action === "rename") return askName("Name", entry ? titleOf(currentPath) : nameOf(path), name => change("place", {key: target, side, name}));
  if (action === "move") return askFolder(opener, side, folderOf(currentPath), folder => change("place", {key: target, side, folder}));
  if (action === "new-folder") return askName("Name of the new folder", "", name => {
    ui.isOpenByPath[ui.openingKey(path)] = true;
    if (ui.isOnlyDifferences) showAll(true);
    return change("create_folder", {side, folder: path ? `${path}/${name}` : name});
  });
  closeMenu({isFocusReturned: true});
  if (action === "new-note") return createNote(side, path);
  if (action === "delete") return change("delete", {key: target, side});
  if (action === "private") {
    const folders = model.state.private, isPrivate = folders.includes(path);
    await post("/api/kb/excluded", {folders: isPrivate ? folders.filter(folder => folder !== path) : [...folders, path]}).catch(error => toast(error.message));
    await refresh({isRedrawn: true});
  }
}

// ---- A file or a folder dragged to a folder: a copy of its row follows the pointer, which holds it by the point pressed.
let drag = null, isClickSpent = false;

sidePane.addEventListener("pointerdown", event => {
  const row = event.target.closest(".line[data-folder] > .folder, .file[data-entry]:not(.ghost)");
  if (!row || event.button || event.pointerType === "touch" || ui.query) return;
  const {left, top, width} = row.getBoundingClientRect(), {folder} = row.parentElement.dataset;
  const {entry: key, side} = folder === undefined ? row.dataset : {entry: `folder:${folder}`, side: row.parentElement.dataset.side};
  drag = {key, side, folder, row, startX: event.clientX, startY: event.clientY, offsetX: event.clientX - left, offsetY: event.clientY - top, width,
    chip: null, target: null, hoverTimer: 0};
});

function moveDrag(event) {
  if (!drag) return;
  if (!drag.chip) {
    if (Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) < DRAG_START_PX) return;
    drag.chip = drag.row.cloneNode(true);
    drag.chip.classList.add("chip");
    drag.chip.style.width = `${drag.width}px`;
    document.body.append(drag.chip);
    document.body.classList.add("dragging");
    hideTip();
  }
  drag.chip.style.transform = `translate(${event.clientX - drag.offsetX}px, ${event.clientY - drag.offsetY}px)`;
  const target = document.elementFromPoint(event.clientX, event.clientY)?.closest("#side .line[data-folder]") || null;
  const isAllowed = target && (drag.folder === undefined || !isUnder(target.dataset.folder, drag.folder));
  aimDrag(isAllowed ? target : null);
  scrollWhileDragging(event.clientY);
}

function aimDrag(target) {
  if (target === drag.target) return;
  drag.target?.classList.remove("drop");
  target?.classList.add("drop");
  drag.target = target;
  clearTimeout(drag.hoverTimer);
  const folder = $(".folder[aria-expanded='false']", target || document.createElement("i"));
  if (folder) drag.hoverTimer = setTimeout(() => toggleFolder(folder), OPEN_ON_HOVER_MS);
}

function scrollWhileDragging(pointerY) {
  const list = $(".scroll", sidePane), {top, bottom} = list.getBoundingClientRect(), edge = 40;
  if (pointerY < top + edge) list.scrollTop -= 8;
  else if (pointerY > bottom - edge) list.scrollTop += 8;
}

function endDrag({isDropped}) {
  const ended = drag;
  drag = null;
  if (!ended?.chip) return;
  clearTimeout(ended.hoverTimer);
  ended.chip.remove();
  ended.target?.classList.remove("drop");
  document.body.classList.remove("dragging");
  isClickSpent = true;
  setTimeout(() => { isClickSpent = false; });
  if (isDropped && ended.target) change("place", {key: ended.key, side: ended.side, folder: ended.target.dataset.folder});
}

addEventListener("pointermove", moveDrag);
addEventListener("pointerup", () => endDrag({isDropped: true}));
addEventListener("pointercancel", () => endDrag({isDropped: false}));

// ---- Clicks.
function toggleFolder(row) {
  ui.isOpenByPath[ui.openingKey(row.dataset.toggle)] = row.getAttribute("aria-expanded") !== "true";
  keepChoices();
  drawSide();
}

function showAll(isAll) {
  ui.isOnlyDifferences = !isAll;
  keepChoices();
  draw();
}

const ACTIONS = {
  "show-left": () => change("leave", {keys: []}),
  "close": () => select(null),
  "backup": async () => {
    const backup = await post("/api/kb/backup", {}).catch(error => ({error: error.message}));
    toast(backup.error || "kulmine backed up your KB.");
    await refresh();
  },
  "give-ids": async button => {
    button.disabled = true;
    button.textContent = "Giving ids…";
    const answer = await post("/api/kb/ids", {}).catch(error => { toast(error.message); return null; });
    if (answer) toast(`${plural(answer.n_of_notes, "note")} got an id${answer.commit ? `, in commit ${answer.commit.slice(0, 7)}` : ""}.`);
    await refresh({isRedrawn: true});
  },
  "keep": button => askFolder(button, "mine", ui.pageFolder, async folder => {
    ui.pageFolder = folder;
    keepChoices();
    const answer = await change("keep_page", {address: ui.selected.page, folder});
    projects = (await read("/api/kb/pages")).projects;
    if (answer) await select({key: answer.note});
  }),
};

function onClick(event) {
  const control = event.target.closest("button");
  if (isClickSpent) return;
  if (!menu.hidden && !menu.contains(event.target) && !control?.dataset.menu) closeMenu();
  if (!control || !model) return;
  const {dataset} = control;
  if (menu.contains(control)) { if (dataset.menuAct) runMenuAction(dataset.menuAct); return; }
  if (dataset.menu) return openActions(control);
  if (dataset.toggle && !(dataset.entry && !event.target.closest(".chev"))) return toggleFolder(control);
  if (dataset.entry) return select({key: dataset.entry});
  if (dataset.page) return select({page: dataset.page});
  if (dataset.arrange) { ui.arrange = dataset.arrange; keepChoices(); return drawSide(); }
  if (dataset.view) return pane.flush().then(() => drawPane({view: dataset.view}));
  if (dataset.decide === "leave") return change("leave", {keys: [ui.selected.key]});
  if (dataset.decide) return change("copy", {keys: [ui.selected.key], source: dataset.decide});
  if (dataset.copy) return change("copy", {keys: [ui.selected.key], source: dataset.source, parts: ui.selected.key.startsWith("folder:") ? [] : [dataset.copy]});
  if (dataset.passage) return pane.copyPassage(control);
  if (dataset.bulk) return change("copy_kind", {kind: dataset.bulk, source: "ai"});
  if (dataset.act) return ACTIONS[dataset.act]?.(control);
}

document.addEventListener("click", onClick);
sidePane.addEventListener("change", event => {
  const {kind} = event.target.dataset;
  if (!kind) return;
  ui.kinds[event.target.checked ? "add" : "delete"](kind);
  keepChoices();
  draw();
});
searchField.addEventListener("input", () => searchFor(searchField.value));
$("#only-differences").addEventListener("click", () => showAll(false));
$("#all-notes").addEventListener("click", () => showAll(true));
$("#undo").addEventListener("click", () => change("undo"));
$("#redo").addEventListener("click", () => change("redo"));
$("#settings").addEventListener("click", () => select({isSettings: true}));
$("#new-note").addEventListener("click", () => {
  const side = ui.arrange, path = model.entryByKey.get(ui.selected?.key)?.[side];
  createNote(side, path ? folderOf(path) : "");
});

// ---- Keys.
function moveInList(event) {
  const rows = [...sidePane.querySelectorAll(".file, .folder")], current = rows.indexOf(document.activeElement);
  if (current < 0 && event.target !== searchField) return false;
  const row = rows[current], isOpen = row?.getAttribute("aria-expanded");
  if (event.key === "ArrowDown") rows[Math.min(current + 1, rows.length - 1)]?.focus();
  else if (event.key === "ArrowUp") (rows[current - 1] || searchField).focus();
  else if (event.key === "ArrowRight" && isOpen === "false" || event.key === "ArrowLeft" && isOpen === "true") toggleFolder(row);
  else if (event.key === "ArrowLeft" && row) row.closest("ul").parentElement.querySelector(":scope > .line > .folder")?.focus();
  else return false;
  return true;
}

addEventListener("keydown", event => {
  if (event.isComposing || !model) return;
  const isCommand = event.metaKey || event.ctrlKey, key = event.key.toLowerCase();
  const isInText = event.target.closest?.("input:not([type=checkbox]), textarea, select, .cm-editor");
  if (isCommand && key === "p" && !event.shiftKey) {
    event.preventDefault();
    searchField.focus();
    searchField.select();
  } else if (event.target === searchField && event.key === "Enter") {
    sidePane.querySelector(".file")?.click();
  } else if (event.target === searchField && event.key === "Escape") {
    clearSearch();
  } else if (menu.contains(event.target) && ["ArrowDown", "ArrowUp"].includes(event.key) && $("[role=menuitem]", menu)) {
    event.preventDefault();
    const items = [...menu.querySelectorAll("[role=menuitem]")], step = event.key === "ArrowDown" ? 1 : -1;
    items.at((items.indexOf(document.activeElement) + step) % items.length).focus();
  } else if ((!isInText || event.target === searchField) && !isCommand && event.key.startsWith("Arrow") && !(event.target === searchField && event.key !== "ArrowDown")) {
    if (moveInList(event)) event.preventDefault();
  } else if (!isInText && isCommand && key === "z") {
    event.preventDefault();
    change(event.shiftKey ? "redo" : "undo");
  } else if (!isInText && event.ctrlKey && key === "y") {
    event.preventDefault();
    change("redo");
  }
}, true);

// ---- The window.
addEventListener("popstate", () => { if (model) select(selectedIn(location.hash), {isPushed: false}); });
addEventListener("beforeunload", event => { if (pane.isPending) { pane.flush(); event.preventDefault(); } });
new ResizeObserver(([{contentRect}]) => document.body.classList.toggle("narrow", contentRect.width < NARROW_PX)).observe(document.body);
document.body.classList.toggle("narrow", innerWidth < NARROW_PX);

// ---- The start.
let snippets = [];

/** Takes the snippets of the KB again. Returns whether they run: the editor keeps the ones it had when they fail. */
async function reloadSnippets() {
  const {source} = await read("/api/kb/snippets");
  try {
    snippets = await snippetExtension(source);
    return true;
  } catch (error) {
    toast(`Your LaTeX snippets fail to run: ${error.message}`);
    return false;
  }
}

function showConnection(kbState) {
  model = null;
  document.body.classList.add("is-connecting");
  drawConnection(notePane, kbState, async () => {
    document.body.classList.remove("is-connecting");
    history.replaceState(null, "", location.pathname);
    ui.selected = null;
    await start();
  });
}

async function start() {
  const kbState = await read("/api/kb/state");
  if (!kbState.kb) return showConnection(kbState);
  model = new KBModel(kbState);
  if (!kbState.has_agent) ui.isOnlyDifferences = false;
  await reloadSnippets();
  ui.selected = selectedIn(location.hash);
  document.body.classList.toggle("has-open", Boolean(ui.selected));
  draw();
  projects = (await read("/api/kb/pages")).projects;
  drawSide();
  await drawPane();
}

setInterval(() => {
  if (document.visibilityState !== "visible" || !model || drag || !menu.hidden) return;
  refresh().catch(() => { /* The server restarts: the next reading finds it. */ });
}, POLL_MS);
start().catch(error => { notePane.innerHTML = `<p class="empty">${escapeHtml(error.message)}</p>`; });
