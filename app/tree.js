// The pieces the trees of the Context screen and of the knowledge base (KB) screen share: the icons, the names in a path, the
// arrow keys and the button that leads back to the list.

const svg = (paths, className = "icon") => `<svg class="${className}" viewBox="0 0 24 24" aria-hidden="true">${paths}</svg>`;
export const ICON = {
  chevron: svg('<path d="m9 6 6 6-6 6"/>', "icon chev"),
  folder: svg('<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>'),
  note: svg('<path d="M6 3h8l4 4v14H6Z"/><path d="M14 3v4h4"/>'),
  glossary: svg('<path d="M5 19.5V5a2 2 0 0 1 2-2h12v18H6.5a1.5 1.5 0 0 1 0-3H19"/><path d="m9.5 13 2.5-6 2.5 6M10.3 11h3.4"/>'),
  html: svg('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/>'),
  file: svg('<path d="M20 11.5 12 19.5a5 5 0 0 1-7-7l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7L9.7 17.2a1.6 1.6 0 0 1-2.3-2.3l7.6-7.6"/>'),
  image: svg('<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m21 16-5-5L6 20"/>'),
  text: svg('<path d="M4 20h4L19 9l-4-4L4 16Z"/>'),
  links: svg('<path d="M10 14a4 4 0 0 0 6 .5l3-3a4 4 0 0 0-6-6l-1 1"/><path d="M14 10a4 4 0 0 0-6-.5l-3 3a4 4 0 0 0 6 6l1-1"/>'),
  index: svg('<path d="M4 4h8l8 8-8 8-8-8Z"/><circle cx="8.5" cy="8.5" r="1"/>'),
  place: svg('<path d="M4 12h15"/><path d="m13 6 6 6-6 6"/>'),
  plus: svg('<path d="M12 5v14M5 12h14"/>'),
  left: svg('<path d="M20 12H5"/><path d="m11 6-6 6 6 6"/>'),
  right: svg('<path d="M4 12h15"/><path d="m13 6 6 6-6 6"/>'),
  more: svg('<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>'),
  trash: svg('<path d="M4 7h16"/><path d="M10 11v6M14 11v6"/><path d="M6 7l1 13h10l1-13"/><path d="M9 7V4h6v3"/>'),
  back: svg('<path d="m15 6-6 6 6 6"/>'),
  close: svg('<path d="M6 6l12 12M18 6 6 18"/>'),
  open: svg('<path d="M14 4h6v6"/><path d="m20 4-9 9"/><path d="M19 14v5H5V5h5"/>'),
  keep: svg('<path d="M12 4v11"/><path d="m7 10 5 5 5-5"/><path d="M5 20h14"/>'),
  lock: svg('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>'),
  check: svg('<path d="m5 12.5 4.5 4.5L19 7.5"/>'),
  revert: svg('<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>'),
  comment: svg('<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z"/>'),
  send: svg('<path d="m20.5 3.5-17 6.5 7 3 3 7z"/><path d="m10.5 13 4-4"/>'),
  expand: svg('<path d="m7 9 5-5 5 5M7 15l5 5 5-5"/>'),
  collapse: svg('<path d="m7 4 5 5 5-5M7 20l5-5 5 5"/>'),
};

/** The button that leads from the open file back to the list, in a narrow window. */
export const BACK = `<button type="button" class="ibtn to-list" data-act="close" aria-label="Back to the list">${ICON.back}</button>`;

export const folderOf = path => path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
export const nameOf = path => path.slice(path.lastIndexOf("/") + 1);
export const byName = (first, second) => first.localeCompare(second, undefined, {numeric: true, sensitivity: "base"});
/** A text in the form in which two names or a search match, whatever their case and accents. */
export const comparable = text => text.normalize("NFC").toLowerCase();
export const plural = (n_of_things, word) => `${n_of_things} ${word}${n_of_things === 1 ? "" : "s"}`;

/** Moves the focus through the rows of `list` with the arrow keys, from the search field above it. The left and the right
 * arrow close and open a folder, with `toggle`. Returns whether the key moved something. */
export function moveInTree({key, target}, {list, searchField, toggle}) {
  const treeRows = [...list.querySelectorAll(".file, .folder")], current = treeRows.indexOf(document.activeElement);
  if (current < 0 && (target !== searchField || key !== "ArrowDown")) return false;
  const row = treeRows[current], isOpen = row?.getAttribute("aria-expanded");
  if (key === "ArrowDown") treeRows[Math.min(current + 1, treeRows.length - 1)]?.focus();
  else if (key === "ArrowUp") (treeRows[current - 1] || searchField).focus();
  else if (key === "ArrowRight" && isOpen === "false" || key === "ArrowLeft" && isOpen === "true") toggle(row);
  else if (key === "ArrowLeft" && row) row.closest("ul").parentElement.querySelector(":scope > .line > .folder")?.focus();
  else return false;
  return true;
}
