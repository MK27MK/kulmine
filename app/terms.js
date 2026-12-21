// Links each term of a domain-expansion page to its note in the user's Obsidian vault, at the term's first mention on
// the page: later mentions stay plain text, so the page doesn't fill up with links.
// The page lists its terms in <script type="application/json" id="kulmine-terms">, each
// {"name", "aliases", "folder", "note"}: `folder` is where a new note goes, `note` the markdown the agent proposes.
// Hovering or tapping a term shows its note in a live-preview editor (note_editor.js); a click on the path opens a
// folder tree (folder_picker.js) to change its folder. A term with no note in the vault only proposes one until the
// save button or ⌘S writes it; from then on every edit and every move of the note reaches the vault as it happens.
(() => {
  const source = document.getElementById("kulmine-terms");
  if (!source) return;
  const terms = JSON.parse(source.textContent).filter(term => term && term.name);
  if (!terms.length) return;

  const style = document.createElement("style");
  style.textContent = `
.k-note { --k-enter: 140ms; --k-exit: 100ms; --k-ease-out: cubic-bezier(0.32, 0.72, 0, 1); }
a.k-term { color: inherit; text-decoration: underline 1.5px var(--accent, #2563eb); text-underline-offset: 3px; }
a.k-term[data-exists="false"] { text-decoration-style: dashed; text-decoration-color: var(--muted, #8a8a8a); }
a.k-term:hover, a.k-term[aria-expanded="true"] { background: color-mix(in srgb, var(--accent, #2563eb) 12%, transparent); border-radius: 3px; }
.k-note { position: absolute; z-index: 50; width: min(440px, calc(100vw - 16px)); box-sizing: border-box; padding: 8px 12px 12px;
  display: grid; gap: 8px; background: var(--surface, #fff); color: var(--ink, var(--fg, #141414));
  border: 1px solid var(--line, #ddd); border-radius: 10px; box-shadow: 0 8px 28px rgb(0 0 0 / .14);
  font: 14px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; opacity: 0; transform: translateY(-4px);
  transition: opacity var(--k-exit) cubic-bezier(0.55, 0, 1, 0.45), transform var(--k-exit) cubic-bezier(0.55, 0, 1, 0.45); }
.k-note[hidden] { display: none; }
.k-note.k-open { opacity: 1; transform: none;
  transition: opacity var(--k-enter) var(--k-ease-out), transform var(--k-enter) var(--k-ease-out); }
.k-note-head { display: flex; align-items: center; gap: 8px; margin-right: -8px; }
.k-note-path { flex: 0 1 auto; margin-right: auto; min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 2px 4px; min-height: 40px;
  padding: 4px 8px; margin-left: -8px; border: 0; border-radius: 6px; background: none; color: var(--muted, #6b6b6b);
  font: inherit; font-size: 12px; line-height: 1.2; text-align: left; cursor: pointer; }
@media (hover: hover) and (pointer: fine) {
  .k-note-path:hover:not(:disabled) { background: color-mix(in srgb, currentColor 8%, transparent); transition: background-color 120ms; }
  .k-note-save:hover:not(:disabled) { background: color-mix(in srgb, currentColor 8%, transparent); transition: background-color 120ms; }
}
.k-note-path[aria-expanded="true"] { background: color-mix(in srgb, currentColor 8%, transparent); }
.k-note-path:disabled { cursor: default; }
.k-note-path:focus-visible, .k-note-save:focus-visible { outline: 2px solid var(--muted, #8a8a8a); outline-offset: -2px; }
.k-note-path .k-note-file { color: var(--ink, var(--fg, #141414)); font-weight: 600; }
.k-note-path i { font-style: normal; }
.k-note-path svg { width: 12px; height: 12px; margin-left: 2px; fill: none; stroke: currentColor; stroke-width: 2; }
.k-note-save { flex: none; display: grid; place-items: center; width: 40px; height: 40px; padding: 0; border: 0;
  border-radius: 8px; background: none; color: var(--ink, var(--fg, #141414)); cursor: pointer; }
.k-note-save:active:not(:disabled) { transform: scale(.96); }
.k-note-save:disabled { cursor: default; }
.k-note-save:disabled:not([aria-pressed="true"]) { opacity: .4; }
.k-note-save svg { width: 22px; height: 22px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linejoin: round; }
.k-note-save[aria-pressed="true"] svg { fill: currentColor; }
.k-note-editor { min-height: 120px; max-height: 50vh; display: grid; cursor: text; }
.k-note-editor .cm-editor { max-height: 50vh; }
.k-note textarea { width: 100%; box-sizing: border-box; min-height: 140px; max-height: 50vh; resize: vertical; padding: 8px;
  border: 1px solid var(--line, #ddd); border-radius: 6px; background: var(--bg, transparent); color: inherit;
  font: 13px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
.k-note-status { margin: 0; font-size: 12px; color: var(--muted, #6b6b6b); }
.k-note-status:empty { display: none; }
@media (pointer: coarse) { .k-note-path { min-height: 44px; } .k-note-save { width: 44px; height: 44px; } }
@media (prefers-reduced-motion: reduce) { .k-note, .k-note.k-open { transition: none; } }`;
  document.head.append(style);

  // Every term's state: the vault's answer, the draft in the editor and the links that point to it. `movedFrom` is
  // the vault path of an existing note the user moved to another folder, until the save moves it.
  const states = terms.map((term, index) => ({
    term, id: index, path: null, exists: false, url: null, breadcrumb: [term.name], base: null,
    draft: term.note || "", links: [], movedFrom: null,
  }));
  let vaultStatus = "Loading the vault…";
  let vault = {name: "", folders: []};
  const addedFolders = [];

  // ---- Link the first occurrence of every term in the page's text, an alias counting as the term.
  const names = [];
  states.forEach((state, index) => {
    for (const name of [state.term.name, ...(state.term.aliases || [])]) {
      if (name && name.trim()) names.push([name.trim(), index]);
    }
  });
  names.sort((first, second) => second[0].length - first[0].length);
  const indexByName = new Map(names.map(([name, index]) => [name.toLocaleLowerCase(), index]));
  const escaped = names.map(([name]) => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}_-])(${escaped.join("|")})(?![\\p{L}\\p{N}_-])`, "giu");
  const containsTerm = new RegExp(pattern.source, "iu");
  const skipped = "a, button, input, textarea, select, code, pre, kbd, script, style, svg, math, .katex, .k-note, [data-k-no-terms]";

  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
    acceptNode: text => !text.parentElement || text.parentElement.closest(skipped) || !containsTerm.test(text.data)
      ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
  });
  const textNodes = [];
  while (walker.nextNode()) textNodes.push(walker.currentNode);
  for (const text of textNodes) {
    const fragment = document.createDocumentFragment();
    let last = 0;
    pattern.lastIndex = 0;
    for (const match of text.data.matchAll(pattern)) {
      const state = states[indexByName.get(match[0].toLocaleLowerCase())];
      if (state.links.length) continue;
      fragment.append(text.data.slice(last, match.index));
      const link = document.createElement("a");
      link.className = "k-term";
      link.textContent = match[0];
      link.href = "#";
      link.dataset.exists = "false";
      link.setAttribute("aria-haspopup", "dialog");
      link.setAttribute("aria-expanded", "false");
      link.kulmineTerm = state;
      state.links.push(link);
      fragment.append(link);
      last = match.index + match[0].length;
    }
    fragment.append(text.data.slice(last));
    text.replaceWith(fragment);
  }

  // ---- The preview, one for the whole page.
  const preview = document.createElement("div");
  preview.className = "k-note";
  preview.hidden = true;
  preview.setAttribute("role", "dialog");
  preview.innerHTML = `
<div class="k-note-head">
  <button type="button" class="k-note-path" aria-haspopup="tree" aria-expanded="false" title="Change folder"></button>
  <button type="button" class="k-note-save" aria-label="Save to vault" title="Save to vault (⌘S)" aria-pressed="false">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3.5h12v17l-6-4.6-6 4.6z"/></svg>
  </button>
</div>
<div class="k-note-editor"></div>
<p class="k-note-status" role="status"></p>`;
  document.body.append(preview);
  const pathButton = preview.querySelector(".k-note-path");
  const saveButton = preview.querySelector(".k-note-save");
  const editorBox = preview.querySelector(".k-note-editor");
  const status = preview.querySelector(".k-note-status");
  let current = null;
  let anchor = null;
  let showTimer = 0;
  let hideTimer = 0;
  let picker = null;

  // The live-preview editor, or a plain textarea when its modules cannot load (offline, a blocked CDN).
  let editor = null;
  const editorReady = import("/note_editor.js").then(({createNoteEditor}) => {
    editor = createNoteEditor({
      parent: editorBox, label: "Note",
      onChange: text => { if (current) { current.draft = text; current.message = ""; changed(current); } },
      onSave: () => save(),
      // The vault serves the images a note embeds, found from the note's path as Obsidian finds them.
      resolveImage: target => current
        ? `/api/vault/file?note=${encodeURIComponent(current.path)}&target=${encodeURIComponent(target)}` : "",
    });
  }).catch(() => {
    const textarea = document.createElement("textarea");
    textarea.setAttribute("aria-label", "Note");
    textarea.spellcheck = true;
    editorBox.replaceWith(textarea);
    textarea.addEventListener("input", () => { current.draft = textarea.value; current.message = ""; changed(current); });
    textarea.addEventListener("keydown", event => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
        event.preventDefault();
        save();
      }
    });
    editor = {
      show: (_, text) => { textarea.value = text; },
      replace: text => { if (textarea.value !== text) textarea.value = text; },
      focus: () => textarea.focus(),
      refresh: () => {},
    };
  }).finally(() => { if (current) editor.show(current.id, current.draft); });

  // A note in the vault stays saved: its edits are written as they happen, so the button never asks for a save again.
  const isSaved = state => state.exists;
  const isWritten = state => state.exists && state.draft === state.base && !state.movedFrom;
  const AUTOSAVE_DELAY_MS = 600;
  const folderOf = path => path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
  const fileOf = path => path.slice(path.lastIndexOf("/") + 1);

  function render() {
    if (!current) return;
    preview.setAttribute("aria-label", `Note: ${current.term.name}`);
    pathButton.replaceChildren(...current.breadcrumb.flatMap((part, index) => {
      const span = document.createElement("span");
      span.textContent = part;
      if (index === current.breadcrumb.length - 1) span.className = "k-note-file";
      if (index === 0) return [span];
      const separator = document.createElement("i");
      separator.textContent = "›";
      return [separator, span];
    }));
    if (current.path) pathButton.insertAdjacentHTML("beforeend", '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.5 6 7.5l3-3"/></svg>');
    pathButton.disabled = !current.path;
    pathButton.setAttribute("aria-label", current.path
      ? `Folder: ${folderOf(current.path) || vault.name}. Change folder` : current.breadcrumb.join(" › "));
    saveButton.setAttribute("aria-pressed", String(isSaved(current)));
    saveButton.disabled = !current.path || isSaved(current);
    saveButton.setAttribute("aria-label", isSaved(current) ? "Saved in the vault" : "Save to vault");
    status.textContent = current.message || (current.path ? "" : vaultStatus);
  }

  function place() {
    const box = anchor.getBoundingClientRect();
    const width = preview.offsetWidth;
    const height = preview.offsetHeight;
    const left = Math.min(Math.max(8, box.left), document.documentElement.clientWidth - width - 8);
    const below = box.bottom + 6 + height <= innerHeight || box.top < height + 6;
    preview.style.left = `${left + scrollX}px`;
    preview.style.top = `${(below ? box.bottom + 6 : box.top - height - 6) + scrollY}px`;
  }

  function show(link) {
    clearTimeout(hideTimer);
    if (anchor && anchor !== link) anchor.setAttribute("aria-expanded", "false");
    if (picker && current !== link.kulmineTerm) picker.close();
    anchor = link;
    current = link.kulmineTerm;
    if (editor) editor.show(current.id, current.draft);
    render();
    preview.hidden = false;
    place();
    link.setAttribute("aria-expanded", "true");
    requestAnimationFrame(() => preview.classList.add("k-open"));
  }

  function hide() {
    clearTimeout(showTimer);
    if (preview.hidden) return;
    if (picker) picker.close();
    preview.classList.remove("k-open");
    preview.hidden = true;
    if (anchor) anchor.setAttribute("aria-expanded", "false");
  }

  const isOpenOn = link => !preview.hidden && anchor === link;

  // An edit of a note in the vault is written after a short pause in the typing; a new note waits for the save button.
  function changed(state) {
    if (state.exists) {
      clearTimeout(state.timer);
      state.timer = setTimeout(() => write(state), AUTOSAVE_DELAY_MS);
    }
    render();
  }

  // ⌘S on a note in the vault writes the pending edit at once.
  function save() {
    const state = current;
    if (!state || !state.path) return;
    if (state.exists) return write(state);
    if (state.writing) return;
    saveButton.disabled = true;
    status.textContent = "Saving…";
    return write(state);
  }

  // One write at a time per note: an edit made while a write is under way goes out when it ends, against the content
  // that write left, so the vault's check for changes made elsewhere never trips on the page's own writes.
  async function write(state) {
    clearTimeout(state.timer);
    if (state.writing) { state.isWriteQueued = true; return; }
    if (!state.path || isWritten(state)) return;
    const wasNew = !state.exists;
    const content = state.draft;
    state.writing = true;
    try {
      const response = await fetch("/api/vault/note", {
        method: "POST", headers: {"Content-Type": "application/json", "X-Kulmine-App": "1"},
        body: JSON.stringify({path: state.path, content, base: state.exists ? state.base : null,
          from: state.movedFrom || ""}),
      });
      const answer = await response.json();
      if (!response.ok) throw new Error(answer.error || `the server answered ${response.status}`);
      const wasMoved = Boolean(state.movedFrom);
      Object.assign(state, {exists: true, url: answer.url, path: answer.path, breadcrumb: answer.breadcrumb,
        base: answer.content, movedFrom: null});
      if (state === current && editor && wasMoved) editor.refresh();
      for (const link of state.links) {
        link.dataset.exists = "true";
        link.href = state.url;
      }
      // A write that goes through clears the error of an earlier one.
      state.message = wasNew ? "Saved in the vault." : wasMoved ? "Moved in the vault." : "";
    } catch (error) {
      state.message = `Not saved: ${error.message}`;
      state.isWriteQueued = false;
    }
    state.writing = false;
    if (state.isWriteQueued) {
      state.isWriteQueued = false;
      write(state);
    }
    if (current === state) render();
  }

  // Leaving the page writes what the pause has not written yet.
  addEventListener("pagehide", () => {
    for (const state of states) {
      if (!state.timer || state.writing || isWritten(state)) continue;
      clearTimeout(state.timer);
      fetch("/api/vault/note", {
        method: "POST", keepalive: true, headers: {"Content-Type": "application/json", "X-Kulmine-App": "1"},
        body: JSON.stringify({path: state.path, content: state.draft, base: state.base, from: state.movedFrom || ""}),
      });
    }
  });

  // ---- The folder tree behind the path.
  async function openPicker(animate) {
    if (!current || !current.path || picker) return;
    const state = current;
    const {openFolderPicker} = await import("/folder_picker.js");
    if (current !== state || preview.hidden) return;
    pathButton.setAttribute("aria-expanded", "true");
    picker = openFolderPicker({
      container: preview, top: pathButton.offsetTop + pathButton.offsetHeight + 4, animate,
      folders: vault.folders, added: addedFolders, current: folderOf(state.path), vaultName: vault.name,
      onChoose: folder => {
        const path = folder ? `${folder}/${fileOf(state.path)}` : fileOf(state.path);
        if (path === state.path) return;
        // An existing note moves when it is saved; an unsaved one just goes elsewhere.
        if (state.exists) {
          const original = state.movedFrom || state.path;
          state.movedFrom = path === original ? null : original;
        }
        state.path = path;
        state.breadcrumb = path.replace(/\.md$/, "").split("/");
        state.message = "";
        // The note's images are found from its folder, the new one now.
        if (state === current && editor) editor.refresh();
        // A note in the vault moves at once, like its edits.
        if (state.exists) write(state);
        render();
      },
      onClose: () => {
        picker = null;
        pathButton.setAttribute("aria-expanded", "false");
        if (!preview.hidden) pathButton.focus({preventScroll: true});
      },
    });
  }

  // ---- Events.
  document.addEventListener("pointerover", event => {
    const link = event.target.closest && event.target.closest("a.k-term");
    if (link && event.pointerType === "mouse") {
      clearTimeout(hideTimer);
      clearTimeout(showTimer);
      if (!isOpenOn(link)) showTimer = setTimeout(() => show(link), 250);
    } else if (preview.contains(event.target)) {
      clearTimeout(hideTimer);
    }
  });
  document.addEventListener("pointerout", event => {
    if (event.pointerType !== "mouse") return;
    const leaving = event.target.closest && (event.target.closest("a.k-term") || event.target.closest(".k-note"));
    const entering = event.relatedTarget && event.relatedTarget.closest &&
      (event.relatedTarget.closest(".k-note") || event.relatedTarget.closest("a.k-term"));
    if (!leaving || entering === anchor || entering === preview) return;
    clearTimeout(showTimer);
    // Keep a note open while it has the focus, so an edit is never lost to a stray mouse move.
    if (!preview.contains(document.activeElement)) hideTimer = setTimeout(hide, 300);
  });
  document.addEventListener("click", event => {
    const link = event.target.closest("a.k-term");
    if (!link) return;
    // The first tap shows the note; a click on an open note that exists follows the link into Obsidian.
    if (!isOpenOn(link) || !link.kulmineTerm.exists) {
      event.preventDefault();
      show(link);
    }
  });
  // Closing on pointerdown sees the target before the editor redraws it: a click on a formula swaps it for its source.
  document.addEventListener("pointerdown", event => {
    if (!preview.hidden && !preview.contains(event.target) && !event.target.closest("a.k-term")) hide();
  });
  document.addEventListener("focusin", event => {
    if (event.target.matches && event.target.matches("a.k-term") && !isOpenOn(event.target)) show(event.target);
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && !preview.hidden) {
      hide();
      if (anchor) anchor.focus({preventScroll: true});
    } else if (event.key === "ArrowDown" && document.activeElement === anchor && !preview.hidden && editor) {
      event.preventDefault();
      editor.focus();
    }
  });
  saveButton.addEventListener("click", () => save());
  // A click from the keyboard has no pointer behind it (`detail` 0): the tree then shows at once, unanimated.
  pathButton.addEventListener("click", event => picker ? picker.close() : openPicker(event.detail > 0));
  addEventListener("resize", () => { if (!preview.hidden) place(); });

  // ---- Ask the vault which terms already have a note.
  fetch("/api/vault/terms", {
    method: "POST", headers: {"Content-Type": "application/json", "X-Kulmine-App": "1"},
    body: JSON.stringify({terms: terms.map(term => ({name: term.name, aliases: term.aliases || [], folder: term.folder || ""}))}),
  }).then(async response => {
    const answer = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(answer.error || "");
    if (answer.vault === null) throw new Error("no vault connected");
    vault = {name: answer.name || "Vault", folders: answer.folders || []};
    answer.terms.forEach((found, index) => {
      const state = states[index];
      Object.assign(state, {path: found.path, exists: found.exists, url: found.url, breadcrumb: found.breadcrumb});
      if (found.exists) state.draft = state.base = found.content;
      for (const link of state.links) {
        link.dataset.exists = String(found.exists);
        if (found.exists) link.href = found.url;
      }
    });
    vaultStatus = "";
  }).catch(error => {
    vaultStatus = error.message === "no vault connected"
      ? "No Obsidian vault connected: connect one in kulmine's web app to save notes."
      : "Open this page with `kulmine open` to save notes to your Obsidian vault.";
  }).finally(async () => {
    await editorReady;
    if (current && editor) editor.replace(current.draft);
    render();
  });
})();
