// The Context screen: the project's glossary and its docs and decisions on the left, the open one on the right
// (`context_glossary.js` for the glossary, `context_file.js` for a file). This file keeps the user's choices, draws the list and
// reads the project again when it changes. The files that instruct the agent are on the Architecture screen.
import {CHEVRON, escapeHtml, iconHTML} from "/actions.js";
import {GLOSSARY, countWaiting, isWaitingFile, marksHTML, partOfId} from "/context_part.js";
import {Changes, watchReview} from "/context_changes.js";
import {startReviewComments} from "/context_comments.js";
import {FilePane} from "/context_file.js";
import {GlossaryPane} from "/context_glossary.js";
import {Search, fileRowHTML} from "/context_search.js";
import {hideTip, read, toast} from "/shared.js";
import {byName, folderOf} from "/tree.js";

const CHOICES_KEY = "kulmine.context.choices";

const $ = (selector, element = document) => element.querySelector(selector);
const listPane = $("#list"), openPane = $("#pane");

let files = [];
let harnessPaths = [];
let projectVersion = "";
let openPath = "";

// ---- The user's choices kept from one visit to the next. The address holds the open file.
const savedChoices = (() => { try { return JSON.parse(localStorage.getItem(CHOICES_KEY)) || {}; } catch { return {}; } })();
const ui = {isOnlyWaiting: savedChoices.isOnlyWaiting ?? true, isOpenByFolder: savedChoices.isOpenByFolder || {}};
const keepChoices = () => localStorage.setItem(CHOICES_KEY, JSON.stringify(ui));

// ---- The list.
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
    return `<li><div class="line"><button type="button" class="folder" data-toggle="${escapeHtml(path)}" aria-expanded="${isOpen}">${CHEVRON}` +
      `<span class="name">${escapeHtml(label)}</span>${n_of_waiting ? `<span class="count">${n_of_waiting}</span>` : ""}</button></div>${isOpen ? nodeHTML(folder, `${path}/`) : ""}</li>`;
  };
  const nodeHTML = (folder, prefix) => `<ul class="tree">${[...folder.folders].sort(([firstName], [secondName]) => byName(firstName, secondName)).map(child => folderHTML(child, prefix)).join("")}` +
    `${folder.files.sort((firstFile, secondFile) => byName(firstFile.path, secondFile.path)).map(file => fileRowHTML(file.path, {marks: marksHTML(file), isOpen: file.path === openPath})).join("")}</ul>`;
  return nodeHTML(root, "");
}

function drawList() {
  const {scrollTop} = listPane, focused = listPane.contains(document.activeElement) ? JSON.stringify({...document.activeElement.dataset}) : "";
  const glossary = files.find(({path}) => path === GLOSSARY), markdownFiles = files.filter(({path}) => path !== GLOSSARY);
  const shownFiles = markdownFiles.filter(file => !ui.isOnlyWaiting || isWaitingFile(file) || file.path === openPath);
  const treeOrReason = shownFiles.length ? treeHTML(shownFiles)
    : `<p class="empty">${markdownFiles.length ? "Nothing to review." : "No docs yet."}</p>`;
  // The glossary keeps its row also before its first term, which creates the file.
  listPane.innerHTML = search.query.trim() ? search.matchesHTML(files)
    : `<ul class="tree">${fileRowHTML(GLOSSARY, {icon: iconHTML("glossary"), label: "Glossary", marks: glossary ? marksHTML(glossary) : "", isOpen: openPath === GLOSSARY})}</ul><div class="group"><h3>Files</h3>${treeOrReason}</div>`;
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

function showOnlyWaiting(isOnlyWaiting) {
  if (ui.isOnlyWaiting === isOnlyWaiting) return;
  ui.isOnlyWaiting = isOnlyWaiting;
  keepChoices();
  drawList();
  if (openPath) paneOf(openPath).draw();
}

// ---- The open file.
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
    openPane.innerHTML = '<p class="empty">Select a file.</p>';
    return;
  }
  if (!key) openPane.scrollTop = 0;
  await paneOf(path).open(path, key);
}

/** Takes the state of the project's files from an answer of the web app. */
function takeFiles({files: reviewedFiles, version, project}) {
  files = reviewedFiles.filter(file => !file.is_harness);
  harnessPaths = reviewedFiles.filter(file => file.is_harness).map(({path}) => path);
  projectVersion = version;
  $("#project").textContent = project;
  document.title = `Context | ${project}`;
  drawList();
}

/** Follows a link of the open file to the file at `path`, on the screen of that file. */
function openLink(path, partKey) {
  if (harnessPaths.includes(path)) location.href = `/architecture?file=${encodeURIComponent(path)}`;
  else if (path === GLOSSARY || files.some(file => file.path === path)) open(path, {key: partKey});
  else toast(`${path} is outside the files to review.`);
}

/** The path of the first file to review after the open file, "" when every other file is approved. */
function nextPath() {
  const waitingPaths = [GLOSSARY, ...files.map(({path}) => path).filter(path => path !== GLOSSARY).sort(byName)]
    .filter(path => path === openPath || files.some(file => file.path === path && countWaiting(file)));
  const openIndex = waitingPaths.indexOf(openPath);
  return [...waitingPaths.slice(openIndex + 1), ...waitingPaths.slice(0, openIndex)][0] || "";
}

async function readFiles() {
  takeFiles(await read("/api/review/files"));
  await comments.refresh();
}

async function readAgain() {
  await readFiles();
  if (openPath) await paneOf(openPath).refresh();
}

const search = new Search({field: $("#search"), side: "context", list: listPane, draw: drawList, toggle: toggleFolder});
const changes = new Changes({undoButton: $("#undo"), redoButton: $("#redo"), openPath: () => openPath, open, refresh: async () => { if (openPath) await paneOf(openPath).refresh(); }});
const screen = {isOnlyWaiting: () => ui.isOnlyWaiting, showOnlyWaiting, make: change => changes.make(change), open, openLink, nextPath, readFiles, takeFiles,
  commentOn: element => comments.writeOn(element), tint: () => comments.tint()};
const filePane = new FilePane(openPane, screen), glossaryPane = new GlossaryPane(openPane, screen);
const paneOf = path => path === GLOSSARY ? glossaryPane : filePane;
const comments = startReviewComments({side: "context", button: $("#comments"), filePane, onSaved: readAgain,
  isOffered: ({anchor}) => Boolean(anchor.closest("[data-k-section]")),
  views: {now: () => "", open: address => { const {path, key} = partOfId(address); return open(path, {key}); }},
  howToComment: "Select a passage and press Comment, or press the comment button of a section or a term"});

// ---- Clicks and keys.
listPane.addEventListener("click", event => {
  const control = event.target.closest("button");
  if (control?.dataset.toggle) toggleFolder(control);
  else if (control) open(control.dataset.file, {key: control.dataset.key});
});
openPane.addEventListener("click", event => { if (event.target.closest("[data-act=close]")) open(""); });
$("#only-waiting").addEventListener("click", () => showOnlyWaiting(true));
$("#all-files").addEventListener("click", () => showOnlyWaiting(false));
addEventListener("keydown", event => { if (!event.isComposing && (event.metaKey || event.ctrlKey) && event.key === "Enter") event.target.form?.requestSubmit(); });

// ---- The start, and the changes the agent makes meanwhile.
/** The file the address names, "" without one. A harness file opens on the Architecture screen: null then. */
function pathInAddress() {
  const path = decodeURIComponent(location.hash.slice(1));
  if (harnessPaths.includes(path)) {
    location.replace(`/architecture?file=${encodeURIComponent(path)}`);
    return null;
  }
  return path === GLOSSARY || files.some(file => file.path === path) ? path : "";
}

addEventListener("popstate", () => {
  const path = pathInAddress();
  if (path !== null) open(path, {isPushed: false});
});

// While the user writes a term, the agent's changes wait for it.
watchReview({version: () => projectVersion, isBusy: () => openPath === GLOSSARY && glossaryPane.isWriting, onChange: readAgain});

async function start() {
  // The knowledge base (KB) screen had these addresses in older links.
  if (["#kb", "#vault"].includes(location.hash)) return location.replace("/kb");
  await readFiles();
  const path = pathInAddress();
  if (path === null) return;
  const isNarrow = document.body.classList.contains("narrow"), listedPaths = [...listPane.querySelectorAll(".file")].map(row => row.dataset.file);
  const firstWaitingPath = listedPaths.find(listedPath => files.some(file => file.path === listedPath && isWaitingFile(file)));
  await open(path || (isNarrow ? "" : firstWaitingPath || GLOSSARY), {isPushed: false});
}
start().catch(error => { openPane.innerHTML = `<p class="empty">${escapeHtml(error.message)}</p>`; });
