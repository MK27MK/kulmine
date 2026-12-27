// The open file of the knowledge base (KB) screen: the user's version and the agent's side by side, or one of the two. Every
// part of a note (name, summary, aliases, other properties, body) is edited here and saves itself while the user types.
import {EditorSelection, EditorState, EditorView, drawMath, editorPackage, keymap, noteExtensions, partPosition, refreshImages}
  from "/note_editor.js";
import {askReason} from "/reason_menu.js";
import {escapeHtml, post, toast} from "/shared.js";
import {iconHTML} from "/actions.js";
import {BACK, folderOf, nameOf} from "/tree.js";
import {NAME, isImage, isNote, isPage, otherSide, rowHTML, titleOf} from "/kb_tree.js";

const [{MergeView}, {autocompletion, closeBrackets, closeBracketsKeymap, completionKeymap}, {search, searchKeymap}] = await Promise.all([
  editorPackage("@codemirror/merge@6.12.1"), editorPackage("@codemirror/autocomplete@6.20.4"), editorPackage("@codemirror/search@6.7.3")]);

const SAVE_DELAY_MS = 500;
const RETRY_DELAY_MS = 5000;
const SIDES = ["mine", "ai"];
const FIELDS = {summary: "Summary", aliases: "Aliases", properties: "Other properties"};
const isSame = (first, second) => JSON.stringify(first) === JSON.stringify(second);

/** The address of a file of one side: the one of `key`, or the one that the note at `note` embeds as `target`. */
export const fileAddress = parameters => `/api/kb/file?${new URLSearchParams(parameters)}`;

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
      this.base = isSame(this.content, sent) ? saved : sent;
      if (!this.isPending && !isSame(saved, sent)) this.show(this.content = saved);
      this.onSaved(correction);
    } catch (error) {
      toast(`Not saved yet: ${error.message}`);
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
  const shown = view.state.doc.toString();
  if (shown === body) return;
  let start = 0, end = 0;
  const shortest = Math.min(shown.length, body.length);
  while (start < shortest && shown[start] === body[start]) start++;
  while (end < shortest - start && shown.at(-1 - end) === body.at(-1 - end)) end++;
  isReceiving = true;
  try { view.dispatch({changes: {from: start, to: shown.length - end, insert: body.slice(start, body.length - end)}}); }
  finally { isReceiving = false; }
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
      const link = isAlone ? title : path.replace(/\.md$/i, "");
      view.dispatch({changes: {from: start, to: end, insert: link + (close ? "]]" : "")}, selection: EditorSelection.cursor(start + link.length + 2)});
    }};
  })};
};

const encoded = file => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(",") + 1));
  reader.onerror = () => reject(reader.error);
  reader.readAsDataURL(file);
});

/** The pane of the open file. `screen` gives `model()`, `kinds()`, `snippets()`, and follows the user: `follow(link, side,
 * path, isByKey)`, `change(operation, parameters)`, `onSaved()`. */
export class NotePane {
  constructor(element, screen) {
    Object.assign(this, {element, screen, parts: [], editors: {}, merge: null, note: null, view: "mine"});
    addEventListener("pagehide", () => { for (const part of this.parts) if (part.isPending) part.send({keepalive: true}); });
    element.addEventListener("input", event => this.onInput(event));
    element.addEventListener("focusout", event => { if (event.target.matches("[data-title]")) this.rename(event.target); });
    element.addEventListener("keydown", event => this.onKey(event));
  }

  get isPending() { return this.parts.some(part => part.isPending); }

  /** A number that grows with each save: a reading of the note begun before one is out of date after it. */
  get n_of_saves() { return this.parts.reduce((total, part) => total + part.n_of_saves + Number(part.isPending), 0); }

  /** Follows the open note to its new key. */
  follow(key) { for (const part of this.parts) part.key = key; }

  /** Saves the parts the user typed in. */
  flush() { return Promise.all(this.parts.map(part => part.save())); }

  close() {
    this.flush();
    this.merge?.destroy();
    this.editors.alone?.destroy();
    Object.assign(this, {parts: [], editors: {}, merge: null, note: null});
  }

  // ---- Drawing.
  /** Shows the file of `entry`, whose two versions are in `note`, in the view `mine`, `ai` or `compare`. */
  open(entry, note, view, {part = ""} = {}) {
    const isWriting = Boolean(document.activeElement?.closest(".cm-editor") && this.element.contains(document.activeElement));
    this.close();
    const shownSide = view === "compare" ? null : note[view] ? view : otherSide(view);
    Object.assign(this, {entry, note, view: shownSide || view});
    this.element.innerHTML = `<div class="panehead"></div><div class="paper"></div>`;
    this.drawHead();
    const paper = this.element.querySelector(".paper");
    if (shownSide) this.drawOne(paper, shownSide, part);
    else this.drawBoth(paper);
    for (const area of this.element.querySelectorAll("textarea")) fit(area);
    this.drawLinkingNotes(paper, shownSide || (note.mine ? "mine" : "ai"));
    if (isWriting) (this.editors.alone || this.editors.mine)?.focus();
  }

  /** Takes a new reading of the same file, leaving the parts the user is typing in. */
  receive(entry, note) {
    const shape = ({mine, ai}) => JSON.stringify([!mine, !ai, mine?.is_page]), placesBefore = this.places;
    const isFile = !isNote(note.mine?.path || note.ai?.path);
    if (shape(note) !== shape(this.note) || isFile && !isSame(note, this.note)) {
      if (!this.isPending) this.open(entry, note, this.view);
      return;
    }
    Object.assign(this, {entry, note});
    this.drawHead();
    if (JSON.stringify(placesBefore) !== JSON.stringify(this.places)) this.drawPlaces();
    for (const part of this.parts) part.receive(note[part.side][part.part]);
    this.showCopies();
  }

  get places() { return [this.note?.mine?.path, this.note?.ai?.path]; }

  /** Draws the names and the folders, and leaves the body alone: the user can be typing there while a rename ends. */
  drawPlaces() {
    const element = this.element.querySelector("[data-places]");
    if (element.contains(document.activeElement) && document.activeElement.matches("[data-title]")) return;
    const isMoved = this.note.mine && this.note.ai && Boolean(this.entry.kinds?.place);
    element.innerHTML = this.view === "compare" ? this.columnHead("mine") + middleHTML("place", isMoved) + this.columnHead("ai") : this.columnHead(this.view);
    for (const area of element.querySelectorAll("textarea")) fit(area);
  }

  drawHead() {
    const {entry, note, view} = this;
    const button = (side, label) => `<button type="button" data-view="${side}" aria-pressed="${view === side}"${side !== "compare" && !note[side] ? " disabled" : ""}>${label}</button>`;
    const views = this.screen.model().state.has_agent && !entry.private
      ? `<div class="seg" role="group" aria-label="View">${button("mine", NAME.mine)}${button("compare", "Compare")}${button("ai", NAME.ai)}</div>` : "";
    const isDifferent = Boolean(entry.kinds);
    const status = entry.private ? "Private: no session reads it" : !views ? "" : !isDifferent ? "Same in both" : entry.left ? "Left different" : view === "compare" ? "" : storyOf(note, entry);
    const path = note[view === "ai" ? "ai" : "mine"]?.path || note.ai?.path;
    const openLink = isNote(path) ? "" : `<a class="k-tool" href="${escapeHtml(this.addressOf(note.mine && view !== "ai" ? "mine" : "ai"))}" target="_blank" rel="noopener" ` +
      `data-tip="Open in its own tab" aria-label="Open in its own tab">${iconHTML("open")}</a>`;
    const head = BACK + views + `<span class="what">${status}</span>${openLink}${isDifferent && !entry.left ? decisionsHTML(note, entry.kinds.single) : ""}`;
    const element = this.element.querySelector(".panehead");
    if (element.dataset.drawn === head) return;
    element.dataset.drawn = head;
    element.innerHTML = head;
  }

  drawOne(paper, side, part) {
    const {note} = this, here = note[side];
    paper.innerHTML = '<div data-places></div>' + (isNote(here.path)
      ? `<div class="index">${this.fieldCell("summary", side)}${this.fieldCell("aliases", side)}${here.properties ? this.fieldCell("properties", side) : ""}</div>` : "")
      + `<div class="body" data-body="${side}"></div>`;
    this.drawPlaces();
    this.bindFields();
    this.drawBody(paper.querySelector("[data-body]"), side, part);
  }

  drawBoth(paper) {
    const {note} = this, inBoth = note.mine && note.ai, isText = isNote((note.mine || note.ai).path);
    const alone = note.mine || note.ai;
    const fields = !isText ? [] : Object.keys(FIELDS).filter(name => inBoth ? !isSame(note.mine[name], note.ai[name]) : alone[name]?.length);
    paper.innerHTML = '<div class="row three" data-places></div>' +
      fields.map(name => `<div class="row three index-row">${this.fieldCell(name, "mine")}${middleHTML(name, inBoth)}${this.fieldCell(name, "ai")}</div>`).join("") +
      (inBoth && isText ? `<div class="merge"></div>`
        : `<div class="row three">${SIDES.map(side => `<div class="cell body" data-body="${side}"></div>`).join('<div class="mid"></div>')}</div>`);
    this.drawPlaces();
    this.bindFields();
    if (inBoth && isText) return this.drawMerge(paper.querySelector(".merge"));
    for (const side of SIDES) if (note[side]) this.drawBody(paper.querySelector(`[data-body="${side}"]`), side);
  }

  columnHead(side) {
    const {entry, note} = this, here = note[side], there = note[otherSide(side)];
    const isCompared = this.view === "compare";
    const isEdited = isCompared && Object.entries(entry.kinds || {}).some(([kind, author]) => kind !== "single" && [side, "both"].includes(author));
    const who = !this.screen.model().state.has_agent ? "" : `<div class="who ${side}">${NAME[side]}${isEdited ? '<span class="tag">edited</span>' : ""}</div>`;
    if (!here) {
      return `<div class="cell head">${who}<h2 class="gone">Not here</h2><p class="path">${storyOf(note, entry)}</p></div>`;
    }
    const title = titleOf(here.path), isRenamed = isCompared && there && titleOf(there.path) !== title;
    const folderThere = isCompared && there ? this.screen.model().translated(folderOf(there.path), otherSide(side)) : "";
    return `<div class="cell head">${who}<div class="titlebar"><h2${isRenamed ? ' class="renamed"' : ""}><textarea rows="1" data-title="${side}" spellcheck="false" aria-label="Name, ${NAME[side]}">${escapeHtml(title)}</textarea></h2>` +
      `<button type="button" class="k-tool" data-menu="note" data-entry="${escapeHtml(entry.key)}" data-path="" data-side="${side}" aria-haspopup="menu" aria-label="Actions on ${escapeHtml(title)}">${iconHTML("more")}</button></div>` +
      `<p class="path">${pathHTML(folderOf(here.path), folderThere)}</p></div>`;
  }

  fieldCell(name, side) {
    if (!this.note[side]) return '<div class="cell"></div>';
    const written = this.note[side][name];
    return `<div class="cell"><label class="field ${side}"><span>${FIELDS[name]}</span><textarea rows="1" data-field="${name}" data-side="${side}" ` +
      `placeholder="None"${name === "properties" ? ' class="code" spellcheck="false"' : ""}>${escapeHtml(asTyped(name, written))}</textarea></label></div>`;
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

  /** The box of the point the user edits in a part: the cursor in the body, else the whole field. */
  placeOf(side, name) {
    if (name !== "body") return this.element.querySelector(`[data-field="${name}"][data-side="${side}"]`)?.getBoundingClientRect();
    const sideEditor = this.editors[side] || this.editors.alone;
    return sideEditor?.coordsAtPos(sideEditor.state.selection.main.head);
  }

  partOf(side, name) { return this.parts.find(part => part.side === side && part.part === name); }

  bindFields() {
    for (const area of this.element.querySelectorAll("[data-field]")) {
      this.addPart(area.dataset.side, area.dataset.field, content => { area.value = asTyped(area.dataset.field, content); fit(area); });
    }
  }

  onInput({target}) {
    if (target.matches("textarea")) fit(target);
    const {field, side} = target.dataset;
    if (!field) return;
    this.partOf(side, field).typed(field === "aliases" ? target.value.split(",").map(alias => alias.trim()).filter(Boolean) : target.value);
    this.showCopies();
  }

  /** A copy button shows while the two versions of its part differ. */
  showCopies() {
    for (const middle of this.element.querySelectorAll("[data-copied]")) {
      const [mine, ai] = SIDES.map(side => this.partOf(side, middle.dataset.copied)?.content);
      if (middle.dataset.copied !== "place") middle.classList.toggle("is-same", isSame(mine, ai));
    }
  }

  onKey(event) {
    const area = event.target;
    if (!area.matches?.("[data-title], [data-field]") || event.isComposing) return;
    if (event.key === "Enter" && area.dataset.field !== "properties") {
      event.preventDefault();
      if (area.dataset.title) (this.editors[area.dataset.title] || this.editors.alone)?.focus();
      area.blur();
      if (area.dataset.title) (this.editors[area.dataset.title] || this.editors.alone)?.focus();
    } else if (event.key === "Escape" && area.dataset.title) {
      area.value = titleOf(this.note[area.dataset.title].path);
      fit(area);
      area.blur();
    }
  }

  async rename(area) {
    const side = area.dataset.title, title = titleOf(this.note?.[side]?.path || ""), typedTitle = area.value.replace(/\s+/g, " ").trim();
    if (!title || typedTitle === title) return;
    if (typedTitle && await this.screen.change("place", {key: this.entry.key, side, name: typedTitle})) return;
    if (!area.isConnected) return;
    area.value = title;
    fit(area);
  }

  /** Selects the name, as for a note just created. */
  focusTitle() { this.element.querySelector("[data-title]")?.select(); }

  // ---- The body.
  editorOptions(side) {
    // A closed editor still draws once, when it loses the focus: it keeps the last path of its note.
    let latestPath = this.note[side].path;
    const pathOf = () => latestPath = this.note?.[side]?.path ?? latestPath;
    const {screen} = this, part = this.partOf(side, "body") || this.addPart(side, "body", body => putBody(this.editors[side] || this.editors.alone, body));
    return {
      label: `${titleOf(pathOf())}, ${NAME[side]}`,
      onChange: body => { if (!isReceiving) part.typed(body); },
      onLink: (link, isByKey) => screen.follow(link, side, pathOf(), isByKey),
      onAddress: address => window.open(address, "_blank", "noopener"),
      // The link itself shows for a file the KB lacks.
      resolveImage: target => screen.model().hasFile(side, target) ? fileAddress({side, note: pathOf(), target}) : "",
      onFile: async file => {
        try {
          const {name} = await post("/api/kb/change", {operation: "paste", side, type: file.type, name: file.name, content: await encoded(file)});
          // The editor shows a file once the screen knows that the KB has it.
          await screen.onSaved();
          return name;
        } catch (error) { toast(error.message); return ""; }
      },
      snippets: [screen.snippets(), autocompletion({override: [completeLink(screen.model, side)], icons: false}), search({top: true}), closeBrackets(),
        EditorState.languageData.of(() => [{closeBrackets: {brackets: ["(", "[", "{"]}}]), keymap.of([...completionKeymap, ...closeBracketsKeymap, ...searchKeymap])],
    };
  }

  drawBody(parent, side, part = "") {
    const {path, body} = this.note[side];
    if (!isNote(path)) return this.drawFile(parent, side, path);
    const view = new EditorView({parent, state: EditorState.create({doc: body, extensions: noteExtensions(this.editorOptions(side))})});
    this.editors.alone = view;
    drawMath(view);
    const position = part ? partPosition(body, part) : null;
    if (position !== null) {
      view.dispatch({selection: EditorSelection.cursor(position), effects: EditorView.scrollIntoView(position, {y: "start", yMargin: 72})});
    }
  }

  addressOf(side) {
    return fileAddress({side, key: this.entry.key});
  }

  drawFile(parent, side, path) {
    if (isImage(path)) {
      parent.innerHTML = `<img class="picture" src="${escapeHtml(this.addressOf(side))}" alt="${escapeHtml(titleOf(path))}">`;
    } else if (isPage(path) || /\.pdf$/i.test(path)) {
      parent.innerHTML = `<iframe class="frame" title="${escapeHtml(titleOf(path))}" src="${escapeHtml(this.addressOf(side))}"></iframe>`;
    } else parent.innerHTML = `<p class="lead">This kind of file opens in its own app.</p>`;
  }

  drawMerge(parent) {
    const {note} = this, isEqual = note.mine.body.trim() === note.ai.body.trim();
    const [mineOptions, aiOptions] = SIDES.map(side => ({doc: note[side].body, extensions: noteExtensions(this.editorOptions(side))}));
    this.merge = new MergeView({parent, a: mineOptions, b: aiOptions, gutter: false, revertControls: "b-to-a", renderRevertControl: passageButtons,
      ...(isEqual ? {} : {collapseUnchanged: {margin: 2, minSize: 6}})});
    this.editors = {mine: this.merge.a, ai: this.merge.b};
    // The library copies one way at the press; here each button copies its own way, at the click.
    parent.querySelector(".cm-merge-revert").addEventListener("mousedown", event => { event.stopImmediatePropagation(); event.preventDefault(); }, true);
    drawMath(this.merge.a);
    drawMath(this.merge.b);
  }

  /** Copies to the other side the passage beside `button`, from the side it names. */
  async copyPassage(button) {
    const source = button.dataset.passage, index = Number(button.closest("[data-chunk]").dataset.chunk);
    await this.flush();
    const chunk = this.merge?.chunks[index];
    if (!chunk) return;
    const [sourceView, targetView] = source === "mine" ? [this.merge.a, this.merge.b] : [this.merge.b, this.merge.a];
    const [start, end, toStart, toEnd] = source === "mine" ? [chunk.fromA, chunk.toA, chunk.fromB, chunk.toB] : [chunk.fromB, chunk.toB, chunk.fromA, chunk.toA];
    const base = targetView.state.doc.toString();
    // A passage ends with its line break, except at the end of the note.
    let passage = sourceView.state.sliceDoc(start, Math.max(start, end - 1));
    if (start !== end && toEnd <= base.length) passage += "\n";
    await this.screen.change("copy_passage", {key: this.entry.key, source, before: base.slice(0, toStart), passage, after: base.slice(Math.min(base.length, toEnd)), base});
  }

  drawLinkingNotes(paper, side) {
    const model = this.screen.model();
    const entries = (this.note[side]?.linking_keys || []).map(key => model.entryByKey.get(key)).filter(entry => entry && entry !== this.entry);
    if (!entries.length) return;
    paper.insertAdjacentHTML("beforeend", `<section class="linking"><h3>Linking notes</h3><ul class="tree">${
      entries.map(entry => rowHTML(entry, {side, kinds: this.screen.kinds()})).join("")}</ul></section>`);
  }

  refreshImages() {
    for (const view of Object.values(this.editors)) view.dispatch({effects: refreshImages.of(null)});
  }

  focusBody() { (this.editors.alone || this.editors.mine)?.focus(); }
}

// ---- The pieces of the pane.
const asTyped = (name, content) => name === "aliases" ? content.join(", ") : content;

/** A text area as tall as its text. */
function fit(area) {
  area.style.height = "0";
  area.style.height = `${area.scrollHeight}px`;
}

const copyButton = (source, attribute, what) => {
  const [className, target, icon] = source === "ai" ? ["take", NAME.mine, iconHTML("toMine")] : ["send", NAME.ai, iconHTML("toAi")];
  return `<button type="button" class="k-tool ${className}" ${attribute} data-tip="Copy to ${target}" aria-label="Copy the ${what} to ${target}">${icon}</button>`;
};

const middleHTML = (name, isDifferent) => `<div class="mid" data-copied="${name}">${isDifferent
  ? copyButton("ai", `data-copy="${name}" data-source="ai"`, name) + copyButton("mine", `data-copy="${name}" data-source="mine"`, name) : ""}</div>`;

function passageButtons() {
  const buttons = document.createElement("div");
  buttons.className = "passage";
  buttons.innerHTML = copyButton("ai", 'data-passage="ai"', "passage") + copyButton("mine", 'data-passage="mine"', "passage");
  return buttons;
}

/** The reason why only one KB has a note, "" when both do. */
function storyOf({mine, ai}, {kinds}) {
  if (mine && ai) return "";
  const author = kinds?.single, isDeletion = author === (mine ? "ai" : "mine");
  return `${author === "ai" ? "The agent" : "You"} ${isDeletion ? "deleted" : "added"} it`;
}

/** The three decisions on a difference: change My KB, leave both, change AI KB. `author` is the side that added or deleted a
 * note only one KB has. */
function decisionsHTML(note, author) {
  // The label of the button that makes one KB match the other.
  const labelFor = side => !note[otherSide(side)] ? `Delete from ${NAME[side]}${author === otherSide(side) ? " too" : ""}`
    : note[side] ? `Copy to ${NAME[side]}` : `Add to ${NAME[side]}`;
  return `<div class="decisions"><button type="button" class="btn take" data-decide="ai">${iconHTML("toMine")}${labelFor("mine")}</button>` +
    `<button type="button" class="btn quiet" data-decide="leave">Leave different</button>` +
    `<button type="button" class="btn send" data-decide="mine">${labelFor("ai")}${iconHTML("toAi")}</button></div>`;
}

/** A path with its folders that differ from the other one's marked. */
function pathHTML(path, against) {
  const names = path.split("/"), namesThere = against ? against.split("/") : names;
  return names.map((name, index) => name === namesThere[index] ? escapeHtml(name) : `<mark>${escapeHtml(name)}</mark>`).join('<span class="slash">/</span>');
}

/** The pane of a folder that sits in another place of the other KB. */
export function folderPaneHTML(model, entry, kinds) {
  const column = side => `<div class="cell head"><div class="who ${side}">${NAME[side]}${[side, "both"].includes(entry.kinds.place) ? '<span class="tag">edited</span>' : ""}</div>` +
    `<h2>${escapeHtml(nameOf(entry[side]))}</h2><p class="path">${pathHTML(entry[side], entry[otherSide(side)])}</p></div>`;
  const movedFiles = entry.keys.map(key => model.entryByKey.get(key)).filter(Boolean).map(inside => rowHTML(inside, {side: "mine", kinds}));
  return `<div class="panehead">${BACK}<span class="what">${entry.left ? "Left different" : "Folder in another place"}</span>${entry.left ? "" : decisionsHTML(entry)}</div>` +
    `<div class="paper"><div class="row three">${column("mine")}${middleHTML("place", true)}${column("ai")}</div>` +
    `<p class="lead">${movedFiles.length === 1 ? "The file inside follows" : `The ${movedFiles.length} files inside follow`} the folder.</p><ul class="tree inside">${movedFiles.join("")}</ul></div>`;
}

/** The pane of a page of a project. */
export function pagePaneHTML({title, type, address}, project) {
  const source = `/pages/${address.split("/").map(encodeURIComponent).join("/")}`;
  return `<div class="panehead">${BACK}<span class="what">Page of ${escapeHtml(project.name)}</span><a class="k-tool" href="${escapeHtml(source)}" target="_blank" rel="noopener" ` +
    `data-tip="Open in its own tab" aria-label="Open in its own tab">${iconHTML("open")}</a><button type="button" class="btn primary" data-act="keep">${iconHTML("toMine")}Keep in ${NAME.mine}</button></div>` +
    `<div class="paper"><div class="cell head"><h2>${escapeHtml(title)}</h2><p class="path">${escapeHtml(project.name)}<span class="slash">/</span>${escapeHtml(type)}</p></div>` +
    `<iframe class="frame" title="${escapeHtml(title)}" src="${escapeHtml(source)}"></iframe></div>`;
}
