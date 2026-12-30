// The Search tab of the knowledge base (KB) screen, as in Obsidian: every passage of the notes with the words typed, under the note
// that holds it. `kb_text_search.py` finds them, and a click opens the note at the passage.
import {CHEVRON, escapeHtml} from "/actions.js";
import {NAME, folderOf, titleOf} from "/kb_tree.js";
import {read, toast} from "/shared.js";
import {plural} from "/tree.js";

const SEARCH_DELAY_MS = 200;
const HINT = 'Type words to find them in the text of your notes. Put “quotes” around an exact phrase.';

/** The search of the text of the notes. `draw` runs when the matches change. */
export class TextSearch {
  constructor(draw) {
    Object.assign(this, {draw, query: "", found: null, timer: 0, foldedKeys: new Set(), shownPassage: ""});
  }

  searchFor(query) {
    this.query = query;
    clearTimeout(this.timer);
    if (query.trim()) this.timer = setTimeout(() => this.ask(), SEARCH_DELAY_MS);
    else this.found = null;
    this.draw();
  }

  /** Asks the server for the matches, again after a change of the KB. The ones before stay until the answer. */
  async ask() {
    const {query} = this;
    if (!query.trim()) return;
    // A quote the keyboard of a phone or of a Mac has curved is still a quote.
    const found = await read(`/api/kb/search-text?q=${encodeURIComponent(query.replace(/[“”„«»]/g, '"'))}`).catch(error => { toast(error.message); return null; });
    if (this.query !== query || !found) return;
    this.found = found;
    this.draw();
  }

  /** What a screen reader says of the matches. */
  get summary() {
    return !this.found ? "" : !this.found.n_of_matches ? "No matches" : `${this.found.n_of_matches} ${this.found.n_of_matches === 1 ? "match" : "matches"} in ${plural(this.found.notes.length, "note")}`;
  }

  toggle(key) {
    if (!this.foldedKeys.delete(key)) this.foldedKeys.add(key);
    this.draw();
  }

  /** Opens or closes the passages of every note. */
  setAllOpen(isOpen) {
    this.foldedKeys = new Set(isOpen ? [] : this.found?.notes.map(({key}) => key));
    this.draw();
  }

  get listHTML() {
    if (!this.query.trim()) return `<p class="empty">${HINT}</p>`;
    if (!this.found) return '<p class="empty">Searching…</p>';
    const {notes, is_cut} = this.found;
    if (!notes.length) return '<p class="empty">No matches</p>';
    return `<div class="group"><h3>${is_cut ? "The first passages. Add a word to find fewer." : this.summary}</h3><ul class="tree passages">${notes.map(note => this.noteHTML(note)).join("")}</ul></div>`;
  }

  noteHTML({key, side, path, n_of_matches, passages}) {
    const isOpen = !this.foldedKeys.has(key), folder = folderOf(path);
    return `<li><div class="line"><button type="button" class="folder" data-act="toggle-passages" data-note="${escapeHtml(key)}" aria-expanded="${isOpen}">${CHEVRON}` +
      `<span class="name">${escapeHtml(titleOf(path))}${folder ? `<small>${escapeHtml(folder)}</small>` : ""}</span>${side === "ai" ? `<span class="only-ai">${NAME.ai}</span>` : ""}<span class="count">${n_of_matches}</span></button></div>` +
      `${isOpen ? `<ul class="tree">${passages.map(passage => this.passageHTML({key, side}, passage)).join("")}</ul>` : ""}</li>`;
  }

  passageHTML({key, side}, {part, line, column, length, pieces}) {
    const passageId = JSON.stringify([key, part, line, column]);
    return `<li><div class="line"><button type="button" class="file" data-act="open-passage" data-entry="${escapeHtml(key)}" data-side="${side}" data-part="${part}" data-line="${line}" ` +
      `data-column="${column}" data-length="${length}" data-passage="${escapeHtml(passageId)}" aria-current="${passageId === this.shownPassage}"><span class="name">` +
      `${pieces.map((piece, index) => index % 2 ? `<mark>${escapeHtml(piece)}</mark>` : escapeHtml(piece)).join("")}</span></button></div></li>`;
  }
}
