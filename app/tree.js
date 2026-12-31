// The pieces the screens with a list and an open file share: the names in a path, the open folders of the tree, the focus through a
// redraw, the arrow keys, the button that leads back to the list, and an open file that loads or fails to load.
import {ACTIONS, iconHTML, rich, toolHTML} from "/actions.js";

export const LOADING = '<p class="empty loading" role="status">Loading…</p>';
export const failureHTML = error => `<div class="empty" role="alert"><p>${rich(error.message)}</p><button type="button" class="btn" data-act="retry">Try again</button></div>`;

/** The button that leads from the open file back to the list, in a narrow window. */
export const BACK = toolHTML("back", {act: "close", className: "to-list", name: "Back to the list"});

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
/** The name of the file at `path`, after its folder when several folders have a file of that name or it repeats `title`. */
export function shortPath(path, title) {
  const fileName = nameOf(path), isAmbiguous = fileName === "SKILL.md" || fileName === title;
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

/** Draws the tool beside the tabs of a list, which closes every folder of `list`, or opens them all once they are closed. */
export function drawFoldTool(tool, list, {isDisabled = false} = {}) {
  const foldRows = [...list.querySelectorAll(".tree .folder[aria-expanded]")];
  tool.disabled = isDisabled || !foldRows.length;
  const isAnyOpen = !foldRows.length || foldRows.some(row => row.getAttribute("aria-expanded") === "true"), action = isAnyOpen ? "collapseAll" : "expandAll";
  if (tool.dataset.tool === action) return;
  const {icon, name} = ACTIONS[action];
  Object.assign(tool.dataset, {tool: action, tip: name});
  tool.setAttribute("aria-label", name);
  tool.innerHTML = iconHTML(icon);
}

/** The words for the number of matches of a search. */
export const matchesText = n_of_matches => `${n_of_matches || "No"} ${n_of_matches === 1 ? "match" : "matches"}`;
