// A folder tree of the Obsidian vault, to choose where a note goes: folders expand and collapse, the note's current
// folder is highlighted, a filter narrows the tree, and the keyboard moves through it. A folder made here lives only
// in the page until a note saved into it creates it in the vault.
// The tree's rows differ in indent by depth on purpose, hence `data-ui-ignore="same-class"` on the list.
const STYLE = `
.k-tree { position: absolute; z-index: 2; left: 8px; right: 8px; display: grid; grid-template-rows: auto minmax(0, 1fr) auto;
  max-height: min(320px, 60vh); background: var(--surface, #fff); border: 1px solid var(--line, #ddd); border-radius: 8px;
  box-shadow: 0 8px 24px rgb(0 0 0 / .14); overflow: hidden; opacity: 0; transform: scale(.97); transform-origin: top left;
  transition: opacity var(--k-enter) var(--k-ease-out), transform var(--k-enter) var(--k-ease-out); }
.k-tree.k-open { opacity: 1; transform: none; }
.k-tree-filter { margin: 4px 4px 0; padding: 0 8px; height: 32px; box-sizing: border-box; border: 1px solid var(--line, #ddd);
  border-radius: 4px; background: transparent; color: inherit; font: inherit; font-size: 13px; line-height: 1; }
.k-tree-filter:focus-visible { outline: 2px solid var(--muted, #8a8a8a); outline-offset: -1px; }
.k-tree-list { margin: 0; padding: 4px; list-style: none; overflow-y: auto; overscroll-behavior: contain; }
.k-tree-row { display: flex; align-items: center; gap: 4px; height: 28px; padding-right: 8px; border-radius: 4px;
  font-size: 13px; line-height: 1; cursor: pointer; white-space: nowrap; }
.k-tree-row[data-active="true"] { background: color-mix(in srgb, currentColor 9%, transparent); }
@media (hover: hover) and (pointer: fine) {
  .k-tree-row:hover { background: color-mix(in srgb, currentColor 6%, transparent); transition: background-color 120ms; }
  .k-tree-row[data-active="true"]:hover { background: color-mix(in srgb, currentColor 9%, transparent); }
}
.k-tree-row[aria-selected="true"], .k-tree-row[aria-selected="true"][data-active="true"] {
  background: color-mix(in srgb, var(--accent, #2563eb) 16%, transparent); }
.k-tree-check { flex: none; width: 16px; height: 16px; margin-left: auto; fill: none; stroke: var(--accent, #2563eb);
  stroke-width: 2; }
.k-tree-name { overflow: hidden; text-overflow: ellipsis; }
.k-tree-name mark { background: color-mix(in srgb, #facc15 40%, transparent); color: inherit; border-radius: 2px; }
.k-tree-toggle { position: relative; flex: none; display: grid; place-items: center; width: 20px; height: 20px; color: var(--muted, #6b6b6b); }
.k-tree-toggle svg { width: 12px; height: 12px; fill: none; stroke: currentColor; stroke-width: 2; transition: transform 120ms; }
.k-tree-row[aria-expanded="true"] .k-tree-toggle svg { transform: rotate(90deg); }
.k-tree-icon { flex: none; width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 1.6; opacity: .7; }
.k-tree-new { margin-left: auto; padding-left: 8px; color: var(--muted, #6b6b6b); font-size: 12px; font-weight: 400; }
.k-tree-input { flex: 1; min-width: 0; height: 24px; padding: 0 6px; box-sizing: border-box; border: 1px solid var(--line, #ddd);
  border-radius: 4px; background: transparent; color: inherit; font: inherit; font-size: 13px; }
.k-tree-input:focus-visible { outline: 2px solid var(--muted, #8a8a8a); outline-offset: -1px; }
.k-tree-empty { padding: 8px; font-size: 13px; color: var(--muted, #6b6b6b); }
.k-tree-foot { display: flex; align-items: center; gap: 8px; padding: 4px; border-top: 1px solid var(--line, #ddd); }
.k-tree-add { display: flex; align-items: center; gap: 8px; height: 40px; padding: 0 12px 0 8px; border: 0; border-radius: 4px;
  background: none; color: inherit; font: inherit; font-size: 13px; line-height: 1; cursor: pointer; }
.k-tree-add svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 1.8; }
@media (hover: hover) and (pointer: fine) { .k-tree-add:hover { background: color-mix(in srgb, currentColor 6%, transparent); } }
.k-tree-add:active { transform: scale(.96); }
.k-tree-add:focus-visible { outline: 2px solid var(--muted, #8a8a8a); outline-offset: -2px; }
@media (pointer: coarse) { .k-tree-row, .k-tree-add { height: 44px; } }
@media (prefers-reduced-motion: reduce) { .k-tree, .k-tree-toggle svg { transition: none; } }`;

const CHEVRON = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M4.5 2.5 8 6l-3.5 3.5"/></svg>';
const FOLDER = '<svg class="k-tree-icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M1.5 4.5v8a1 1 0 0 0 1 1h11a1 1 0 0 0 1-1v-6.5a1 1 0 0 0-1-1H8L6.5 3h-4a1 1 0 0 0-1 1.5z"/></svg>';
const VAULT = '<svg class="k-tree-icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 2.5h11v11h-11z M5 5.5h6 M5 8h6 M5 10.5h3.5"/></svg>';
const CHECK = '<svg class="k-tree-check" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5 6.5 11.5 12.5 4.5"/></svg>';
const PLUS ='<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v10M3 8h10"/></svg>';
// Characters Obsidian refuses in a file or folder name.
const UNSAFE_IN_NAMES = /[\\/:*?"<>|#^[\]]/;

let styled = false;
let counter = 0;

const parentOf = folder => folder.includes("/") ? folder.slice(0, folder.lastIndexOf("/")) : "";
const nameOf = folder => folder.slice(folder.lastIndexOf("/") + 1);
const ancestorsOf = folder => folder.split("/").map((_, index, parts) => parts.slice(0, index).join("/"));

/**
 * Open the tree inside `container`, below `top` px. `folders` are the vault's folder paths, `added` the folders made
 * in the page so far (the picker adds to it), `current` the folder the note is in ("" for the vault's root).
 * `onChoose(folder)` gets the chosen folder; `onClose()` runs once the tree is gone. `animate` false shows the tree
 * at once, for an opening from the keyboard.
 */
export function openFolderPicker({container, top, animate = true, folders, added, current, vaultName, onChoose, onClose}) {
  if (!styled) {
    const style = document.createElement("style");
    style.textContent = STYLE;
    document.head.append(style);
    styled = true;
  }
  const id = `k-tree-${++counter}`;
  const panel = document.createElement("div");
  panel.className = "k-tree";
  panel.style.top = `${top}px`;
  panel.innerHTML = `
<input class="k-tree-filter" type="text" role="combobox" aria-expanded="true" aria-autocomplete="list"
  aria-controls="${id}" aria-label="Filter folders" placeholder="Filter folders" spellcheck="false" autocomplete="off">
<ul class="k-tree-list" id="${id}" role="tree" aria-label="Folders of ${vaultName}" data-ui-ignore="same-class"></ul>
<div class="k-tree-foot">
  <button type="button" class="k-tree-add">${PLUS}<span>New folder</span></button>
</div>`;
  container.append(panel);
  const filter = panel.querySelector(".k-tree-filter");
  const list = panel.querySelector(".k-tree-list");
  const addButton = panel.querySelector(".k-tree-add");

  // Every folder, its ancestors included, so a path like "a/b" gives "a" too.
  const known = new Set([""]);
  for (const folder of [...folders, ...added, current]) {
    if (!folder) continue;
    for (const ancestor of ancestorsOf(folder)) if (ancestor) known.add(ancestor);
    known.add(folder);
  }
  const vaultFolders = new Set(folders);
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
      const shown = new Set([""]);
      for (const folder of known) {
        if (folder && nameOf(folder).toLocaleLowerCase().includes(needle)) {
          ancestorsOf(folder).forEach(ancestor => shown.add(ancestor));
          shown.add(folder);
        }
      }
      const walk = folder => [folder, ...childrenOf(folder).filter(child => shown.has(child)).flatMap(walk)];
      return walk("");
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
      if (hasChildren) toggle.innerHTML = CHEVRON;
      const name = document.createElement("span");
      name.className = "k-tree-name";
      name.append(...highlight(folder ? nameOf(folder) : vaultName));
      row.append(toggle);
      row.insertAdjacentHTML("beforeend", folder ? FOLDER : VAULT);
      row.append(name);
      if (folder && !vaultFolders.has(folder)) {
        const fresh = document.createElement("span");
        fresh.className = "k-tree-new";
        fresh.textContent = "new";
        row.append(fresh);
      }
      if (folder === current) row.insertAdjacentHTML("beforeend", CHECK);
      const fragment = [row];
      if (creating === folder) fragment.push(newFolderRow(level + 1));
      return fragment;
    }).flat();
    list.replaceChildren(...items);
    if (!items.length) {
      const empty = document.createElement("li");
      empty.className = "k-tree-empty";
      empty.textContent = "No folder matches.";
      list.append(empty);
    }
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
    input.setAttribute("aria-label", `Name of the new folder in ${creating ? nameOf(creating) : vaultName}`);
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
        const problem = !name ? "Type a name." : UNSAFE_IN_NAMES.test(name) ? "A folder name can't hold \\ / : * ? \" < > | # ^ [ ]."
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
  if (animate) requestAnimationFrame(() => panel.classList.add("k-open"));
  else panel.classList.add("k-open");
  return {close, panel};
}
