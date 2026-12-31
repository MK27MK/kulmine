// The actions of the web app: the icon, the name and the key of each, in one list, so that an action looks the same wherever
// the user meets it. An action takes one of three forms, by its place:
// - a tool, beside the thing it acts on: the icon alone, with the name and the key in its tooltip (`toolHTML`, or
//   `<button data-tool="undo"></button>` in the HTML of a screen);
// - a row of a menu: the icon and the name (`menuRowHTML`);
// - a button that ends a task or starts a large one, such as Save or Approve all: its words alone, as `.btn`.
// Each icon has one meaning. `test_actions.py` refuses an icon or a tool drawn in another file.

export const escapeHtml = text => String(text ?? "").replace(/[&<>"']/g,
  character => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[character]);

/** The HTML of a text with its `code`. */
export const rich = text => escapeHtml(text).replace(/`([^`]+)`/g, "<code>$1</code>");

const BUBBLE = '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z"/>';
const PAGE = '<path d="M6 3h8l4 4v14H6Z"/><path d="M14 3v4h4"/>';
const FOLDER = '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>';

/** The drawing of each icon, on a grid of 24. */
const DRAWINGS = {
  // The actions.
  undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
  redo: '<path d="m15 14 5-5-5-5"/><path d="M20 9H10a6 6 0 0 0 0 12h3"/>',
  comments: BUBBLE,
  comment: `${BUBBLE}<path d="M13 8.5v7M9.5 12h7"/>`,
  disable: '<circle cx="12" cy="12" r="8.5"/><path d="m6 6 12 12"/>',
  enable: '<circle cx="12" cy="12" r="8.5"/><path d="M12 8v8M8 12h8"/>',
  dash: '<path d="M6 12h12"/>',
  trash: '<path d="M4 7h16"/><path d="M10 11v6M14 11v6"/><path d="M6 7l1 13h10l1-13"/><path d="M9 7V4h6v3"/>',
  pencil: '<path d="M4 20h4L19 9l-4-4L4 16Z"/>',
  pin: '<path d="M12 15.5V21"/><path d="M9.5 3.5V9l-3 4v2.5h11V13l-3-4V3.5"/><path d="M8 3.5h8"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  // The cursor in a name field, as in the File Explorer of Windows.
  rename: '<path d="M6 4h1.5A2.5 2.5 0 0 1 10 6.5 2.5 2.5 0 0 1 12.5 4H14M6 20h1.5a2.5 2.5 0 0 0 2.5-2.5 2.5 2.5 0 0 0 2.5 2.5H14M10 6.5v11"/><path d="M6 8H4.5A1.5 1.5 0 0 0 3 9.5v5A1.5 1.5 0 0 0 4.5 16H6M14 8h5.5A1.5 1.5 0 0 1 21 9.5v5a1.5 1.5 0 0 1-1.5 1.5H14"/>',
  // Of the find bar: the case of the letters, and a letter that takes the place of another.
  letterCase: '<path d="m3 18 4.5-12L12 18M4.5 14h6"/><circle cx="17.5" cy="14.5" r="3.5"/><path d="M21 11v7"/>',
  replace: '<rect x="3" y="3" width="8" height="8" rx="1.5"/><rect x="13" y="13" width="8" height="8" rx="1.5"/><path d="M15 5h2a2 2 0 0 1 2 2v3"/><path d="m16.5 8 2.5 2.5L21.5 8"/>',
  // The kinds of difference between two versions of a note. A rename and a move have the icons of their actions.
  text: '<path d="M5 7V5h14v2"/><path d="M12 5v14M9.5 19h5"/>',
  single: '<rect x="3" y="6" width="8" height="12" rx="1.5"/><path d="M14 10V7.5A1.5 1.5 0 0 1 15.5 6M18.5 6A1.5 1.5 0 0 1 20 7.5V10M20 14v2.5a1.5 1.5 0 0 1-1.5 1.5M15.5 18a1.5 1.5 0 0 1-1.5-1.5V14"/>',
  links: '<path d="M10 14a4 4 0 0 0 6 .5l3-3a4 4 0 0 0-6-6l-1 1"/><path d="M14 10a4 4 0 0 0-6-.5l-3 3a4 4 0 0 0 6 6l1-1"/>',
  properties: '<path d="M4 4h8l8 8-8 8-8-8Z"/><circle cx="8.5" cy="8.5" r="1"/>',
  noteFromText: `${PAGE}<path d="M12 11v6M9 14h6"/>`,
  move: `${FOLDER}<path d="M8 13h7m-2.5-2.5L15 13l-2.5 2.5"/>`,
  lock: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  later: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5V12l3 2"/>',
  marked: '<path fill-rule="evenodd" d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm-1 5h2v4.5l3 2-1.1 1.7-3.9-2.6z"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  columns: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M12 4.5v15"/>',
  toMine: '<path d="M20 12H5"/><path d="m11 6-6 6 6 6"/>',
  toAi: '<path d="M4 12h15"/><path d="m13 6 6 6-6 6"/>',
  // The ways around.
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  back: '<path d="m15 6-6 6 6 6"/>',
  arrowLeft: '<path d="M19 12H5"/><path d="m12 5-7 7 7 7"/>',
  arrowRight: '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
  next: '<path d="m9 6 6 6-6 6"/>',
  up: '<path d="m6 15 6-6 6 6"/>',
  below: '<path d="m6 9 6 6 6-6"/>',
  collapse: '<path d="m7 20 5-5 5 5"/><path d="m7 4 5 5 5-5"/>',
  expand: '<path d="m7 15 5 5 5-5"/><path d="m7 9 5-5 5 5"/>',
  down: '<path d="M12 5v14"/><path d="m6 13 6 6 6-6"/>',
  list: '<path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01"/>',
  sidebar: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M9.5 4.5v15"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  more: '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
  open: '<path d="M14 4h6v6"/><path d="m20 4-9 9"/><path d="M19 14v5H5V5h5"/>',
  settings: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  // The owners of a part of kulmine.
  person: '<circle cx="12" cy="8" r="3.5"/><path d="M5 20a7 7 0 0 1 14 0"/>',
  people: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M15.5 4.9a3.5 3.5 0 0 1 0 6.2M18.5 14.6a6.5 6.5 0 0 1 3 5.4"/>',
  // The kinds of file in a list.
  folder: FOLDER,
  note: PAGE,
  glossary: '<path d="M5 19.5V5a2 2 0 0 1 2-2h12v18H6.5a1.5 1.5 0 0 1 0-3H19"/><path d="m9.5 13 2.5-6 2.5 6M10.3 11h3.4"/>',
  html: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/>',
  file: '<path d="M20 11.5 12 19.5a5 5 0 0 1-7-7l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7L9.7 17.2a1.6 1.6 0 0 1-2.3-2.3l7.6-7.6"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m21 16-5-5L6 20"/>',
};

/** Each action by its id: its icon, its name, and its key where the key works on every screen that has the action. */
export const ACTIONS = {
  approve: {icon: "check", name: "Approve", key: "A"},
  approveRest: {icon: "dash", name: "Approve the rest", key: "A"},
  unapprove: {icon: "check", name: "Move back to review"},
  fold: {icon: "next", name: "Show the text"},
  undo: {icon: "undo", name: "Undo", key: "⌘Z"},
  redo: {icon: "redo", name: "Redo", key: "⇧⌘Z"},
  comments: {icon: "comments", name: "Comments"},
  comment: {icon: "comment", name: "Comment"},
  disable: {icon: "disable", name: "Disable"},
  enable: {icon: "enable", name: "Enable"},
  delete: {icon: "trash", name: "Delete"},
  edit: {icon: "pencil", name: "Edit"},
  rename: {icon: "rename", name: "Rename"},
  pin: {icon: "pin", name: "Pin"},
  unpin: {icon: "pin", name: "Unpin"},
  add: {icon: "plus", name: "New"},
  note: {icon: "noteFromText", name: "Save as note"},
  move: {icon: "move", name: "Move to…"},
  private: {icon: "lock", name: "Private"},
  later: {icon: "later", name: "Mark for later"},
  marks: {icon: "list", name: "For later"},
  read: {icon: "marked", name: "Mark as read", key: "⌫"},
  toMine: {icon: "toMine", name: "Copy to My KB"},
  toAi: {icon: "toAi", name: "Copy to AI KB"},
  close: {icon: "close", name: "Close", key: "Esc"},
  projects: {icon: "sidebar", name: "Projects", key: "["},
  removeProject: {icon: "close", name: "Remove from the sidebar"},
  back: {icon: "back", name: "Back"},
  stepBack: {icon: "arrowLeft", name: "Back"},
  stepForward: {icon: "arrowRight", name: "Forward"},
  previous: {icon: "back", name: "Previous", key: "←"},
  next: {icon: "next", name: "Next", key: "→"},
  find: {icon: "search", name: "Find in the note", key: "⌘F"},
  previousMatch: {icon: "up", name: "Previous match", key: "⇧⏎"},
  nextMatch: {icon: "below", name: "Next match", key: "⏎"},
  matchCase: {icon: "letterCase", name: "Match case"},
  replace: {icon: "replace", name: "Replace"},
  collapseAll: {icon: "collapse", name: "Collapse all"},
  expandAll: {icon: "expand", name: "Expand all"},
  nextToReview: {icon: "down", name: "Next to review", key: "J"},
  more: {icon: "more", name: "More"},
  openBeside: {icon: "columns", name: "Open beside"},
  open: {icon: "open", name: "Open in a new tab"},
  settings: {icon: "settings", name: "KB settings"},
};

/** An icon as HTML. Inside a line it measures 16 px (`.icon` in workspace.css), and in a tool 20. */
export const iconHTML = (name, className = "") =>
  `<svg class="icon ${name === "marked" ? "k-solid " : ""}${className}" viewBox="0 0 24 24" aria-hidden="true">${DRAWINGS[name]}</svg>`;

/** An icon as an image for a style, where the browser draws the control itself. The style uses it as a mask, over its own colour. */
export const iconUrl = iconName =>`url("data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" ' +
  `stroke="#000" stroke-width="2.25" stroke-linecap="round" stroke-linejoin="round">${DRAWINGS[iconName]}</svg>`)}")`;

/** The arrow of a row that opens and closes the ones under it: it turns with `aria-expanded`. */
export const CHEVRON = iconHTML("next", "chev");

const attributesHTML = attributes => Object.entries(attributes).filter(([, text]) => text !== undefined && text !== false)
  .map(([name, text]) => ` ${name}="${escapeHtml(text === true ? "" : text)}"`).join("");

/** The attributes that name a tool, for the tooltip and for a screen reader. `label` replaces the name where a screen reader
 * needs the thing the tool acts on, as in "Delete Cart". */
const nameAttributes = (action, {name = ACTIONS[action].name, label = name, key = ACTIONS[action].key} = {}) =>
  ({"aria-label": label, "data-tip": name, "data-key": key});

/** A tool: `action` is an id of `ACTIONS`, and `act` the `data-act` its click handler reads. A name says more than the one of the
 * list where the tool has a narrower effect, such as "New term". */
export function toolHTML(action, {name, label, key, act = action, className = "", attributes = {}} = {}) {
  const names = nameAttributes(action, {name, label, key});
  return `<button type="button" class="k-tool${className && ` ${className}`}" data-act="${act}"${attributesHTML({...names, ...attributes})}>${iconHTML(ACTIONS[action].icon)}</button>`;
}

/** A row of a menu, with the same options as a tool. */
export const menuRowHTML = (action, {name = ACTIONS[action].name, act = action, attributes = {}} = {}) =>
  `<button type="button" role="menuitem" data-act="${act}"${attributesHTML(attributes)}>${iconHTML(ACTIONS[action].icon)}<span>${escapeHtml(name)}</span></button>`;

/** Draws the tools and the icons that the HTML of a screen names with `data-tool` and `data-icon`. A tool keeps the
 * `aria-label` it has. */
export function drawTools(root) {
  for (const tool of root.querySelectorAll("[data-tool]:empty")) {
    const {tool: action, tip: name, key} = tool.dataset;
    tool.classList.add("k-tool");
    tool.innerHTML = iconHTML(ACTIONS[action].icon);
    for (const [attribute, text] of Object.entries(nameAttributes(action, {name, key, label: tool.getAttribute("aria-label") || undefined}))) {
      if (text) tool.setAttribute(attribute, text);
    }
  }
  for (const iconElement of root.querySelectorAll("[data-icon]:empty")) iconElement.outerHTML = iconHTML(iconElement.dataset.icon);
}
