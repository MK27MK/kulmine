// The settings of the knowledge base (KB) screen: the folder it reads, the ids that match a note across moves, the backup of the user's notes to
// git, the private folders, the LaTeX snippets of the editor. Without a connected KB, the screen asks for its folder first.
import {escapeHtml, iconHTML} from "/actions.js";
import {fieldHTML, formHTML, onSubmit, picksHTML, quietHTML, submitHTML} from "/forms.js";
import {paneHeadHTML} from "/kb_note.js";
import {NAME, isUnder} from "/kb_tree.js";
import {closeOnEscape, post, read, toast} from "/shared.js";
import {LOADING, keepFocus, plural} from "/tree.js";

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

const OTHER_FOLDER = "other", NEW_FOLDER = "new";
const TYPING_PAUSE_MS = 300;

/** The form that asks for the folder of the KB, with the connected one first. Its private folders come before the connection, so no
 * session reads them. */
function connectionHTML({folders, new_folder: newFolder, has_folder_window: hasFolderWindow}, connectedName) {
  const pathField = `<div class="fields" data-other hidden><div class="beside"><input type="text" name="path" placeholder="/Users/you/Documents/Notes" aria-label="Folder path" ` +
    `autocomplete="off" autocapitalize="off" spellcheck="false">${hasFolderWindow ? '<button type="button" class="btn" data-act="pick">Browse…</button>' : ""}</div></div>`;
  return formHTML({title: "Choose your notes folder",
    text: `With each message the agent gets your notes on its subject. Your files stay as they are: once you turn the backup on, the agent writes in its own version, ${NAME.ai}.`,
    body: picksHTML({name: "folder", label: "Folder", options: [
      ...folders.map(({path, name, n_of_notes}, place) => ({value: path, name, isChecked: !place,
        details: `${connectedName && !place ? "Connected now. " : ""}${path}, ${plural(n_of_notes, "note")}`})),
      {value: OTHER_FOLDER, name: folders.length ? "Another folder" : "Folder of markdown notes", isChecked: !folders.length, extraHTML: pathField},
      {value: NEW_FOLDER, name: "I have no notes yet", details: `Create the empty folder ${newFolder}`}]}) + "<div data-private-folders></div>",
    buttons: submitHTML("Connect the notes") + (connectedName ? quietHTML("Cancel", "cancel") : "")});
}

const privatePicksHTML = ({folders}) => folders.length ? picksHTML({name: "private", title: "Private folders", isMultiple: true,
  note: "No session reads the folders you mark.", options: folders.map(({path, n_of_notes, is_private: isPrivate}) =>
    ({value: path, name: path, details: plural(n_of_notes, "note"), isChecked: isPrivate}))}) : "";

/** Asks for the folder of the KB. `onLeave(isConnected)` runs once kulmine reads it, or when the user keeps the KB they have. */
export async function drawConnection(element, {connected_name: connectedName = ""}, onLeave) {
  element.innerHTML = LOADING;
  const proposals = await read("/api/kb/known");
  const backLink = connectedName ? "" : `<a class="btn quiet back" href="/architecture#setup">${iconHTML("back")}Setup</a>`;
  element.innerHTML = `<div class="paper"><div>${backLink}${connectionHTML(proposals, connectedName)}</div></div>`;
  const form = element.querySelector("form"), otherFolder = form.querySelector("[data-other]"), privateFolders = form.querySelector("[data-private-folders]");
  const forgetEscape = connectedName ? closeOnEscape(() => leave(false)) : () => {};
  const leave = isConnected => { forgetEscape(); return onLeave(isConnected); };
  const picked = () => new FormData(form).get("folder");
  // The folder on show with its private folders, and its path as the user typed or picked it.
  let shownFolder = {folders: []}, shownPath = "";

  function show(folder, path) {
    [shownFolder, shownPath] = [folder, path];
    privateFolders.innerHTML = privatePicksHTML(folder);
  }

  async function lookAtTypedPath() {
    const path = form.path.value;
    const folder = await post("/api/kb/look", {path});
    if (picked() === OTHER_FOLDER && form.path.value === path) show(folder, path);
  }

  function showPicked() {
    const folder = proposals.folders.find(({path}) => path === picked());
    otherFolder.hidden = picked() !== OTHER_FOLDER;
    show(folder ?? {folders: []}, folder?.path ?? "");
    // A path typed halfway stays silent: the submit reports a wrong one.
    if (!otherFolder.hidden && form.path.value) lookAtTypedPath().catch(() => {});
  }

  let typingPause;
  form.path.addEventListener("input", () => {
    clearTimeout(typingPause);
    typingPause = setTimeout(showPicked, TYPING_PAUSE_MS);
  });
  for (const radio of form.elements.folder) radio.addEventListener("change", () => { showPicked(); if (!otherFolder.hidden) form.path.focus(); });
  form.querySelector("[data-act=pick]")?.addEventListener("click", async () => {
    const pickedFolder = await request("/api/kb/pick-folder", {});
    if (!pickedFolder?.path) return;
    form.path.value = pickedFolder.path;
    showPicked();
  });
  form.querySelector("[data-act=cancel]")?.addEventListener("click", () => leave(false));
  onSubmit(form, async formData => {
    const isOther = picked() === OTHER_FOLDER, isNew = picked() === NEW_FOLDER;
    if (isOther && (!shownPath || shownPath !== form.path.value)) {
      clearTimeout(typingPause);
      await lookAtTypedPath();
      // The user reads the private folders before they connect the notes.
      if (shownFolder.folders.length) {
        privateFolders.querySelector("input").focus();
        throw new Error("Mark the folders no session may read, then connect the notes.");
      }
    }
    const path = isNew ? proposals.new_folder : isOther ? form.path.value : picked();
    const {name} = await post("/api/kb/connect", {path, private: formData.getAll("private"), is_new: isNew});
    await leave(true);
    toast(`Connected ${name}`);
  });
  showPicked();
  (otherFolder.hidden ? form.querySelector("h1") : form.path).focus();
}

const backupStatus = ({at, error}) => error ? `Backup failed. ${error}`
  : at ? `Last backup: ${new Date(at * 1000).toLocaleString(undefined, {dateStyle: "medium", timeStyle: "short"})}` : "No backups yet";

const intervalName = minutes => !minutes ? "Off" : minutes === 60 ? "Every hour" : `Every ${minutes} minutes`;

/** The form for the repository on GitHub, once the notes are under git. */
const remoteHTML = name => `<form class="setup-form" data-remote><p>Keep a copy of all your notes, the private folders included, in a private repository on GitHub: they outlive this computer.</p>` +
  `<div class="buttons"><a class="btn" href="https://github.com/new?${new URLSearchParams({name: name.replaceAll(/\s+/g, "-").toLowerCase(), visibility: "private"})}" target="_blank" rel="noopener">Create the repository</a></div>` +
  `<div class="fields">${fieldHTML({name: "address", label: "Address of the repository", placeholder: "https://github.com/you/notes.git"})}</div><p role="alert"></p>` +
  `<div class="buttons"><button type="submit" class="btn">Connect GitHub</button></div></form>`;

// The user's records (`records.py`) are on a branch of their own in the same repository.
const recordsStatus = ({records_error: error, has_remote: hasRemote}) => error ? `Sync of your reviews and comments failed. ${error}`
  : `Your approvals, comments and corrections are in the same repository, on the branch "kulmine". They ${hasRemote ? "sync with GitHub at each change" : "stay on this computer until you connect GitHub"}.`;

function backupHTML({name, is_repository: isRepository, backup}) {
  if (!isRepository) {
    return `<section><h3>Backup</h3><p>kulmine puts the folder under git, commits your notes at regular intervals and keeps every version. The agent can then write its own version, ${NAME.ai}, too.</p>` +
      `<button type="button" class="btn" data-start-backup>Turn on the backup</button></section>`;
  }
  const minutes = [...new Set([...MINUTES, backup.minutes])].sort((first, second) => first - second);
  const options = minutes.map(choice => `<option value="${choice}"${choice === backup.minutes ? " selected" : ""}>${intervalName(choice)}</option>`).join("");
  const explanation = backup.has_remote ? "While the app is open, kulmine commits your notes at this interval and syncs them with GitHub."
    : "While the app is open, kulmine commits your notes at this interval.";
  return `<section><h3>Backup</h3><p>${explanation}</p><div class="row-form"><select aria-label="Backup interval" data-backup-minutes>${options}</select>` +
    `<button type="button" class="btn" data-backup-now>Back up now</button></div><p class="lead" data-backup-status role="status">${escapeHtml(backupStatus(backup))}</p>` +
    `<p class="lead">${escapeHtml(recordsStatus(backup))}</p>${backup.has_remote ? "" : remoteHTML(name)}</section>`;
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
 * `redraw()`, `reloadSnippets()`, `reconnect(kbState)` and `togglePrivate(folder)`. */
export async function drawSettings(element, kbState, actions) {
  const {scrollTop} = element, typedSnippets = element.querySelector(".snippets")?.value;
  let snippets;
  try { snippets = await actions.read("/api/kb/snippets"); }
  catch (error) { toast(error.message); snippets = null; }
  keepFocus(element, () => {
    element.innerHTML = paneHeadHTML({title: "KB settings", tools: '<a class="btn quiet" href="/architecture#setup">All parts to set up</a>'}) + `<div class="paper settings">` +
      `<section><h3>${escapeHtml(kbState.name)}</h3><p class="lead">${escapeHtml(kbState.path)}</p>` +
      `<button type="button" class="btn" data-change-kb>Change KB</button></section>` +
      `${idsHTML(kbState)}${backupHTML(kbState)}${privateHTML(kbState)}${snippets ? snippetsHTML(snippets) : ""}</div>`;
  });
  element.scrollTop = scrollTop;
  const findInSettings = selector => element.querySelector(selector);

  findInSettings("[data-change-kb]").addEventListener("click", () => actions.reconnect({connected_name: kbState.name}));
  // A refresh reads the notes and leaves this panel as it is, so a new shape of the backup draws the panel again.
  const redraw = async () => { await actions.refresh(); await actions.redraw(); };
  findInSettings("[data-start-backup]")?.addEventListener("click", async event => {
    const button = event.target;
    button.disabled = true;
    const backup = await request("/api/kb/repository", {});
    button.disabled = false;
    if (!backup) return;
    await redraw();
    toast("Turned on the backup");
  });
  const remoteForm = findInSettings("[data-remote]");
  if (remoteForm) {
    onSubmit(remoteForm, async formData => {
      await post("/api/kb/remote", {address: formData.get("address").trim()});
      await redraw();
      toast("Connected GitHub");
    });
  }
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

  findInSettings("[data-private]")?.addEventListener("submit", event => {
    event.preventDefault();
    const folder = event.target.querySelector("select").value;
    if (folder) actions.togglePrivate(folder);
  });
  for (const button of element.querySelectorAll("[data-open-folder]")) button.addEventListener("click", () => actions.togglePrivate(button.dataset.openFolder));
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
