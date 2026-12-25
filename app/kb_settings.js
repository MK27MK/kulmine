// The settings of the knowledge base (KB) screen: the folder it reads, the backup of the user's notes to git, the private
// folders, the LaTeX snippets of the editor. Without a connected KB, the screen asks for its folder first.
import {escapeHtml, post, toast} from "/shared.js";
import {isUnder} from "/kb_tree.js";
import {BACK, ICON} from "/tree.js";

const MINUTES = [0, 5, 10, 30, 60];
const ORIGIN = {
  kulmine: "These are the snippets of your KB, in <code>.kulmine/latex-snippets.js</code>.",
  obsidian: "These come from Obsidian's Latex Suite plugin. Your first change here saves them in your KB, in <code>.kulmine/latex-snippets.js</code>.",
  default: "These are kulmine's own. Your first change here saves them in your KB, in <code>.kulmine/latex-snippets.js</code>.",
};

/** Runs a request of the user's, and shows why it failed. */
async function request(path, body) {
  try { return await post(path, body); }
  catch (error) { toast(error.message); return null; }
}

/** Asks for the folder of the KB. `onConnected` runs once kulmine reads it, or when the user keeps the KB they have. */
export function drawConnection(element, {obsidian_folders: knownFolders, connected_name: connectedName = ""}, onConnected) {
  const knownFolderRows = knownFolders.map(path => `<li><div class="line"><button type="button" class="file" data-connect="${escapeHtml(path)}">${ICON.folder}` +
    `<span class="name">${escapeHtml(path.split("/").pop())}<small>${escapeHtml(path)}</small></span></button></div></li>`).join("");
  element.innerHTML = `<div class="paper settings"><section><h2>My KB</h2><p>Pick your knowledge base (KB), a folder of markdown notes on this computer. kulmine shows it here as My KB, ` +
    `next to AI KB, the version the agent keeps for itself.</p>${knownFolderRows ? `<ul class="tree">${knownFolderRows}</ul>` : ""}` +
    `<form class="row-form"><input type="text" name="path" placeholder="/Users/you/Documents/Notes" aria-label="Path of the folder" required autocomplete="off">` +
    `<button type="submit" class="btn primary">Connect</button></form>` +
    `${connectedName ? `<button type="button" class="btn" data-keep-kb>Keep ${escapeHtml(connectedName)}</button>` : ""}</section></div>`;
  const connect = async path => { if (await request("/api/kb/connect", {path})) await onConnected(); };
  element.querySelector("[data-keep-kb]")?.addEventListener("click", onConnected);
  element.querySelector("form").addEventListener("submit", event => {
    event.preventDefault();
    connect(event.target.path.value.trim());
  });
  for (const button of element.querySelectorAll("[data-connect]")) button.addEventListener("click", () => connect(button.dataset.connect));
}

const backupStatus = ({at, error}) => error ? `The last one stopped: ${error}`
  : at ? `Last one ${new Date(at * 1000).toLocaleString(undefined, {dateStyle: "medium", timeStyle: "short"})}` : "No backup from kulmine yet";

function backupHTML({is_repository: isRepository, backup}) {
  if (!isRepository) {
    return `<section><h2>Backup</h2><p>Your KB is not a git repository yet. Run <code>git init</code> in its folder: git then keeps every version of your notes, and ` +
      `the agent can keep a version of its own.</p></section>`;
  }
  const minutes = [...new Set([...MINUTES, backup.minutes])].sort((first, second) => first - second);
  const options = minutes.map(choice => `<option value="${choice}"${choice === backup.minutes ? " selected" : ""}>${choice ? `Every ${choice} minutes` : "Off"}</option>`).join("");
  const reach = backup.has_remote ? "takes the ones you changed on another computer and pushes yours to GitHub"
    : "on this computer alone until you connect its folder to a GitHub repository with <code>git remote add origin</code>";
  return `<section><h2>Backup</h2><p>While kulmine is open it commits your notes, ${reach}.</p>` +
    `<div class="row-form"><select aria-label="How often" data-backup-minutes>${options}</select><button type="button" class="btn" data-backup-now>Back up now</button>` +
    `<span class="lead" data-backup-status>${escapeHtml(backupStatus(backup))}</span></div></section>`;
}

function privateHTML({private: folders, folders: {mine}}) {
  const chips = folders.map(folder => `<li class="folder-chip">${ICON.lock}<span>${escapeHtml(folder)}</span>` +
    `<button type="button" class="ibtn" data-open-folder="${escapeHtml(folder)}" data-tip="Let the agent read it" aria-label="Let the agent read ${escapeHtml(folder)}">` +
    `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button></li>`).join("");
  const foldersToMakePrivate = mine.filter(folder => !folders.some(skipped => isUnder(folder, skipped)));
  return `<section><h2>Private folders</h2><p>You read and edit these folders here. Sessions and searches of the agent skip them.</p>` +
    `${chips ? `<ul class="folder-chips">${chips}</ul>` : ""}<form class="row-form" data-private><select aria-label="Folder to make private">` +
    `${foldersToMakePrivate.map(folder => `<option>${escapeHtml(folder)}</option>`).join("")}</select><button type="submit" class="btn">Make private</button></form></section>`;
}

const snippetsHTML = ({source, origin}) => `<section><h2>LaTeX snippets</h2><p>${ORIGIN[origin]}</p>` +
  `<textarea class="code snippets" spellcheck="false" aria-label="LaTeX snippets">${escapeHtml(source)}</textarea>` +
  `<div class="row-form"><button type="button" class="btn primary" data-save-snippets disabled>Save snippets</button></div></section>`;

/** Draws the settings of the connected KB. `actions` are the ones of the screen: `read(path)`, `refresh(options)`,
 * `reloadSnippets()` and `reconnect(kbState)`. */
export async function drawSettings(element, kbState, actions) {
  const snippets = await actions.read("/api/kb/snippets");
  element.innerHTML = `<div class="panehead">${BACK}<span class="what">KB settings</span></div><div class="paper settings">` +
    `<section><h2>${escapeHtml(kbState.name)}</h2><p class="path">${escapeHtml(kbState.path)}</p>` +
    `<div class="row-form"><button type="button" class="btn" data-change-kb>Change KB</button></div></section>` +
    `${backupHTML(kbState)}${privateHTML(kbState)}${snippetsHTML(snippets)}</div>`;
  const findInSettings = selector => element.querySelector(selector);

  findInSettings("[data-change-kb]").addEventListener("click", async () => actions.reconnect({...await actions.read("/api/kb/known"), connected_name: kbState.name}));
  findInSettings("[data-backup-minutes]")?.addEventListener("change", async event => {
    if (await request("/api/kb/backup", {minutes: Number(event.target.value)})) await actions.refresh();
  });
  findInSettings("[data-backup-now]")?.addEventListener("click", async event => {
    event.target.disabled = true;
    const backup = await request("/api/kb/backup", {});
    event.target.disabled = false;
    if (backup) findInSettings("[data-backup-status]").textContent = backupStatus(backup);
    await actions.refresh();
  });

  const makePrivate = async folders => {
    if (!await request("/api/kb/excluded", {folders})) return;
    await actions.refresh({isRedrawn: true});
    const {scrollTop} = element;
    await drawSettings(element, await actions.read("/api/kb/state"), actions);
    element.scrollTop = scrollTop;
  };
  findInSettings("[data-private]").addEventListener("submit", event => {
    event.preventDefault();
    const folder = event.target.querySelector("select").value;
    // A folder made private covers the ones inside it.
    if (folder) makePrivate([...kbState.private.filter(skipped => !isUnder(skipped, folder)), folder]);
  });
  for (const button of element.querySelectorAll("[data-open-folder]")) {
    button.addEventListener("click", () => makePrivate(kbState.private.filter(folder => folder !== button.dataset.openFolder)));
  }

  const area = findInSettings(".snippets"), save = findInSettings("[data-save-snippets]");
  area.addEventListener("input", () => { save.disabled = area.value === snippets.source; });
  save.addEventListener("click", async () => {
    if (!await request("/api/kb/snippets", {source: area.value})) return;
    snippets.source = area.value;
    save.disabled = true;
    if (await actions.reloadSnippets()) toast("kulmine saved your snippets.");
  });
}
