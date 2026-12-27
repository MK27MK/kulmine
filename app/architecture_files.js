// The files that instruct the agent in the open project, managed from the map of the Architecture screen: the marks on their rows,
// the pane of the open file, the search, the comments and the user's changes.
import {markCurrent} from "/architecture_drawings.js";
import {hideExplanation, kindMarkup, momentWords} from "/architecture_tip.js";
import {breakable, plainName, rich, shortPath} from "/architecture_rows.js";
import {$, all, momentOrder, page, pane, state, sum, tip} from "/architecture_state.js";
import {escapeHtml, toolHTML} from "/actions.js";
import {countWaiting, isWaitingFile, marksHTML} from "/context_part.js";
import {Changes, watchReview} from "/context_changes.js";
import {startReviewComments} from "/context_comments.js";
import {FilePane} from "/context_file.js";
import {Search, matchGroupHTML, smallHTML} from "/context_search.js";
import {hideTip, read, toast} from "/shared.js";

const CHOICES_KEY = "kulmine.architecture.choices";
const matchesBox = $("#matches");

/** Whether the open file covers the map, as in a narrow window. */
export const isPaneOverMap = () => !pane.hidden && pane.getBoundingClientRect().left <= 0;

/** `map` moves the map: `read()` reads it again, `fit()` draws it in the room beside the open file, `showLayerOf(id)` shows the row
 * of a piece, and `showPiece(id)` its explanation too. `views` and `screenStore` are those of `startReviewComments`. */
export class HarnessFiles {
  constructor({map, views, screenStore}) {
    const savedChoices = (() => { try { return JSON.parse(localStorage.getItem(CHOICES_KEY)) || {}; } catch { return {}; } })();
    Object.assign(this, {map, files: [], fileByPath: new Map(), version: "", openPath: "", mapReading: Promise.resolve(), isOnlyWaiting: savedChoices.isOnlyWaiting ?? false});
    this.filePane = new FilePane(pane, {
      isOnlyWaiting: () => this.isOnlyWaiting, showOnlyWaiting: isOnlyWaiting => this.showOnlyWaiting(isOnlyWaiting), make: change => this.changes.make(change),
      open: path => this.open(path), readFiles: () => this.readFiles(), takeFiles: answer => this.takeFiles(answer),
      commentOn: element => this.comments.writeOn(element), tint: () => this.comments.tint(),
      openLink: (path, partKey) => this.openLink(path, partKey), nextPath: () => this.nextPath(), hasSwitches: true,
      closeButton: toolHTML("close"), aboutHTML: path => this.aboutHTML(path)});
    this.changes = new Changes({undoButton: $("#undo"), redoButton: $("#redo"), openPath: () => this.openPath, open: path => this.open(path),
      refresh: async () => { if (this.openPath) await this.filePane.refresh(); }});
    this.search = new Search({field: $("#search"), side: "harness", list: matchesBox, draw: () => this.drawMatches()});
    this.comments = startReviewComments({side: "harness", screenStore, views, filePane: this.filePane, button: $("#comments"), onSaved: () => this.readAgain(),
      // The words of an explanation leave the screen with it, so its own button comments on the piece.
      isOffered: ({anchor}) => !tip.contains(anchor) && !matchesBox.contains(anchor) && (!pane.contains(anchor) || Boolean(anchor.closest("[data-k-section]"))),
      howToComment: "Select a text of the map or of an open file, or click a file, and press Comment"});
    $("#only-waiting").addEventListener("click", () => this.showOnlyWaiting(true));
    $("#all-files").addEventListener("click", () => this.showOnlyWaiting(false));
    pane.addEventListener("click", ({target}) => {
      if (target.closest("[data-act=close]")) this.open("");
      const tab = target.closest(".file-tabs [data-file]");
      if (tab) this.open(tab.dataset.file);
    });
    matchesBox.addEventListener("click", ({target}) => this.pick(target.closest("button")));
    this.search.field.addEventListener("focus", () => this.drawMatches());
    document.addEventListener("pointerdown", ({target}) => { if (!target.closest(".search")) matchesBox.hidden = true; });
    watchReview({version: () => this.version, onChange: () => this.readAgain()});
  }

  // ---- The state of the files.
  takeFiles({files, version}) {
    this.files = files.filter(file => file.is_harness);
    this.fileByPath = new Map(this.files.map(file => [file.path, file]));
    // A change to the files changes the map: a file added or deleted, or a rule that loads for other paths.
    const isMapOld = this.version ? this.version !== version : this.files.some(({path}) => !state.placeByPath.has(path));
    this.version = version;
    $("#n-waiting").textContent = sum(this.files.map(countWaiting));
    for (const control of [$("#show"), $("#history")]) control.hidden = !this.files.length;
    this.map.fit();
    this.drawAbout();
    if (isMapOld) this.mapReading = this.map.read();
  }

  /** Draws again the place of the open file and the counts on its tabs. */
  drawAbout() {
    const about = $(".about-file", pane);
    if (about && state.placeByPath.has(this.openPath)) about.outerHTML = this.aboutHTML(this.openPath);
  }

  async readFiles() {
    this.takeFiles(await read("/api/review/files"));
    await this.comments.refresh();
  }

  async readAgain() {
    await this.readFiles();
    if (this.openPath && !this.fileByPath.has(this.openPath)) await this.open("");
    else if (this.openPath) await this.filePane.refresh();
  }

  // ---- The marks on the map.
  /** The counts of several files together, null when none of them is the user's to manage. */
  countsOf(paths) {
    const managedFiles = paths.map(path => this.fileByPath.get(path)).filter(Boolean);
    return managedFiles.length ? Object.fromEntries(["new", "changed", "comments"].map(name => [name, sum(managedFiles.map(file => file[name]))])) : null;
  }

  /** Fills the marks beside the names of the pieces and of the layers, before the map is laid out around them. */
  drawMarks() {
    const fill = (box, paths) => {
      const counts = this.countsOf(paths);
      box.innerHTML = counts ? marksHTML(counts, {hasTips: false}) : "";
    };
    for (const row of all(".piece", page)) {
      const {piece} = state.placeById.get(row.dataset.piece);
      if (piece.managed.length) fill($(".to-review", row), piece.managed);
      markCurrent(row, piece.managed.includes(this.openPath));
    }
    for (const {label, parts} of state.layers) fill($("h2 .to-review", label), parts.flatMap(part => part.pieces.flatMap(piece => piece.managed)));
  }

  /** Tells the pieces with something left to review, and the piece of the open file, from the others on every drawing of the map. */
  lightPieces() {
    page.classList.toggle("is-only-waiting", this.isOnlyWaiting && this.files.length > 0);
    $("#only-waiting").setAttribute("aria-pressed", this.isOnlyWaiting);
    $("#all-files").setAttribute("aria-pressed", !this.isOnlyWaiting);
    for (const mark of all("[data-piece]", page)) {
      const {managed} = state.placeById.get(mark.dataset.piece).piece, counts = this.countsOf(managed);
      mark.classList.toggle("is-waiting", Boolean(counts) && isWaitingFile(counts));
      mark.classList.toggle("is-open-file", managed.includes(this.openPath));
    }
  }

  showOnlyWaiting(isOnlyWaiting) {
    if (this.isOnlyWaiting === isOnlyWaiting) return;
    this.isOnlyWaiting = isOnlyWaiting;
    localStorage.setItem(CHOICES_KEY, JSON.stringify({isOnlyWaiting}));
    this.lightPieces();
    if (this.openPath) this.filePane.draw();
  }

  // ---- The open file. The address holds it, before the view of the map.
  /** Opens a file beside the map, at the section `key` when it is given. The empty path closes the open one. `historyMethod` writes
   * the address in the browser's history, and is empty when the address is there already. */
  async open(path, {key = "", historyMethod = "pushState"} = {}) {
    await this.mapReading;
    if (path && !state.placeByPath.has(path)) return toast(`${path} is not among the project's files that instruct the agent`);
    hideExplanation();
    hideTip();
    matchesBox.hidden = true;
    const pathBefore = this.openPath;
    if (pathBefore && pathBefore !== path) this.filePane.close();
    if (historyMethod && path !== pathBefore) history[historyMethod](null,"", `${path ? `?file=${encodeURIComponent(path)}` : location.pathname}${location.hash}`);
    this.openPath = path;
    pane.hidden = !path;
    document.body.classList.toggle("has-file", Boolean(path));
    if (Boolean(path) !== Boolean(pathBefore)) this.map.fit();
    else {
      this.drawMarks();
      this.lightPieces();
    }
    if (!path) return this.leavePane(pathBefore);
    if (path !== pathBefore) pane.scrollTop = 0;
    await this.filePane.open(path, key);
    if (path === pathBefore) return;
    pane.focus({preventScroll: true});
    if (!isPaneOverMap()) all(".piece[aria-current]", page).find(row => row.checkVisibility())?.scrollIntoView({block: "nearest"});
  }

  /** Follows a link of the open file to the file at `path`, on the screen of that file. */
  openLink(path, partKey) {
    if (this.fileByPath.has(path)) this.openWithLayer(path, partKey);
    else if (path.endsWith(".md")) location.href = `/context#${encodeURIComponent(path)}`;
    else toast(`${path} is outside the files to review.`);
  }

  /** The path of the first file to review after the open file, "" when every other file is approved. */
  nextPath() {
    const waitingPaths = this.files.filter(file => file.path === this.openPath || countWaiting(file)).map(({path}) => path);
    const openIndex = waitingPaths.indexOf(this.openPath);
    return [...waitingPaths.slice(openIndex + 1), ...waitingPaths.slice(0, openIndex)][0] || "";
  }

  /** Opens a file from outside the map, as a match or a comment: its layer shows too. */
  openWithLayer(path, key) {
    const place = state.placeByPath.get(path), hashBefore = location.hash;
    if (place) this.map.showLayerOf(place.piece.id);
    // The layer and the file are one step of the browser's history.
    return this.open(path, {key, historyMethod: location.hash === hashBefore ? "pushState" : "replaceState"});
  }

  /** Empties the pane and gives the focus back to the row of the closed file. */
  leavePane(closedPath) {
    pane.innerHTML = "";
    const closedPiece = state.placeByPath.get(closedPath)?.piece;
    if (closedPiece) all(".piece", page).find(row => row.dataset.piece === closedPiece.id && row.checkVisibility({visibilityProperty: true}))?.focus({preventScroll: true});
  }

  /** The place of a file on the map: its kind, its words, the moments when it acts and the files that work with it. */
  aboutHTML(path) {
    const {piece, part, layer: order} = state.placeByPath.get(path), layer = state.layers[order];
    const place = layer ? ` in <a class="quiet" href="#${layer.slug}">${escapeHtml(`${layer.name}, ${part.name}`)}</a>` : "";
    const momentLinks = momentWords(piece).map((words, position) => `<a class="quiet" href="#flow/${state.moments[momentOrder(piece.moments[position].moment)].slug}">${words}</a>`);
    const wayToLoad = piece.isOwn && piece.moments[0]?.says !== piece.says ? piece.moments[0]?.says : "";
    const tabs = piece.managed.map(managedPath => `<button type="button" class="btn" data-file="${escapeHtml(managedPath)}" aria-current="${managedPath === path}">` +
      `${breakable(shortPath({file: managedPath}))}${marksHTML(this.fileByPath.get(managedPath) || {new: 0, changed: 0, comments: 0})}</button>`);
    const otherFiles = piece.files.filter(file => !piece.managed.includes(file)).map(file => `<code>${breakable(shortPath({file}))}</code>`);
    return `<section class="about-file">${kindMarkup(piece, place)}<p class="what-it-says">${rich(piece.says)}${wayToLoad ? ` ${rich(wayToLoad)}` : ""}</p>` +
      `${momentLinks.length ? `<p>When: ${momentLinks.join(", ")}</p>` : ""}${otherFiles.length && !piece.isOwn ? `<p>With: ${otherFiles.join(", ")}</p>` : ""}` +
      `${tabs.length > 1 ? `<nav class="file-tabs" aria-label="Files of ${escapeHtml(plainName(piece))}">${tabs.join("")}</nav>` : ""}</section>`;
  }

  // ---- The search, among the files and among the other pieces of the map.
  drawMatches() {
    const {search} = this;
    matchesBox.hidden = !search.query.trim();
    if (matchesBox.hidden) return;
    const otherPieces = [...state.placeById.values()].filter(({piece}) => !piece.managed.length && search.isIn(`${plainName(piece)} ${piece.file} ${piece.says}`));
    const pieceRows = otherPieces.map(({piece, layer}) => `<li><div class="line"><button type="button" class="file" data-found="${escapeHtml(piece.id)}">` +
      `<span class="dot" data-kind="${piece.has_model ? "model" : piece.kind}"></span><span class="name">${escapeHtml(plainName(piece))}${smallHTML(state.layers[layer]?.name ?? state.base.name)}</span></button></div></li>`);
    matchesBox.innerHTML = search.matchesHTML(this.files, matchGroupHTML("Rest of the map", pieceRows));
  }

  /** Closes the matches and gives the focus back to the search. Returns whether they were open. */
  leaveMatches() {
    if (matchesBox.hidden) return false;
    matchesBox.hidden = true;
    this.search.field.focus();
    return true;
  }

  pick(control) {
    if (!control) return;
    matchesBox.hidden = true;
    const {found, file, key} = control.dataset;
    if (found) return this.map.showPiece(found);
    this.openWithLayer(file, key);
  }
}
