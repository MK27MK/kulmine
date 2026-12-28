// The pieces the screens with a list and an open file share: the names in a path, the arrow keys, the button that leads back to
// the list, and an open file that loads or fails to load.
import {rich, toolHTML} from "/actions.js";

export const LOADING = '<p class="empty loading" role="status">Loading…</p>';
export const failureHTML = error => `<div class="empty" role="alert"><p>${rich(error.message)}</p><button type="button" class="btn" data-act="retry">Try again</button></div>`;

/** The button that leads from the open file back to the list, in a narrow window. */
export const BACK = toolHTML("back", {act: "close", className: "to-list", label: "Back to the list"});

/** Keeps `--head-height` of `pane`, the open file, equal to the height of its title bar: the headings of the text stick under it.
 * The bar grows and shrinks with the window and with its own tools. Returns the function to call after each drawing of the bar. */
export function followHeadHeight(pane) {
  let titleBar = null;
  const keepHeight = () => pane.style.setProperty("--head-height", `${titleBar.offsetHeight}px`);
  const sizeObserver = new ResizeObserver(() => { if (titleBar.isConnected) keepHeight(); });
  return () => {
    const currentTitleBar = pane.querySelector(".panehead");
    if (currentTitleBar !== titleBar) {
      sizeObserver.disconnect();
      titleBar = currentTitleBar;
      sizeObserver.observe(titleBar, {box: "border-box"});
    }
    // The place in the text is restored right after a drawing, before the observer runs.
    keepHeight();
  };
}

export const folderOf = path => path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
export const nameOf = path => path.slice(path.lastIndexOf("/") + 1);
// The files of several folders have these names.
const REPEATED_NAMES = ["SKILL.md", "rules.md"];
/** The name of the file at `path`, after its folder when the name alone is ambiguous or repeats `title`. */
export function shortPath(path, title) {
  const fileName = nameOf(path), isAmbiguous = REPEATED_NAMES.includes(fileName) || fileName === title;
  return isAmbiguous && folderOf(path) ? `${nameOf(folderOf(path))}/${fileName}` : fileName;
}
export const byName =(first, second) => first.localeCompare(second, undefined, {numeric: true, sensitivity: "base"});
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
