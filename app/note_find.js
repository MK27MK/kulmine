// The find bar of an open note, as in Obsidian: ⌘F opens it over the text, each letter typed selects the next match, and the bar
// counts the matches. It takes the place of the panel of CodeMirror's search, which does the searching.
import {drawTools, escapeHtml, toolHTML} from "/actions.js";
import {Decoration, EditorSelection, EditorView, StateEffect, StateField, editorPackage, keymap, panels, setFocus} from "/note_editor.js";

const {SearchQuery, closeSearchPanel, getSearchQuery, openSearchPanel, replaceAll, replaceNext, search, searchKeymap, setSearchQuery} =
  await editorPackage("@codemirror/search@6.7.3");

/** The room a match keeps from the edges of the pane: the header and the bar cover its top. */
const MATCH_MARGIN_PX = 120;
const barByEditor = new WeakMap();

class FindBar {
  constructor(view, {label, isHidden}) {
    // One function for the life of the bar: the library compares two queries by it too.
    const isSeen = (_, state, from) => !isHidden(state, from);
    Object.assign(this, {view, isSeen, matches: [], start: view.state.selection.main.from, top: true, dom: document.createElement("div")});
    this.dom.className = "find";
    this.dom.setAttribute("role", "search");
    this.dom.innerHTML = `<div class="find-row"><label class="searchbox"><span data-icon="search"></span><input name="search" main-field="true" placeholder="${escapeHtml(label)}" aria-label="${escapeHtml(label)}" autocomplete="off" spellcheck="false">` +
      `<span class="count" role="status"></span></label>${toolHTML("previousMatch")}${toolHTML("nextMatch")}${toolHTML("matchCase", {attributes: {"aria-pressed": "false"}})}` +
      `${toolHTML("replace", {act: "showReplace", attributes: {"aria-expanded": "false"}})}${toolHTML("close", {act: "closeFind", name: "Close the find bar"})}</div>` +
      `<div class="find-row" data-replace hidden><input name="replace" placeholder="Replace with" aria-label="Replace with" autocomplete="off" spellcheck="false">` +
      '<button type="button" class="btn" data-act="replaceOne">Replace</button><button type="button" class="btn" data-act="replaceEvery">Replace all</button></div>';
    drawTools(this.dom);
    [this.field, this.replaceField] = this.dom.querySelectorAll("input");
    this.caseTool = this.dom.querySelector('[data-act="matchCase"]');
    this.replaceTool = this.dom.querySelector('[data-act="showReplace"]');
    this.show(getSearchQuery(view.state));
    this.dom.addEventListener("input", event => this.typed(event));
    this.dom.addEventListener("keydown", event => this.onKey(event));
    this.dom.addEventListener("click", event => this.onClick(event));
    barByEditor.set(view, this);
  }

  // ---- What the library calls.
  mount() { this.field.select(); }

  update({docChanged, selectionSet, transactions}) {
    const query = transactions.flatMap(({effects}) => effects).findLast(effect => effect.is(setSearchQuery))?.value;
    if (query) this.show(query);
    if (query || docChanged) this.findMatches();
    if (query || docChanged || selectionSet) this.count();
  }

  /** Puts a query in the fields, unless it comes from them. */
  show({search: words, replace, caseSensitive}) {
    if (this.field.value !== words) this.field.value = words;
    if (this.replaceField.value !== replace) this.replaceField.value = replace;
    this.caseTool.setAttribute("aria-pressed", caseSensitive);
  }

  // ---- The matches.
  findMatches() {
    const query = getSearchQuery(this.view.state);
    this.matches = query.valid ? [...query.getCursor(this.view.state)] : [];
  }

  get current() {
    const {from, to} = this.view.state.selection.main;
    return this.matches.findIndex(match => match.from === from && match.to === to);
  }

  count() {
    const {current, matches: {length: n_of_matches}} = this;
    this.dom.querySelector(".count").textContent = !this.field.value ? "" : !n_of_matches ? "No matches"
      : current < 0 ? `${n_of_matches}` : `${current + 1} of ${n_of_matches}`;
    const tools = [...this.dom.querySelectorAll('[data-act$="Match"], .btn')];
    // A disabled button would drop the focus, and Esc would no longer close the bar.
    if (!n_of_matches && tools.includes(document.activeElement)) this.field.focus();
    for (const tool of tools) tool.disabled = !n_of_matches;
  }

  /** Searches for the words in the fields. The library starts a query of its own from the selected text. */
  search() {
    this.view.dispatch({effects: setSearchQuery.of(new SearchQuery({search: this.field.value, replace: this.replaceField.value,
      caseSensitive: this.caseTool.getAttribute("aria-pressed") === "true", literal: true, test: this.isSeen}))});
  }

  select(match) {
    if (!match) return;
    this.view.dispatch({selection: EditorSelection.range(match.from, match.to), userEvent: "select.search",
      effects: [setFocus.of(true), EditorView.scrollIntoView(match.from, {yMargin: MATCH_MARGIN_PX})]});
  }

  /** Selects the first match from where the search started, as the user types. */
  selectFirst() { this.select(this.matches.find(({from}) => from >= this.start) || this.matches[0]); }

  /** Selects the next match, or with -1 the previous one. After the last comes the first. */
  step(direction) {
    const {from, to} = this.view.state.selection.main;
    this.select(direction > 0 ? this.matches.find(match => match.from >= to && match.to > from) || this.matches[0]
      : this.matches.findLast(match => match.to <= from) || this.matches.at(-1));
    this.start = this.view.state.selection.main.from;
  }

  // ---- What the user does.
  typed({target}) {
    this.search();
    if (target === this.field) this.selectFirst();
  }

  onKey(event) {
    if (event.isComposing) return;
    const key = event.key.toLowerCase(), isCommand = event.metaKey || event.ctrlKey;
    if (key === "escape") this.close();
    else if (key === "enter" && event.target === this.field || isCommand && key === "g") this.step(event.shiftKey ? -1 : 1);
    else if (key === "enter" && event.target === this.replaceField) this.replaceOne();
    else return;
    event.preventDefault();
    // Esc closes the bar alone, and not a panel of the screen too.
    event.stopPropagation();
  }

  onClick({target}) {
    const action = target.closest("[data-act]")?.dataset.act;
    if (action === "previousMatch") this.step(-1);
    else if (action === "nextMatch") this.step(1);
    else if (action === "closeFind") this.close();
    else if (action === "replaceOne") this.replaceOne();
    else if (action === "replaceEvery") replaceAll(this.view);
    else if (action === "matchCase") {
      this.caseTool.setAttribute("aria-pressed", this.caseTool.getAttribute("aria-pressed") !== "true");
      this.search();
      this.selectFirst();
    } else if (action === "showReplace") {
      const replaceRow = this.dom.querySelector("[data-replace]");
      replaceRow.hidden = !replaceRow.hidden;
      this.replaceTool.setAttribute("aria-expanded", !replaceRow.hidden);
      (replaceRow.hidden ? this.field : this.replaceField).focus();
    }
  }

  /** Replaces the selected match and selects the next one. */
  replaceOne() {
    if (this.current < 0) return this.step(1);
    replaceNext(this.view);
    this.view.dispatch({effects: setFocus.of(true)});
  }

  close() { closeFind(this.view); }
}

/** The find bar of an editor, in the element `room`. `label` says where it searches, and `isHidden(state, position)` tells a match the
 * reader cannot see. */
export const findBar = ({room, label, isHidden = () => false}) => [
  search({top: true, literal: true, createPanel: view => new FindBar(view, {label, isHidden})}), panels({topContainer: room}),
  keymap.of(searchKeymap), foundPassage,
];

/** Opens the find bar of an editor with the selected words, or goes back to its field. */
export function openFind(view) {
  openSearchPanel(view);
  const bar = barByEditor.get(view);
  bar.start = view.state.selection.main.from;
  bar.search();
  bar.field.focus();
  bar.field.select();
}

export const closeFind = view => closeSearchPanel(view);

// ---- The passage of a match picked in the search of the whole KB, until the next click or change.
const showFound = StateEffect.define();
const FOUND = Decoration.mark({class: "k-found"});

const foundPassage = StateField.define({
  create: () => Decoration.none,
  update(found, {effects, docChanged, selection}) {
    const shown = effects.find(effect => effect.is(showFound))?.value;
    if (shown) return shown.from < shown.to ? Decoration.set(FOUND.range(shown.from, shown.to)) : Decoration.none;
    return docChanged || selection ? Decoration.none : found;
  },
  provide: field => EditorView.decorations.from(field),
});

/** Marks the text at `{line, column, length}` of an editor and puts the cursor there. Returns its position. */
export function showMatch(view, {line, column, length}) {
  const {doc} = view.state, {from: lineStart, to: lineEnd} = doc.line(Math.min(Math.max(line, 1), doc.lines));
  const from = Math.min(lineStart + column, lineEnd), to = Math.min(from + length, lineEnd);
  view.dispatch({selection: EditorSelection.cursor(from), effects: [setFocus.of(true), showFound.of({from, to})]});
  return from;
}
