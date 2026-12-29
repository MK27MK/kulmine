// The files that instruct the agent in the open project, managed from the map of the Architecture screen: the marks on their rows,
// the list of those to review, the pane of the open file, the search, the comments and the user's changes.
import {markCurrent} from "/architecture_drawings.js";
import {hideExplanation, momentWords} from "/architecture_tip.js";
import {KINDS, breakable, kindOf, markHTML, plainName} from "/architecture_rows.js";
import {rowOfRule} from "/architecture_rules.js";
import {$, all, momentOrder, page, pane, stage, state, sum, tip, waitingList} from "/architecture_state.js";
import {escapeHtml, rich, toolHTML} from "/actions.js";
import {countWaiting, isWaitingFile, marksHTML, plainText} from "/context_part.js";
import {Changes, watchReview} from "/changes.js";
import {startReviewComments} from "/context_comments.js";
import {FilePane} from "/context_file.js";
import {Search, fileRowHTML, matchGroupHTML, smallHTML} from "/context_search.js";
import {hideTip, read, toast} from "/shared.js";
import {folderOf, shortPath} from "/tree.js";

const CHOICES_KEY = "kulmine.architecture.choices";
const matchesBox = $("#matches");

/** Whether the open file covers the whole map, as in a narrow window. The projects sidebar stays beside both. */
const isPaneOverMap = () => !pane.hidden && pane.getBoundingClientRect().left <= parseFloat(getComputedStyle(document.documentElement).paddingLeft);

/** The room between the piece of the open file and the pane, in pixels. */
const GAP_PX = 16;
const isSeen = element => element.checkVisibility({visibilityProperty: true});

/** `map` moves the map: `read()` reads it again, `fit()` draws it again around its marks, `showPiece(id)` shows the row of a
 * piece with its explanation, and `showRule(id)` the row of a rule. `hasFailed()` tells that an error stands in its place, and `start()` reads everything again.
 * `views` and `screenStore` are those of `startReviewComments`. */
export class HarnessFiles {
  constructor({map, views, screenStore}) {
    const savedChoices = (() => { try { return JSON.parse(localStorage.getItem(CHOICES_KEY)) || {}; } catch { return {}; } })();
    Object.assign(this, {map, files: [], fileByPath: new Map(), version: "", openPath: "", mapReading: Promise.resolve(), isOnlyWaiting: savedChoices.isOnlyWaiting ?? false});
    this.filePane = new FilePane(pane, {
      isOnlyWaiting: () => this.isOnlyWaiting, showOnlyWaiting: isOnlyWaiting => this.showOnlyWaiting(isOnlyWaiting), make: change => this.changes.make(change),
      open: (path, options) => this.open(path, options), readFiles: () => this.readFiles(), takeFiles: answer => this.takeFiles(answer),
      commentOn: (firstPiece, options) => this.comments.writeOn(firstPiece, options), tint: () => this.comments.tint(),
      openLink: (path, partKey) => this.openLink(path, partKey), nextPath: () => this.nextPath(), canDisable: true,
      closeButton: toolHTML("close"), aboutHTML: path => this.aboutHTML(path)});
    this.changes = new Changes({undoButton: $("#undo"), redoButton: $("#redo"), openPath: () => this.openPath, open: (path, options) => this.open(path, options),
      refresh: async () => { if (this.openPath) await this.filePane.refresh(); }});
    this.search = new Search({field: $("#search"), side: "harness", list: matchesBox, draw: () => this.drawMatches()});
    this.comments = startReviewComments({side: "harness", screenStore, views, filePane: this.filePane, button: $("#comments"), onSaved: () => this.readAgain(), keepChange: change => this.changes.keep(change),
      // The words of an explanation leave the screen with it, so its own button comments on the piece.
      isOffered: ({anchor}) => !tip.contains(anchor) && !matchesBox.contains(anchor) && (!pane.contains(anchor) || Boolean(anchor.closest("[data-k-section]")))});
    $("#only-waiting").addEventListener("click", () => this.showOnlyWaiting(true));
    $("#all-files").addEventListener("click", () => this.showOnlyWaiting(false));
    pane.addEventListener("click", ({target}) => {
      if (target.closest("[data-act=close]")) this.open("");
      const tab = target.closest(".file-tabs [data-file]");
      if (tab) this.open(tab.dataset.file);
    });
    waitingList.addEventListener("click", ({target}) => {
      const row = target.closest("[data-file]");
      if (row) this.open(row.dataset.file);
    });
    matchesBox.addEventListener("click", ({target}) => this.pick(target.closest("button")));
    this.search.field.addEventListener("focus", () => this.drawMatches());
    document.addEventListener("pointerdown", ({target}) => { if (!target.closest(".search")) matchesBox.hidden = true; });
    watchReview({version: () => this.version, hasFailed: () => map.hasFailed() || this.filePane.hasFailed, onChange: () => map.hasFailed() ? map.start() : this.readAgain()});
    // The panel of the comments, a child of the root, moves the open file over more of the map.
    new MutationObserver(() => this.makeRoom()).observe(document.documentElement, {childList: true});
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

  /** Draws again the words over the open file and the counts on its tabs. */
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

  // ---- The files to review, on the map and by name over it.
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
    // The filter is about files, and the list of the rules has none.
    for (const button of all("#show button")) button.disabled = !this.version || state.view.name === "rules";
    for (const mark of all("[data-piece]", page)) {
      const {managed} = state.placeById.get(mark.dataset.piece).piece, counts = this.countsOf(managed);
      mark.classList.toggle("is-waiting", Boolean(counts) && isWaitingFile(counts));
      mark.classList.toggle("is-open-file", managed.includes(this.openPath));
    }
    this.drawWaitingList();
  }

  /** Under the filter "To review", the files with something left and the open one, except those with a row on the map in sight. */
  drawWaitingList() {
    const waitingFiles = this.files.filter(file => isWaitingFile(file) || file.path === this.openPath);
    const shownPieceIds = new Set(all(".piece", page).filter(isSeen).map(row => row.dataset.piece));
    const unshownFiles = waitingFiles.filter(({path}) => !shownPieceIds.has(state.placeByPath.get(path)?.piece.id));
    waitingList.hidden = state.view.name === "rules" || !this.isOnlyWaiting || !this.files.length || waitingFiles.length > 0 && !unshownFiles.length;
    if (waitingList.hidden) return;
    const focusedPath = waitingList.contains(document.activeElement) ? document.activeElement.dataset.file : "";
    const fileRows = unshownFiles.map(file => {
      const place = state.placeByPath.get(file.path);
      return fileRowHTML(file.path, {icon: place && markHTML(kindOf(place.piece)), details: smallHTML(folderOf(file.path)), marks: marksHTML(file), isOpen: file.path === this.openPath});
    });
    waitingList.innerHTML = fileRows.length ? `<ul>${fileRows.join("")}</ul>` : '<p class="empty">Nothing to review.</p>';
    if (focusedPath) this.waitingRowOf(focusedPath)?.focus({preventScroll: true});
  }

  waitingRowOf(path) { return $(`[data-file="${CSS.escape(path)}"]`, waitingList); }

  showOnlyWaiting(isOnlyWaiting) {
    if (this.isOnlyWaiting === isOnlyWaiting) return;
    this.isOnlyWaiting = isOnlyWaiting;
    localStorage.setItem(CHOICES_KEY, JSON.stringify({isOnlyWaiting}));
    hideExplanation();
    this.lightPieces();
    this.makeRoom();
    if (this.openPath) this.filePane.draw();
  }

  // ---- The open file, over the right side of the map. The address holds it, before the view of the map.
  /** Shows the pane before the file is known, with the map still to come. */
  expect() {
    pane.innerHTML = '<p class="empty" role="status">Loading…</p>';
    this.showPane(true);
  }

  showPane(isShown) {
    pane.hidden = !isShown;
    document.body.classList.toggle("has-file", isShown);
    this.makeRoom();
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
    matchesBox.hidden = true;
    const pathBefore = this.openPath;
    if (pathBefore && pathBefore !== path) this.filePane.close();
    if (historyMethod && path !== pathBefore) history[historyMethod](null, "", `${path ? `?file=${encodeURIComponent(path)}` : location.pathname}${location.hash}`);
    this.openPath = path;
    this.drawMarks();
    this.lightPieces();
    this.showPane(Boolean(path));
    if (!path) return this.leavePane(pathBefore);
    if (!isPaneOverMap()) this.openMark()?.scrollIntoView({block: "nearest"});
    if (path !== pathBefore) pane.scrollTop = 0;
    const opening = this.filePane.open(path, key);
    if (path !== pathBefore) pane.focus({preventScroll: true});
    await opening;
  }

  /** Brings the rule with this id to the middle of the open file. */
  revealRule(id) {
    const idInFile = all(".k-md-code, code", pane).find(({textContent}) => textContent.trim() === id);
    idInFile?.closest("[data-line]")?.scrollIntoView({block: "center", behavior: "instant"});
  }

  /** The row or the mark of the open file on the map, null when the view on the screen has none. A file that acts in several moments
   * has a mark in each: the one of the moment the user chose comes first. */
  openMark() {
    const seenMarks = all(".is-open-file", page).filter(isSeen), {name, moment} = state.view ?? {}, chosenMoment = state.moments[moment];
    const isMain = name === "plan" ? mark => mark.matches(".piece") : ({dataset}) => chosenMoment && dataset.moment === chosenMoment.id;
    return seenMarks.find(isMain) ?? seenMarks[0] ?? null;
  }

  /** Moves the drawing to the left as far as the piece of the open file needs to stay beside the pane, then calls `coverMap`. It
   * measures the drawing, so it runs once the drawing stands still. */
  makeRoom() {
    const mark = pane.hidden || isPaneOverMap() ? null : this.openMark();
    let shiftPx = 0;
    if (mark) {
      const {left: markLeft, right: markRight} = mark.getBoundingClientRect(), stageLeft = stage.getBoundingClientRect().left;
      const offsetPx = parseFloat(getComputedStyle(stage).left) || 0;
      shiftPx = Math.max(0, Math.ceil(Math.min(markRight - offsetPx + GAP_PX - pane.getBoundingClientRect().left, markLeft - stageLeft)));
    }
    stage.style.left = shiftPx ? `${-shiftPx}px` : "";
    this.coverMap();
  }

  /** Takes out of reach the controls of the map under the open file. */
  coverMap() {
    const wasCovered = page.inert, paneLeft = pane.hidden ? Infinity : pane.getBoundingClientRect().left;
    page.inert = isPaneOverMap();
    for (const control of all("a, button, input", page)) control.inert = control.getBoundingClientRect().left >= paneLeft;
    // The comments that covered the map gave the focus back to a button still out of reach.
    if (wasCovered && this.openPath && !page.inert && document.activeElement === document.body) $("#comments").focus({preventScroll: true});
  }

  /** Follows a link over the open file to a view of the map, `showView()`. A window that the file fills shows the map in its place. */
  async leaveForView(showView) {
    if (isPaneOverMap()) {
      await this.open("");
      // The list of a narrow window has only the files to review under the filter.
      this.showOnlyWaiting(false);
    }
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

  /** Empties the pane and gives the focus back to a row of the closed file, on the map or in a list, or to the search. */
  leavePane(closedPath) {
    pane.innerHTML = "";
    const closedPiece = state.placeByPath.get(closedPath)?.piece, chosenRow = state.view?.place && rowOfRule(state.view.place);
    const pieceRow = closedPiece && all(".piece", page).find(row => row.dataset.piece === closedPiece.id && row.checkVisibility({visibilityProperty: true}));
    (chosenRow || pieceRow || this.waitingRowOf(closedPath) || this.search.field).focus({preventScroll: true});
  }

  /** The words over an open file: the reason Claude Code loads it, the links to its layer and to its moments on the map, and a tab
   * for each file of a piece with several. */
  aboutHTML(path) {
    const {piece, part, layer: layerOrder} = state.placeByPath.get(path), kind = kindOf(piece), layer = state.layers[layerOrder];
    const linkTo = (address, words) => `<a class="quiet" href="#${address}">${words}</a>`;
    const layerLink = layer ? linkTo(layer.slug, escapeHtml(`${part.name} in ${layer.name}`)) : "";
    const momentLinks = momentWords(piece).map((words, position) => linkTo(`flow/${state.moments[momentOrder(piece.moments[position].moment)].slug}`, words));
    const places = [layerLink, momentLinks.length && `When: ${momentLinks.join(", ")}`].filter(Boolean).map(place => `<span>${place}</span>`).join("");
    const tabs = piece.managed.map(managedPath => `<button type="button" class="btn" data-file="${escapeHtml(managedPath)}" aria-current="${managedPath === path}">` +
      `${breakable(shortPath(managedPath))}${marksHTML(this.fileByPath.get(managedPath) || {new: 0, changed: 0, comments: 0})}</button>`);
    return `<section class="about-file"><p>${markHTML(kind)}<span><span class="unseen">${KINDS[kind].name}. </span>${rich(piece.moments[0]?.says ?? piece.says)}</span></p><p class="places">${places}</p>` +
      `${tabs.length > 1 ? `<nav class="file-tabs" aria-label="Files of ${escapeHtml(plainName(piece))}">${tabs.join("")}</nav>` : ""}</section>`;
  }

  // ---- The search, among the files, the rules of the hooks and the other pieces of the map.
  drawMatches() {
    const {search} = this;
    matchesBox.hidden = !search.query.trim();
    if (matchesBox.hidden) return;
    const otherPieces = [...state.placeById.values()].filter(({piece}) => !piece.managed.length && search.isIn(`${plainName(piece)} ${piece.file} ${piece.says}`));
    const pieceRows = otherPieces.map(({piece, layer}) => `<li><div class="line"><button type="button" class="file" data-found="${escapeHtml(piece.id)}">` +
      `${markHTML(kindOf(piece), piece.is_off)}<span class="name">${escapeHtml(plainName(piece))}${smallHTML(state.layers[layer]?.name ?? state.base.name)}</span></button></div></li>`);
    const ruleRows = [...state.ruleById.values()].filter(({rule}) => search.isIn(`${rule.id} ${rule.text}`)).map(({rule}) => `<li><div class="line"><button type="button" class="file" data-rule="${rule.id}">` +
      `${markHTML(rule.kind, rule.is_off)}<span class="name">${rule.id}${smallHTML(plainText(rule.text))}</span></button></div></li>`);
    matchesBox.innerHTML = search.matchesHTML(this.files, matchGroupHTML("Rules", ruleRows) + matchGroupHTML("kulmine", pieceRows));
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
    const {found, rule, file, key} = control.dataset;
    if (found) this.map.showPiece(found);
    else if (rule) this.map.showRule(rule);
    else this.open(file, {key});
  }

  /** Closes the open file where it hides the whole map, for a view of the map to show. */
  uncoverMap() { return isPaneOverMap() ? this.open("") : null; }
}
