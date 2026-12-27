// The settings of the knowledge base (KB) screen: the folder it reads, the ids that match a note across moves, the backup of the user's notes to
// git, the private folders, the LaTeX snippets of the editor. Without a connected KB, the screen asks for its folder first.
import {escapeHtml, iconHTML} from "/actions.js";
import {paneHeadHTML} from "/kb_note.js";
import {NAME, isUnder, keepFocus} from "/kb_tree.js";
import {post, toast} from "/shared.js";

const MINUTES = [0, 5, 10, 30, 60];
const SNIPPETS_FILE = "<code>.kulmine/latex-snippets.js</code>";
const SAVED_BY_CHANGE = `Your first change saves a copy in ${NAME.mine}, in ${SNIPPETS_FILE}.`;
const ORIGIN = {
  kulmine: `Snippets from ${NAME.mine}, in ${SNIPPETS_FILE}.`,
  obsidian: `Snippets from Obsidian's Latex Suite. ${SAVED_BY_CHANGE}`,
  default: `kulmine's default snippets. ${SAVED_BY_CHANGE}`,
};

/** Runs a request of the user's, and shows why it failed. */
async function request(path, body) {
  try { return await post(path, body); }
  catch (error) { toast(error.message); return null; }
}

/** Asks for the folder of the KB. `onConnected` runs once kulmine reads it, or when the user keeps the KB they have. */
export function drawConnection(element, {obsidian_folders: knownFolders, connected_name: connectedName = ""}, onConnected) {
  const knownFolderRows = knownFolders.map(path => `<li><div class="line"><button type="button" class="file" data-connect="${escapeHtml(path)}">${iconHTML("folder")}` +
    `<span class="name">${escapeHtml(path.split("/").pop())}<small>${escapeHtml(path)}</small></span></button></div></li>`).join("");
  element.innerHTML = `<div class="paper settings"><section><h1>${NAME.mine}</h1><p>Choose the folder of markdown notes to use as ${NAME.mine}, your knowledge base. ` +
    `The agent keeps its own version beside it, ${NAME.ai}.</p>${knownFolderRows ? `<ul class="tree">${knownFolderRows}</ul>` : ""}` +
    `<form class="row-form"><input type="text" name="path" placeholder="/Users/you/Documents/Notes" aria-label="Folder path" required autocomplete="off" spellcheck="false">` +
    `<button type="submit" class="btn primary">Connect</button></form>` +
    `${connectedName ? `<button type="button" class="btn" data-keep-kb>Keep ${escapeHtml(connectedName)}</button>` : ""}</section></div>`;
  const connect = async path => { if (await request("/api/kb/connect", {path})) await onConnected(); };
  element.querySelector("[data-keep-kb]")?.addEventListener("click", onConnected);
  element.querySelector("form").addEventListener("submit", event => {
    event.preventDefault();
    connect(event.target.path.value.trim());
  });
  for (const button of element.querySelectorAll("[data-connect]")) button.addEventListener("click", () => connect(button.dataset.connect));
  element.querySelector("[data-connect], input").focus();
}

const backupStatus = ({at, error}) => error ? `Backup failed. ${error}`
  : at ? `Last backup: ${new Date(at * 1000).toLocaleString(undefined, {dateStyle: "medium", timeStyle: "short"})}` : "No backups yet";

const intervalName = minutes => !minutes ? "Off" : minutes === 60 ? "Every hour" : `Every ${minutes} minutes`;

function backupHTML({is_repository: isRepository, backup}) {
  if (!isRepository) {
    return `<section><h3>Backup</h3><p>Backups need a git repository. Run <code>git init</code> in the KB's folder. The agent can then keep ${NAME.ai} too.</p></section>`;
  }
  const minutes = [...new Set([...MINUTES, backup.minutes])].sort((first, second) => first - second);
  const options = minutes.map(choice => `<option value="${choice}"${choice === backup.minutes ? " selected" : ""}>${intervalName(choice)}</option>`).join("");
  const explanation = backup.has_remote ? "While the app is open, kulmine commits your notes at this interval and syncs them with GitHub."
    : "While the app is open, kulmine commits your notes at this interval. To sync them with GitHub, run <code>git remote add origin URL</code> in the folder.";
  return `<section><h3>Backup</h3><p>${explanation}</p><div class="row-form"><select aria-label="Backup interval" data-backup-minutes>${options}</select>` +
    `<button type="button" class="btn" data-backup-now>Back up now</button></div><p class="lead" data-backup-status role="status">${escapeHtml(backupStatus(backup))}</p></section>`;
}

const idsHTML = ({has_agent: hasAgent, has_ids: hasIds}) => !hasAgent || hasIds ? "" : `<section><h3>Note ids</h3>` +
  `<p>Your notes have no ids yet. An id lets kulmine match the two versions of a note after a move or a rename. It adds one line to each note's properties, in one commit you can revert.</p>` +
  `<button type="button" class="btn" data-act="add-ids">Add ids</button></section>`;

function privateHTML({private: privateFolders, folders: {mine}}) {
  const folderRows = privateFolders.map(folder => `<li>${iconHTML("lock")}<span class="name">${escapeHtml(folder)}</span>` +
    `<button type="button" class="btn" data-open-folder="${escapeHtml(folder)}" aria-label="Let the agent read ${escapeHtml(folder)}">Let the agent read it</button></li>`).join("");
  const otherFolders = mine.filter(folder => !privateFolders.some(privateFolder => isUnder(folder, privateFolder)));
  const form = `<form class="row-form" data-private><select aria-label="Folder to make private">${otherFolders.map(folder => `<option>${escapeHtml(folder)}</option>`).join("")}</select>` +
    `<button type="submit" class="btn">Make private</button></form>`;
  return `<section><h3>Private folders</h3><p>kulmine leaves these folders out of the agent's searches and ${NAME.ai}. You still see and edit them here.</p>` +
    `${folderRows ? `<ul class="private-folders">${folderRows}</ul>` : ""}${otherFolders.length ? form : ""}</section>`;
}

const snippetsHTML = ({source, origin}) => `<section><h3>LaTeX snippets</h3><p>${ORIGIN[origin]}</p>` +
  `<textarea class="code snippets" spellcheck="false" aria-label="LaTeX snippets">${escapeHtml(source)}</textarea>` +
  `<button type="button" class="btn primary" data-save-snippets disabled>Save</button></section>`;

/** Draws the settings of the connected KB. `actions` are the ones of the screen: `read(path)`, `refresh(options)`,
 * `reloadSnippets()` and `reconnect(kbState)`. */
export async function drawSettings(element, kbState, actions) {
  const {scrollTop} = element, typedSnippets = element.querySelector(".snippets")?.value;
  let snippets;
  try { snippets = await actions.read("/api/kb/snippets"); }
  catch (error) { toast(error.message); snippets = null; }
  keepFocus(element, () => {
    element.innerHTML = paneHeadHTML({title: "KB settings"}) + `<div class="paper settings">` +
      `<section><h3>${escapeHtml(kbState.name)}</h3><p class="lead">${escapeHtml(kbState.path)}</p>` +
      `<button type="button" class="btn" data-change-kb>Change KB</button></section>` +
      `${idsHTML(kbState)}${backupHTML(kbState)}${privateHTML(kbState)}${snippets ? snippetsHTML(snippets) : ""}</div>`;
  });
  element.scrollTop = scrollTop;
  const findInSettings = selector => element.querySelector(selector);

  findInSettings("[data-change-kb]").addEventListener("click", async () => actions.reconnect({...await actions.read("/api/kb/known"), connected_name: kbState.name}));
  findInSettings("[data-backup-minutes]")?.addEventListener("change", async event => {
    if (await request("/api/kb/backup", {minutes: Number(event.target.value)})) await actions.refresh();
  });
  findInSettings("[data-backup-now]")?.addEventListener("click", async event => {
    const button = event.target, status = findInSettings("[data-backup-status]");
    button.disabled = true;
    status.textContent = "Backing up…";
    const backup = await request("/api/kb/backup", {});
    button.disabled = false;
    button.focus();
    status.textContent = backupStatus(backup || kbState.backup);
    await actions.refresh();
  });

  const setPrivateFolders = async folders => {
    if (!await request("/api/kb/excluded", {folders})) return;
    await actions.refresh({isRedrawn: true});
    await drawSettings(element, await actions.read("/api/kb/state"), actions);
  };
  findInSettings("[data-private]")?.addEventListener("submit", event => {
    event.preventDefault();
    const folder = event.target.querySelector("select").value;
    // A folder made private covers the ones inside it.
    if (folder) setPrivateFolders([...kbState.private.filter(privateFolder => !isUnder(privateFolder, folder)), folder]);
  });
  for (const button of element.querySelectorAll("[data-open-folder]")) {
    button.addEventListener("click", () => setPrivateFolders(kbState.private.filter(folder => folder !== button.dataset.openFolder)));
  }
  if (snippets) bindSnippets(findInSettings, snippets, typedSnippets, actions);
}

/** Saves the snippets with their button. `typedSnippets` are the ones the user had typed before this drawing. */
function bindSnippets(findInSettings, {source}, typedSnippets, actions) {
  const area = findInSettings(".snippets"), save = findInSettings("[data-save-snippets]");
  let savedSource = source;
  if (typedSnippets !== undefined) area.value = typedSnippets;
  const showWhetherSaved = () => { save.disabled = area.value === savedSource; };
  area.addEventListener("input", showWhetherSaved);
  showWhetherSaved();
  save.addEventListener("click", async () => {
    if (!await request("/api/kb/snippets", {source: area.value})) return;
    savedSource = area.value;
    showWhetherSaved();
    area.focus();
    if (await actions.reloadSnippets()) toast("Saved the snippets");
  });
}
