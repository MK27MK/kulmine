// The Context screen: the project's glossary and markdown files on the left, the open one on the right (`context_glossary.js` for
// the glossary, `context_file.js` for a file). This file keeps the user's choices, draws the list, searches, runs the user's
// changes with their undo and reads the project again when it changes.
import {escapeHtml, hideTip, post, read, toast} from "/shared.js";
import {Drafts} from "/context_card.js";
import {FilePane} from "/context_file.js";
import {GlossaryPane} from "/context_glossary.js";
import {ICON, byName, comparable, folderOf, moveInTree, nameOf, plural} from "/tree.js";

const POLL_MS = 3000;
const SEARCH_DELAY_MS = 200;
const CHOICES_KEY = "kulmine.context.choices";
const GLOSSARY = "GLOSSARY.md";

const $ = (selector, element = document) => element.querySelector(selector);
const listPane = $("#list"), openPane = $("#pane"), searchField = $("#search");

let files = [];
let projectVersion = "";
let openPath = "";

// ---- The user's choices kept from one visit to the next. The address holds the open file.
const savedChoices = (() => { try { return JSON.parse(localStorage.getItem(CHOICES_KEY)) || {}; } catch { return {}; } })();
const ui = {
  isOnlyWaiting: savedChoices.isOnlyWaiting ?? true,
  isOpenByFolder: savedChoices.isOpenByFolder || {},
  query: "", matches: [], isSearching: false,
};
const keepChoices = () => localStorage.setItem(CHOICES_KEY, JSON.stringify({isOnlyWaiting: ui.isOnlyWaiting, isOpenByFolder: ui.isOpenByFolder}));

/** The parts of a file the user has yet to approve as they read now. */
const countWaiting = file => file.new + file.changed;
const isWaiting = file => countWaiting(file) > 0 || file.comments > 0;

// ---- The list.
const partOf = path => path === GLOSSARY ? "term" : "section";

/** The marks on a file's row: the open comments, then the number of parts to approve, or a check when none is left. */
function marksHTML(file) {
  const n_of_waiting = countWaiting(file), part = partOf(file.path);
  const comments = file.comments ? `<span class="mark comments" data-tip="${plural(file.comments, "open comment")}">${ICON.comment}<span class="count">${file.comments}</span></span>` : "";
  const status = n_of_waiting ? `<span class="waiting" data-tip="${plural(n_of_waiting, part)} to review">${n_of_waiting}</span>`
    : `<span class="mark" data-tip="You approved every ${part}">${ICON.check}</span>`;
  return `<span class="marks">${comments}${status}</span>`;
}

const fileRowHTML = (path, {icon = ICON.note, label = nameOf(path), details = "", marks = "", key = ""} = {}) =>
  `<li><div class="line"><button type="button" class="file" data-file="${escapeHtml(path)}" data-key="${escapeHtml(key)}" aria-current="${!key && path === openPath}">${icon}` +
  `<span class="name">${escapeHtml(label)}${details}</span>${marks}</button></div></li>`;

function folderNode() { return {folders: new Map(), files: []}; }

function treeHTML(shownFiles) {
  const root = folderNode();
  for (const file of shownFiles) {
    let folder = root;
    for (const name of folderOf(file.path).split("/").filter(Boolean)) {
      if (!folder.folders.has(name)) folder.folders.set(name, folderNode());
      folder = folder.folders.get(name);
    }
    folder.files.push(file);
  }
  const filesIn = folder => [...folder.files, ...[...folder.folders.values()].flatMap(filesIn)];

  const folderHTML = ([name, folder], prefix) => {
    let label = name, path = prefix + name;
    // A folder that holds one folder alone shares its row.
    while (!folder.files.length && folder.folders.size === 1) {
      const [[nextName, nextFolder]] = folder.folders;
      label += `/${nextName}`;
      path += `/${nextName}`;
      folder = nextFolder;
    }
    const filesInside = filesIn(folder), n_of_waiting = filesInside.reduce((total, file) => total + countWaiting(file), 0);
    // Until the user opens or closes it, a folder is open when it holds something to review or the open file.
    const isOpen = ui.isOpenByFolder[path] ?? (n_of_waiting > 0 || filesInside.some(file => file.path === openPath));
    return `<li><div class="line"><button type="button" class="folder" data-toggle="${escapeHtml(path)}" aria-expanded="${isOpen}">${ICON.chevron}` +
      `<span class="name">${escapeHtml(label)}</span>${n_of_waiting ? `<span class="count">${n_of_waiting}</span>` : ""}</button></div>${isOpen ? nodeHTML(folder, `${path}/`) : ""}</li>`;
  };
  const nodeHTML = (folder, prefix) => `<ul class="tree">${[...folder.folders].sort(([firstName], [secondName]) => byName(firstName, secondName)).map(child => folderHTML(child, prefix)).join("")}` +
    `${folder.files.sort((firstFile, secondFile) => byName(firstFile.path, secondFile.path)).map(file => fileRowHTML(file.path, {marks: marksHTML(file)})).join("")}</ul>`;
  return nodeHTML(root, "");
}

function matchesHTML() {
  const words = comparable(ui.query).split(/\s+/).filter(Boolean);
  const namedFiles = files.filter(({path}) => path !== GLOSSARY && words.every(word => comparable(path).includes(word))).slice(0, 20);
  const small = text => text ? `<small>${escapeHtml(text)}</small>` : "";
  const fileRows = namedFiles.map(file => fileRowHTML(file.path, {details: small(folderOf(file.path)), marks: marksHTML(file)}));
  const partRows = ui.matches.map(({path, key, heading, line}) => fileRowHTML(path, {key, label: heading, icon: path === GLOSSARY ? ICON.glossary : ICON.note,
    details: small(path === GLOSSARY ? "Glossary" : path) + small(line)}));
  if (!fileRows.length && !partRows.length) return `<p class="empty">${ui.isSearching ? "Searching…" : "No file, section or term matches."}</p>`;
  const group = (title, matchRows) => matchRows.length ? `<div class="group matches"><h3>${title}</h3><ul class="tree">${matchRows.join("")}</ul></div>` : "";
  return group("Files", fileRows) + group("Sections and terms", partRows);
}

function drawList() {
  const {scrollTop} = listPane, focused = listPane.contains(document.activeElement) ? JSON.stringify({...document.activeElement.dataset}) : "";
  const glossary = files.find(({path}) => path === GLOSSARY), markdownFiles = files.filter(({path}) => path !== GLOSSARY);
  const shownFiles = markdownFiles.filter(file => !ui.isOnlyWaiting || isWaiting(file) || file.path === openPath);
  const treeOrReason = shownFiles.length ? treeHTML(shownFiles)
    : `<p class="empty">${markdownFiles.length ? "You approved every file as it reads now." : "No markdown file in this project yet."}</p>`;
  // The glossary keeps its row also before its first term, which creates the file.
  listPane.innerHTML = ui.query.trim() ? matchesHTML()
    : `<ul class="tree">${fileRowHTML(GLOSSARY, {icon: ICON.glossary, label: "Glossary", marks: glossary ? marksHTML(glossary) : ""})}</ul><div class="group"><h3>Files</h3>${treeOrReason}</div>`;
  listPane.scrollTop = scrollTop;
  if (focused) [...listPane.querySelectorAll("button")].find(({dataset}) => JSON.stringify({...dataset}) === focused)?.focus({preventScroll: true});
  $("#n-waiting").textContent = files.reduce((total, file) => total + countWaiting(file), 0);
  $("#only-waiting").setAttribute("aria-pressed", ui.isOnlyWaiting);
  $("#all-files").setAttribute("aria-pressed", !ui.isOnlyWaiting);
}

function toggleFolder(row) {
  ui.isOpenByFolder[row.dataset.toggle] = row.getAttribute("aria-expanded") !== "true";
  keepChoices();
  drawList();
}

// ---- The open file.
const screen = {drafts: new Drafts(), isOnlyWaiting: () => ui.isOnlyWaiting, showOnlyWaiting, make, open, readFiles, takeFiles};
const filePane = new FilePane(openPane, screen), glossaryPane = new GlossaryPane(openPane, screen);
const paneOf = path => path === GLOSSARY ? glossaryPane : filePane;

/** Opens a file, at the section or the term `key` when it is given. The empty path shows the list alone in a narrow window. */
async function open(path, {key = "", isPushed = true} = {}) {
  hideTip();
  if (openPath && openPath !== path) paneOf(openPath).close();
  if (isPushed && path !== openPath) history.pushState(null, "", path ? `#${encodeURIComponent(path)}` : location.pathname);
  openPath = path;
  document.body.classList.toggle("has-open", Boolean(path));
  drawList();
  listPane.querySelector('[aria-current="true"]')?.scrollIntoView({block: "nearest"});
  if (!path) {
    openPane.innerHTML = '<p class="empty">Pick a file on the left.</p>';
    return;
  }
  if (!key) openPane.scrollTop = 0;
  await paneOf(path).open(path, key);
}

function showOnlyWaiting(isOnlyWaiting) {
  if (ui.isOnlyWaiting === isOnlyWaiting) return;
  ui.isOnlyWaiting = isOnlyWaiting;
  keepChoices();
  drawList();
  if (openPath) paneOf(openPath).draw();
}

/** Takes the state of the project's files from an answer of the web app. */
function takeFiles(answer) {
  ({files, version: projectVersion} = answer);
  $("#project").textContent = answer.project;
  document.title = `Context · ${answer.project}`;
  drawList();
}

async function readFiles() { takeFiles(await read("/api/review/files")); }

// ---- The user's changes, one after the other, and the way back from each.
const done = [], undone = [];
let running = Promise.resolve();

function drawHistory() {
  $("#undo").disabled = !done.length;
  $("#redo").disabled = !undone.length;
}

/** Runs one step after the ones before it. A step that fails says why and leaves the history as it was. */
function runNext(step) {
  running = running.then(step).catch(async error => {
    toast(error.message);
    if (openPath) await paneOf(openPath).refresh().catch(() => { /* The toast has told the reason. */ });
  }).then(drawHistory);
  return running;
}

/** Makes a change of the user's: `run` makes it, now and on a redo, `takeBack` undoes it, `label` tells it. Both run with the
 * file at `path` open. */
function make({label, run, takeBack, path = openPath}) {
  const change = {label, run, takeBack, path};
  return runNext(async () => {
    if (await run() === false) return;
    done.push(change);
    undone.length = 0;
    toast(label, undo);
  });
}

const stepBetween = (from, to, act, labelOf) => () => runNext(async () => {
  const change = from.at(-1);
  if (!change) return;
  if (change.path && change.path !== openPath) await open(change.path);
  await act(change);
  to.push(from.pop());
  toast(labelOf(change));
});
const undo = stepBetween(done, undone, change => change.takeBack(), change => `Undone: ${change.label}`);
const redo = stepBetween(undone, done, change => change.run(), change => change.label);

// ---- The search.
let searchTimer = 0;

/** Shows the files whose path matches at once, then the sections and terms the server finds. */
function searchFor(query) {
  Object.assign(ui, {query, matches: [], isSearching: Boolean(query.trim())});
  clearTimeout(searchTimer);
  drawList();
  if (!ui.isSearching) return;
  searchTimer = setTimeout(async () => {
    const answer = await read(`/api/review/search?q=${encodeURIComponent(query)}`).catch(error => { toast(error.message); return {matches: []}; });
    if (ui.query !== query) return;
    Object.assign(ui, {matches: answer.matches, isSearching: false});
    drawList();
  }, SEARCH_DELAY_MS);
}

// ---- Clicks and keys.
listPane.addEventListener("click", event => {
  const control = event.target.closest("button");
  if (control?.dataset.toggle) toggleFolder(control);
  else if (control) open(control.dataset.file, {key: control.dataset.key});
});
openPane.addEventListener("click", event => { if (event.target.closest("[data-act=close]")) open(""); });
searchField.addEventListener("input", () => searchFor(searchField.value));
$("#only-waiting").addEventListener("click", () => showOnlyWaiting(true));
$("#all-files").addEventListener("click", () => showOnlyWaiting(false));
$("#undo").addEventListener("click", undo);
$("#redo").addEventListener("click", redo);

addEventListener("keydown", event => {
  if (event.isComposing || event.defaultPrevented) return;
  const isCommand = event.metaKey || event.ctrlKey, key = event.key.toLowerCase();
  const isInText = event.target.closest?.("input:not([type=checkbox]), textarea");
  if (isCommand && key === "p" && !event.shiftKey || key === "/" && !isInText) {
    event.preventDefault();
    searchField.focus();
    searchField.select();
  } else if (isCommand && event.key === "Enter" && isInText) {
    event.target.form?.requestSubmit();
  } else if (event.target === searchField && event.key === "Enter") {
    listPane.querySelector(".file")?.click();
  } else if (event.target === searchField && event.key === "Escape") {
    searchField.value = "";
    searchFor("");
  } else if (!isCommand && event.key.startsWith("Arrow") && (!isInText || event.target === searchField)) {
    if (moveInTree(event, {list: listPane, searchField, toggle: toggleFolder})) event.preventDefault();
  } else if (!isInText && isCommand && (key === "z" || key === "y")) {
    event.preventDefault();
    if (key === "y" || event.shiftKey) redo();
    else undo();
  }
});

// ---- The start, and the changes the agent makes meanwhile.
const pathIn = hash => {
  const path = decodeURIComponent(hash.slice(1));
  return path === GLOSSARY || files.some(file => file.path === path) ? path : "";
};
addEventListener("popstate", () => open(pathIn(location.hash), {isPushed: false}));

setInterval(async () => {
  if (document.visibilityState !== "visible") return;
  try {
    const {version} = await read("/api/review/version");
    // While the user writes a comment, the agent's changes wait for it.
    if (version === projectVersion || openPath && paneOf(openPath).isWriting) return;
    await readFiles();
    if (openPath) await paneOf(openPath).refresh();
  } catch { /* The server restarts: the next reading finds it. */ }
}, POLL_MS);

async function start() {
  // The knowledge base (KB) screen had these addresses in older links.
  if (["#kb", "#vault"].includes(location.hash)) return location.replace("/kb");
  await readFiles();
  const isNarrow = document.body.classList.contains("narrow"), listedPaths = [...listPane.querySelectorAll(".file")].map(row => row.dataset.file);
  const firstWaitingPath = listedPaths.find(listedPath => files.some(file => file.path === listedPath && isWaiting(file)));
  await open(pathIn(location.hash) || (isNarrow ? "" : firstWaitingPath || GLOSSARY), {isPushed: false});
}
start().catch(error => { openPane.innerHTML = `<p class="empty">${escapeHtml(error.message)}</p>`; });
