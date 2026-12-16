// Links every term of a teaching page to its note in the user's Obsidian vault, wherever the term appears.
// The page lists its terms in <script type="application/json" id="kulmine-terms">, each
// {"name", "aliases", "folder", "note"}: `folder` is where a new note goes, `note` the markdown the agent proposes.
// Hovering or tapping a term shows its note, editable; the save button writes it to the vault, a click on the path
// saves it and opens it in Obsidian. A term with no note in the vault only proposes one until it is saved.
(() => {
  const source = document.getElementById("kulmine-terms");
  if (!source) return;
  const terms = JSON.parse(source.textContent).filter(term => term && term.name);
  if (!terms.length) return;

  const style = document.createElement("style");
  style.textContent = `
a.k-term { color: inherit; text-decoration: underline 1.5px var(--accent, #2563eb); text-underline-offset: 3px; }
a.k-term[data-exists="false"] { text-decoration-style: dashed; text-decoration-color: var(--muted, #8a8a8a); }
a.k-term:hover, a.k-term[aria-expanded="true"] { background: color-mix(in srgb, var(--accent, #2563eb) 12%, transparent); border-radius: 3px; }
.k-note { position: absolute; z-index: 50; width: min(380px, calc(100vw - 16px)); box-sizing: border-box; padding: 10px;
  display: grid; gap: 8px; background: var(--surface, #fff); color: var(--ink, var(--fg, #141414));
  border: 1px solid var(--line, #ddd); border-radius: 10px; box-shadow: 0 8px 28px rgb(0 0 0 / .14);
  font: 14px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; opacity: 0; transform: translateY(-4px);
  transition: opacity .14s ease-out, transform .14s ease-out; }
.k-note[hidden] { display: none; }
.k-note.k-open { opacity: 1; transform: none; }
.k-note-head { display: flex; align-items: center; gap: 8px; }
.k-note-path { flex: 1; display: flex; flex-wrap: wrap; align-items: center; gap: 2px 4px; padding: 6px 8px; margin: -2px 0;
  border: 0; border-radius: 6px; background: none; color: var(--muted, #6b6b6b); font: inherit; font-size: 12.5px;
  text-align: left; cursor: pointer; }
.k-note-path:hover { background: color-mix(in srgb, var(--accent, #2563eb) 10%, transparent); }
.k-note-path span:last-child { color: var(--ink, var(--fg, #141414)); font-weight: 600; }
.k-note-path i { font-style: normal; opacity: .6; }
.k-note-badge { padding: 2px 8px; border-radius: 99px; font-size: 12px; color: var(--muted, #6b6b6b);
  border: 1px dashed var(--muted, #8a8a8a); white-space: nowrap; }
.k-note-save { display: grid; place-items: center; width: 40px; height: 40px; margin: -4px 0; border: 0;
  border-radius: 8px; background: none; color: var(--ink, var(--fg, #141414)); cursor: pointer; }
.k-note-save:hover { background: color-mix(in srgb, var(--accent, #2563eb) 10%, transparent); }
.k-note-save:disabled { cursor: default; }
.k-note-save:disabled:not([aria-pressed="true"]) { opacity: .4; }
.k-note-save svg { width: 22px; height: 22px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linejoin: round; }
.k-note-save[aria-pressed="true"] svg { fill: currentColor; }
.k-note textarea { width: 100%; box-sizing: border-box; min-height: 140px; max-height: 50vh; resize: vertical; padding: 8px;
  border: 1px solid var(--line, #ddd); border-radius: 6px; background: var(--bg, transparent); color: inherit;
  font: 13px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
.k-note-status { margin: 0; font-size: 12.5px; color: var(--muted, #6b6b6b); }
.k-note-status:empty { display: none; }
@media (prefers-reduced-motion: reduce) { .k-note { transition: none; } }`;
  document.head.append(style);

  // Every term's state: the vault's answer, the draft in the editor and the links that point to it.
  const states = terms.map(term => ({
    term, path: null, exists: false, url: null, breadcrumb: [term.name], base: null,
    draft: term.note || "", links: [],
  }));
  let vaultStatus = "Loading the vault…";

  // ---- Link every occurrence of every term in the page's text.
  const names = [];
  states.forEach((state, index) => {
    for (const name of [state.term.name, ...(state.term.aliases || [])]) {
      if (name && name.trim()) names.push([name.trim(), index]);
    }
  });
  names.sort((a, b) => b[0].length - a[0].length);
  const indexByName = new Map(names.map(([name, index]) => [name.toLocaleLowerCase(), index]));
  const escaped = names.map(([name]) => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}_])(${escaped.join("|")})(?![\\p{L}\\p{N}_])`, "giu");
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
      fragment.append(text.data.slice(last, match.index));
      const state = states[indexByName.get(match[0].toLocaleLowerCase())];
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
  <button type="button" class="k-note-path" title="Save and open in Obsidian"></button>
  <span class="k-note-badge" hidden>Proposed note</span>
  <button type="button" class="k-note-save" aria-label="Save to vault" title="Save to vault (⌘S)" aria-pressed="false">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3.5h12v17l-6-4.6-6 4.6z"/></svg>
  </button>
</div>
<textarea aria-label="Note" spellcheck="true"></textarea>
<p class="k-note-status" role="status"></p>`;
  document.body.append(preview);
  const pathButton = preview.querySelector(".k-note-path");
  const badge = preview.querySelector(".k-note-badge");
  const saveButton = preview.querySelector(".k-note-save");
  const editor = preview.querySelector("textarea");
  const status = preview.querySelector(".k-note-status");
  let current = null;
  let anchor = null;
  let showTimer = 0;
  let hideTimer = 0;

  const isSaved = state => state.exists && state.draft === state.base;

  function render() {
    if (!current) return;
    preview.setAttribute("aria-label", `Note: ${current.term.name}`);
    pathButton.replaceChildren(...current.breadcrumb.flatMap((part, index) => {
      const span = document.createElement("span");
      span.textContent = part;
      if (index === 0) return [span];
      const separator = document.createElement("i");
      separator.textContent = "›";
      return [separator, span];
    }));
    pathButton.disabled = !current.path;
    badge.hidden = current.exists;
    if (editor.value !== current.draft) editor.value = current.draft;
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
    anchor = link;
    current = link.kulmineTerm;
    render();
    preview.hidden = false;
    place();
    link.setAttribute("aria-expanded", "true");
    requestAnimationFrame(() => preview.classList.add("k-open"));
  }

  function hide() {
    clearTimeout(showTimer);
    if (preview.hidden) return;
    preview.classList.remove("k-open");
    preview.hidden = true;
    if (anchor) anchor.setAttribute("aria-expanded", "false");
  }

  const isOpenOn = link => !preview.hidden && anchor === link;

  async function save() {
    const state = current;
    if (!state || !state.path || isSaved(state)) return state && state.exists;
    state.message = "";
    status.textContent = "Saving…";
    let saved = false;
    try {
      const response = await fetch("/api/vault/note", {
        method: "POST", headers: {"Content-Type": "application/json", "X-Kulmine-App": "1"},
        body: JSON.stringify({path: state.path, content: state.draft, base: state.exists ? state.base : null}),
      });
      const answer = await response.json();
      if (!response.ok) throw new Error(answer.error || `the server answered ${response.status}`);
      Object.assign(state, {exists: true, url: answer.url, path: answer.path, breadcrumb: answer.breadcrumb, base: answer.content});
      for (const link of state.links) {
        link.dataset.exists = "true";
        link.href = state.url;
      }
      state.message = "Saved in the vault.";
      saved = true;
    } catch (error) {
      state.message = `Not saved: ${error.message}`;
    }
    if (current === state) render();
    return saved;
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
    // Keep a note open while its text has the focus, so an edit is never lost to a stray mouse move.
    if (!preview.contains(document.activeElement)) hideTimer = setTimeout(hide, 300);
  });
  document.addEventListener("click", event => {
    const link = event.target.closest("a.k-term");
    if (link) {
      // The first tap shows the note; a click on an open note that exists follows the link into Obsidian.
      if (!isOpenOn(link) || !link.kulmineTerm.exists) {
        event.preventDefault();
        show(link);
      }
      return;
    }
    if (!preview.contains(event.target)) hide();
  });
  document.addEventListener("focusin", event => {
    if (event.target.matches && event.target.matches("a.k-term") && !isOpenOn(event.target)) show(event.target);
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && !preview.hidden) {
      hide();
      if (anchor) anchor.focus({preventScroll: true});
    } else if (event.key === "ArrowDown" && document.activeElement === anchor && !preview.hidden) {
      event.preventDefault();
      editor.focus();
    }
  });
  editor.addEventListener("input", () => {
    current.draft = editor.value;
    current.message = "";
    render();
  });
  editor.addEventListener("keydown", event => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      save();
    }
  });
  saveButton.addEventListener("click", () => save());
  pathButton.addEventListener("click", async () => {
    if (await save() && current.url) location.href = current.url;
  });
  addEventListener("resize", () => { if (!preview.hidden) place(); });

  // ---- Ask the vault which terms already have a note.
  fetch("/api/vault/terms", {
    method: "POST", headers: {"Content-Type": "application/json", "X-Kulmine-App": "1"},
    body: JSON.stringify({terms: terms.map(term => ({name: term.name, aliases: term.aliases || [], folder: term.folder || ""}))}),
  }).then(async response => {
    const answer = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(answer.error || "");
    if (answer.vault === null) throw new Error("no vault connected");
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
  }).finally(render);
})();
