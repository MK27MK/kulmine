// The left side of the knowledge base (KB) screen, as HTML: the kinds of difference to show, one tree for the user's KB and
// the agent's, the search matches and the pages of every project. `KBModel` answers the questions of the tree and of the note
// about the KB's files; `kb_screen.js` puts the HTML on the screen and follows its clicks.
import {CHEVRON, escapeHtml, iconHTML, toolHTML} from "/actions.js";
import {byName, comparable, folderOf as folderOnDisk, nameOf, plural} from "/tree.js";

export const NAME = {mine: "My KB", ai: "AI KB"};
export const otherSide = side => side === "mine" ? "ai" : "mine";

/** The kinds of difference shown until the user ticks others. */
export const DEFAULT_KINDS = new Set(["text", "name", "folder", "single"]);
/** A file or a folder has another name, sits in another folder, or both. */
export const PLACE_KINDS = ["name", "folder"];
/** The kinds the user ticked, as this browser keeps them. A choice made while a rename and a move were one kind, `place`, means
 * both. */
export const currentKinds = keptKinds => new Set([...keptKinds].flatMap(kind => kind === "place" ? PLACE_KINDS : kind));

/** Each kind of difference, with its name and what it means. */
export const KINDS = {
  text: {label: "Text", hint: "Different text or file"},
  name: {label: "Renamed", hint: "Different name"},
  folder: {label: "Moved", hint: "Different folder"},
  single: {label: "Only in one KB", hint: "Missing from the other KB"},
  links: {label: "Links", hint: "Same text, different [[links]]"},
  index: {label: "Properties", hint: "Different summary, aliases or other properties"},
};
const ICON_BY_KIND = {text: "text", name: "rename", folder: "move", links: "links", index: "properties", single: "single"};
const iconOfKind = kind => iconHTML(ICON_BY_KIND[kind]);
const IS_COPIED_IN_BULK = {links: true, index: true};
const WHO = {mine: "you", ai: "the agent", both: "both"};
const ROOT_FOLDER = "root folder";
const PRIVATE = "Private: left out of the agent's searches and AI KB";

// ---- Paths.
export const isNote = path => /\.md$/i.test(path);
export const isPage = path => /\.html?$/i.test(path);
export const isImage = path => /\.(png|jpe?g|gif|webp|svg|bmp|avif)$/i.test(path);
const KB_SKILL = /^skills\/([^/]+)\/SKILL\.md$/;
export const isKbSkill = path => KB_SKILL.test(path);
/** The path that names a file to the user: the folder and the file of a KB skill are one note, `skills/create-website.md`. */
export const shownPath = path => path.replace(KB_SKILL, "skills/$1.md");
export const folderOf = path => folderOnDisk(shownPath(path));
/** The name the user reads: a note and a page go without their suffix. */
export const titleOf = path => isNote(path) || isPage(path) ? nameOf(shownPath(path)).replace(/\.[^.]+$/, "") : nameOf(path);
export const isUnder = (path, folder) => path === folder || path.startsWith(`${folder}/`);

const iconOf = path => iconHTML(isNote(path) ? "note" : isPage(path) ? "html" : isImage(path) ? "image" : "file");

/** Two folders without the parents they share. When one holds the other, the outer one stays in both. */
function partedFolders(folders) {
  const [folderParts, otherFolderParts] = folders.map(folder => folder.split("/").filter(Boolean));
  let n_of_shared_parents = 0;
  while (n_of_shared_parents < Math.min(folderParts.length, otherFolderParts.length) - 1
    && folderParts[n_of_shared_parents] === otherFolderParts[n_of_shared_parents]) n_of_shared_parents++;
  return [folderParts, otherFolderParts].map(parts => parts.slice(n_of_shared_parents).join("/") || ROOT_FOLDER);
}

/** The files of the KB, as the server's state describes them. An entry is a file, or a folder renamed or moved in one
 * KB: `{key, mine, ai, kinds, left, private, keys}`, with its path on each side and the author of each kind of difference. */
export class KBModel {
  constructor(kbState) {
    this.state = kbState;
    this.entryByKey = new Map(kbState.entries.map(entry => [entry.key, entry]));
    this.moves = kbState.entries.filter(entry => entry.keys);
    this.files = kbState.entries.filter(entry => !entry.keys);
    this.differences = kbState.entries.filter(entry => entry.kinds && !entry.left);
    this.agentDifferences = this.differences.filter(entry => Object.values(entry.kinds).some(author => author !== "mine"));
    this.leftEntries = kbState.entries.filter(entry => entry.kinds && entry.left);
    this.nameSetBySide = {};
  }

  /** Whether one of the kinds the user ticked differs. */
  differs = (entry, kinds) => Boolean(entry.kinds && !entry.left && Object.keys(entry.kinds).some(kind => kinds.has(kind)));

  /** The folder of the other KB that stands for `folder` of the KB `from`. */
  translated(folder, from) {
    const move = this.moves.filter(candidate => isUnder(folder, candidate[from]))
      .sort((first, second) => second[from].length - first[from].length)[0];
    return move ? move[otherSide(from)] + folder.slice(move[from].length) : folder;
  }

  /** The name of a file or of a folder on each side, `[on side, on the other]`. Two titles that match show their suffixes. */
  namesOf(entry, side) {
    const paths = [entry[side], entry[otherSide(side)]], titles = paths.map(path => entry.keys ? nameOf(path) : titleOf(path));
    return titles[0] === titles[1] ? paths.map(path => nameOf(shownPath(path))) : titles;
  }

  /** The folder of a file or of a folder on each side, `[on side, on the other]`, both with the folder names of `side`. */
  foldersOf(entry, side) {
    const there = otherSide(side);
    return [folderOf(entry[side]), this.translated(folderOf(entry[there]), there)];
  }

  /** The two names, or the two folders, of a renamed or moved entry in the order of time: the side that changed it comes
   * last. When both sides did, `side` comes first. */
  changeOf(entry, kind, side) {
    const own = {side, text: ""}, other = {side: otherSide(side), text: ""}, author = entry.kinds[kind];
    [own.text, other.text] = kind === "name" ? this.namesOf(entry, side) : partedFolders(this.foldersOf(entry, side));
    return {versions: author === side ? [other, own] : [own, other], sign: author === "both" ? "↔" : "→"};
  }

  /** Whether a side has a file with this name, for an embed of a note. */
  hasFile(side, name) {
    this.nameSetBySide[side] ??= new Set(this.files.filter(entry => entry[side]).map(entry => comparable(nameOf(entry[side]))));
    return this.nameSetBySide[side].has(comparable(nameOf(name)));
  }
}

// ---- The focus through a redraw.
const CONTROLS = "button, a[href], input, select, textarea";
/** The attributes that tell a control from the others, without the ones that change with its state. */
const identityOf = ({localName, type, dataset: {tip, key, count, ...identity}}) => JSON.stringify([localName, type, identity]);

/** Redraws the content of `element` with `draw`. The control that had the focus gets it back, or else the button now in its
 * place, so that the next Tab goes on from there. */
export function keepFocus(element, draw) {
  const focusedControl = document.activeElement, controlsIn = selector => [...element.querySelectorAll(selector)].filter(control => !control.disabled);
  if (!element.contains(focusedControl) || !focusedControl.matches(CONTROLS)) return draw();
  const index = controlsIn("button, a[href]").indexOf(focusedControl), identity = identityOf(focusedControl), {selectionStart} = focusedControl;
  draw();
  if (focusedControl.isConnected) return;
  const twin = controlsIn(CONTROLS).find(control => identityOf(control) === identity), buttons = controlsIn("button, a[href]");
  (twin || buttons[Math.min(Math.max(index, 0), buttons.length - 1)] || element).focus({preventScroll: true});
  if (twin?.matches("textarea")) twin.setSelectionRange(selectionStart, selectionStart);
}

// ---- The open folders.
/** The folders of the tree the user opened and closed, as this browser keeps them. Each view of the tree, the differences or the folders
 * of one KB, has its own: `isOpenByPath` holds the folders the user pressed, by `view:path`, and `isAllOpenByView` the last press of
 * Expand all or Collapse all, which the folders pressed later leave. */
export class OpenFolders {
  constructor({isOpenByPath = {}, isAllOpenByView = {}} = {}) { Object.assign(this, {isOpenByPath, isAllOpenByView}); }

  /** Without a choice of the user, the folders around the open file (`holdsSelected`) are open, and of the others the ones the
   * view opens by itself. */
  isOpen(view, path, {isOpenByItself = false, holdsSelected = false} = {}) {
    return this.isOpenByPath[`${view}:${path}`] ?? (holdsSelected || (this.isAllOpenByView[view] ?? isOpenByItself));
  }

  set(view, path, isOpen) { this.isOpenByPath[`${view}:${path}`] = isOpen; }

  /** Opens or closes every folder, the ones around the file at `selectedPath` too. */
  setAll(view, isOpen, selectedPath = "") {
    for (const key of Object.keys(this.isOpenByPath)) if (key.startsWith(`${view}:`)) delete this.isOpenByPath[key];
    this.isAllOpenByView[view] = isOpen;
    if (!isOpen) for (const path of foldersAround(selectedPath)) this.set(view, path, false);
  }
}

/** The folders around a path, the outermost first: `a` and `a/b` for `a/b/c`. */
export const foldersAround = path => path.split("/").slice(0, -1).map((_, index, names) => names.slice(0, index + 1).join("/"));

// ---- The marks of a row: one icon for each kind of difference, in the colour of its author, and the author's name when the
// agent is not the only one.
const markHTML = (tip, className, icon) => `<span class="mark${className}" role="img" aria-label="${escapeHtml(tip)}" data-tip="${escapeHtml(tip)}">${icon}</span>`;
const privateMarkHTML = () => markHTML(PRIVATE, "", iconHTML("lock"));

/** The reason a file is in one KB alone: an addition there or a deletion in the other. Without ids, a note missing from the
 * other KB may be there under another name. */
export function singleStory(model, {kinds, mine}) {
  const owner = mine ? "mine" : "ai", there = NAME[otherSide(owner)];
  if (kinds.single !== owner && !model.state.has_ids) return `Only in ${NAME[owner]}: nothing in ${there} matches it`;
  return `Only in ${NAME[owner]}: ${WHO[kinds.single]} ${kinds.single === owner ? "added it" : `deleted it from ${there}`}`;
}

/** The words of one difference: its kind, its author and, for a rename or a move, the two names or the two folders. */
function tipOf(model, entry, kind, side) {
  if (kind === "single") return singleStory(model, entry);
  const author = entry.kinds[kind];
  if (!PLACE_KINDS.includes(kind)) {
    const path = entry.mine || entry.ai, label = kind === "text" && !isNote(path) && !isPage(path) ? "File" : KINDS[kind].label;
    return `${label}: ${WHO[author]} changed it`;
  }
  const {versions} = model.changeOf(entry, kind, side);
  return `${KINDS[kind].label} by ${WHO[author]}: ${author === "both" ? versions.map(version => `${version.text} in ${NAME[version.side]}`).join(", ")
    : versions.map(({text}) => text).join(" → ")}`;
}

function marksHTML(model, entry, {kinds, side}) {
  const shownKinds = Object.entries(entry.kinds || {}).filter(([kind]) => kinds.has(kind)), owner = entry.mine ? "mine" : "ai";
  const changes = shownKinds.filter(([kind]) => kind !== "single"), isByAgent = changes.every(([, author]) => author === "ai");
  const author = isByAgent ? "" : changes.every(([, changeAuthor]) => changeAuthor === "mine") ? "You" : "Both";
  return `<span class="marks">${author && `<span class="by" aria-hidden="true">${author}</span>`}${shownKinds.map(([kind, changeAuthor]) =>
    markHTML(tipOf(model, entry, kind, side), ` by-${kind === "single" ? owner : changeAuthor}`, iconOfKind(kind))).join("")}</span>`;
}

/** The name of a file or of a folder in a row of the tree. A renamed one shows its two names, the other KB's in grey, and a moved
 * one its two folders below. */
function changedNameHTML(model, entry, {kinds, side, name}) {
  const isShown = kind => entry.kinds?.[kind] && !entry.left && kinds.has(kind);
  const changeHTML = (kind, textHTML) => {
    const {versions, sign} = model.changeOf(entry, kind, side);
    return versions.map(textHTML).join(` <span class="other">${sign}</span> `);
  };
  const nameHTML = isShown("name") ? changeHTML("name", version => version.side === side ? escapeHtml(version.text) : `<span class="other">${escapeHtml(version.text)}</span>`) : escapeHtml(name);
  return nameHTML + (isShown("folder") ? `<small>${changeHTML("folder", ({text}) => escapeHtml(text))}</small>` : "");
}

/** A row that opens a file, as the lists of the tree, of the search and of the backlinks draw it. `isChangeShown` adds the other
 * name and the other folder. */
export function rowHTML(model, entry, {side, kinds, selectedKey = "", details = "", isGhost = false, isChangeShown = false, more = ""}) {
  const path = entry[side] || entry[otherSide(side)], name = titleOf(path);
  return `<li><div class="line" data-side="${side}"><button type="button" class="file${isGhost ? " ghost" : ""}" data-act="open-note" data-entry="${escapeHtml(entry.key)}" data-side="${side}" ` +
    `aria-current="${selectedKey === entry.key}">${iconOf(path)}<span class="name">${isChangeShown ? changedNameHTML(model, entry, {kinds, side, name}) : escapeHtml(name)}${details}</span>` +
    `${entry.private ? privateMarkHTML() : ""}${entry.left ? "" : marksHTML(model, entry, {kinds, side})}</button>${more}</div></li>`;
}

/** The tool that opens the menu of a file or of a folder of one side. */
export const moreToolHTML = (menu, {side, path = "", key = "", title, className = ""}) => toolHTML("more", {act: "menu", label: `Actions on ${title}`, className,
  attributes: {"data-menu": menu, "data-entry": key, "data-path": path, "data-side": side, "aria-haspopup": "menu", "aria-expanded": "false"}});

// ---- The tree.
function folderNode() { return {folders: new Map(), files: [], n_of_own_differences: 0}; }

function nodeAt(root, path) {
  let node = root;
  for (const name of path.split("/").filter(Boolean)) {
    if (!node.folders.has(name)) node.folders.set(name, folderNode());
    node = node.folders.get(name);
  }
  return node;
}

function emptyTreeHTML(model, ui) {
  if (ui.isOnlyDifferences) return `<p class="empty">${model.differences.length ? "No differences of the selected kinds." : "No differences."}</p>`;
  return '<div class="empty"><p>No notes yet.</p><button type="button" class="btn" data-act="new-note">New note</button></div>';
}

/** The tree with the folders of `ui.arrange`: each file once, at its own place, or at the place that stands for it when this
 * side lacks the file. */
function treeHTML(model, ui) {
  const side = ui.arrange, there = otherSide(side);
  const isShown = entry => model.differs(entry, ui.kinds);
  const shownMoves = model.moves.filter(isShown);
  const shownFiles = model.files.filter(entry => !ui.isOnlyDifferences || isShown(entry));
  if (!shownFiles.length && !shownMoves.length) return emptyTreeHTML(model, ui);

  const root = folderNode();
  if (ui.isOnlyDifferences) for (const move of shownMoves) nodeAt(root, move[side]).n_of_own_differences = 1;
  else for (const folder of model.state.folders[side]) nodeAt(root, folder);
  for (const entry of shownFiles) {
    const isGhost = !entry[side];
    nodeAt(root, isGhost ? model.translated(folderOf(entry[there]), there) : folderOf(entry[side])).files.push({entry, isGhost});
  }
  const moveByPath = new Map(shownMoves.map(move => [move[side], move]));
  const selectedEntry = model.entryByKey.get(ui.selected?.key), selectedPath = selectedEntry?.[side] || "";
  const count = node => node.files.length + node.n_of_own_differences + [...node.folders.values()].reduce((total, child) => total + count(child), 0);

  const folderHTML = ([name, child], prefix) => {
    let outerFolders = "", path = prefix + name;
    // A folder that holds one folder alone shares its row.
    while (!child.files.length && child.folders.size === 1 && !moveByPath.has(path)) {
      const [[nextName, grandchild]] = child.folders;
      outerFolders += `${nameOf(path)}/`;
      path += `/${nextName}`;
      child = grandchild;
    }
    const move = moveByPath.get(path), isPrivate = side === "mine" && model.state.private.some(folder => isUnder(path, folder));
    const isOpen = ui.isOpen(path, {holdsSelected: isUnder(selectedPath, path) && selectedPath !== path});
    // A renamed or moved folder without differences inside has nothing to unfold here: its pane lists its files.
    const isLeaf = move && !child.files.length && !child.folders.size;
    const label = escapeHtml(outerFolders) + (move ? changedNameHTML(model, move, {kinds: ui.kinds, side, name: nameOf(path)}) : escapeHtml(nameOf(path)));
    return `<li><div class="line" data-folder="${escapeHtml(path)}" data-side="${side}"><button type="button" class="folder" ` +
      `${isLeaf ? 'data-act="open-note"' : `data-act="toggle-folder" data-toggle="${escapeHtml(path)}" aria-expanded="${isOpen}"`}` +
      `${move ? ` data-entry="${escapeHtml(move.key)}" aria-current="${ui.selected?.key === move.key}"` : ""}>${isLeaf ? iconHTML("folder") : CHEVRON}` +
      `<span class="name">${label}</span>${isPrivate ? privateMarkHTML() : ""}` +
      `${move ? marksHTML(model, move, {kinds: ui.kinds, side}) : `<span class="count">${count(child)}</span>`}</button>${moreToolHTML("folder", {side, path, title: outerFolders + nameOf(path), className: "more"})}</div>` +
      `${isOpen && !isLeaf ? nodeHTML(child, `${path}/`) : ""}</li>`;
  };
  const fileHTML = ({entry, isGhost}) => rowHTML(model, entry, {side, kinds: ui.kinds, selectedKey: ui.selected?.key, isGhost, isChangeShown: true,
    more: isGhost ? "" : moreToolHTML("note", {side, key: entry.key, title: titleOf(entry[side]), className: "more"})});
  const nodeHTML = (node, prefix) => {
    const folders = [...node.folders].sort(([first], [second]) => byName(first, second)).map(folder => folderHTML(folder, prefix));
    const nameOfFile = ({entry}) => nameOf(shownPath(entry[side] || entry[there]));
    const files = node.files.sort((first, second) => byName(nameOfFile(first), nameOfFile(second)));
    return `<ul class="tree">${folders.join("")}${files.map(fileHTML).join("")}</ul>`;
  };
  return nodeHTML(root, "");
}

// ---- The controls above the tree.
function kindsHTML(model, ui) {
  if (!model.differences.length) return "";
  const kinds = Object.entries(KINDS), n_of_shown = kinds.filter(([kind]) => ui.kinds.has(kind)).length;
  const kindRows = kinds.map(([kind, {label, hint}]) => {
    const n_of_differences = model.differences.filter(entry => entry.kinds[kind]).length;
    const copyTool = IS_COPIED_IN_BULK[kind] ? toolHTML("toMine", {name: `Copy ${n_of_differences > 1 ? `all ${n_of_differences}` : "it"} to ${NAME.mine}`,
      label: `Copy the ${label.toLowerCase()} differences to ${NAME.mine}`, act: "copy-kind", className: "take",
      attributes: {"data-copied-kind": kind, disabled: !n_of_differences}}) : "";
    return `<div class="kind"><label data-tip="${hint}"><input type="checkbox" data-kind="${kind}"${ui.kinds.has(kind) ? " checked" : ""}>${iconOfKind(kind)}` +
      `<span>${label}</span><span class="count">${n_of_differences}</span></label>${copyTool}</div>`;
  });
  return `<div class="kinds" role="group" aria-label="Kinds of difference"><button type="button" class="kinds-head" data-act="toggle-kinds" aria-expanded="${ui.isKindsOpen}">${CHEVRON}` +
    `<span class="name">Kinds of difference</span><span class="count">${n_of_shown} of ${kinds.length}</span></button>${ui.isKindsOpen ? kindRows.join("") : ""}</div>`;
}

function differencesHTML(model, ui) {
  const n_of_left = model.leftEntries.length, n_of_changes = model.agentDifferences.length;
  return kindsHTML(model, ui) +
    (n_of_left ? `<button type="button" class="btn quiet" data-act="stop-ignoring-all">Stop ignoring ${plural(n_of_left, "difference")}</button>` : "") +
    (n_of_changes ? `<button type="button" class="btn" data-act="copy-all" data-tip="Copy the agent's ${plural(n_of_changes, "change")}">Copy all to ${NAME.mine}</button>` : "");
}

const arrangeHTML = ui => `<div class="arrange"><span id="arrange-label">Folders from</span><div class="seg" role="group" aria-labelledby="arrange-label">${
  ["mine", "ai"].map(side => `<button type="button" data-act="arrange" data-arrange="${side}" aria-pressed="${ui.arrange === side}">${NAME[side]}</button>`).join("")}</div></div>`;

const noticeHTML = (message, buttons = "") => `<div class="notice"><p>${message}</p>${buttons && `<div class="notice-buttons">${buttons}</div>`}</div>`;

/** The offer to give each note an id, under the notes: the list starts from the differences to read. */
const idsNoticeHTML = ({state}, ui) => !state.has_agent || state.has_ids || ui.isIdsNoticeHidden ? ""
  : noticeHTML(`Add an id to each note, so its versions in ${NAME.mine} and ${NAME.ai} stay paired after a move or a rename.`,
    '<button type="button" class="btn" data-act="add-ids">Add ids</button><button type="button" class="btn quiet" data-act="hide-ids-notice">Not now</button>');

function noticesHTML({state}) {
  const notices = [];
  if (state.sync_error) notices.push(noticeHTML(`${NAME.ai} is out of date. ${escapeHtml(state.sync_error)}`));
  if (state.backup.error) {
    notices.push(noticeHTML(`Backup failed. ${escapeHtml(state.backup.error)}`, '<button type="button" class="btn" data-act="backup">Try again</button>'));
  }
  return notices.join("");
}

// ---- The search and the pages.
const REASON = {meaning: "Close in meaning"};

function matchesHTML(model, ui) {
  const matchRows = ui.matches.filter(({key}) => model.entryByKey.has(key)).map(({key, side, path, by, snippet}) => {
    const folder = folderOf(path), details = [folder, snippet || REASON[by]].filter(Boolean);
    return rowHTML(model, model.entryByKey.get(key), {side, kinds: ui.kinds, selectedKey: ui.selected?.key,
      details: details.map(detail => `<small>${escapeHtml(detail)}</small>`).join("")});
  });
  return matchRows.length ? `<div class="group matches"><h3>Notes</h3><ul class="tree">${matchRows.join("")}</ul></div>` : "";
}

function pagesHTML(projects, ui) {
  const words = comparable(ui.query).split(/\s+/).filter(Boolean);
  const matching = ({title}) => words.every(word => comparable(title).includes(word));
  const pageRow = page => `<li><div class="line"><button type="button" class="file" data-act="open-page" data-page="${escapeHtml(page.address)}" ` +
    `aria-current="${ui.selected?.page === page.address}">${iconHTML("html")}<span class="name">${escapeHtml(page.title)}</span></button></div></li>`;
  const folderRow = (path, label, n_of_pages, content) => {
    const isOpen = Boolean(words.length) || ui.isOpen(path, {isOfPages: true});
    return `<li><div class="line"><button type="button" class="folder" data-act="toggle-folder" data-toggle="${escapeHtml(path)}" aria-expanded="${isOpen}">${CHEVRON}` +
      `<span class="name">${escapeHtml(label)}</span><span class="count">${n_of_pages}</span></button></div>${isOpen ? content() : ""}</li>`;
  };
  const projectRows = projects.map(project => ({...project, pages: project.pages.filter(matching)})).filter(({pages}) => pages.length)
    .map(({id, name, pages}) => folderRow(`project:${id}`, name, pages.length, () => `<ul class="tree">${
      [...Map.groupBy(pages, page => page.type)].sort(([first], [second]) => byName(first, second)).map(([type, pagesOfType]) =>
        folderRow(`project:${id}/${type}`, type, pagesOfType.length, () => `<ul class="tree">${pagesOfType.map(pageRow).join("")}</ul>`)).join("")}</ul>`));
  return projectRows.length ? `<div class="group"><h3>Pages of every project</h3><ul class="tree">${projectRows.join("")}</ul></div>` : "";
}

/** The list on the left side. `ui` holds the user's choices, `projects` the pages of every project. */
export function listHTML(model, ui, projects) {
  if (ui.query.trim()) {
    return matchesHTML(model, ui) + pagesHTML(projects, ui) || `<p class="empty">${ui.isSearching ? "Searching…" : "No matches"}</p>`;
  }
  const controls = !model.state.has_agent ? "" : (ui.isOnlyDifferences ? differencesHTML(model, ui) : "") + arrangeHTML(ui);
  return noticesHTML(model) + controls + treeHTML(model, ui) + idsNoticeHTML(model, ui) + pagesHTML(projects, ui);
}
