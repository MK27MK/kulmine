// The open file of the knowledge base (KB) screen: one version of it, the user's or the agent's, or the comparison of the two.
// The user edits every part of a note here (name, summary, aliases, other properties, body), and each part saves itself.
import {CHEVRON, drawTools, escapeHtml, iconHTML, toolHTML} from "/actions.js";
import {stepsHTML} from "/kb_steps.js";
import {NAME, PLACE_KINDS, isImage, isNote, isPage, moreToolHTML, otherSide, rowHTML, singleStory, titleOf} from "/kb_tree.js";
import {differences, mergeLines} from "/note_changes.js";
import {create, plainLines} from "/note_lines.js";
import {askReason} from "/reason_menu.js";
import {openAddress, post, tellFailure, toast} from "/shared.js";
import {BACK, LOADING, comparable, failureHTML, followHeadHeight, keepFocus, nameOf, plural} from "/tree.js";
import {folderOf, isKbSkill} from "/kb_tree.js";

const SAVE_DELAY_MS = 500;
const RETRY_DELAY_MS = 5000;
/** Under this width two versions side by side leave too few words on a line: the comparison takes one column. */
const NARROWEST_SIDE_BY_SIDE_PX = 640;
const SIDES = ["mine", "ai"];
const FIELDS = {
  summary: {label: "Summary", prompt: "Add a summary"},
  aliases: {label: "Aliases", prompt: "Add aliases"},
  properties: {label: "Other properties", prompt: "None"},
};
const CHANGE_BY_PLACE_KIND = {name: "renamed", folder: "moved"};
const isSame = (first, second) => JSON.stringify(first) === JSON.stringify(second);

// ---- The editor, the comparison side by side and the drawing of a note come from the network. Without them a note shows, and is
// edited, as plain text.
let library = null;
const libraryLoading = (async () => {
  const noteEditor = await import("/note_editor.js"), {editorPackage} = noteEditor;
  const packages = await Promise.all([import("/note_document.js"), import("/note_folds.js"), import("/note_comments.js"), import("/note_find.js"), editorPackage("@codemirror/merge@6.12.1"), editorPackage("@codemirror/autocomplete@6.20.4")]);
  library = Object.assign({}, noteEditor, ...packages);
})().catch(() => {});

/** Waits for the editor. Returns whether it arrived. */
export const loadEditor = () => libraryLoading.then(() => Boolean(library));

/** The address of a file of one side: the one of `key`, or the one that the note at `note` embeds as `target`. */
export const fileAddress = parameters => `/api/kb/file?${new URLSearchParams(parameters)}`;

/** The file at an address that an HTML note links, `/kb/files/<side>/<path>#<part>`; null for any other address. */
export function fileAt(address) {
  const [, side, path, part = ""] = /^\/kb\/files\/(mine|ai)\/([^#]+)(?:#(.*))?$/.exec(address) || [];
  try { return path ? {side, path: decodeURIComponent(path), part: decodeURIComponent(part)} : null; } catch { return null; }
}

/** One part of one side's note, saved by itself once the user stops typing. `show(content)` puts on the screen a content that
 * comes from the KB. */
class Part {
  constructor({key, side, part, content, show, onSaved}) {
    Object.assign(this, {key, side, part, content, base: content, show, onSaved, timer: 0, saving: Promise.resolve(), n_of_saves: 0});
  }

  get isPending() { return !isSame(this.content, this.base); }

  typed(content) {
    this.content = content;
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.save(), SAVE_DELAY_MS);
  }

  save() {
    clearTimeout(this.timer);
    this.saving = this.saving.then(() => this.isPending ? this.send() : null);
    return this.saving;
  }

  async send(options = {}) {
    const sent = this.content;
    this.n_of_saves++;
    try {
      const {saved, correction} = await post("/api/kb/change", {operation: "edit", key: this.key, side: this.side, part: this.part,
        text: sent, base: this.base}, options);
      // The KB may have joined the text with an edit made elsewhere meanwhile.
      const hasTypedMore = !isSame(this.content, sent);
      this.base = hasTypedMore ? sent : saved;
      if (!hasTypedMore && !isSame(saved, sent)) this.show(this.content = saved);
      this.onSaved(correction);
    } catch (error) {
      tellFailure(error);
      this.timer = setTimeout(() => this.save(), RETRY_DELAY_MS);
    }
  }

  /** Takes the KB's content, unless the user is typing here. */
  receive(content) {
    if (this.isPending || isSame(this.content, content)) return;
    this.content = this.base = content;
    this.show(content);
  }
}

// ---- The editors.
// A change that arrives from the KB must not look typed by the user.
let isReceiving = false;

function putBody(view, body) {
  isReceiving = true;
  try { library.putText(view, body); }
  finally { isReceiving = false; }
}

/** The length of the heading that opens a note with the note's own name, and of the blank lines around it; 0 without one. */
function repeatedNameLength(body, title) {
  const [opening = "", heading = ""] = /^(?:[ \t]*\n)*#[ \t]+([^\n]+?)[ \t]*\n(?:[ \t]*\n)*/.exec(body) || [];
  return heading && comparable(heading) === comparable(title) ? opening.length : 0;
}

/** The editor extension that hides the heading that repeats the name above the text. The cursor stays after it. */
function hideRepeatedName(titleNow) {
  const {Decoration, EditorSelection, EditorState, EditorView, StateField, keymap, refreshImages} = library;
  const lengthIn = state => repeatedNameLength(state.doc.toString(), titleNow());
  const hiddenLength = StateField.define({
    create: lengthIn,
    update: (length, transaction) => transaction.docChanged || transaction.effects.some(effect => effect.is(refreshImages)) ? lengthIn(transaction.state) : length,
    provide: field => EditorView.decorations.from(field, length => length ? Decoration.set(Decoration.replace({block: true}).range(0, length - 1)) : Decoration.none),
  });
  const keepCursorAfter = EditorState.transactionFilter.of(transaction => {
    const {main} = transaction.newSelection, length = transaction.selection ? repeatedNameLength(transaction.newDoc.toString(), titleNow()) : 0;
    return main.empty && main.head < length ? [transaction, {selection: EditorSelection.cursor(length), sequential: true}] : transaction;
  });
  const isAtStart = ({state}) => state.selection.main.empty && state.field(hiddenLength) > 0 && state.selection.main.head === state.field(hiddenLength);
  return [hiddenLength, keepCursorAfter, keymap.of([{key: "Backspace", run: isAtStart}])];
}

// Typing `[[` offers the files of that KB, `![[` its images, pages and PDFs too.
const completeLink = (model, side) => context => {
  const opened = context.matchBefore(/!?\[\[[^\]|#\n]*/);
  if (!opened) return null;
  const isEmbed = opened.text.startsWith("!"), from = opened.from + opened.text.indexOf("[[") + 2;
  const linkedEntries = model().files.filter(entry => entry[side] && !entry.private && (isEmbed || isNote(entry[side])));
  const namesakesByTitle = Map.groupBy(linkedEntries, entry => titleOf(entry[side]).toLowerCase());
  return {from, validFor: /^[^\]|#\n]*$/, options: linkedEntries.map(entry => {
    const path = entry[side], title = isPage(path) ? nameOf(path) : titleOf(path);
    const isAlone = namesakesByTitle.get(titleOf(path).toLowerCase()).length === 1;
    return {label: title, detail: folderOf(path), apply: (view, _, start, end) => {
      const close = view.state.sliceDoc(end, end + 2) === "]]" ? 0 : 1;
      // Every KB skill is a file `SKILL.md`: the link takes its path, and the name to show.
      const link = isKbSkill(path) ? `${path.replace(/\.md$/, "")}|${title.replaceAll("-", " ")}` : isAlone ? title : path.replace(/\.md$/i, "");
      view.dispatch({changes: {from: start, to: end, insert: link + (close ? "]]" : "")}, selection: library.EditorSelection.cursor(start + link.length + 2)});
    }};
  })};
};

const encoded = file => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(",") + 1));
  reader.onerror = () => reject(reader.error);
  reader.readAsDataURL(file);
});

/** The view a file opens in: `view` when its two versions differ, else the only one or the user's. */
const viewOf = ({kinds}, {mine, ai}, view) => !mine ? "ai" : !ai || !kinds ? "mine" : view;

// The buttons that bring the text of one KB into the other.
const COPY_BUTTONS = '[data-act="copy-passage"], [data-act="copy-part"], [data-act="decide"]';

/** The pane of the open file. `screen` gives `model()`, `kinds()`, `snippets()`, and follows the user: `follow(link, side,
 * path, isByKey)`, `change(operation, parameters)`, `onSaved()`, `onDrawn()` after each drawing of the text, and `redraw()` when the
 * pane needs another layout. */
export class NotePane {
  constructor(element, screen) {
    Object.assign(this, {element, screen, parts: [], editors: {}, merge: null, note: null, entry: null, view: "mine", isStacked: false,
      // The parts of closed notes that the KB has yet to receive, as after a stop of the web app.
      unsavedParts: new Set(),
      // The passages of the comparison in one column, each with its lines on both sides.
      passages: [], marking: 0, passageToFocus: null,
      // The lines of that comparison, for the comments (`kb_comments.js`).
      drawnParts: [],
      // Unfolds the unchanged lines around a position of an editor of the comparison side by side.
      unfoldAt: () => {},
      // The key of the note whose unchanged lines stay in view: a passage the user has copied would fold away with them.
      unfoldedKey: "", keepHeadHeight: followHeadHeight(element)});
    element.tabIndex = -1;
    addEventListener("pagehide", () => { for (const part of this.waitingParts) part.send({keepalive: true}); });
    element.addEventListener("input", event => this.onInput(event));
    element.addEventListener("focusout", event => { if (event.target.matches("[data-title]")) this.rename(event.target); });
    element.addEventListener("keydown", event => this.onKey(event));
    new ResizeObserver(() => {
      for (const area of element.querySelectorAll("textarea")) fit(area);
      if (this.isStacked === this.isNarrow) return;
      this.isStacked = this.isNarrow;
      if (this.note) this.flush().then(() => this.screen.redraw());
    }).observe(element);
  }

  get isNarrow() { return this.element.clientWidth < NARROWEST_SIDE_BY_SIDE_PX; }

  get waitingParts() { return [...this.unsavedParts, ...this.parts].filter(part => part.isPending); }

  get isPending() { return this.waitingParts.length > 0; }

  /** A number that grows with each save: a reading of the note begun before one is out of date after it. */
  get n_of_saves() { return this.parts.reduce((total, part) => total + part.n_of_saves + Number(part.isPending), 0); }

  /** Follows the open note to its new key. */
  follow(key) { for (const part of this.parts) part.key = key; }

  /** Saves the parts the user typed in, the ones of a closed note included. */
  async flush() {
    await Promise.all([...this.unsavedParts, ...this.parts].map(part => part.save()));
    for (const part of this.unsavedParts) if (!part.isPending) this.unsavedParts.delete(part);
  }

  close() {
    for (const part of this.parts) {
      if (!part.isPending) continue;
      // The fields of the part go away with the note, so a late answer of the KB has no place to show.
      part.show = () => {};
      this.unsavedParts.add(part);
    }
    this.flush();
    this.merge?.destroy();
    this.editors.alone?.destroy();
    cancelAnimationFrame(this.marking);
    Object.assign(this, {parts: [], editors: {}, merge: null, note: null, passages: [], drawnParts: [], unfoldAt: () => {}, marking: 0});
  }

  // ---- The comments.
  /** The editors on the screen, each `{side, editor}`. */
  get shownEditors() {
    const {alone, mine, ai} = this.editors;
    return alone ? [{side: this.view, editor: alone}] : mine ? [{side: "mine", editor: mine}, {side: "ai", editor: ai}] : [];
  }

  // The names of the editor's library, which arrives after this file.
  get showComments() { return library.showComments; }

  commentAt(editor, position) { return library.commentAt(editor, position); }

  /** Whether the open file has the same layout in a pane `width` pixels wide. */
  keepsLayoutAt(width) { return !this.merge || width >= NARROWEST_SIDE_BY_SIDE_PX; }

  // ---- The search in the note.
  /** Whether the open file has a text the find bar can search. The browser finds the words of a page by itself. */
  get isSearchable() { return this.shownEditors.length > 0 && this.element.checkVisibility(); }

  /** Opens the find bar over the text. In a comparison it searches the version of `side`, by default the one with the cursor, else the
   * user's. Returns whether it opened. */
  find(side = "") {
    if (!this.isSearchable) return false;
    const focusedElement = document.activeElement, isIn = ({editor}) => editor.dom.contains(focusedElement);
    const askedSide = side || (focusedElement.closest("[data-find]") && this.element.contains(focusedElement) ? this.findSide : "");
    const shown = this.shownEditors.find(shownEditor => shownEditor.side === askedSide) || this.shownEditors.find(isIn) || this.shownEditors[0];
    for (const {editor} of this.shownEditors) if (editor !== shown.editor) library.closeFind(editor);
    this.findSide = shown.side;
    library.openFind(shown.editor);
    return true;
  }

  /** Shows the passage of a match of the search: `{part, line, column, length}`. */
  async showPassage({part, ...place}) {
    const {alone} = this.editors;
    if (part === "body" && alone) await this.scrollTo(alone, library.showMatch(alone, place));
    else this.element.querySelector(`[data-field="${part}"]`)?.scrollIntoView({block: "center"});
  }

  /** Brings a position of an editor to the middle of the pane. The lines above it get their real height once drawn, so it goes there
   * again after the first time. */
  async scrollTo(editor, position) {
    this.unfoldAt(editor, position);
    for (let n_of_tries = 2; n_of_tries && editor.dom.isConnected; n_of_tries--) {
      editor.dispatch({effects: library.EditorView.scrollIntoView(position, {y: "center"})});
      await new Promise(resolve => { requestAnimationFrame(() => setTimeout(resolve)); });
    }
  }

  // ---- Drawing.
  /** Shows the name of a file while the pane reads it, so that no control of the file before it stays on the screen. */
  showLoading(path) {
    this.close();
    keepFocus(this.element, () => { this.element.innerHTML = paneHeadHTML({title: titleOf(path), folder: folderOf(path)}) + LOADING; });
  }

  showFailure(path, error) {
    this.close();
    this.element.innerHTML = paneHeadHTML({title: titleOf(path), folder: folderOf(path)}) + failureHTML(error);
  }

  /** Shows the file of `entry`, whose two versions are in `note`, in the view `mine`, `ai` or `compare`. */
  open(entry, note, view, {part = ""} = {}) {
    const focusedControl = document.activeElement, isWriting = Boolean(focusedControl?.closest(".cm-editor") && this.element.contains(focusedControl));
    const isCopying = this.element.contains(focusedControl) && focusedControl.matches(COPY_BUTTONS);
    // The tools of a passage come back after the comparison has drawn itself.
    if (focusedControl?.matches('[data-act="copy-passage"]') && !this.passageToFocus) {
      this.passageToFocus = {index: Number(focusedControl.dataset.index), source: focusedControl.dataset.source};
    }
    if (this.unfoldedKey !== entry.key) this.unfoldedKey = "";
    keepFocus(this.element, () => {
      this.close();
      Object.assign(this, {entry, note, view: viewOf(entry, note, view), isStacked: this.isNarrow});
      this.element.innerHTML = '<header class="panehead"><div class="head" data-head></div><div class="find-room" data-find></div></header><div class="paper"></div>';
      const paper = this.element.querySelector(".paper");
      paper.innerHTML = '<div class="note-title" data-note-title></div><div class="story" data-story></div><div data-content></div>';
      this.drawHead();
      const content = paper.querySelector("[data-content]");
      if (this.view === "compare") this.drawBoth(content);
      else this.drawOne(content, this.view, part);
      this.bindFields();
      for (const area of this.element.querySelectorAll("textarea")) fit(area);
      this.drawBacklinks(paper);
      if (this.isStacked) paper.insertAdjacentHTML("beforeend", this.decisionsHTML());
    });
    if (isWriting) this.focusBody();
    this.screen.onDrawn();
    // After a copy, the focus goes to the next difference, or to the note once its versions match.
    if (isCopying && !document.activeElement.matches(COPY_BUTTONS)) {
      this.element.focus({preventScroll: true});
      if (this.view === "compare") this.passageToFocus ||= {index: 0, source: focusedControl.dataset.source};
    }
  }

  /** Takes a new reading of the same file, leaving the parts the user is typing in. */
  receive(entry, note) {
    const shape = ({mine, ai}) => JSON.stringify([!mine, !ai, mine?.is_page]), pathsOf = ({mine, ai}) => [mine?.path, ai?.path];
    const isFile = !isNote(note.mine?.path || note.ai?.path), isReadOnly = this.view === "compare" && !this.merge;
    if (shape(note) !== shape(this.note) || (isFile || isReadOnly) && !isSame(note, this.note)) {
      if (!this.isPending) this.open(entry, note, this.view);
      return;
    }
    const isMoved = !isSame(pathsOf(note), pathsOf(this.note));
    Object.assign(this, {entry, note});
    this.drawHead();
    this.drawColumns();
    for (const part of this.parts) part.receive(note[part.side][part.part]);
    this.showCopies();
    if (!isMoved) return;
    for (const view of Object.values(this.editors)) view.dispatch({effects: library.refreshImages.of(null)});
    this.screen.onDrawn();
  }

  /** Draws the header and the line about the file, when they changed. A name the user is typing stays. */
  drawHead() {
    const {entry, note, view} = this, side = view === "compare" ? "mine" : view, {path} = note[side], title = titleOf(path);
    const typedTitle = document.activeElement?.matches("[data-title]") && document.activeElement.value;
    if (typedTitle && typedTitle !== title) return;
    const viewButton = (name, label) => `<button type="button" data-act="view" data-view="${name}" aria-pressed="${view === name}">${label}</button>`;
    const isComparable = note.mine && note.ai && (entry.kinds || view !== "mine");
    const views = isComparable ? `<div class="seg" role="group" aria-label="Version">${viewButton("mine", NAME.mine)}${entry.kinds ? viewButton("compare", "Compare") : ""}${viewButton("ai", NAME.ai)}</div>` : "";
    const openTool = isNote(path) ? "" : openToolHTML(this.addressOf(side));
    const moreTool = view === "compare" ? "" : moreToolHTML("note", {side, key: entry.key, title});
    const titleSide = view === "compare" ? "" : side;
    // As in Obsidian, the name of a note stands over its text too, and scrolls with it.
    drawWhenChanged(this.element.querySelector("[data-note-title]"), titleSide && isNote(path) ? `<textarea rows="1" ${titleAttributes(titleSide)}>${escapeHtml(title)}</textarea>` : "");
    drawWhenChanged(this.element.querySelector("[data-head]"), headContentHTML({title, folder: folderOf(path), folderSide: side, titleSide,
      tools: views + (this.isStacked ? "" : this.decisionsHTML()) + openTool + moreTool}));
    drawWhenChanged(this.element.querySelector("[data-story]"), storyHTML(this.screen.model(), entry));
    for (const area of this.element.querySelectorAll("textarea[data-title]")) fit(area);
    this.keepHeadHeight();
  }

  /** The three decisions on a difference: change My KB, ignore it, change AI KB. They show with both versions in view, or with
   * the only one. */
  decisionsHTML() {
    const {entry, note, view} = this;
    return !entry.kinds || entry.left || view !== "compare" && note.mine && note.ai ? "" : decisionsHTML(entry);
  }

  drawOne(content, side, part) {
    const {path, properties} = this.note[side];
    if (!isNote(path)) return this.drawFile(content, side, part);
    content.className = "one";
    content.innerHTML = `<div class="properties">${this.fieldHTML("summary", side)}${this.fieldHTML("aliases", side)}${properties ? this.fieldHTML("properties", side) : ""}</div>` +
      `<div class="body" data-body="${side}"></div>`;
    this.drawBody(content.querySelector("[data-body]"), side, part);
  }

  drawBoth(content) {
    const {note} = this, isText = isNote(note.mine.path);
    const differingFields = isText ? Object.keys(FIELDS).filter(name => !isSame(note.mine[name], note.ai[name])) : [];
    this.element.querySelector(".paper").classList.add("is-comparison");
    content.className = "both";
    content.innerHTML = '<div class="columns" data-columns></div>' +
      differingFields.map(name => `<div class="three">${this.fieldHTML(name, "mine")}<div class="mid" data-copied="${name}"></div>${this.fieldHTML(name, "ai")}</div>`).join("") +
      (isText ? '<div data-comparison></div>' : `<div class="three">${SIDES.map(side => `<div class="body" data-body="${side}"></div>`).join('<div class="mid"></div>')}</div>`);
    this.drawColumns();
    if (!isText) for (const side of SIDES) this.drawFile(content.querySelector(`[data-body="${side}"]`), side);
    else if (library && !this.isStacked) this.drawSideBySide(content.querySelector("[data-comparison]"));
    else this.drawInOneColumn(content.querySelector("[data-comparison]"));
  }

  /** The heads of the two columns, then the name and the folder of the file in each KB when they differ. */
  drawColumns() {
    const columns = this.element.querySelector("[data-columns]"), {entry, note} = this;
    if (!columns) return;
    const menuHTML = side => moreToolHTML("note", {side, key: entry.key, title: `${titleOf(note[side].path)} in ${NAME[side]}`});
    drawWhenChanged(columns, columnHeadsHTML(entry, menuHTML) + placeRowsHTML(this.screen.model(), entry));
  }

  fieldHTML(name, side) {
    const {label, prompt} = FIELDS[name], written = this.note[side][name];
    return `<label class="field ${name} ${side}"><span class="field-name">${label}${inKbHTML(side)}</span><textarea rows="1" data-field="${name}" data-side="${side}" aria-label="${label} in ${NAME[side]}" ` +
      `placeholder="${prompt}"${name === "properties" ? ' spellcheck="false"' : ""}>${escapeHtml(asTyped(name, written))}</textarea></label>`;
  }

  // ---- The parts of the note, each tied to its place on the screen.
  addPart(side, name, show) {
    const onSaved = correctionId => {
      // A note closed while it was saving has no place on the screen for the question.
      if (this.parts.includes(part)) askReason(correctionId, () => this.placeOf(side, name));
      this.screen.onSaved();
    };
    const part = new Part({key: this.entry.key, side, part: name, content: this.note[side][name], show, onSaved});
    this.parts.push(part);
    return part;
  }

  /** The box of the point the user edits in a part: the cursor in the editor, else the whole field. */
  placeOf(side, name) {
    const area = this.element.querySelector(`[data-field="${name}"][data-side="${side}"]`), sideEditor = this.editors[side] || this.editors.alone;
    return area ? area.getBoundingClientRect() : sideEditor?.coordsAtPos(sideEditor.state.selection.main.head);
  }

  partOf(side, name) { return this.parts.find(part => part.side === side && part.part === name); }

  bindFields() {
    for (const area of this.element.querySelectorAll("[data-field]")) {
      this.addPart(area.dataset.side, area.dataset.field, content => { area.value = asTyped(area.dataset.field, content); fit(area); });
    }
    this.showCopies();
  }

  onInput({target}) {
    if (target.matches("textarea")) fit(target);
    const {field, side} = target.dataset;
    if (!field) return;
    this.partOf(side, field).typed(field === "aliases" ? target.value.split(",").map(alias => alias.trim()).filter(Boolean) : target.value);
    this.showCopies();
  }

  /** The copy tools of a field show while its two versions differ. */
  showCopies() {
    for (const middle of this.element.querySelectorAll("[data-copied]")) {
      const name = middle.dataset.copied, [mine, ai] = SIDES.map(side => this.partOf(side, name)?.content);
      drawWhenChanged(middle, isSame(mine, ai) ? "" : partCopyToolsHTML(name, SIDES.find(side => !this.partOf(side, name).content.length)));
    }
  }

  onKey(event) {
    const area = event.target;
    if (area.matches?.(".cm-collapsedLines") && ["Enter", " "].includes(event.key)) {
      event.preventDefault();
      area.click();
      return;
    }
    if (!area.matches?.('[data-title], [data-field]:not([data-field="body"])') || event.isComposing) return;
    if (event.key === "Enter" && area.dataset.field !== "properties") {
      event.preventDefault();
      area.blur();
      this.focusBody(area.dataset.title || area.dataset.side);
    } else if (event.key === "Escape" && area.dataset.title) {
      area.value = titleOf(this.note[area.dataset.title].path);
      if (area.matches("textarea")) fit(area);
      area.blur();
    }
  }

  async rename(area) {
    const side = area.dataset.title, title = titleOf(this.note?.[side]?.path || ""), typedTitle = area.value.replace(/\s+/g, " ").trim();
    if (!title || typedTitle === title) return;
    const isNamed = typedTitle && await this.screen.change("place", {key: this.entry.key, side, name: typedTitle});
    if (!area.isConnected) return;
    // The name of a skill has small letters and hyphens: the saved name replaces the typed one.
    area.value = isNamed ? titleOf(this.note?.[side]?.path || "") || title : title;
    if (area.matches("textarea")) fit(area);
  }

  /** Selects the name, as for a note just created. */
  focusTitle() { (this.element.querySelector("textarea[data-title]") || this.element.querySelector("[data-title]"))?.select(); }

  focusBody(side = "mine") { (this.editors.alone || this.editors[side] || this.element.querySelector('[data-field="body"]') || this.element).focus(); }

  // ---- The body.
  editorOptions(side) {
    // A closed editor still draws once, when it loses the focus: it keeps the last path of its note.
    let latestPath = this.note[side].path;
    const pathOf = () => latestPath = this.note?.[side]?.path ?? latestPath;
    const {screen} = this, part = this.partOf(side, "body") || this.addPart(side, "body", body => putBody(this.editors[side] || this.editors.alone, body));
    const {EditorState, autocompletion, closeBrackets, closeBracketsKeymap, completionKeymap, findBar, keymap} = library, isNameRepeated = this.isNameRepeated();
    const titleNow = () => titleOf(pathOf());
    return {
      label: `Text in ${NAME[side]}`,
      onChange: body => { if (!isReceiving) part.typed(body); },
      onLink: (link, isByKey) => screen.follow(link, side, pathOf(), isByKey),
      onAddress: address => openAddress(address).catch(error => toast(error.message)),
      resolveImage: target => this.imageAddress(side, pathOf(), target),
      onFile: async file => {
        try {
          const {name} = await post("/api/kb/change", {operation: "paste", side, type: file.type, name: file.name, content: await encoded(file)});
          // The editor shows a file once the screen knows that the KB has it.
          await screen.onSaved();
          return name;
        } catch (error) { toast(error.message); return ""; }
      },
      snippets: [library.commentTint, isNameRepeated ? hideRepeatedName(titleNow) : [], screen.snippets(),
        autocompletion({override: [completeLink(screen.model, side)], icons: false}), closeBrackets(),
        findBar({room: this.element.querySelector("[data-find]"), label: this.view === "compare" ? `Find in ${NAME[side]}` : "Find",
          isHidden: ({doc}, position) => isNameRepeated && position < repeatedNameLength(doc.toString(), titleNow())}),
        EditorState.languageData.of(() => [{closeBrackets: {brackets: ["(", "[", "{"]}}]), keymap.of([...completionKeymap, ...closeBracketsKeymap])],
    };
  }

  /** The address of an image a note embeds. The link itself shows for a file the KB lacks. */
  imageAddress(side, note, target) {
    let name = target;
    // The address of an image in HTML or in markdown writes a space as `%20`.
    try { name = decodeURIComponent(target); } catch { /* A name with a percent sign of its own. */ }
    return this.screen.model().hasFile(side, name) ? fileAddress({side, note, target}) : "";
  }

  /** Whether the pane hides a heading that repeats the name: in a comparison, only the one both versions open with. */
  isNameRepeated() {
    if (this.view !== "compare") return true;
    const [headingInMine, headingInAi] = SIDES.map(side => this.note[side].body.slice(0, repeatedNameLength(this.note[side].body, titleOf(this.note[side].path))).trim());
    return headingInMine === headingInAi;
  }

  drawBody(parent, side, part = "") {
    const {body} = this.note[side];
    if (!library) {
      parent.innerHTML = `${NO_NETWORK}<textarea class="plain-body" data-field="body" data-side="${side}" aria-label="Text">${escapeHtml(body)}</textarea>`;
      return;
    }
    const {EditorSelection, EditorState, EditorView, drawMath, noteExtensions, partPosition} = library;
    const view = new EditorView({parent, state: EditorState.create({doc: body, selection: EditorSelection.cursor(repeatedNameLength(body, titleOf(this.note[side].path))),
      extensions: noteExtensions(this.editorOptions(side))})});
    this.editors.alone = view;
    drawMath(view);
    const position = part ? partPosition(body, part) : null;
    if (position !== null) {
      view.dispatch({selection: EditorSelection.cursor(position), effects: EditorView.scrollIntoView(position, {y: "start", yMargin: 72})});
    }
  }

  /** Whether `frameWindow` is the window of an HTML note open here. */
  hasFrame(frameWindow) { return [...this.element.querySelectorAll("iframe")].some(({contentWindow}) => contentWindow === frameWindow); }

  addressOf(side) {
    return fileAddress({side, key: this.entry.key});
  }

  /** Shows a file that is no markdown note. `part` is the id of the element of an HTML note to start from. */
  drawFile(parent, side, part = "") {
    const {path} = this.note[side], address = escapeHtml(this.addressOf(side)), title = escapeHtml(titleOf(path));
    if (isImage(path)) parent.innerHTML = `${inKbHTML(side)}<img class="picture" src="${address}" alt="${title}">`;
    else if (isPage(path) || /\.pdf$/i.test(path)) {
      parent.innerHTML = `${inKbHTML(side)}<iframe class="frame" title="${title}" src="${address}${part && `#${encodeURIComponent(part)}`}"></iframe>`;
      this.element.querySelector(".paper").classList.add("has-frame");
    } else parent.innerHTML = `${inKbHTML(side)}<p class="lead">No preview for this file. Open it in a new tab.</p>`;
  }

  // ---- The comparison side by side.
  drawSideBySide(parent) {
    const {note} = this, isEqual = note.mine.body.trim() === note.ai.body.trim(), {EditorView, MergeView, drawMath, foldUnchanged, noteExtensions} = library;
    const markLater = EditorView.updateListener.of(() => this.markLater());
    const [mineOptions, aiOptions] = SIDES.map(side => ({doc: note[side].body, extensions: [noteExtensions(this.editorOptions(side)), markLater]}));
    this.merge = new MergeView({parent, a: mineOptions, b: aiOptions, gutter: false, revertControls: "b-to-a",
      renderRevertControl: () => { this.markLater(); return create("div", "passage"); }});
    if (!isEqual && !this.unfoldedKey) this.unfoldAt = foldUnchanged(this.merge);
    this.editors = {mine: this.merge.a, ai: this.merge.b};
    this.openedTexts = new Set();
    this.merge.dom.addEventListener("toggle", ({target}) => this.toggleBesides(target), true);
    // The library copies one way at the press; here each button copies its own way, at the click.
    parent.querySelector(".cm-merge-revert").addEventListener("mousedown", event => { event.stopImmediatePropagation(); event.preventDefault(); }, true);
    drawMath(this.merge.a);
    drawMath(this.merge.b);
  }

  /** Opens or closes the same `<details>` of the other version, so the two versions stay side by side. */
  toggleBesides(details) {
    if (!this.merge) return;
    const {a: mineView, b: aiView} = this.merge, views = mineView.dom.contains(details) ? [mineView, aiView] : [aiView, mineView];
    const nameOfDetails = element => element.querySelector("summary")?.textContent;
    const [here, there] = views.map(({contentDOM}) => [...contentDOM.querySelectorAll("details")].filter(element => nameOfDetails(element) === nameOfDetails(details)));
    const counterpart = there[here.indexOf(details)];
    if (counterpart) counterpart.open = details.open;
  }

  markLater() {
    this.marking ||= requestAnimationFrame(() => {
      this.marking = 0;
      this.markPassages();
    });
  }

  /** Marks the tables, the code and the other drawn blocks that differ, since the merge library marks lines alone. Gives each
   * passage its tools. */
  markPassages() {
    if (!this.merge) return;
    const {a: mineView, b: aiView, chunks} = this.merge;
    for (const [view, start, end] of [[mineView, "fromA", "toA"], [aiView, "fromB", "toB"]]) {
      for (const block of view.contentDOM.querySelectorAll(`:scope > :is(${BLOCKS})`)) {
        const {from: blockFrom, to: blockTo} = view.lineBlockAt(view.posAtDOM(block)), isDifferent = chunks.some(chunk => chunk[start] <= blockTo && blockFrom < chunk[end]);
        block.classList.toggle("is-different", isDifferent);
        // A difference inside a closed `<details>` would stay out of sight. It opens once, so the user can close it.
        if (!isDifferent || this.openedTexts.has(block.textContent)) continue;
        this.openedTexts.add(block.textContent);
        for (const details of block.querySelectorAll("details")) details.open = true;
      }
    }
    for (const passage of this.element.querySelectorAll(".passage[data-chunk]")) {
      const {fromA, toA, fromB, toB} = chunks[passage.dataset.chunk] || {};
      const hasText = [[mineView, fromA, toA], [aiView, fromB, toB]].some(([view, start, end]) => view.state.sliceDoc(start, Math.max(start, end - 1)).trim());
      drawWhenChanged(passage, hasText ? copyToolsHTML("passage", fromA === toA ? "mine" : fromB === toB ? "ai" : "", {act: "copy-passage", attributes: {"data-index": passage.dataset.chunk}}) : "");
    }
    // The library aligns the versions while one of them still has its old heights, as when a `<details>` opens in both.
    this.merge.measure();
    if (this.passageToFocus && this.focusPassage(this.passageToFocus)) this.passageToFocus = null;
  }

  focusPassage({index, source}) {
    const tools = [...this.element.querySelectorAll(`[data-act="copy-passage"][data-source="${source}"]`)];
    (tools.find(({dataset}) => Number(dataset.index) >= index) || tools.at(-1))?.focus({preventScroll: true});
    return tools.length > 0;
  }

  // ---- The comparison in one column, to read: the words of My KB alone are struck, and the ones of AI KB alone underlined.
  drawInOneColumn(parent) {
    const {noteLines, createNoteBox, hasMath, loadKatex} = library || PLAIN_DRAWING, {note} = this;
    const isNameRepeated = this.isNameRepeated();
    const [mineText, aiText] = SIDES.map(side => {
      const {body, path} = note[side], n_of_hidden_lines = isNameRepeated ? body.slice(0, repeatedNameLength(body, titleOf(path))).split("\n").length - 1 : 0;
      return new DrawnText(body, noteLines(body, {resolveImage: target => this.imageAddress(side, path, target)}), n_of_hidden_lines);
    });
    const {box, content} = createNoteBox(), changes = differences(mineText.blocks.map(({text}) => text), aiText.blocks.map(({text}) => text));
    this.passages = changes.map(({before, after}) => ({mine: mineText.linesOf(before), ai: aiText.linesOf(after)}));
    this.drawnParts = [];
    let nextBlock = 0, nextBlockOfAi = 0;
    const appendUnchanged = (blockRange, ends) => {
      const elements = mineText.elementsOf(blockRange);
      for (const [index, block] of mineText.blocks.slice(...blockRange).entries()) {
        const shift = aiText.offsetOf(aiText.blocks[nextBlockOfAi + index].from) - mineText.offsetOf(block.from);
        this.drawnParts.push({element: block.element, shiftBySide: {mine: 0, ai: shift}});
      }
      content.append(...(this.unfoldedKey ? elements : unchangedElements(elements, ends)));
    };
    for (const [index, {before: [mineFrom, mineTo], after: [, aiTo]}] of changes.entries()) {
      appendUnchanged([nextBlock, mineFrom], {isFirst: !index});
      content.append(this.passageElement(index, mineText, aiText));
      [nextBlock, nextBlockOfAi] = [mineTo, aiTo];
    }
    appendUnchanged([nextBlock, mineText.blocks.length], {isFirst: !changes.length, isLast: true});
    parent.className = "one-column";
    parent.innerHTML = (library ? "" : NO_NETWORK) + (changes.length ? `<p class="legend"><del class="k-gone">Only in ${NAME.mine}</del> <ins class="k-came">Only in ${NAME.ai}</ins></p>` : "");
    parent.append(box);
    // A formula shows as written until its library is here.
    if (!window.katex && SIDES.some(side => hasMath(note[side].body))) loadKatex().then(() => {
      if (!parent.isConnected || !window.katex) return;
      this.drawInOneColumn(parent);
      this.screen.onDrawn();
    }).catch(() => {});
  }

  passageElement(index, mineText, aiText) {
    const passage = this.passages[index], {mine, ai} = passage, element = create("section", "difference");
    const [mineLines, aiLines] = [mineText.elementsBetween(mine), aiText.elementsBetween(ai)];
    const hasText = lines => lines.some(line => !line.matches(".k-md-blank"));
    element.append(...mergeLines(mineLines, aiLines));
    this.drawnParts.push(...[...element.children].flatMap(line => {
      const partOf = (drawn, side) => ({element: drawn, shiftBySide: {[side]: 0}, passage});
      return aiLines.includes(line) ? [partOf(line, "ai"), ...[...line.querySelectorAll(".k-gone")].map(removed => partOf(removed, "mine"))] : [partOf(line, "mine")];
    }));
    element.insertAdjacentHTML("beforeend", `<div class="difference-tools">${copyToolsHTML("passage", !hasText(mineLines) ? "mine" : !hasText(aiLines) ? "ai" : "",
      {act: "copy-passage", attributes: {"data-index": index}})}</div>`);
    return element;
  }

  // ---- Copying a passage.
  /** Copies to the other side the passage beside `button`, from the side it names. */
  async copyPassage({dataset: {source, index}}) {
    await this.flush();
    const passageChange = this.merge ? this.changeOfChunk(source, this.merge.chunks[index]) : this.changeOfLines(source, this.passages[index]);
    if (!passageChange) return;
    if (this.merge) this.passageToFocus = {index: Number(index), source};
    this.unfoldedKey = this.entry.key;
    await this.screen.change("copy_passage", {key: this.entry.key, source, ...passageChange});
  }

  changeOfChunk(source, chunk) {
    if (!chunk) return null;
    const [sourceView, targetView] = source === "mine" ? [this.merge.a, this.merge.b] : [this.merge.b, this.merge.a];
    const [start, end, toStart, toEnd] = source === "mine" ? [chunk.fromA, chunk.toA, chunk.fromB, chunk.toB] : [chunk.fromB, chunk.toB, chunk.fromA, chunk.toA];
    const base = targetView.state.doc.toString();
    // A passage ends with its line break, except at the end of the note.
    let passage = sourceView.state.sliceDoc(start, Math.max(start, end - 1));
    if (start !== end && toEnd <= base.length) passage += "\n";
    return {before: base.slice(0, toStart), passage, after: base.slice(Math.min(base.length, toEnd)), base};
  }

  changeOfLines(source, passageLines) {
    if (!passageLines) return null;
    const base = this.note[otherSide(source)].body, [from, to] = passageLines[otherSide(source)], targetLines = linesWithBreaks(base);
    const before = targetLines.slice(0, from).join(""), after = targetLines.slice(to).join("");
    let passage = linesWithBreaks(this.note[source].body).slice(...passageLines[source]).join("");
    if (passage && before && !before.endsWith("\n")) passage = `\n${passage}`;
    if (passage && after && !passage.endsWith("\n")) passage += "\n";
    return {before, passage, after, base};
  }

  drawBacklinks(paper) {
    const model = this.screen.model(), side = this.view === "ai" ? "ai" : "mine";
    const entries = (this.note[side].linking_keys || []).map(key => model.entryByKey.get(key)).filter(entry => entry && entry !== this.entry);
    if (!entries.length) return;
    paper.insertAdjacentHTML("beforeend", `<section class="backlinks"><h3>Backlinks</h3><ul class="tree">${
      entries.map(entry => rowHTML(model, entry, {side, kinds: this.screen.kinds()})).join("")}</ul></section>`);
  }
}

// ---- The text of a side in the comparison in one column.
const BLOCKS = ".k-md-pre, .k-md-table-wrap, .k-md-math-display, .k-md-image-block, .k-md-frame, .k-md-html";
const linesWithBreaks = body => body.split(/(?<=\n)/);

/** The drawing without a network: the markdown as written. */
const PLAIN_DRAWING = {
  noteLines: plainLines,
  hasMath: () => false,
  createNoteBox() {
    const box = create("div", "is-plain");
    return {box, content: box};
  },
};

/** One version of a note, drawn: its `elements`, one for each line, table or block of code, and among them its `blocks`, the ones
 * with some text. A range of blocks or of lines is `[from, to]`, the end left out. */
class DrawnText {
  constructor(body, elements, n_of_hidden_lines) {
    const lines = body.split("\n");
    this.n_of_lines = lines.length;
    this.lineOffsets = [0];
    for (const line of lines) this.lineOffsets.push(this.lineOffsets.at(-1) + line.length + 1);
    this.elements = elements.map(element => {
      const from = Number(element.dataset.line) - 1, to = Number(element.dataset.last ?? element.dataset.line);
      return {element, from, to, text: lines.slice(from, to).join("\n").trimEnd()};
    }).filter(({from}) => from >= n_of_hidden_lines);
    this.blocks = this.elements.filter(({text}) => text);
  }

  /** The position in the text of the start of a line. */
  offsetOf(line) { return this.lineOffsets[line]; }

  /** The lines of a range of blocks, with the blank lines around them. */
  linesOf([first, end]) { return [this.blocks[first - 1]?.to ?? this.elements[0]?.from ?? 0, this.blocks[end]?.from ?? this.n_of_lines]; }

  elementsBetween([from, to]) { return this.elements.filter(drawn => drawn.from >= from && drawn.from < to).map(({element}) => element); }

  elementsOf([first, end]) { return first < end ? this.elementsBetween([this.blocks[first].from, this.blocks[end - 1].to]) : []; }
}

const N_OF_LINES_AROUND = 2, FEWEST_FOLDED_LINES = 4;

/** The elements both versions share, with a long stretch of them folded away from the passages that differ. */
function unchangedElements(elements, {isFirst = false, isLast = false}) {
  const start = isFirst ? 0 : N_OF_LINES_AROUND, end = isLast ? elements.length : elements.length - N_OF_LINES_AROUND, foldedElements = elements.slice(start, Math.max(start, end));
  const n_of_folded = foldedElements.filter(element => !element.matches(".k-md-blank")).length;
  if (n_of_folded < FEWEST_FOLDED_LINES || isFirst && isLast) return elements;
  const details = create("details", "unchanged");
  details.innerHTML = `<summary>${CHEVRON}${plural(n_of_folded, "unchanged line")}</summary>`;
  details.append(...foldedElements);
  return [...elements.slice(0, start), details, ...elements.slice(end)];
}

// ---- The pieces of the pane.
const NO_NETWORK = '<div class="no-network"><p>The editor needs a network. This is the note as plain text.</p><button type="button" class="btn" data-act="reload">Try again</button></div>';

const asTyped = (name, content) => name === "aliases" ? content.join(", ") : content;

/** A text area as tall as its text. */
function fit(area) {
  area.style.height = "0";
  area.style.height = `${area.scrollHeight + area.offsetHeight - area.clientHeight}px`;
}

const drawnHTML = new WeakMap();
/** Puts `html` in `element` unless it is there already, so that a new reading of the KB leaves the controls in peace. */
function drawWhenChanged(element, html) {
  if (drawnHTML.get(element) === html) return;
  drawnHTML.set(element, html);
  keepFocus(element, () => { element.innerHTML = html; });
  drawTools(element);
}

const titleAttributes = side => `data-title="${side}" spellcheck="false" autocomplete="off" aria-label="Name"`;

/** The folders of a file, as in Obsidian: `Trading / Risk /`. In a KB, the side `folderSide`, each one leads to its row of the tree. */
const foldersHTML = (folder, folderSide) => folder.split("/").filter(Boolean).map((name, index, names) => {
  const attributes = folderSide && ` type="button" data-act="show-folder" data-path="${escapeHtml(names.slice(0, index + 1).join("/"))}" data-side="${folderSide}"`;
  return `<${folderSide ? "button" : "span"} class="crumb"${attributes}>${escapeHtml(name)}</${folderSide ? "button" : "span"}><span class="slash" aria-hidden="true">/</span>`;
}).join("");

/** The content of a pane's header: the arrows, the folders, the name and the tools. With a `titleSide` the user edits the name of that side. */
const headContentHTML = ({title, folder = "", folderSide = "", titleSide = "", tools = ""}) => `${BACK}${stepsHTML()}<div class="crumbs">${foldersHTML(folder, folderSide)}` +
  `<h2>${titleSide ? `<input ${titleAttributes(titleSide)} size="${Math.max(title.length, 1)}" value="${escapeHtml(title)}">` : escapeHtml(title)}</h2></div>${tools}`;

export const paneHeadHTML = head => `<header class="panehead"><div class="head">${headContentHTML(head)}</div></header>`;

const openToolHTML = address => `<a data-tool="open" href="${escapeHtml(address)}" target="_blank" rel="noopener"></a>`;

/** The name of a side's KB beside its part, where the two versions stand one under the other. */
const inKbHTML = side => `<span class="in-kb ${side}">${NAME[side]}</span>`;

/** The two tools between the versions of a part of a note, each to make one KB match the other. Where the KB `emptySide` lacks
 * the part, the match is to delete it. */
const copyToolsHTML = (what, emptySide, {act, attributes}) => ["ai", "mine"].map(source => {
  const target = otherSide(source), isDeletion = source === emptySide, action = isDeletion ? "delete" : target === "mine" ? "toMine" : "toAi";
  return toolHTML(action, {act, className: target === "mine" ? "take" : "send", name: isDeletion ? `Delete from ${NAME[target]}` : `Copy to ${NAME[target]}`,
    label: isDeletion ? `Delete the ${what} from ${NAME[target]}` : `Copy the ${what} to ${NAME[target]}`, attributes: {"data-source": source, ...attributes}});
}).join("");

const partCopyToolsHTML = (part, emptySide = "") => copyToolsHTML(FIELDS[part]?.label.toLowerCase() || part, emptySide, {act: "copy-part", attributes: {"data-part": part}});

/** The line under the header about a file that only one KB has, that the user ignores or that the agent never reads. */
function storyHTML(model, entry) {
  if (entry.private) return `<p>${iconHTML("lock")}Private: left out of the agent's searches and AI KB.</p>`;
  if (entry.left) return `<p>Ignored until ${NAME.mine} or ${NAME.ai} changes.</p><button type="button" class="btn" data-act="stop-ignoring">Stop ignoring</button>`;
  return entry.kinds?.single ? `<p>${singleStory(model, entry)}.</p>` : "";
}

/** The buttons of the three decisions on a file or a folder. A note the user has just written needs no button that deletes it
 * beside its name: its menu has one. */
function decisionsHTML({mine, ai, kinds}) {
  const pathBySide = {mine, ai}, isWrittenByUser = !ai && kinds.single === "mine", differingKinds = Object.keys(kinds);
  const placeVerb = differingKinds.every(kind => PLACE_KINDS.includes(kind))
    && (kinds.name && kinds.folder ? "Rename and move in" : kinds.name ? "Rename in" : "Move in");
  // The button that makes one KB match the other.
  const labelFor = side => !pathBySide[otherSide(side)] ? `Delete from ${NAME[side]}`
    : pathBySide[side] ? `${placeVerb || "Copy to"} ${NAME[side]}` : `Add to ${NAME[side]}`;
  return `<div class="decisions">${isWrittenByUser ? "" : `<button type="button" class="btn" data-act="decide" data-source="ai">${labelFor("mine")}</button>`}` +
    `<button type="button" class="btn quiet" data-act="ignore">Ignore</button>` +
    `<button type="button" class="btn" data-act="decide" data-source="mine">${labelFor("ai")}</button></div>`;
}

/** The heads of the two columns: each KB with the changes its owner made to the file or the folder. */
function columnHeadsHTML({kinds = {}}, menuHTML = () => "") {
  const headHTML = side => {
    const changes = Object.entries(kinds).filter(([kind, author]) => kind !== "single" && [side, "both"].includes(author)).map(([kind]) => CHANGE_BY_PLACE_KIND[kind] || "edited");
    return `<div class="who ${side}">${NAME[side]}${changes.length ? `<span class="tag">${[...new Set(changes)].join(", ")}</span>` : ""}${menuHTML(side)}</div>`;
  };
  return `<div class="three heads">${headHTML("mine")}<div class="mid"></div>${headHTML("ai")}</div>`;
}

/** The two names of a renamed file or folder and the two folders of a moved one, with the parts that differ marked. Each has its
 * own copy tools when the button in the header copies something else too. */
function placeRowsHTML(model, entry) {
  const {kinds = {}} = entry, isCopiedAlone = Object.keys(kinds).length > 1;
  const written = (text, textThere) => text === textThere ? escapeHtml(text) : `<mark>${escapeHtml(text)}</mark>`;
  const folderHTML = (folder, folderThere) => {
    const folderNamesThere = folderThere.split("/");
    return folder ? folder.split("/").map((folderName, index) => written(folderName, folderNamesThere[index])).join('<span class="slash">/</span>') : "<mark>Root folder</mark>";
  };
  const rowOf = (kind, label, contentHTML) => {
    const sideHTML = side => `<div class="place ${side}"><span class="field-name">${label}${inKbHTML(side)}</span><p>${contentHTML(side)}</p></div>`;
    return kinds[kind] ? `<div class="three">${sideHTML("mine")}<div class="mid">${isCopiedAlone ? partCopyToolsHTML(kind) : ""}</div>${sideHTML("ai")}</div>` : "";
  };
  return rowOf("name", "Name", side => written(...model.namesOf(entry, side))) + rowOf("folder", "Folder", side => folderHTML(...model.foldersOf(entry, side)));
}

/** The pane of a folder that the other KB has under another name or in another folder. */
export function folderPaneHTML(model, entry, kinds) {
  const filesInside = entry.keys.map(key => model.entryByKey.get(key)).filter(Boolean).map(fileEntry => rowHTML(model, fileEntry, {side: "mine", kinds}));
  return paneHeadHTML({title: nameOf(entry.mine), folder: folderOf(entry.mine), tools: entry.left ? "" : decisionsHTML(entry)}) +
    `<div class="paper is-comparison">${entry.left ? `<div class="story">${storyHTML(model, entry)}</div>` : ""}<div class="both">${columnHeadsHTML(entry)}${placeRowsHTML(model, entry)}</div>` +
    `<section class="backlinks"><h3>${plural(filesInside.length, "file")} inside</h3><ul class="tree">${filesInside.join("")}</ul></section></div>`;
}

/** The pane of a page of a project. */
export function pagePaneHTML({title, type, address}, project) {
  const source = `/pages/${address.split("/").map(encodeURIComponent).join("/")}`;
  return paneHeadHTML({title, folder: `${project.name}/${type}`, tools: `${openToolHTML(source)}<button type="button" class="btn primary" data-act="move-page">Move to ${NAME.mine}</button>`}) +
    `<div class="paper has-frame"><iframe class="frame" title="${escapeHtml(title)}" src="${escapeHtml(source)}"></iframe></div>`;
}
