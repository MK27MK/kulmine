// The left side of the knowledge base (KB) screen, as HTML: the kinds of difference to show, one tree for the user's KB and
// the agent's, the search matches and the pages of every project. `KBModel` answers the questions of the tree and of the note
// about the KB's files; `kb_screen.js` puts the HTML on the screen and follows its clicks.
import {escapeHtml} from "/shared.js";

export const NAME = {mine: "My KB", ai: "Agent's KB"};
export const otherSide = side => side === "mine" ? "ai" : "mine";

const svg = (paths, className = "icon") => `<svg class="${className}" viewBox="0 0 24 24" aria-hidden="true">${paths}</svg>`;
export const ICON = {
  chevron: svg('<path d="m9 6 6 6-6 6"/>', "icon chev"),
  folder: svg('<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>'),
  note: svg('<path d="M6 3h8l4 4v14H6Z"/><path d="M14 3v4h4"/>'),
  html: svg('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/>'),
  file: svg('<path d="M20 11.5 12 19.5a5 5 0 0 1-7-7l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7L9.7 17.2a1.6 1.6 0 0 1-2.3-2.3l7.6-7.6"/>'),
  image: svg('<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m21 16-5-5L6 20"/>'),
  text: svg('<path d="M4 20h4L19 9l-4-4L4 16Z"/>'),
  links: svg('<path d="M10 14a4 4 0 0 0 6 .5l3-3a4 4 0 0 0-6-6l-1 1"/><path d="M14 10a4 4 0 0 0-6-.5l-3 3a4 4 0 0 0 6 6l1-1"/>'),
  index: svg('<path d="M4 4h8l8 8-8 8-8-8Z"/><circle cx="8.5" cy="8.5" r="1"/>'),
  place: svg('<path d="M4 12h15"/><path d="m13 6 6 6-6 6"/>'),
  single: svg('<path d="M12 5v14M5 12h14"/>'),
  left: svg('<path d="M20 12H5"/><path d="m11 6-6 6 6 6"/>'),
  right: svg('<path d="M4 12h15"/><path d="m13 6 6 6-6 6"/>'),
  more: svg('<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>'),
  trash: svg('<path d="M4 7h16"/><path d="M10 11v6M14 11v6"/><path d="M6 7l1 13h10l1-13"/><path d="M9 7V4h6v3"/>'),
  back: svg('<path d="m15 6-6 6 6 6"/>'),
  open: svg('<path d="M14 4h6v6"/><path d="m20 4-9 9"/><path d="M19 14v5H5V5h5"/>'),
  keep: svg('<path d="M12 4v11"/><path d="m7 10 5 5 5-5"/><path d="M5 20h14"/>'),
  lock: svg('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>'),
};

/** The kinds of difference shown until the user ticks others. */
export const DEFAULT_KINDS = new Set(["text", "place", "single"]);

/** Each kind of difference, with its name and what it means. */
export const KINDS = {
  text: {label: "Text", hint: "The words of the note differ"},
  place: {label: "Place", hint: "Another folder or another name"},
  single: {label: "Only in one", hint: "One KB has the note, the other lacks it"},
  links: {label: "Links", hint: "Same words, different [[links]]"},
  index: {label: "Index", hint: "Summary, aliases and other properties, used by the search"},
};
const IS_COPIED_IN_BULK = {links: true, index: true};
const WHO = {mine: "changed by you", ai: "changed by the agent", both: "changed by both"};

// ---- Paths.
export const folderOf = path => path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
export const nameOf = path => path.slice(path.lastIndexOf("/") + 1);
export const isNote = path => /\.md$/i.test(path);
export const isPage = path => /\.html?$/i.test(path);
export const isImage = path => /\.(png|jpe?g|gif|webp|svg|bmp|avif)$/i.test(path);
/** The name the user reads: a note and a page go without their suffix. */
export const titleOf = path => isNote(path) || isPage(path) ? nameOf(path).replace(/\.[^.]+$/, "") : nameOf(path);
export const isUnder = (path, folder) => path === folder || path.startsWith(`${folder}/`);
export const comparable = text => text.normalize("NFC").toLowerCase();
const byName = (first, second) => first.localeCompare(second, undefined, {numeric: true, sensitivity: "base"});
export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

const iconOf = path => ICON[isNote(path) ? "note" : isPage(path) ? "html" : isImage(path) ? "image" : "file"];

/** The end of a path, from the first folder where it leaves the other one. */
export function tailOf(path, against) {
  const names = path.split("/"), otherNames = against.split("/");
  let first = 0;
  while (first < names.length - 1 && names[first] === otherNames[first]) first++;
  return names.slice(first).join("/");
}

/** The files of the KB, as the server's state describes them. An entry is a file, or a folder that sits elsewhere in the other
 * KB: `{key, mine, ai, kinds, left, private, keys}`, with its path on each side and the author of each kind of difference. */
export class KBModel {
  constructor(kbState) {
    this.state = kbState;
    this.entryByKey = new Map(kbState.entries.map(entry => [entry.key, entry]));
    this.moves = kbState.entries.filter(entry => entry.keys);
    this.files = kbState.entries.filter(entry => !entry.keys);
    this.differences = kbState.entries.filter(entry => entry.kinds && !entry.left);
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

  /** Whether a side has a file with this name, for an embed of a note. */
  hasFile(side, name) {
    this.nameSetBySide[side] ??= new Set(this.files.filter(entry => entry[side]).map(entry => comparable(nameOf(entry[side]))));
    return this.nameSetBySide[side].has(comparable(nameOf(name)));
  }
}

// ---- The marks of a row: one icon for each kind of difference, in the colour of its author.
export function marksHTML(entry, kinds) {
  const shown = Object.entries(entry.kinds || {}).filter(([kind]) => kinds.has(kind));
  return `<span class="marks">${shown.map(([kind, author]) => {
    const owner = entry.mine ? "mine" : "ai", isSingle = kind === "single";
    const tip = isSingle ? `Only in ${owner === "mine" ? "my KB" : "the agent's KB"}` : `${KINDS[kind].label}: ${WHO[author]}`;
    return `<span class="mark by-${isSingle ? owner : author}" data-tip="${tip}">${ICON[kind]}</span>`;
  }).join("")}</span>`;
}

/** Where the other KB keeps a file: its name, its folder or both, whichever differs. A folder that moved whole says so on
 * its own row. */
function placeElsewhere(model, entry, side) {
  const there = otherSide(side), folder = folderOf(entry[there]), name = titleOf(entry[there]);
  const isRenamed = name !== titleOf(entry[side]), isMoved = folder !== model.translated(folderOf(entry[side]), side);
  if (!isMoved) return name;
  const shownFolder = tailOf(folder, folderOf(entry[side]));
  return isRenamed ? `${shownFolder}/${name}` : shownFolder;
}

/** A row that opens a file, as the lists of the tree, of the search and of the linked notes draw it. */
export function rowHTML(entry, {side, kinds, selectedKey = "", details = "", isGhost = false, more = ""}) {
  const path = entry[side] || entry[otherSide(side)];
  return `<li><div class="line" data-side="${side}"><button type="button" class="file${isGhost ? " ghost" : ""}" data-entry="${escapeHtml(entry.key)}" data-side="${side}" ` +
    `aria-current="${selectedKey === entry.key}">${iconOf(path)}<span class="name">${escapeHtml(titleOf(path))}${details}</span>` +
    `${entry.private ? `<span class="mark" data-tip="Private: no session reads it">${ICON.lock}</span>` : ""}${entry.left ? "" : marksHTML(entry, kinds)}</button>${more}</div></li>`;
}

const moreButton = (menu, {side, path = "", key = ""}, title) =>
  `<button type="button" class="ibtn more" data-menu="${menu}" data-entry="${escapeHtml(key)}" data-path="${escapeHtml(path)}" data-side="${side}" ` +
  `aria-haspopup="menu" aria-label="Actions on ${escapeHtml(title)}">${ICON.more}</button>`;

// ---- The tree.
function folderNode() { return {folders: new Map(), rows: []}; }

function nodeAt(root, path) {
  let node = root;
  for (const name of path.split("/").filter(Boolean)) {
    if (!node.folders.has(name)) node.folders.set(name, folderNode());
    node = node.folders.get(name);
  }
  return node;
}

/** The tree with the folders of `ui.arrange`: each file once, at its own place, or at the place that stands for it when this
 * side lacks the file. */
function treeHTML(model, ui) {
  const side = ui.arrange, there = otherSide(side);
  const isShown = entry => model.differs(entry, ui.kinds);
  const shownMoves = model.moves.filter(isShown);
  const shownFiles = model.files.filter(entry => !ui.isOnlyDifferences || isShown(entry)
    || shownMoves.some(move => entry.mine && entry.ai && isUnder(entry.mine, move.mine)));
  if (!shownFiles.length) return `<p class="empty">${ui.isOnlyDifferences ? "The two KBs match on the kinds you ticked." : "No note here yet."}</p>`;

  const root = folderNode();
  if (!ui.isOnlyDifferences) for (const folder of model.state.folders[side]) nodeAt(root, folder);
  for (const entry of shownFiles) {
    const isGhost = !entry[side];
    nodeAt(root, isGhost ? model.translated(folderOf(entry[there]), there) : folderOf(entry[side])).rows.push({entry, isGhost});
  }
  const moveByPath = new Map(shownMoves.map(move => [move[side], move]));
  const selectedEntry = model.entryByKey.get(ui.selected?.key), selectedPath = selectedEntry?.[side] || "";
  const count = node => node.rows.length + [...node.folders.values()].reduce((total, child) => total + count(child), 0);

  const folderHTML = ([name, child], prefix) => {
    let label = name, path = prefix + name;
    // A folder that holds one folder alone shares its row.
    while (!child.rows.length && child.folders.size === 1 && !moveByPath.has(path)) {
      const [[nextName, grandchild]] = child.folders;
      label += `/${nextName}`;
      path += `/${nextName}`;
      child = grandchild;
    }
    const move = moveByPath.get(path), isPrivate = side === "mine" && model.state.private.some(folder => isUnder(path, folder));
    const isOpen = ui.isOpen(path, {isMoved: Boolean(move), holdsSelected: isUnder(selectedPath, path) && selectedPath !== path});
    const elsewhere = move ? `<small>${NAME[there]}: ${escapeHtml(tailOf(move[there], move[side]))}</small>` : "";
    return `<li><div class="line" data-folder="${escapeHtml(path)}" data-side="${side}"><button type="button" class="folder" data-toggle="${escapeHtml(path)}" ` +
      `aria-expanded="${isOpen}"${move ? ` data-entry="${escapeHtml(move.key)}" aria-current="${ui.selected?.key === move.key}"` : ""}>${ICON.chevron}` +
      `<span class="name">${escapeHtml(label)}${elsewhere}</span>${isPrivate ? `<span class="mark" data-tip="Private: no session reads it">${ICON.lock}</span>` : ""}` +
      `${move ? marksHTML(move, ui.kinds) : `<span class="count">${count(child)}</span>`}</button>${moreButton("folder", {side, path}, label)}</div>` +
      `${isOpen ? nodeHTML(child, `${path}/`) : ""}</li>`;
  };
  const fileHTML = ({entry, isGhost}) => {
    const path = entry[side] || entry[there];
    const elsewhere = entry.kinds?.place && ui.kinds.has("place") && !entry.left ? placeElsewhere(model, entry, side) : "";
    return rowHTML(entry, {side, kinds: ui.kinds, selectedKey: ui.selected?.key, isGhost,
      details: elsewhere && `<small>${NAME[there]}: ${escapeHtml(elsewhere)}</small>`,
      more: isGhost ? "" : moreButton("note", {side, key: entry.key}, titleOf(path))});
  };
  const nodeHTML = (node, prefix) => {
    const folders = [...node.folders].sort(([first], [second]) => byName(first, second)).map(folder => folderHTML(folder, prefix));
    const files = node.rows.sort((first, second) => byName(nameOf(first.entry[side] || first.entry[there]), nameOf(second.entry[side] || second.entry[there])));
    return `<ul class="tree">${folders.join("")}${files.map(fileHTML).join("")}</ul>`;
  };
  return nodeHTML(root, "");
}

// ---- The controls above the tree.
function kindsHTML(model, ui) {
  const rows = Object.entries(KINDS).map(([kind, {label, hint}]) => {
    const n_of_differences = model.differences.filter(entry => entry.kinds[kind]).length;
    const copyAll = IS_COPIED_IN_BULK[kind]
      ? `<button type="button" class="ibtn take" data-bulk="${kind}"${n_of_differences ? "" : " disabled"} data-tip="Copy all ${n_of_differences} to my KB" ` +
        `aria-label="Copy all ${n_of_differences} ${label.toLowerCase()} differences to my KB">${ICON.left}</button>` : "";
    return `<div class="kind"><label data-tip="${hint}"><input type="checkbox" data-kind="${kind}"${ui.kinds.has(kind) ? " checked" : ""}>${ICON[kind]}` +
      `<span>${label}</span><span class="count">${n_of_differences}</span></label>${copyAll}</div>`;
  });
  const n_of_left = model.leftEntries.length;
  return `<fieldset class="kinds"><legend>Show the differences in</legend>${rows.join("")}</fieldset>` +
    (n_of_left ? `<button type="button" class="btn quiet" data-act="show-left">Show again ${n_of_left} left different</button>` : "");
}

const arrangeHTML = ui => `<div class="arrange"><span>Folders of</span><div class="seg" role="group" aria-label="Folders of">${
  ["mine", "ai"].map(side => `<button type="button" data-arrange="${side}" aria-pressed="${ui.arrange === side}">${NAME[side]}</button>`).join("")}</div></div>`;

const noticeHTML = (message, button = "") => `<div class="notice" role="status"><p>${message}</p>${button}</div>`;

function noticesHTML({state}) {
  const notices = [];
  if (!state.has_ids) {
    notices.push(noticeHTML("Your notes have no id yet. With one line in its properties, a note stays the same note after you move or rename it, " +
      "and the two KBs always match it.", '<button type="button" class="btn" data-act="give-ids">Give every note an id</button>'));
  }
  if (state.sync_error) notices.push(noticeHTML(`The agent's KB is behind yours: ${escapeHtml(state.sync_error)}`));
  if (state.backup.error) {
    notices.push(noticeHTML(`The backup stopped: ${escapeHtml(state.backup.error)}`, '<button type="button" class="btn" data-act="backup">Try again</button>'));
  }
  return notices.join("");
}

// ---- The search and the pages.
const REASON = {meaning: "Close in meaning"};

function matchesHTML(model, ui) {
  const rows = ui.matches.filter(({key}) => model.entryByKey.has(key)).map(({key, side, path, by, snippet}) => {
    const folder = folderOf(path), details = [folder, snippet || REASON[by]].filter(Boolean);
    return rowHTML(model.entryByKey.get(key), {side, kinds: ui.kinds, selectedKey: ui.selected?.key,
      details: details.map(detail => `<small>${escapeHtml(detail)}</small>`).join("")});
  });
  if (!rows.length) return `<p class="empty">${ui.isSearching ? "Searching…" : "No note matches."}</p>`;
  const heading = `<h3>${ui.isSearching ? "Searching…" : "Notes"}</h3>`;
  return `<div class="group matches">${heading}<ul class="tree">${rows.join("")}</ul></div>`;
}

function pagesHTML(projects, ui) {
  const words = comparable(ui.query).split(/\s+/).filter(Boolean);
  const matching = ({title}) => words.every(word => comparable(title).includes(word));
  const pageRow = page => `<li><div class="line"><button type="button" class="file" data-page="${escapeHtml(page.address)}" ` +
    `aria-current="${ui.selected?.page === page.address}">${ICON.html}<span class="name">${escapeHtml(page.title)}</span></button></div></li>`;
  const folderRow = (path, label, n_of_pages, content) => {
    const isOpen = Boolean(words.length) || ui.isOpen(path, {isMoved: true});
    return `<li><div class="line"><button type="button" class="folder" data-toggle="${escapeHtml(path)}" aria-expanded="${isOpen}">${ICON.chevron}` +
      `<span class="name">${escapeHtml(label)}</span><span class="count">${n_of_pages}</span></button></div>${isOpen ? content() : ""}</li>`;
  };
  const rows = projects.map(project => ({...project, pages: project.pages.filter(matching)})).filter(({pages}) => pages.length)
    .map(({id, name, pages}) => folderRow(`project:${id}`, name, pages.length, () => `<ul class="tree">${
      [...Map.groupBy(pages, page => page.type)].sort(([first], [second]) => byName(first, second)).map(([type, pagesOfType]) =>
        folderRow(`project:${id}/${type}`, type, pagesOfType.length, () => `<ul class="tree">${pagesOfType.map(pageRow).join("")}</ul>`)).join("")}</ul>`));
  return rows.length ? `<div class="group"><h3>Pages of every project</h3><ul class="tree">${rows.join("")}</ul></div>` : "";
}

/** The left side. `ui` holds the user's choices, `projects` the pages of every project. */
export function sideHTML(model, ui, projects) {
  const above = !model.state.has_agent ? "" : (ui.isOnlyDifferences ? kindsHTML(model, ui) : "") + arrangeHTML(ui);
  const content = ui.query.trim() ? matchesHTML(model, ui) : noticesHTML(model) + above + treeHTML(model, ui);
  return `<div class="scroll">${content}${pagesHTML(projects, ui)}</div>`;
}
