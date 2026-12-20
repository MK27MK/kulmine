// The Obsidian vault's panel of the Context screen: connects the vault, keeps the folders kulmine skips, and lists the
// changes of the agent's own branch of the vault (in the AI copy, its git worktree beside the vault), to copy into the vault or undo. `kulmineVault.mount(element, onChange)` draws it into
// `element` and calls `onChange(vault, aiState)` after every change; the screen that loads this file defines the colour
// variables it uses (--surface, --bg, --fg, --muted, --faint, --line, --soft, --sans, --mono).
{
  const style = document.createElement("style");
  style.textContent = `
.vault-panel { display: flex; flex-direction: column; gap: 16px; }
.vault-panel .head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; }
.vault-panel .head h2 { font: 600 22px/1.2 var(--sans); margin: 0; margin-right: auto; overflow-wrap: anywhere; }
.vault-panel .path { color: var(--muted); font-size: 13px; overflow-wrap: anywhere; flex-basis: 100%; }
.vault-panel p { margin: 0; }
.vault-panel select, .vault-panel input[type=text] { height: 36px; padding: 0 10px; border: 1px solid var(--line); border-radius: 8px;
  background: var(--surface); font: inherit; font-size: 15px; color: inherit; }
.vault-panel form.row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.vault-panel form.row input[type=text] { flex: 1 1 260px; }
.vault-panel form.row select { flex: 0 1 auto; max-width: 100%; }
.vault-panel .btn.link { border-color: transparent; background: transparent; color: var(--muted); }
.vault-panel .btn.link:hover { color: var(--fg); background: var(--soft); }
.vault-panel .card { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 12px 16px 16px;
  display: flex; flex-direction: column; gap: 8px; }
.vault-panel .card header { display: flex; align-items: baseline; gap: 8px 12px; flex-wrap: wrap; }
.vault-panel .card h3 { font: 600 17px/1.3 var(--sans); margin: 0; margin-right: auto; }
.vault-panel .muted { color: var(--muted); font-size: 13px; }
.vault-panel .chips { display: flex; flex-wrap: wrap; gap: 8px; }
.vault-panel .chip { display: inline-flex; align-items: center; gap: 4px; font: 12.5px/1 var(--mono); height: 28px; padding: 0 4px 0 10px;
  border-radius: 999px; background: var(--soft); }
.vault-panel .chip button { position: relative; display: grid; place-items: center; width: 20px; height: 20px; border: 0; border-radius: 50%;
  background: none; padding: 0; color: var(--muted); font-size: 14px; line-height: 1; cursor: pointer; }
.vault-panel .chip button::after { content: ""; position: absolute; width: 32px; height: 32px; }
.vault-panel .chip button:hover { color: var(--fg); background: var(--line); }
.vault-panel .known { display: flex; flex-direction: column; gap: 8px; }
.vault-panel .known button { display: flex; align-items: baseline; gap: 12px; text-align: left; border: 1px solid var(--line); background: var(--surface);
  border-radius: 8px; padding: 8px 12px; min-height: 40px; cursor: pointer; font: inherit; color: inherit; }
.vault-panel .known button:hover { border-color: var(--faint); }
.vault-panel .known b { flex: none; font-weight: 600; }
.vault-panel .known small { color: var(--muted); font-size: 12.5px; overflow-wrap: anywhere; }
.vault-panel h4 { font: 600 12px/1.4 var(--sans); color: var(--muted); text-transform: uppercase; letter-spacing: .04em; margin: 8px 0 0; }
.vault-panel .branch { border-top: 1px solid var(--line); padding-top: 12px; }
.vault-panel .branch-head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.vault-panel .branch-head b { font: 14px/1.3 var(--mono); margin-right: auto; overflow-wrap: anywhere; }
.vault-panel .rows { list-style: none; margin: 8px 0 0; padding: 0; display: flex; flex-direction: column; }
.vault-panel .rows li { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; padding: 6px 0; border-top: 1px dashed var(--line); }
.vault-panel .rows li:first-child { border-top: 0; }
.vault-panel .rows .subject { flex: 1 1 240px; font-size: 14px; }
.vault-panel .rows .btn { height: 32px; padding: 0 10px; }
.vault-panel .changes { flex-basis: 100%; margin: 6px 0 4px; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); padding: 8px 10px; }
.vault-panel .files { list-style: none; margin: 0; padding: 0; max-height: 14em; overflow: auto; font: 12.5px/1.8 var(--mono); }
.vault-panel .files button { border: 0; background: none; padding: 0; text-align: left; color: inherit; font: inherit; overflow-wrap: anywhere; cursor: pointer; }
.vault-panel .files button:hover, .vault-panel .files button[aria-current=true] { text-decoration: underline; }
.vault-panel .files .stat { color: var(--muted); margin-left: 8px; }
.vault-panel .patch { margin: 8px 0 0; padding: 8px 0; max-height: 26em; overflow: auto; font: 12.5px/1.5 var(--mono); white-space: pre-wrap;
  overflow-wrap: anywhere; border-top: 1px solid var(--line); }
.vault-panel .patch .add { display: block; background: color-mix(in srgb, #1a7f37 14%, transparent); }
.vault-panel .patch .del { display: block; background: color-mix(in srgb, #b42318 14%, transparent); }
.vault-panel .patch .hunk { display: block; color: var(--muted); }
.vault-panel .error { color: #b42318; font-size: 13.5px; min-height: 1.5em; }
@media (prefers-color-scheme: dark) { .vault-panel .error { color: #ff8a80; } }`;
  document.head.append(style);

  const esc = text => String(text ?? "").replace(/[&<>"']/g, character => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]);
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const day = iso => new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  async function api(path, body) {
    const response = await fetch(path, body === undefined ? { cache: "no-store" } : {
      method: "POST", headers: { "Content-Type": "application/json", "X-Kulmine-App": "1" }, body: JSON.stringify(body) });
    const answer = await response.json();
    if (!response.ok) throw new Error(answer.error || response.statusText);
    return answer;
  }
  function patchHTML(patch) {
    return patch.split("\n").filter(line => !/^(diff --git|index |--- |\+\+\+ )/.test(line)).map(line =>
      line.startsWith("@@") ? `<span class="hunk">${esc(line)}</span>`
      : line.startsWith("+") ? `<span class="add">${esc(line)}</span>`
      : line.startsWith("-") ? `<span class="del">${esc(line)}</span>` : esc(line) + "\n").join("");
  }

  // A slow request shows on its button: disabled, with a word saying what is running, until the answer comes.
  async function busy(button, runningLabel, request) {
    const label = button.textContent;
    button.disabled = true;
    button.textContent = runningLabel;
    try { await request; } finally {
      if (button.isConnected) { button.disabled = false; button.textContent = label; }
    }
  }

  function mount(root, onChange = () => {}) {
    let vault = { vault: null }, aiState = null, error = "", typedPath = "";

    async function load() {
      aiState = vault.vault ? await api("/api/vault/ai").catch(exception => { error = exception.message; return null; }) : null;
      onChange(vault, aiState);
      draw();
    }
    async function act(path, body) {
      error = "";
      try { vault = await api(path, body); } catch (exception) { error = exception.message; return draw(); }
      await load();
    }
    async function actAI(path, body, question) {
      if (question && !confirm(question)) return;
      error = "";
      try {
        aiState = await api(path, body);
        vault = await api("/api/vault");
        // A merge stopped by the user's own edits comes back as a normal answer with its reason.
        error = aiState.refused || "";
      } catch (exception) { error = exception.message; }
      onChange(vault, aiState);
      draw();
    }

    function connectView() {
      const known = (vault.obsidian_vaults || []).map(path =>
        `<button type="button" data-path="${esc(path)}"><b>${esc(path.split("/").pop())}</b><small>${esc(path)}</small></button>`).join("");
      return `<div class="head"><h2>Obsidian vault</h2></div>
        <p>Connect your Obsidian vault: kulmine reads every note in it, except the folders you exclude.</p>
        ${known ? `<div class="known">${known}</div>` : ""}
        <form class="row" data-form="connect">
          <input type="text" name="path" value="${esc(typedPath)}" placeholder="/Users/you/Documents/Vault" aria-label="Path of the vault folder" required>
          <button class="btn primary" type="submit">Connect</button>
        </form>`;
    }

    function excludedView() {
      const free = vault.folders.filter(folder => !vault.excluded.some(skipped => folder === skipped || folder.startsWith(skipped + "/")));
      return `<section class="card" aria-label="Excluded folders">
        <header><h3>Excluded folders</h3><span class="muted">${plural(vault.n_of_notes, "note")} read</span></header>
        <p class="muted">kulmine never reads these folders: keep here the notes no session should see, like health records or a diary.</p>
        <div class="chips">${vault.excluded.map(folder => `<span class="chip">${esc(folder)}<button type="button" data-act="include" data-folder="${esc(folder)}" aria-label="Include ${esc(folder)} again">×</button></span>`).join("")
          || '<span class="muted">No folder excluded: kulmine reads every note.</span>'}</div>
        ${free.length ? `<form class="row" data-form="exclude"><select aria-label="Folder to exclude">${free.map(folder => `<option>${esc(folder)}</option>`).join("")}</select>
          <button class="btn" type="submit">Exclude folder</button></form>` : ""}
      </section>`;
    }

    function aiView() {
      if (!aiState) return "";
      if (!aiState.repository) return `<section class="card" aria-label="AI changes"><header><h3>AI changes</h3></header>
        <p class="muted">Your vault is not a git repository yet: run git init in it and commit your notes, then the agent can keep its own branch of it.</p></section>`;
      const nOfChanges = aiState.branches.reduce((total, branch) => total + branch.commits.length, 0);
      const branches = aiState.branches.map(branch => `
        <div class="branch" data-branch="${esc(branch.branch)}">
          <div class="branch-head"><b>${esc(branch.branch)}</b>
            <span class="muted">${plural(branch.commits.length, "commit")} · ${plural(branch.n_of_files, "note")}</span>
            <button class="btn" type="button" data-show="">Show changes</button></div>
          <div class="changes" data-changes="" hidden></div>
          <ul class="rows">${branch.commits.map(commit => `
            <li><span class="subject">${esc(commit.subject)}</span>
              <span class="muted">${esc(day(commit.date))} · ${plural(commit.n_of_files, "note")}</span>
              <button class="btn" type="button" data-show="${esc(commit.commit)}">Show</button>
              <button class="btn" type="button" data-merge="${esc(commit.commit)}">Copy to my vault</button>
              <div class="changes" data-changes="${esc(commit.commit)}" hidden></div></li>`).join("")}
          </ul>
        </div>`).join("");
      const merges = aiState.merges.map(merge => `
        <li><span class="subject">${esc(merge.subject)}</span><span class="muted">${esc(day(merge.date))}</span>
          ${merge.reverted ? '<span class="muted">undone</span>' : `<button class="btn" type="button" data-revert="${esc(merge.commit)}">Undo</button>`}</li>`).join("");
      return `<section class="card" aria-label="AI changes">
        <header><h3>AI changes</h3><span class="muted">${nOfChanges ? `${plural(nOfChanges, "change")} not in your vault` : "same notes as your vault"}</span></header>
        <p class="muted">The agent keeps its own branch of your vault, ai, and changes it freely, one commit per change: your vault changes only when you copy a change into it.</p>
        ${branches || '<p class="muted">The agent has not opened its branch yet.</p>'}
        ${merges ? `<h4>Copied into your vault</h4><ul class="rows">${merges}</ul>` : ""}
      </section>`;
    }

    function connectedView() {
      return `<div class="head"><h2>${esc(vault.name)}</h2>
          <button class="btn link" type="button" data-act="change">Change vault</button>
          <span class="path">${esc(vault.vault)}</span></div>
        ${excludedView()}${aiView()}`;
    }

    function draw() {
      root.innerHTML = `<div class="vault-panel">${vault.vault ? connectedView() : connectView()}<p class="error" role="alert">${esc(error)}</p></div>`;
    }

    async function toggleChanges(branchEl, commit) {
      const panel = branchEl.querySelector(`[data-changes="${CSS.escape(commit)}"]`);
      if (!panel.hidden) { panel.hidden = true; return; }
      const query = `branch=${encodeURIComponent(branchEl.dataset.branch)}&commit=${encodeURIComponent(commit)}`;
      try {
        const { files } = await api(`/api/vault/ai/diff?${query}`);
        panel.innerHTML = `<ul class="files">${files.map(file => `<li><button type="button" data-file="${esc(file.path)}" data-query="${esc(query)}">${esc(file.path)}</button>
          <span class="stat">+${file.added} −${file.removed}</span></li>`).join("")}</ul><div class="patch" hidden></div>`;
        panel.hidden = false;
      } catch (exception) { error = exception.message; draw(); }
    }
    async function showPatch(button) {
      const panel = button.closest(".changes");
      panel.querySelectorAll("[aria-current]").forEach(other => other.removeAttribute("aria-current"));
      button.setAttribute("aria-current", "true");
      const { patch } = await api(`/api/vault/ai/diff?${button.dataset.query}&file=${encodeURIComponent(button.dataset.file)}`);
      const view = panel.querySelector(".patch");
      view.innerHTML = patchHTML(patch); view.hidden = false;
    }

    root.onclick = async event => {
      const button = event.target.closest("button");
      if (!button) return;
      if (button.dataset.path) return act("/api/vault/connect", { path: button.dataset.path });
      if (button.dataset.file) return showPatch(button);
      if (button.dataset.act === "change") {
        typedPath = vault.vault;
        vault = { vault: null, obsidian_vaults: (await api("/api/vault/known")).obsidian_vaults };
        return draw();
      }
      if (button.dataset.act === "include")
        return act("/api/vault/excluded", { folders: vault.excluded.filter(folder => folder !== button.dataset.folder) });
      if (button.dataset.revert) return actAI("/api/vault/ai/revert", { commit: button.dataset.revert },
        "Undo this change in your vault? kulmine adds a commit that reverses this change.");
      const branchEl = button.closest("[data-branch]");
      if (!branchEl) return;
      const branch = branchEl.dataset.branch;
      if (button.dataset.show !== undefined) busy(button, "Loading…", toggleChanges(branchEl, button.dataset.show));
      else if (button.dataset.merge)
        busy(button, "Copying…", actAI("/api/vault/ai/merge", { branch, commits: [button.dataset.merge] }));
    };
    root.onsubmit = event => {
      event.preventDefault();
      const form = event.target.closest("form[data-form]");
      if (form.dataset.form === "connect") { typedPath = form.path.value.trim(); return act("/api/vault/connect", { path: typedPath }); }
      act("/api/vault/excluded", { folders: [...vault.excluded, form.querySelector("select").value] });
    };

    root.innerHTML = '<p class="empty">Loading…</p>';
    api("/api/vault").then(answer => { vault = answer; return load(); }).catch(exception => { error = exception.message; draw(); });
  }

  window.kulmineVault = { mount };
}
