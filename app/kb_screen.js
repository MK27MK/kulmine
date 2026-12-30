// The knowledge base (KB) screen: one tree for the user's KB and the agent's on the left (`kb_tree.js`), the open file on the
// right (`kb_note.js`), alone or beside others in tiles (`kb_tiles.js`), its settings (`kb_settings.js`). This file keeps the user's choices, reads the KB again when it
// changes, and turns clicks, keys and drags into the operations of `/api/kb/change`.
import {ACTIONS, drawTools, escapeHtml, iconHTML, menuRowHTML} from "/actions.js";
import {openFolderPicker} from "/folder_picker.js";
import {startNoteComments} from "/kb_comments.js";
import {NotePane, fileAt, folderPaneHTML, loadEditor, pagePaneHTML, paneHeadHTML} from "/kb_note.js";
import {drawConnection, drawSettings} from "/kb_settings.js";
import * as steps from "/kb_steps.js";
import {DEFAULT_KINDS, KBModel, NAME, OpenFolders, currentKinds, foldersAround, isUnder, keepFocus, listHTML, titleOf} from "/kb_tree.js";
import {TextSearch} from "/kb_text_search.js";
import {Tiles, nearestSide} from "/kb_tiles.js";
import {snippetExtension} from "/latex_snippets.js";
import {askReason} from "/reason_menu.js";
import {closeOnEscape, hideTip, hideToast, post, read, toast} from "/shared.js";
import {LOADING, comparable, failureHTML, moveInTree, nameOf, plural} from "/tree.js";
import {folderOf, isKbSkill, shownPath} from "/kb_tree.js";

const POLL_MS = 3000;
const SEARCH_DELAY_MS = 200;
const DRAG_START_PX = 5;
const OPEN_ON_HOVER_MS = 600;
/** A note opens as plain text when the editor takes longer than this to load. */
const EDITOR_WAIT_MS = 4000;
const CHOICES_KEY = "kulmine.kb.choices";

const $ = (selector, element = document) => element.querySelector(selector);
const listPane = $("#list"), menu = $("#menu");
/** The search field of each tab of the list. */
const fieldByTab = {files: $("#search"), text: $("#text-search")}, searchField = fieldByTab.files;
listPane.tabIndex = -1;

let model = null;
let projects = [];

// ---- The user's choices kept from one visit to the next. The address holds the open file.
const saved = (() => { try { return JSON.parse(localStorage.getItem(CHOICES_KEY)) || {}; } catch { return {}; } })();
const ui = {
  isOnlyDifferences: saved.isOnlyDifferences ?? true,
  kinds: currentKinds(saved.kinds || DEFAULT_KINDS),
  isKindsOpen: saved.isKindsOpen || false,
  arrange: saved.arrange || "mine",
  folders: new OpenFolders(saved),
  isIdsNoticeHidden: saved.isIdsNoticeHidden || false,
  // The folder of the last page the user moved to My KB.
  pageFolder: saved.pageFolder || "",
  // The address of the last file read: `/kb` opens it again.
  lastHash: saved.lastHash || "",
  // The tiles of the last visit, each with the address of its file.
  layout: saved.layout || null, hashByTile: saved.hashByTile || {},
  query: "", matches: [], isSearching: false,
  // The list shows the files or the passages of a search. Each tab keeps its scroll.
  tab: "files", scrollByTab: {files: 0, text: 0},
  /** The file selected in the active tile. */
  get selected() { return tiles.active?.selected ?? null; },
  /** The view of the tree, for the folders open in it. */
  get view() { return this.isOnlyDifferences ? "differences" : this.arrange; },
  /** Whether a folder of the tree shows its content: the user's choice, else every folder with a difference, and in the
   * whole KB only the ones around the open file. The pages of a project stay folded. */
  isOpen(path, {isOfPages = false, holdsSelected = false}) {
    return this.folders.isOpen(this.view, path, {isOpenByItself: this.isOnlyDifferences && !isOfPages, holdsSelected});
  },
};

function keepChoices() {
  const {isOnlyDifferences, kinds, isKindsOpen, arrange, folders: {isOpenByPath, isAllOpenByView}, isIdsNoticeHidden, pageFolder, lastHash, layout, hashByTile} = ui;
  localStorage.setItem(CHOICES_KEY, JSON.stringify({isOnlyDifferences, kinds: [...kinds], isKindsOpen, arrange, isOpenByPath, isAllOpenByView, isIdsNoticeHidden, pageFolder, lastHash, layout, hashByTile}));
}

// ---- The left side: the list and the controls above it.
function drawList() {
  const {scrollTop} = listPane;
  keepFocus(listPane, () => { listPane.innerHTML = ui.tab === "text" ? textSearch.listHTML : listHTML(model, ui, projects); });
  listPane.scrollTop = scrollTop;
  updateFoldTool();
  if (ui.tab === "text") {
    $("#n-of-matches").textContent = textSearch.summary;
    return;
  }
  const n_of_matches = ui.query.trim() && !ui.isSearching ? listPane.querySelectorAll(".file").length : null;
  $("#n-of-matches").textContent = n_of_matches === null ? "" : `${n_of_matches || "No"} ${n_of_matches === 1 ? "match" : "matches"}`;
}

/** The tool beside the tabs closes every folder, or opens them all once they are closed. */
function updateFoldTool() {
  const tool = $("#fold-all"), foldRows = [...listPane.querySelectorAll(".tree .folder[aria-expanded]")];
  // The matches of a search among the files stay open.
  tool.disabled = !foldRows.length || ui.tab === "files" && Boolean(ui.query.trim());
  const isAnyOpen = !foldRows.length || foldRows.some(row => row.getAttribute("aria-expanded") === "true"), action = isAnyOpen ? "collapseAll" : "expandAll";
  if (tool.dataset.tool === action) return;
  const {icon, name} = ACTIONS[action];
  Object.assign(tool.dataset, {tool: action, tip: name});
  tool.setAttribute("aria-label", name);
  tool.innerHTML = iconHTML(icon);
}

function foldAll() {
  const isOpening = $("#fold-all").dataset.tool === "expandAll";
  if (ui.tab === "text") return textSearch.setAllOpen(isOpening);
  ui.folders.setAll(ui.view, isOpening, model.entryByKey.get(ui.selected?.key)?.[ui.arrange] || "");
  keepChoices();
  drawList();
}

function drawControls() {
  const {state} = model, n_of_differences = model.differences.filter(entry => model.differs(entry, ui.kinds)).length;
  $("#kb-name").textContent = state.name;
  $("#n-of-differences").textContent = n_of_differences;
  $("#only-differences").setAttribute("aria-pressed", ui.isOnlyDifferences);
  $("#all-notes").setAttribute("aria-pressed", !ui.isOnlyDifferences);
  for (const [tab, field] of Object.entries(fieldByTab)) {
    $(`#${tab}-tab`).setAttribute("aria-pressed", ui.tab === tab);
    field.closest(".searchbox").hidden = ui.tab !== tab;
  }
  $("#show").hidden = !state.has_agent || ui.tab === "text";
  for (const [id, label] of [["undo", state.undo], ["redo", state.redo]]) {
    const button = $(`#${id}`), name = id === "undo" ? "Undo" : "Redo";
    button.disabled = !label;
    button.dataset.tip = label ? `${name}: ${label.replace(/\.$/, "")}` : name;
  }
}

function draw() {
  drawControls();
  drawList();
}

// ---- The open file. Its key is in the address, so that Back returns to the file before and a link opens one.
const hashOf = selected => !selected ? "" : selected.page ? `#page=${encodeURIComponent(selected.page)}`
  : selected.isSettings ? "#settings" : `#${encodeURIComponent(selected.key)}`;

function selectedIn(hash) {
  let address = "";
  try { address = decodeURIComponent(hash.replace(/^#/, "")); } catch { /* A typed address with a stray percent sign opens no file. */ }
  if (!address || ["kb", "vault"].includes(address)) return null;
  if (address === "settings") return {isSettings: true};
  if (address.startsWith("page=")) return {page: address.slice(5)};
  // A page of the app links a note by its path, which is also the key of a note without an id, after `path:`.
  const entry = model.entryByKey.get(address) || entryAt(address.replace(/^path:/, ""));
  return entry ? {key: entry.key} : null;
}

const entryAt = path => model.files.find(({mine}) => mine === path) || model.files.find(({ai}) => ai === path);

steps.readFilesWith(hash => model ? hashOf(selectedIn(hash)) : "");

function keepLastFile() {
  if (ui.selected?.isSettings) return;
  ui.lastHash = hashOf(ui.selected);
  keepTiles();
}

/** Keeps the layout of the tiles and their files for the next visit. */
function keepTiles() {
  if (!areTilesOpen) return;
  ui.layout = tiles.layout();
  ui.hashByTile = Object.fromEntries(tiles.all.map(({id, selected}) => [id, hashOf(selected)]));
  keepChoices();
}

/** Keeps the note of a tile selected under its new key: a note without an id has its path as key. */
function takeKey(tile, key) {
  tile.selected = {key};
  if (tile.openNote) tile.openNote = key;
  if (tile === tiles.active) {
    steps.rename(hashOf(tile.selected));
    keepLastFile();
  } else keepTiles();
  tile.pane.follow(key);
}

// ---- The tiles. Each has its selected file, its pane and the key of the note open in it; the active one follows the tree.
/** Whether the tiles have their files: until then a change of the layout is the start of the screen, not one of the user's. */
let areTilesOpen = false;
const tiles = new Tiles($("#tiles"), {
  fill: tile => {
    Object.assign(tile, {selected: null, openNote: null, n_of_openings: 0, pane: new NotePane(tile.element, {
      model: () => model, kinds: () => ui.kinds, snippets: () => snippets, follow, change, onSaved: () => refresh(), redraw: () => redrawNote(tile), onDrawn: () => comments.refresh(),
    })});
    comments.watch(tile.pane);
  },
  onActivate: tile => {
    // A new tile has no file yet: its opening writes the address.
    if (!areTilesOpen || !model || !tile?.selected) return;
    // Another tile is another file read. After a move in the history the address names it already.
    if (hashOf(tile.selected) !== hashOf(selectedIn(location.hash))) steps.open(hashOf(tile.selected));
    updateArrows();
    keepLastFile();
    drawList();
  },
  // A text still to save goes on from the closed tile.
  onClose: tile => {
    tile.pane.close();
    closedPanes.add(tile.pane);
  },
  onChange: keepTiles,
});
/** The panes of closed tiles, which may hold a text the web app has yet to save. */
const closedPanes = new Set();
const flushAll = () => Promise.all([...tiles.all.map(({pane}) => pane), ...closedPanes].map(async pane => {
  await pane.flush();
  if (!pane.isPending) closedPanes.delete(pane);
}));
const tileOfNote = key => tiles.all.find(({selected}) => selected?.key === key);

/** Opens a file in a tile of its own, on one side of another tile. A file already open keeps its tile. */
async function openBeside(selected, {reference = tiles.active, direction = "right"} = {}) {
  if (!tileOfNote(selected.key)) {
    tiles.activate(reference);
    // The first file needs no second tile.
    if (reference.selected) tiles.add({reference, direction});
  }
  await select(selected);
}

/** Dims the arrows with nowhere to go, in every tile. */
function updateArrows() {
  for (const {element} of tiles.all) steps.updateSteps(element);
}

const comments = startNoteComments({panes: () => tiles.all.map(({pane}) => pane), activePane: () => tiles.active.pane, button: $("#comments"), model: () => model, select,
  differs: entry => model.differs(entry, ui.kinds)});

async function select(selected, {view = null, part = "", passage = null, isPushed = true, isTitleFocused = false} = {}) {
  hideTip();
  // One tile for each file: two editors of one note would save over each other.
  const tileThere = selected?.key && tileOfNote(selected.key);
  if (tileThere) tiles.activate(tileThere);
  const tile = tiles.active, {element: notePane} = tile;
  const isSameFile = selected?.key && selected.key === ui.selected?.key, previousKey = ui.selected?.key;
  if (isPushed && !isSameFile) steps.open(hashOf(selected));
  tile.selected = selected;
  keepLastFile();
  document.body.classList.toggle("has-open", Boolean(selected));
  drawList();
  // A narrow window shows the list or the file: the focus goes along.
  if (document.body.classList.contains("narrow")) {
    const row = [...listPane.querySelectorAll("[data-entry]")].find(({dataset}) => dataset.entry === previousKey);
    (selected ? notePane : row || listPane).focus({preventScroll: Boolean(selected)});
  }
  await drawPane({view, part}, tile);
  if (passage) await tile.pane.showPassage(passage);
  else if (!part) notePane.scrollTop = 0;
  updateArrows();
  if (isTitleFocused) tile.pane.focusTitle();
}

/** Gives the focus to the pane when the focused control has left the screen, so that the next key goes on from there. */
function keepFocusOnScreen() {
  const notePane = tiles.active.element;
  if (document.activeElement === document.body && notePane.checkVisibility()) notePane.focus({preventScroll: true});
}

/** Shows `html` in the pane of a tile, for all that is not a note. */
function showInPane({element: notePane}, html) {
  keepFocus(notePane, () => { notePane.innerHTML = html; });
  drawTools(notePane);
}

/** Draws the pane of the file selected in a tile, in the given view, else as a comparison when its two versions differ on the ticked
 * kinds. One version shows alone when they match or the other KB lacks the note. */
async function drawPane({view = null, part = ""} = {}, tile = tiles.active) {
  await tile.attached;
  const opening = ++tile.n_of_openings, {selected, pane, element: notePane} = tile;
  const entry = model.entryByKey.get(selected?.key);
  const isLeaving = tile.openNote && tile.openNote !== entry?.key;
  if (!entry || entry.keys || isLeaving) pane.close();
  if (selected?.isSettings) {
    tile.openNote = null;
    return drawSettings(notePane, model.state, {read, refresh, redraw: () => drawPane({}, tile), reloadSnippets, reconnect: showConnection, togglePrivate});
  }
  if (selected?.page) {
    tile.openNote = null;
    const project = projects.find(({pages}) => pages.some(({address}) => address === selected.page));
    if (project) showInPane(tile, pagePaneHTML(project.pages.find(({address}) => address === selected.page), project));
    else showInPane(tile, `${paneHeadHTML({title: ""})}<p class="empty">This page is gone from its project.</p>`);
    return;
  }
  if (!entry || entry.keys) {
    tile.openNote = null;
    showInPane(tile, entry ? folderPaneHTML(model, entry, ui.kinds) : `${paneHeadHTML({title: ""})}<p class="empty">Select a note.</p>`);
    return;
  }
  const path = entry.mine || entry.ai;
  if (tile.openNote !== entry.key) pane.showLoading(path);
  tile.openNote = null;
  try {
    // A text the web app has yet to save, as after a stop, reaches the note before its reading.
    await pane.flush();
    const [note] = await Promise.all([read(`/api/kb/note?key=${encodeURIComponent(entry.key)}`), editorReady]);
    if (opening !== tile.n_of_openings) return;
    pane.open(entry, note, view || (model.differs(entry, ui.kinds) ? "compare" : "mine"), {part});
    tile.openNote = entry.key;
  } catch (error) {
    if (opening === tile.n_of_openings) pane.showFailure(path, error);
  }
}

/** Draws the open note again in its view, as when the pane takes another width. */
async function redrawNote(tile = tiles.active) {
  const {element: notePane, pane} = tile, {scrollTop} = notePane;
  await drawPane({view: pane.view}, tile);
  notePane.scrollTop = scrollTop;
}

let nOfReadings = 0, latestReading = 0;
/** Reads the KB again. `isRedrawn` draws the open file anew, as after a change made with a button. */
async function refresh({isRedrawn = false} = {}) {
  const reading = ++nOfReadings;
  const kbState = await read(`/api/kb/state?version=${isRedrawn ? "" : model?.state.version || ""}`);
  // The answer to a reading that started earlier can arrive last, with the KB as it was before a change.
  if (!kbState || reading < latestReading) return;
  latestReading = reading;
  if (!kbState.kb) return showConnection(kbState);
  const previousModel = model;
  model = new KBModel(kbState);
  const readings = tiles.all.map(tile => refreshTile(tile, previousModel, isRedrawn));
  draw();
  if (previousModel && ui.tab === "text") textSearch.ask();
  updateArrows();
  await Promise.all(readings);
}

/** Brings the file of a tile up to the model just read, after `previousModel`. */
async function refreshTile(tile, previousModel, isRedrawn) {
  const {pane, element: notePane} = tile, previousEntry = previousModel?.entryByKey.get(tile.selected?.key);
  // A note gets an id from a copy or from Add ids, so its key changes while its place stays. A folder has its path in My KB as
  // key: it takes a new one when the user copies its name and leaves it in its folder.
  const entryInSamePlace = previousEntry && !model.entryByKey.has(previousEntry.key) && (previousEntry.keys
    ? model.moves.find(({mine, ai}) => mine === previousEntry.mine || ai === previousEntry.ai) : entryAt(previousEntry.ai || previousEntry.mine));
  if (entryInSamePlace) takeKey(tile, entryInSamePlace.key);
  if (tile.selected?.key && !model.entryByKey.has(tile.selected.key)) {
    // The tile of a note that is gone closes. The last one stays, and a narrow window gives the list back.
    if (tiles.all.length > 1) return tiles.close(tile);
    return select(null, {isPushed: false});
  }
  const {openNote} = tile;
  if (!openNote) {
    // The settings and a page of a project stay as they are.
    if ((isRedrawn || entryInSamePlace) && !tile.selected?.isSettings && !tile.selected?.page) await drawPane({}, tile);
    return;
  }
  const entry = model.entryByKey.get(openNote), {n_of_saves, view} = pane;
  const note = await read(`/api/kb/note?key=${encodeURIComponent(openNote)}`);
  if (tile.openNote !== entry.key || pane.n_of_saves !== n_of_saves) return;
  if (isRedrawn) {
    const {scrollTop} = notePane, isDifferentAgain = !previousEntry?.kinds && model.differs(entry, ui.kinds);
    pane.open(entry, note, isDifferentAgain ? "compare" : view);
    notePane.scrollTop = scrollTop;
  } else pane.receive(entry, note);
}

// ---- Changes. Each one waits for the one before, then its label shows with a button to undo it.
let running = Promise.resolve();
// These leave the text of a note as it is: its editor stays, with the cursor in it.
const TEXT_KEEPING_OPERATIONS = ["place", "create_folder"];

function change(operation, parameters = {}) {
  const next = running.then(() => runChange(operation, parameters));
  running = next.catch(() => null);
  return next;
}

async function runChange(operation, parameters) {
  await flushAll();
  const isHistory = operation === "undo" || operation === "redo";
  let answer;
  try { answer = await post("/api/kb/change", {operation, ...parameters}); }
  catch (error) {
    toast(error.message);
    await refresh({isRedrawn: true}).catch(() => { /* The next reading finds the server again. */ });
    return null;
  }
  askReason(isHistory ? "" : answer.correction);
  // A note without an id takes a new key with its new place.
  const placedTile = operation === "place" && tileOfNote(parameters.key);
  if (placedTile && answer.note && answer.note !== parameters.key) takeKey(placedTile, answer.note);
  await refresh({isRedrawn: !(tiles.active.openNote && TEXT_KEEPING_OPERATIONS.includes(operation))});
  if (isHistory && model.entryByKey.has(answer.note) && answer.note !== ui.selected?.key) await select({key: answer.note});
  keepFocusOnScreen();
  if (isHistory) toast(`${operation === "undo" ? "Undone" : "Redone"}: ${answer.label}`);
  else if (answer.label) toast(answer.label, () => change("undo"));
  return answer;
}

/** Opens the file a link of a note on `side` leads to, on the same side unless its versions differ. */
const openLinked = (key, side, part) => select({key}, {view: model.entryByKey.get(key)?.kinds ? null : side, part});

/** Opens the file an HTML note links. The note runs apart from the app and may send anything: only the address of a file counts. */
addEventListener("message", ({data, source}) => {
  const tile = source && tiles.all.find(({pane}) => pane.hasFrame(source)), file = tile && fileAt(String(data?.linkedFile ?? ""));
  if (!file || !model) return;
  const {side, path, part} = file, onSide = model.files.filter(entry => entry[side]);
  const entry = onSide.find(candidate => candidate[side] === path) || onSide.find(candidate => comparable(candidate[side]) === comparable(path));
  if (!entry) return toast(`${NAME[side]} has no file “${path}”.`);
  tiles.activate(tile);
  openLinked(entry.key, side, part);
});

/** Opens the note a link leads to. As in Obsidian, a link to a missing note creates it. */
async function follow({target, part}, side, path) {
  if (!target) return select({key: ui.selected.key}, {view: side, part});
  const reached = await read(`/api/kb/reached?${new URLSearchParams({side, note: path, target})}`).catch(error => { toast(error.message); return null; });
  if (!reached) return;
  if (reached.key) return openLinked(reached.key, side, part);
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
    .filter(({path}) => words.every(word => comparable(nameOf(shownPath(path))).includes(word)))
    .sort((first, second) => nameOf(shownPath(first.path)).length - nameOf(shownPath(second.path)).length).slice(0, 40);
  drawList();
  if (!words.length) return;
  searchTimer = setTimeout(async () => {
    const answer = await read(`/api/kb/search?q=${encodeURIComponent(query)}`).catch(error => { toast(error.message); return null; });
    if (ui.query !== query) return;
    ui.isSearching = false;
    if (answer) ui.matches = answer.matches;
    drawList();
  }, SEARCH_DELAY_MS);
}

const textSearch = new TextSearch(() => { if (model && ui.tab === "text") drawList(); });

/** Shows a tab of the list: `files` or `text`, the search of the text of the notes. */
function showTab(tab, {isFieldFocused = false} = {}) {
  // A narrow window shows the list again.
  if (document.body.classList.contains("narrow") && ui.selected) select(null);
  if (ui.tab !== tab) {
    ui.scrollByTab[ui.tab] = listPane.scrollTop;
    ui.tab = tab;
    // The KB may have changed since the matches came.
    if (tab === "text") textSearch.ask();
    draw();
    listPane.scrollTop = ui.scrollByTab[tab];
  }
  if (!isFieldFocused) return;
  fieldByTab[tab].focus();
  fieldByTab[tab].select();
}

/** Shows a folder of one side in the tree, open, as a folder in the header of a note asks. */
function showFolder(folder, side) {
  const path = side === ui.arrange ? folder : model.translated(folder, side);
  showTab("files");
  if (ui.query) clearSearch();
  // A folder that holds one folder alone shares its row, whose path is the one of the inner folder.
  const rowOf = () => [...listPane.querySelectorAll(".line[data-folder]")].find(({dataset}) => isUnder(dataset.folder, path));
  const openTo = target => {
    for (const opened of [...foldersAround(target), target]) ui.folders.set(ui.view, opened, true);
    drawList();
  };
  openTo(path);
  if (!rowOf() && ui.isOnlyDifferences) {
    showAll(true);
    openTo(path);
  }
  const row = rowOf();
  if (!row) return;
  if (row.dataset.folder !== path) openTo(row.dataset.folder);
  keepChoices();
  $(".folder", rowOf()).focus();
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
// The keyboard of a touch screen changes the height of the window: a menu with a field stays open with the text the user types.
addEventListener("resize", () => {
  if (menu.hidden) return;
  if ($("input", menu)) placeMenu();
  else closeMenu({isFocusReturned: true});
});

function closeMenu({isFocusReturned = false} = {}) {
  if (menu.hidden) return;
  forgetEscape();
  menu.hidden = true;
  menu.className = "";
  menu.replaceChildren();
  menuOpener.setAttribute("aria-expanded", "false");
  if (isFocusReturned && menuOpener.isConnected) menuOpener.focus();
}

/** Opens the menu of a file, or of a folder, of one side. */
function openActions(button) {
  const {menu: kind, entry: key, path, side} = button.dataset;
  menuTarget = {key, path, side};
  const isPrivate = model.state.private.includes(path), isInsidePrivate = model.state.private.some(folder => isUnder(path, folder));
  // The agent finds a KB skill only among the others, so it stays there.
  const moveRows = isKbSkill(model.entryByKey.get(key)?.[side] || `${path}/SKILL.md`) ? [] : [menuRowHTML("move")];
  const placeRows = [menuRowHTML("rename"), ...moveRows, menuRowHTML("delete", {name: `Delete from ${NAME[side]}`})];
  if (kind === "folder" && side === "mine" && (isPrivate || !isInsidePrivate)) {
    placeRows.splice(-1, 0,menuRowHTML("private", {name: isPrivate ? "Let the agent read it" : "Make private"}));
  }
  const newRows = kind === "folder" ? [menuRowHTML("add", {name: "New note", act: "new-note-here"}), menuRowHTML("add", {name: "New folder", act: "new-folder"})] : [];
  // The open note of a narrow window covers Undo, Redo and Comments, at the top of the list.
  const isListCovered = tiles.active.element.contains(button) && document.body.classList.contains("narrow");
  const historyRows = isListCovered ? ["undo", "redo"].filter(operation => model.state[operation]).map(operation => menuRowHTML(operation)) : [];
  if (kind !== "folder" && !document.body.classList.contains("narrow") && !tileOfNote(key)) placeRows.unshift(menuRowHTML("openBeside", {act: "open-beside"}));
  if (isListCovered) historyRows.push(menuRowHTML("comments", {name: $("#comments").getAttribute("aria-label")}));
  if (kind !== "folder" && tiles.active.element.contains(button) && tiles.active.pane.isSearchable) placeRows.unshift(menuRowHTML("find"));
  openMenu(button, `<div role="menu" aria-label="${escapeHtml(button.getAttribute("aria-label"))}">${[...historyRows, ...newRows, ...placeRows].join("")}</div>`);
}

function askName({label, name = "", button}, onNamed) {
  openMenu(menuOpener, `<form><label>${label}<input type="text" value="${escapeHtml(name)}" required autocomplete="off"></label><button class="btn primary" type="submit">${button}</button></form>`);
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
  openFolderPicker({container: menu, top: 0, animate: false, folders: model.state.folders[side], added: new Set(), current, kbName: model.state.name,
    onChoose: folder => { closeMenu({isFocusReturned: true}); onChosen(folder); }, onClose: () => closeMenu({isFocusReturned: true})});
  placeMenu();
}

/** The file or the folder whose menu is open: its key for `/api/kb/change`, its side and its path there. */
function targetOfMenu() {
  const {key, path, side} = menuTarget, entry = model.entryByKey.get(key);
  return {key: key || `folder:${path}`, side, path: entry ? entry[side] : path, title: entry ? titleOf(entry[side]) : nameOf(path)};
}

async function setPrivateFolders(folders, message, {isUndone = false} = {}) {
  const previousFolders = model.state.private;
  try { await post("/api/kb/excluded", {folders}); }
  catch (error) { toast(error.message); return; }
  await refresh({isRedrawn: true});
  if (ui.selected?.isSettings) await drawPane();
  keepFocusOnScreen();
  toast(isUndone ? `Undone: ${message}` : message, isUndone ? null : () => setPrivateFolders(previousFolders, message, {isUndone: true}));
}

/** Makes a folder of My KB private, or lets the agent read it again. */
function togglePrivate(folder) {
  const privateFolders = model.state.private, folderName = nameOf(folder);
  // A private folder covers the folders inside it.
  return privateFolders.includes(folder)
    ? setPrivateFolders(privateFolders.filter(privateFolder => privateFolder !== folder), `Let the agent read ${folderName}`)
    : setPrivateFolders([...privateFolders.filter(privateFolder => !isUnder(privateFolder, folder)), folder], `Made ${folderName} private`);
}

// ---- The clicks, by the `data-act` of the control.
function toggleFolder(row) {
  if (row.dataset.note) return textSearch.toggle(row.dataset.note);
  ui.folders.set(ui.view, row.dataset.toggle, row.getAttribute("aria-expanded") !== "true");
  keepChoices();
  drawList();
}

function showAll(isAll) {
  ui.isOnlyDifferences = !isAll;
  keepChoices();
  draw();
}

/** Sets one of the choices and draws the list with it. */
function choose(choice) {
  Object.assign(ui, choice);
  keepChoices();
  drawList();
}

/** Says on a button what it is doing. It ignores the clicks until the list is drawn again, and keeps the focus. */
function showBusy(button, text) {
  button.setAttribute("aria-disabled", "true");
  button.textContent = text;
}

const HANDLERS = {
  // The list.
  "open-note": ({dataset}, _, event) => (event.metaKey || event.ctrlKey ? openBeside : select)({key: dataset.entry}),
  "open-page": ({dataset}) => select({page: dataset.page}),
  "toggle-folder": (row, clicked) => row.dataset.entry && !clicked.closest(".chev") ? select({key: row.dataset.entry}) : toggleFolder(row),
  "toggle-passages": toggleFolder,
  "open-passage": ({dataset: {entry, side, part, line, column, length, passage}}) => {
    textSearch.shownPassage = passage;
    return select({key: entry}, {view: side, passage: {part, line: Number(line), column: Number(column), length: Number(length)}});
  },
  "toggle-kinds": () => choose({isKindsOpen: !ui.isKindsOpen}),
  "arrange": ({dataset}) => choose({arrange: dataset.arrange}),
  "hide-ids-notice": () => choose({isIdsNoticeHidden: true}),
  "stop-ignoring-all": () => change("stop_leaving", {keys: model.leftEntries.map(({key}) => key)}),
  "copy-kind": ({dataset}) => change("copy_kind", {kind: dataset.copiedKind, source: "ai"}),
  "copy-all": async button => {
    showBusy(button, "Copying…");
    await change("copy_all");
    drawList();
  },
  "backup": async button => {
    showBusy(button, "Backing up…");
    const backup = await post("/api/kb/backup", {}).catch(error => ({error: error.message}));
    toast(backup.error ? `Backup failed. ${backup.error}` : `Backed up ${NAME.mine}`);
    await refresh();
    drawList();
  },
  "add-ids": async button => {
    showBusy(button, "Adding ids…");
    const answer = await post("/api/kb/ids", {}).catch(error => { toast(error.message); return null; });
    if (answer) toast(`Added ids to ${plural(answer.n_of_notes, "note")}${answer.commit ? ` in commit ${answer.commit.slice(0, 7)}` : ""}`);
    await refresh({isRedrawn: true});
    if (ui.selected?.isSettings) await drawPane();
  },
  // The open file.
  "close": () => select(null),
  "close-tile": button => tiles.close(tiles.tileOf(button)),
  "stepBack": () => takeStep("stepBack"),
  "stepForward": () => takeStep("stepForward"),
  "show-folder": ({dataset: {path, side}}) => showFolder(path, side),
  "menu": openActions,
  "view": ({dataset}) => tiles.active.pane.flush().then(() => drawPane({view: dataset.view})),
  "decide": ({dataset}) => change("copy", {keys: [ui.selected.key], source: dataset.source}),
  "ignore": () => change("leave", {keys: [ui.selected.key]}),
  "stop-ignoring": () => change("stop_leaving", {keys: [ui.selected.key]}),
  "copy-part": ({dataset}) => change("copy", {keys: [ui.selected.key], source: dataset.source, parts: [dataset.part]}),
  "copy-passage": button => tiles.active.pane.copyPassage(button),
  "move-page": button => askFolder(button, "mine", ui.pageFolder, async folder => {
    ui.pageFolder = folder;
    const answer = await change("keep_page", {address: ui.selected.page, folder});
    projects = (await read("/api/kb/pages")).projects;
    if (answer) await select({key: answer.note});
  }),
  "retry": () => model ? drawPane() : start(),
  "reload": () => location.reload(),
  // The menu.
  "find": () => {
    const {side} = menuTarget;
    closeMenu();
    tiles.active.pane.find(side);
  },
  "open-beside": () => {
    const {key} = menuTarget;
    closeMenu();
    return openBeside({key});
  },
  "rename": () => {
    const {key, side, title} = targetOfMenu();
    askName({label: "Name", name: title, button: "Rename"}, name => change("place", {key, side, name}));
  },
  "move": () => {
    const {key, side, path} = targetOfMenu();
    askFolder(menuOpener, side, folderOf(path), folder => change("place", {key, side, folder}));
  },
  "delete": () => {
    const {key, side} = targetOfMenu();
    closeMenu({isFocusReturned: true});
    return change("delete", {key, side});
  },
  "undo": () => stepInHistory("undo"),
  "redo": () => stepInHistory("redo"),
  "comments": () => {
    closeMenu({isFocusReturned: true});
    $("#comments").click();
  },
  "new-note-here": () => {
    const {side, path} = targetOfMenu();
    closeMenu({isFocusReturned: true});
    return createNote(side, path);
  },
  "new-folder": () => {
    const {side, path} = targetOfMenu();
    askName({label: "Name of the new folder", button: "Create"}, name => {
      if (ui.isOnlyDifferences) showAll(true);
      ui.folders.set(ui.view, path, true);
      return change("create_folder", {side, folder: path ? `${path}/${name}` : name});
    });
  },
  "private": () => {
    const {path} = targetOfMenu();
    closeMenu({isFocusReturned: true});
    return togglePrivate(path);
  },
};

function takeStep(action) {
  const fileHash = steps.step(action);
  if (fileHash) return select(selectedIn(fileHash), {isPushed: false});
}

function stepInHistory(operation) {
  closeMenu({isFocusReturned: true});
  return change(operation);
}

HANDLERS["new-note"] = () => {
  const side = ui.arrange, path = model.entryByKey.get(ui.selected?.key)?.[side];
  return createNote(side, path ? folderOf(path) : "");
};

let isClickSpent = false;

document.addEventListener("click", event => {
  const {target} = event;
  // The panel and the toolbar of the comments have tools of the same names, such as Delete, with a handler of their own.
  const control = target.closest(".k-ui") ? null : target.closest("[data-act]");
  if (isClickSpent || control?.getAttribute("aria-disabled") === "true") return;
  if (!menu.hidden && !menu.contains(target)) {
    const isOpener = control === menuOpener;
    closeMenu({isFocusReturned: isOpener});
    if (isOpener) return;
  }
  if (control && (model || control.dataset.act === "retry")) HANDLERS[control.dataset.act]?.(control, target, event);
});
listPane.addEventListener("change", ({target}) => {
  const {kind} = target.dataset;
  if (!kind) return;
  ui.kinds[target.checked ? "add" : "delete"](kind);
  keepChoices();
  draw();
});
searchField.addEventListener("input", () => { if (model) searchFor(searchField.value); });
fieldByTab.text.addEventListener("input", ({target}) => { if (model) textSearch.searchFor(target.value); });
$("#files-tab").addEventListener("click", () => { if (model) showTab("files"); });
$("#text-tab").addEventListener("click", () => { if (model) showTab("text", {isFieldFocused: true}); });
$("#fold-all").addEventListener("click", () => { if (model) foldAll(); });
$("#only-differences").addEventListener("click", () => showAll(false));
$("#all-notes").addEventListener("click", () => showAll(true));
$("#undo").addEventListener("click", () => change("undo"));
$("#redo").addEventListener("click", () => change("redo"));
$("#settings").addEventListener("click", () => select({isSettings: true}));
$("#new-note").addEventListener("click", () => HANDLERS["new-note"]());

// ---- The drag of a file or a folder to a folder, or of a file to a side of a tile, where it opens. A copy of its row follows the pointer, held by the point pressed.
let drag = null;

listPane.addEventListener("pointerdown", event => {
  const row = event.target.closest(".line[data-folder] > .folder, .file[data-entry]:not(.ghost)");
  if (!row || event.button || event.pointerType === "touch" || ui.query || ui.tab === "text") return;
  const {left, top, width} = row.getBoundingClientRect(), {folder} = row.parentElement.dataset;
  const {entry: key, side} = folder === undefined ? row.dataset : {entry: `folder:${folder}`, side: row.parentElement.dataset.side};
  drag = {key, side, folder, row, startX: event.clientX, startY: event.clientY, offsetX: event.clientX - left, offsetY: event.clientY - top, width,
    chip: null, target: null, tile: null, hoverTimer: 0};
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
  const pointed = document.elementFromPoint(event.clientX, event.clientY), target = pointed?.closest("#list .line[data-folder]") || null;
  const isAllowed = target && (drag.folder === undefined || !isUnder(target.dataset.folder, drag.folder));
  aimDrag(isAllowed ? target : null);
  aimAtTile(drag.folder === undefined ? tiles.tileOf(pointed) : null, event);
  scrollWhileDragging(event.clientY);
}

function aimDrag(target) {
  if (target === drag.target) return;
  drag.target?.classList.remove("drop");
  target?.classList.add("drop");
  drag.target = target;
  clearTimeout(drag.hoverTimer);
  const closedFolder = target?.querySelector(".folder[aria-expanded='false']");
  if (closedFolder) drag.hoverTimer = setTimeout(() => toggleFolder(closedFolder), OPEN_ON_HOVER_MS);
}

/** Marks the half of a tile where the dragged file opens: the whole of a tile without a file. */
function aimAtTile(tile, event) {
  const frameOf = ({element}) => element.closest("[data-dragon-tile]");
  if (drag.tile && drag.tile !== tile) delete frameOf(drag.tile).dataset.drop;
  drag.tile = tile;
  if (!tile) return;
  drag.direction = nearestSide(tile, event);
  frameOf(tile).dataset.drop = tile.selected ? drag.direction : "whole";
}

function scrollWhileDragging(pointerY) {
  const {top, bottom} = listPane.getBoundingClientRect(), edge = 40;
  if (pointerY < top + edge) listPane.scrollTop -= 8;
  else if (pointerY > bottom - edge) listPane.scrollTop += 8;
}

function endDrag({isDropped}) {
  const ended = drag;
  drag = null;
  if (!ended?.chip) return;
  clearTimeout(ended.hoverTimer);
  ended.chip.remove();
  ended.target?.classList.remove("drop");
  if (ended.tile) delete ended.tile.element.closest("[data-dragon-tile]").dataset.drop;
  document.body.classList.remove("dragging");
  isClickSpent = true;
  setTimeout(() => { isClickSpent = false; });
  if (isDropped && ended.tile) openBeside({key: ended.key}, {reference: ended.tile, direction: ended.direction});
  else if (isDropped && ended.target) change("place", {key: ended.key, side: ended.side, folder: ended.target.dataset.folder});
}

addEventListener("pointermove", moveDrag);
addEventListener("pointerup", () => endDrag({isDropped: true}));
addEventListener("pointercancel", () => endDrag({isDropped: false}));

// ---- Keys.
const isInText = ({target}) => Boolean(target.closest?.("input:not([type=checkbox]), textarea, select, .cm-editor"));
const isCommand = event => (event.metaKey || event.ctrlKey) && !event.altKey;

function moveInMenu(event) {
  const menuRows = [...menu.querySelectorAll("[role=menuitem]")], current = menuRows.indexOf(document.activeElement);
  const next = {ArrowDown: (current + 1) % menuRows.length, ArrowUp: current - 1, Home: 0, End: -1}[event.key];
  if (!menuRows.length || next === undefined) return false;
  menuRows.at(next).focus();
  return true;
}

addEventListener("keydown", event => {
  if (event.isComposing || !model) return;
  const listField = fieldByTab[ui.tab], key = event.key.toLowerCase(), isPlain = !event.metaKey && !event.ctrlKey && !event.altKey;
  if (isCommand(event) && key === "k" && !event.shiftKey || key === "/" && isPlain && !isInText(event)) {
    event.preventDefault();
    showTab("files", {isFieldFocused: true});
  } else if (isCommand(event) && key === "f") {
    // The browser would search the lines on the screen alone: the editor draws a long note a part at a time.
    if (event.shiftKey) showTab("text", {isFieldFocused: true});
    else if (!tiles.active.pane.find()) return;
    event.preventDefault();
    event.stopPropagation();
  } else if (event.target === listField && event.key === "Enter") {
    listPane.querySelector(".file")?.click();
  } else if (event.target === listField && event.key === "Escape") {
    if (ui.tab === "files") return clearSearch();
    listField.value = "";
    textSearch.searchFor("");
  } else if (menu.contains(event.target)) {
    // Tab leaves the menu from the tool that opened it.
    if (event.key === "Tab" && $("[role=menu]", menu)) closeMenu({isFocusReturned: true});
    else if (moveInMenu(event)) event.preventDefault();
  } else if (isPlain && event.key.startsWith("Arrow") && (!isInText(event) || event.target === listField)) {
    if (moveInTree(event, {list: listPane, searchField: listField, toggle: toggleFolder})) event.preventDefault();
  }
}, true);

// The editor and the toast with an Undo button take their ⌘Z before the screen does.
addEventListener("keydown", event => {
  const key = event.key.toLowerCase();
  if (event.isComposing || event.defaultPrevented || !model || !isCommand(event) || isInText(event) || !["z", "y"].includes(key)) return;
  event.preventDefault();
  change(key === "y" || event.shiftKey ? "redo" : "undo");
});

// ---- The window.
addEventListener("popstate", () => {
  if (!model) return;
  steps.arrive();
  select(selectedIn(location.hash), {isPushed: false});
});
// The browser can show this screen again as the user left it, after they read other files in a later visit.
addEventListener("pageshow", () => {
  if (!model) return;
  steps.arrive();
  updateArrows();
});
addEventListener("pagehide", steps.leave);
addEventListener("beforeunload", event => { if ([...tiles.all.map(({pane}) => pane), ...closedPanes].some(({isPending}) => isPending)) { flushAll(); event.preventDefault(); } });

// ---- The start.
let snippets = [];
/** Settles once a note can open in the editor, or as plain text when the editor is late. */
let editorReady = null;

/** Takes the snippets of the KB again. Returns whether they run: the editor keeps the ones it had when they fail. */
async function reloadSnippets() {
  const {source} = await read("/api/kb/snippets");
  // The snippets belong to the editor: without a network neither is here.
  if (!await loadEditor()) return true;
  try {
    snippets = await snippetExtension(source);
    return true;
  } catch (error) {
    toast(`Fix your LaTeX snippets in KB settings: ${error.message}`);
    return false;
  }
}

function showConnection(kbState) {
  model = null;
  // Another KB has other notes: one tile stays, for the form.
  for (const tile of tiles.all) if (tile !== tiles.active) tiles.close(tile);
  const tile = tiles.active, {element: notePane} = tile;
  tile.pane.close();
  Object.assign(tile, {selected: null, openNote: null});
  document.body.classList.add("is-connecting");
  // The dock moves to the middle, where a message about the earlier step would cover it.
  hideToast();
  drawConnection(notePane, kbState, async isConnected => {
    document.body.classList.remove("is-connecting");
    // Another KB has other notes: the address of the open one leads nowhere there. A user who came for the settings of the KB
    // stays on them, where the backup is.
    if (isConnected) {
      if (location.hash !== "#settings") history.replaceState(null, "", location.pathname);
      ui.lastHash = "";
    }
    await start();
    keepFocusOnScreen();
  }).catch(showFailure);
}

function showFailure(error) {
  model = null;
  document.body.classList.add("has-open");
  tiles.active.element.innerHTML = failureHTML(error);
}

/** Opens the tiles of the last visit, or one. */
async function openTiles() {
  await tiles.ready;
  if (!tiles.all.length && !tiles.restore(ui.layout)) tiles.add();
}

/** Gives each tile its file: the one of the address to the active tile, or to the tile that has it already. */
function takeSelections() {
  const selected = selectedIn(location.hash), openKeys = new Set();
  if (!areTilesOpen) for (const tile of tiles.all) tile.selected = selectedIn(ui.hashByTile[tile.id] || "");
  const tileThere = selected?.key && tileOfNote(selected.key);
  if (tileThere) tiles.activate(tileThere);
  tiles.active.selected = selected;
  // A tile whose file is gone, or open in another one, closes.
  for (const tile of [tiles.active, ...tiles.all.filter(other => other !== tiles.active)]) {
    const hash = hashOf(tile.selected);
    if (tile !== tiles.active && (!hash || openKeys.has(hash))) tiles.close(tile);
    openKeys.add(hash);
  }
}

async function start() {
  await openTiles();
  const {element: notePane} = tiles.active;
  notePane.innerHTML = LOADING;
  try {
    const kbState = await read("/api/kb/state");
    if (!kbState.kb) return showConnection(kbState);
    model = new KBModel(kbState);
    if (!kbState.has_agent) ui.isOnlyDifferences = false;
    const editorLoading = Promise.all([loadEditor(), reloadSnippets().catch(error => toast(error.message))]);
    editorReady = Promise.race([editorLoading, new Promise(resolve => { setTimeout(resolve, EDITOR_WAIT_MS); })]);
    // An editor that arrives late takes the place of the plain text.
    editorLoading.then(([isLoaded]) => { for (const tile of tiles.all) if (isLoaded && $(".no-network", tile.element)) redrawNote(tile); });
    if (!location.hash && ui.lastHash) history.replaceState(history.state, "", ui.lastHash);
    takeSelections();
    draw();
    // A wide window opens the first note of the list, as Context opens its first file, or the first renamed or moved folder.
    const firstRow = listPane.querySelector(".tree [data-act][data-entry]:not([data-menu])");
    if (!ui.selected && firstRow && !document.body.classList.contains("narrow")) {
      tiles.active.selected = {key: firstRow.dataset.entry};
      history.replaceState(history.state, "", hashOf(ui.selected));
      drawList();
    }
    comments.start();
    steps.arrive();
    // After `arrive`: a step added by a change of tile needs its history entry.
    areTilesOpen = true;
    document.body.classList.toggle("has-open", Boolean(ui.selected));
    projects = (await read("/api/kb/pages")).projects;
    drawList();
    keepTiles();
    await Promise.all(tiles.all.map(tile => drawPane({}, tile)));
  } catch (error) { showFailure(error); }
}

setInterval(() => {
  if (document.visibilityState !== "visible" || !model || drag || !menu.hidden) return;
  refresh().catch(() => { /* The server restarts: the next reading finds it. */ });
}, POLL_MS);
start();
