// A folder tree of the KB, to choose where a note goes: folders expand and collapse, the note's current
// folder is highlighted, a filter narrows the tree, and the keyboard moves through it. A folder made here lives only
// in the page until a note saved into it creates it in the KB.
// The tree's rows differ in indent by depth on purpose, hence `data-ui-ignore="same-class"` on the list.
import {iconHTML} from "/actions.js";
import {addStyle, escapeHtml, uiElement} from "/shared.js";

addStyle(`
  &.k-tree { position: absolute; z-index: 2; left: 8px; right: 8px; display: grid; grid-template-rows: auto minmax(0, 1fr) auto auto;
    max-height: min(360px, 60vh); background: var(--k-surface); border: 1px solid var(--k-line); border-radius: 12px;
    box-shadow: 0 8px 28px rgb(0 0 0 / .18); overflow: hidden; scroll-margin: 8px; opacity: 0; transform: scale(.97); transform-origin: top left;
    transition: opacity 160ms var(--k-enter), transform 160ms var(--k-enter); }
  &.k-tree.k-open { opacity: 1; transform: none; }
  &.k-tree :focus-visible { outline-offset: -2px; }
  &.k-tree svg { width: 16px; height: 16px; flex: none; }
  .k-tree-search { position: relative; padding: 8px 8px 4px; }
  .k-tree-search svg { position: absolute; left: 20px; top: 20px; color: var(--k-muted); pointer-events: none; }
  .k-tree-filter { width: 100%; height: 40px; padding: 0 12px 1px 36px; border: 1px solid var(--k-field); border-radius: 8px; background: none; }
  .k-tree-list { padding: 4px 8px; overflow-y: auto; overscroll-behavior: contain; }
  .k-tree-row { display: flex; align-items: center; gap: 8px; height: 32px; padding-right: 8px; border-radius: 8px;
    line-height: 20px; cursor: pointer; white-space: nowrap; }
  .k-tree-row[data-active="true"] { background: color-mix(in srgb, currentColor 9%, transparent); }
  @media (hover: hover) and (pointer: fine) {
    .k-tree-row:hover { background: color-mix(in srgb, currentColor 6%, transparent); transition: background-color 120ms; }
    .k-tree-row[data-active="true"]:hover { background: color-mix(in srgb, currentColor 9%, transparent); }
    .k-tree-add:hover { background: color-mix(in srgb, currentColor 6%, transparent); }
  }
  .k-tree-row[aria-selected="true"] { font-weight: 600; }
  .k-tree-name { overflow: hidden; text-overflow: ellipsis; }
  .k-tree-name mark { padding: 0; font: inherit; background: color-mix(in srgb, #facc15 40%, transparent); color: inherit; border-radius: 2px; }
  .k-tree-toggle { flex: none; display: grid; place-items: center; align-self: stretch; width: 24px; margin-right: -8px; color: var(--k-muted); }
  .k-tree-toggle svg { transition: transform 120ms; }
  .k-tree-row[aria-expanded="true"] .k-tree-toggle svg { transform: rotate(90deg); }
  .k-tree-row > svg { color: var(--k-muted); }
  .k-tree-status { margin-left: auto; padding-left: 8px; color: var(--k-muted); font-size: 12px; font-weight: 400; }
  .k-tree-input { flex: 1; min-width: 0; height: 28px; padding: 0 8px; border: 1px solid var(--k-field); border-radius: 4px;
    background: none; }
  .k-tree-empty:not(:empty) { padding: 4px 16px 16px; color: var(--k-muted); }
  .k-tree-foot { padding: 4px 8px; border-top: 1px solid var(--k-line); }
  .k-tree-add { display: flex; align-items: center; gap: 8px; max-width: 100%; height: 40px; padding: 0 12px 0 8px; border: 0; border-radius: 8px;
    background: none; cursor: pointer; }
  .k-tree-add span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .k-tree-add:active { transform: scale(.96); }
  @media (pointer: coarse) { .k-tree-filter, .k-tree-row, .k-tree-add { height: 44px; } .k-tree-search svg { top: 22px; }
    .k-tree-toggle { width: 36px; } .k-tree-input { height: 40px; } .k-tree-filter, .k-tree-input { font-size: 16px; } }
  @media (forced-colors: active) { .k-tree-row[data-active="true"] { background: Highlight; color: HighlightText; forced-color-adjust: none; } }
  @media (prefers-reduced-motion: reduce) { &.k-tree, .k-tree-toggle svg { transition: none; } }`);

const FOLDER = iconHTML("folder");
// Characters Obsidian refuses in a file or folder name.
const UNSAFE_IN_NAMES = /[\\/:*?"<>|#^[\]]/;

let counter = 0;

const parentOf = folder => folder.includes("/") ? folder.slice(0, folder.lastIndexOf("/")) : "";
// The keyboard types precomposed accents, Unicode's normalization form C (NFC); a name on the disk may have decomposed ones.
const nameOf = folder => folder.slice(folder.lastIndexOf("/") + 1).normalize("NFC");
const ancestorsOf = folder => folder.split("/").map((_, index, parts) => parts.slice(0, index).join("/"));

/**
 * Open the tree inside `container`, below `top` px. `folders` are the KB's folder paths, `added` the folders made
 * in the page so far (the picker adds to it), `current` the folder the note is in ("" for the KB's root).
 * `onChoose(folder)` gets the chosen folder; `onClose()` runs once the tree is gone. `animate` false shows the tree
 * at once, for an opening from the keyboard.
 */
export function openFolderPicker({container, top, animate = true, folders, added, current, kbName, onChoose, onClose}) {
  const id = `k-tree-${++counter}`;
  const panel = uiElement("div", "k-tree");
  panel.style.top = `${top}px`;
  panel.innerHTML = `
<div class="k-tree-search">${iconHTML("search")}<input class="k-tree-filter" type="text" role="combobox" aria-expanded="true" aria-haspopup="tree"
  aria-autocomplete="list" aria-controls="${id}" aria-label="Search folders" placeholder="Search folders" spellcheck="false" autocomplete="off"></div>
<ul class="k-tree-list" id="${id}" role="tree" aria-label="Folders of ${escapeHtml(kbName)}" data-ui-ignore="same-class"></ul>
<p class="k-tree-empty" role="status"></p>
<div class="k-tree-foot">
  <button type="button" class="k-tree-add">${iconHTML("plus")}<span>New folder</span></button>
</div>`;
  container.append(panel);
  const filter = panel.querySelector(".k-tree-filter");
  const list = panel.querySelector(".k-tree-list");
  const emptyMessage = panel.querySelector(".k-tree-empty");
  const addButton = panel.querySelector(".k-tree-add");

  // Every folder, its ancestors included, so a path like "a/b" gives "a" too.
  const known = new Set([""]);
  for (const folder of [...folders, ...added, current]) {
    if (!folder) continue;
    for (const ancestor of ancestorsOf(folder)) if (ancestor) known.add(ancestor);
    known.add(folder);
  }
  const kbFolders = new Set(folders);
  const childrenOf = folder => [...known].filter(other => other && parentOf(other) === folder)
    .sort((first, second) => nameOf(first).localeCompare(nameOf(second), undefined, {sensitivity: "base", numeric: true}));
  const expanded = new Set(["", ...ancestorsOf(current)]);
  let active = current;
  let creating = null;
  let visible = [];
  let closed = false;

  const query = () => filter.value.trim().toLocaleLowerCase();

  // The rows on screen: the expanded tree, or every folder matching the filter with its ancestors.
  function rows() {
    const needle = query();
    if (needle) {
      const matches = [...known].filter(folder => (folder ? nameOf(folder) : kbName).toLocaleLowerCase().includes(needle));
      const shown = new Set(matches.flatMap(folder => ["", ...ancestorsOf(folder), folder]));
      const walk = folder => [folder, ...childrenOf(folder).filter(child => shown.has(child)).flatMap(walk)];
      return matches.length ? walk("") : [];
    }
    const walk = folder => [folder, ...(expanded.has(folder) ? childrenOf(folder).flatMap(walk) : [])];
    return walk("");
  }

  function highlight(name) {
    const needle = query();
    const at = needle ? name.toLocaleLowerCase().indexOf(needle) : -1;
    if (at < 0) return [document.createTextNode(name)];
    const marked = document.createElement("mark");
    marked.textContent = name.slice(at, at + needle.length);
    return [document.createTextNode(name.slice(0, at)), marked, document.createTextNode(name.slice(at + needle.length))];
  }

  function rowId(folder) {
    return `${id}-${visible.indexOf(folder)}`;
  }

  function render() {
    visible = rows();
    if (!visible.includes(active)) active = visible.find(folder => folder && nameOf(folder).toLocaleLowerCase().includes(query())) ?? "";
    const filtering = Boolean(query());
    const items = visible.map((folder, index) => {
      const level = folder ? folder.split("/").length + 1 : 1;
      const hasChildren = childrenOf(folder).length > 0 || creating === folder;
      const isOpen = filtering || expanded.has(folder) || creating === folder;
      const row = document.createElement("li");
      row.className = "k-tree-row";
      row.id = `${id}-${index}`;
      row.setAttribute("role", "treeitem");
      row.setAttribute("aria-level", String(level));
      row.setAttribute("aria-selected", String(folder === current));
      if (hasChildren) row.setAttribute("aria-expanded", String(isOpen));
      row.dataset.active = String(folder === active);
      row.dataset.folder = folder;
      row.style.paddingLeft = `${4 + (level - 1) * 16}px`;
      const toggle = document.createElement("span");
      toggle.className = "k-tree-toggle";
      if (hasChildren) toggle.innerHTML = iconHTML("next");
      const name = document.createElement("span");
      name.className = "k-tree-name";
      name.append(...highlight(folder ? nameOf(folder) : kbName));
      row.append(toggle);
      row.insertAdjacentHTML("beforeend", FOLDER);
      row.append(name);
      const folderStatus = folder === current ? "current" : folder && !kbFolders.has(folder) ? "new" : "";
      if (folderStatus) row.insertAdjacentHTML("beforeend", `<span class="k-tree-status">${folderStatus}</span>`);
      const fragment = [row];
      if (creating === folder) fragment.push(newFolderRow(level + 1));
      return fragment;
    }).flat();
    list.replaceChildren(...items);
    list.hidden = !items.length;
    emptyMessage.textContent = items.length ? "" : "No matches";
    filter.setAttribute("aria-activedescendant", visible.includes(active) ? rowId(active) : "");
    addButton.querySelector("span").textContent = active ? `New folder in ${nameOf(active)}` : "New folder";
  }

  function newFolderRow(level) {
    const row = document.createElement("li");
    row.className = "k-tree-row";
    row.style.paddingLeft = `${4 + (level - 1) * 16}px`;
    row.innerHTML = `<span class="k-tree-toggle"></span>${FOLDER}`;
    const input = document.createElement("input");
    input.className = "k-tree-input";
    input.placeholder = "Folder name";
    input.setAttribute("aria-label", `Name of the new folder in ${creating ? nameOf(creating) : kbName}`);
    input.spellcheck = false;
    input.addEventListener("keydown", event => {
      event.stopPropagation();
      if (event.key === "Escape") {
        event.preventDefault();
        creating = null;
        render();
        filter.focus();
      } else if (event.key === "Enter") {
        event.preventDefault();
        const name = input.value.trim();
        const folder = creating ? `${creating}/${name}` : name;
        const problem = !name ? "Type a name." : UNSAFE_IN_NAMES.test(name) ? "A folder name can't contain \\ / : * ? \" < > | # ^ [ ]."
          : name.startsWith(".") ? "A folder name can't start with a dot." : known.has(folder) ? "That folder already exists." : "";
        if (problem) {
          input.setCustomValidity(problem);
          input.reportValidity();
          return;
        }
        added.push(folder);
        choose(folder);
      }
    });
    input.addEventListener("input", () => input.setCustomValidity(""));
    queueMicrotask(() => input.focus());
    row.append(input);
    return row;
  }

  function scrollToActive() {
    const row = list.querySelector('[data-active="true"]');
    if (row) row.scrollIntoView({block: "nearest"});
  }

  function move(folder) {
    if (folder === undefined) return;
    active = folder;
    render();
    scrollToActive();
  }

  function choose(folder) {
    onChoose(folder);
    close();
  }

  function close() {
    if (closed) return;
    closed = true;
    document.removeEventListener("pointerdown", outsideClick, true);
    panel.remove();
    onClose();
  }

  function outsideClick(event) {
    if (!panel.contains(event.target)) close();
  }

  filter.addEventListener("input", () => {
    active = null;
    render();
    scrollToActive();
  });
  filter.addEventListener("keydown", event => {
    const index = visible.indexOf(active);
    const filtering = Boolean(query());
    const hasChildren = active !== null && childrenOf(active).length > 0;
    if (event.key === "ArrowDown") move(visible[Math.min(index + 1, visible.length - 1)]);
    else if (event.key === "ArrowUp") move(visible[Math.max(index - 1, 0)]);
    else if (event.key === "Home" && !filtering) move(visible[0]);
    else if (event.key === "End" && !filtering) move(visible.at(-1));
    else if (event.key === "ArrowRight" && !filtering) {
      if (hasChildren && !expanded.has(active)) {
        expanded.add(active);
        render();
      } else if (hasChildren) move(childrenOf(active)[0]);
      else return;
    } else if (event.key === "ArrowLeft" && !filtering) {
      if (expanded.has(active) && hasChildren && active !== "") {
        expanded.delete(active);
        render();
      } else if (active) move(parentOf(active));
      else return;
    } else if (event.key === "Enter") {
      if (active !== null && visible.includes(active)) choose(active);
    } else if (event.key === "Escape") {
      if (filter.value) {
        filter.value = "";
        active = current;
        render();
        scrollToActive();
      } else close();
    } else return;
    event.preventDefault();
    event.stopPropagation();
  });
  panel.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      close();
    }
  });
  list.addEventListener("mousedown", event => {
    // Keep the focus in the filter, since the filter takes the keyboard input.
    if (!event.target.closest(".k-tree-input")) event.preventDefault();
  });
  list.addEventListener("click", event => {
    const row = event.target.closest(".k-tree-row[data-folder]");
    if (!row) return;
    const folder = row.dataset.folder;
    if (event.target.closest(".k-tree-toggle") && childrenOf(folder).length && !query()) {
      if (expanded.has(folder)) expanded.delete(folder);
      else expanded.add(folder);
      active = folder;
      render();
      return;
    }
    choose(folder);
  });
  addButton.addEventListener("click", () => {
    creating = active ?? "";
    if (filter.value) {
      filter.value = "";
      ancestorsOf(creating).forEach(ancestor => expanded.add(ancestor));
    }
    expanded.add(creating);
    render();
  });
  document.addEventListener("pointerdown", outsideClick, true);

  render();
  scrollToActive();
  filter.focus({preventScroll: true});
  panel.scrollIntoView({block: "nearest"});
  if (animate) requestAnimationFrame(() => panel.classList.add("k-open"));
  else panel.classList.add("k-open");
  return {close, panel};
}
