// The files that instruct the agent in the open project, managed from the map of the Architecture screen: the marks on their rows,
// the tree that holds them, the pane of the open file, the search, the comments and the user's changes.
import {markCurrent} from "/architecture_drawings.js";
import {hideExplanation, momentWords} from "/architecture_tip.js";
import {KINDS, markHTML, plainName} from "/architecture_rows.js";
import {rowOfRule} from "/architecture_rules.js";
import {$, all, list, momentOrder, page, pane, state, sum, tip} from "/architecture_state.js";
import {escapeHtml, rich, toolHTML} from "/actions.js";
import {countWaiting, isWaitingFile, marksHTML, plainText} from "/context_part.js";
import {Changes, watchReview} from "/changes.js";
import {startReviewComments} from "/context_comments.js";
import {FilePane} from "/context_file.js";
import {Search, matchGroupHTML, smallHTML} from "/context_search.js";
import {fileTreeHTML, redrawList} from "/file_tree.js";
import {hideTip, read, toast} from "/shared.js";

const CHOICES_KEY = "kulmine.architecture.choices";
const side = $("#side");
const isNarrow = () => document.body.classList.contains("narrow");

/** `map` moves the map: `read()` reads it again, `fit()` draws it again around its marks, `showPiece(id)` shows the row of a
 * piece with its explanation, and `showRule(id)` the row of a rule. `hasFailed()` tells that an error stands in its place, and `start()` reads everything again.
 * `views` and `screenStore` are those of `startReviewComments`. */
export class HarnessFiles {
  constructor({map, views, screenStore}) {
    const savedChoices = (() => { try { return JSON.parse(localStorage.getItem(CHOICES_KEY)) || {}; } catch { return {}; } })();
    Object.assign(this, {map, files: [], fileByPath: new Map(), version: "", openPath: "", mapReading: Promise.resolve(), isMapShown: false,
      isOnlyWaiting: savedChoices.isOnlyWaiting ?? false, isOpenByFolder: savedChoices.isOpenByFolder ?? {}});
    this.filePane = new FilePane(pane, {
      isOnlyWaiting: () => this.isOnlyWaiting, showOnlyWaiting: isOnlyWaiting => this.showOnlyWaiting(isOnlyWaiting), make: change => this.changes.make(change),
      open: (path, options) => this.open(path, options), readFiles: () => this.readFiles(), takeFiles: answer => this.takeFiles(answer),
      commentOn: (firstPiece, options) => this.comments.writeOn(firstPiece, options), tint: () => this.comments.tint(),
      openLink: (path, partKey) => this.openLink(path, partKey), nextPath: () => this.nextPath(), canDisable: true,
      closeButton: toolHTML("close"), aboutHTML: path => this.aboutHTML(path)});
    this.changes = new Changes({undoButton: $("#undo"), redoButton: $("#redo"), openPath: () => this.openPath, open: (path, options) => this.open(path, options),
      refresh: async () => { if (this.openPath) await this.filePane.refresh(); }});
    this.search = new Search({field: $("#search"), side: "harness", list, draw: () => this.drawList(), toggle: row => this.toggleFolder(row)});
    this.comments = startReviewComments({side: "harness", screenStore, views, filePane: this.filePane, button: $("#comments"), onSaved: () => this.readAgain(), keepChange: change => this.changes.keep(change),
      // The words of an explanation leave the screen with it, so its own button comments on the piece.
      isOffered: ({anchor}) => !tip.contains(anchor) && !side.contains(anchor) && (!pane.contains(anchor) || Boolean(anchor.closest("[data-k-section]")))});
    $("#only-waiting").addEventListener("click", () => this.showOnlyWaiting(true));
    $("#all-files").addEventListener("click", () => this.showOnlyWaiting(false));
    pane.addEventListener("click", ({target}) => {
      if (target.closest("[data-act=close]")) this.closeFile();
    });
    list.addEventListener("click", ({target}) => this.pick(target.closest("button")));
    watchReview({version: () => this.version, hasFailed: () => map.hasFailed() || this.filePane.hasFailed, onChange: () => map.hasFailed() ? map.start() : this.readAgain()});
  }

  // ---- The state of the files.
  takeFiles({files, version}) {
    this.files = files.filter(file => file.is_harness);
    this.fileByPath = new Map(this.files.map(file => [file.path, file]));
    // A change to the files changes the map: a file added or deleted, or a rule that loads for other paths.
    const isMapOld = this.version ? this.version !== version : this.files.some(({path}) => !state.placeByPath.has(path));
    this.version = version;
    $("#n-waiting").textContent = sum(this.files.map(countWaiting)) || "";
    $("#show").hidden = !this.files.length;
    this.map.fit();
    this.drawAbout();
    if (isMapOld) this.mapReading = this.map.read();
  }

  /** Draws again the tree and the words over the open file, which come from the map. */
  drawAbout() {
    this.drawList();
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

  // ---- The files to review, on the map and in the tree.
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
    // The filter is about files, and the lists of the rules and of the parts to set up have none.
    for (const button of all("#show button")) button.disabled = !this.version || ["rules", "setup"].includes(state.view.name);
    for (const mark of all("[data-piece]", page)) {
      const {managed} = state.placeById.get(mark.dataset.piece).piece, counts = this.countsOf(managed);
      mark.classList.toggle("is-waiting", Boolean(counts) && isWaitingFile(counts));
      mark.classList.toggle("is-open-file", managed.includes(this.openPath));
    }
  }

  // ---- The tree at the left: the map first, then the files in their folders, or the matches of the search.
  drawList() {
    const {search} = this, shownFiles = this.files.filter(file => !this.isOnlyWaiting || isWaitingFile(file) || file.path === this.openPath);
    const iconOf = ({path}) => {
      const place = state.placeByPath.get(path);
      return place && markHTML(place.piece.kind, place.piece.is_off);
    };
    const mapRow = `<ul class="tree"><li><div class="line"><button type="button" class="file" data-map aria-current="${!this.openPath}"><span class="name">Map</span></button></div></li></ul>`;
    const fileRows = shownFiles.length ? fileTreeHTML(shownFiles, {openPath: this.openPath, isOpenByFolder: this.isOpenByFolder, iconOf})
      : `<p class="empty">${this.files.length ? "Nothing to review." : "No harness files yet."}</p>`;
    redrawList(list, search.query.trim() ? this.matchesHTML() : `${mapRow}<div class="group"><h3>Files</h3>${fileRows}</div>`);
  }

  toggleFolder(row) {
    this.isOpenByFolder[row.dataset.toggle] = row.getAttribute("aria-expanded") !== "true";
    this.keepChoices();
    this.drawList();
  }

  keepChoices() { localStorage.setItem(CHOICES_KEY, JSON.stringify({isOnlyWaiting: this.isOnlyWaiting, isOpenByFolder: this.isOpenByFolder})); }

  showOnlyWaiting(isOnlyWaiting) {
    if (this.isOnlyWaiting === isOnlyWaiting) return;
    this.isOnlyWaiting = isOnlyWaiting;
    this.keepChoices();
    hideExplanation();
    this.lightPieces();
    this.drawList();
    if (this.openPath) this.filePane.draw();
  }

  // ---- The open file, beside the tree and over the map. The address holds it, before the view of the map.
  /** Shows the pane before the file is known, with the map still to come. */
  expect() {
    pane.innerHTML = '<p class="empty" role="status">Loading…</p>';
    this.showPane(true);
  }

  showPane(isShown) {
    pane.hidden = !isShown;
    document.body.classList.toggle("has-file", isShown);
    this.placeMap(this.isMapShown);
  }

  /** Opens a file at the section `key` when it is given. The empty path closes the open one. `historyMethod` writes the address in
   * the browser's history, and is empty when the address is there already. */
  async open(path, {key = "", historyMethod = "pushState"} = {}) {
    await this.mapReading;
    if (path && !state.placeByPath.has(path)) {
      if (!this.openPath) {
        this.showPane(false);
        history.replaceState(null, "", location.pathname + location.hash);
      }
      return toast(`${path} is not a harness file of this project.`);
    }
    hideExplanation();
    hideTip();
    const pathBefore = this.openPath;
    if (pathBefore && pathBefore !== path) this.filePane.close();
    if (historyMethod && path !== pathBefore) history[historyMethod](null, "", `${path ? `?file=${encodeURIComponent(path)}` : location.pathname}${location.hash}`);
    this.openPath = path;
    this.drawMarks();
    this.lightPieces();
    this.showPane(Boolean(path));
    this.drawList();
    if (!path) return this.leavePane(pathBefore);
    $('[aria-current="true"]', list)?.scrollIntoView({block: "nearest"});
    if (path !== pathBefore) pane.scrollTop = 0;
    const opening = this.filePane.open(path, key);
    if (path !== pathBefore) pane.focus({preventScroll: true});
    await opening;
  }

  /** Takes out of reach the map under the open file, or under the tree of a narrow window. */
  coverMap() { page.inert = !pane.hidden || isNarrow() && !this.isMapShown; }

  /** Brings the rule with this id to the middle of the open file. */
  revealRule(id) {
    const idInFile = all(".k-md-code, code", pane).find(({textContent}) => textContent.trim() === id);
    idInFile?.closest("[data-line]")?.scrollIntoView({block: "center", behavior: "instant"});
  }

  /** In a narrow window, which has room for one pane, shows the map or the tree when no file is open. */
  placeMap(isShown) {
    this.isMapShown = isShown;
    document.body.classList.toggle("has-open", isShown || !pane.hidden);
    this.coverMap();
  }

  /** Shows the map in place of the open file. The address then names the map, so a reload stays on it. */
  async showMap() {
    this.placeMap(true);
    if (this.openPath) await this.open("");
    if (!location.hash) history.replaceState(null, "", "#layers");
    this.drawList();
  }

  /** Leads a narrow window from the map back to the tree. */
  showList() {
    history.pushState(null, "", location.pathname);
    this.placeMap(false);
    this.search.field.focus({preventScroll: true});
  }

  /** Closes the open file: the map takes its place, and in a narrow window the tree. */
  async closeFile() {
    if (!isNarrow()) return this.showMap();
    this.isMapShown = false;
    await this.open("");
  }

  /** Opens the first file to review, or else the first of the tree, beside the tree of a wide window. */
  async openFirst() {
    if (isNarrow() || !this.files.length) return;
    const treePaths = all("[data-file]", list).map(({dataset}) => dataset.file);
    const path = treePaths.find(treePath => countWaiting(this.fileByPath.get(treePath))) ?? treePaths[0] ?? this.files[0].path;
    await this.open(path, {historyMethod: "replaceState"});
  }

  /** Follows a link over the open file to a view of the map, `showView()`. */
  async leaveForView(showView) {
    // The map of a narrow window has only the files to review under the filter.
    if (isNarrow()) this.showOnlyWaiting(false);
    await this.showMap();
    showView();
  }

  /** Follows a link of the open file to the file at `path`, on the screen of that file. */
  openLink(path, partKey) {
    if (this.fileByPath.has(path)) this.open(path, {key: partKey});
    else if (path.endsWith(".md")) location.href = `/context#${encodeURIComponent(path)}`;
    else toast(`${path} is outside the files to review.`);
  }

  /** The path of the first file to review after the open file, "" when every other file is approved. */
  nextPath() {
    const waitingPaths = this.files.filter(file => file.path === this.openPath || countWaiting(file)).map(({path}) => path);
    const openIndex = waitingPaths.indexOf(this.openPath);
    return [...waitingPaths.slice(openIndex + 1), ...waitingPaths.slice(0, openIndex)][0] || "";
  }

  /** Empties the pane and gives the focus back to the rule in the address, to the row of the closed file in the tree, or to the search. */
  leavePane(closedPath) {
    pane.innerHTML = "";
    const chosenRow = state.view?.place && rowOfRule(state.view.place);
    (chosenRow || all("[data-file]", list).find(({dataset}) => dataset.file === closedPath) || this.search.field).focus({preventScroll: true});
  }

  /** The words over an open file: the reason Claude Code loads it, and the links to its layer and to its moments on the map. */
  aboutHTML(path) {
    const {piece, part, layer: layerOrder} = state.placeByPath.get(path), kind = piece.kind, layer = state.layers[layerOrder];
    const linkTo = (address, words) => `<a class="quiet" href="#${address}">${words}</a>`;
    const layerLink = linkTo(layer.slug, escapeHtml(`${part.name} in ${layer.name}`));
    const momentLinks = momentWords(piece).map((words, position) => linkTo(`flow/${state.moments[momentOrder(piece.moments[position].moment)].slug}`, words));
    const places = [layerLink, momentLinks.length && `When: ${momentLinks.join(", ")}`].filter(Boolean).map(place => `<span>${place}</span>`).join("");
    return `<section class="about-file"><p>${markHTML(kind, piece.is_off)}<span><span class="unseen">${KINDS[kind].name}. </span>${rich(piece.moments[0]?.says ?? piece.says)}${piece.is_off ? " <b>Off in this project.</b>" : ""}</span></p><p class="places">${places}</p></section>`;
  }

  // ---- The search, among the files, the hook rules and the other pieces of the map.
  matchesHTML() {
    const {search} = this;
    const otherPieces = [...state.placeById.values()].filter(({piece}) => !piece.managed.length && search.isIn(`${plainName(piece)} ${piece.file} ${piece.says}`));
    const pieceRows = otherPieces.map(({piece, layer}) => `<li><div class="line"><button type="button" class="file" data-found="${escapeHtml(piece.id)}">` +
      `${markHTML(piece.kind, piece.is_off)}<span class="name">${escapeHtml(plainName(piece))}${smallHTML(state.layers[layer].name)}</span></button></div></li>`);
    const ruleRows = [...state.ruleById.values()].filter(({rule}) => search.isIn(`${rule.id} ${rule.text}`)).map(({rule}) => `<li><div class="line"><button type="button" class="file" data-rule="${rule.id}">` +
      `${markHTML("hook", rule.is_off)}<span class="name">${rule.id}${smallHTML(plainText(rule.text))}</span></button></div></li>`);
    return search.matchesHTML(this.files, matchGroupHTML("Rules", ruleRows) + matchGroupHTML("On the map", pieceRows));
  }

  pick(control) {
    if (!control) return;
    const {found, rule, file, key, toggle, map} = control.dataset;
    if (toggle !== undefined) this.toggleFolder(control);
    else if (map !== undefined) this.showMap();
    else if (found) this.map.showPiece(found);
    else if (rule) this.map.showRule(rule);
    else this.open(file, {key});
  }
}
