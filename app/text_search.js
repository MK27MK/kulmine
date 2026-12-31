// The Search tab of a list of files, as in Obsidian: every passage of the text with the words typed, under the file that holds it.
// `text_search.py` finds them, and a click opens the file at the passage. The knowledge base (KB), the Context and the Architecture
// screens have one each.
import {CHEVRON, escapeHtml} from "/actions.js";
import {read, toast} from "/shared.js";
import {matchesText, plural} from "/tree.js";

const SEARCH_DELAY_MS = 200;

/** The search of the text of the files. `address` answers it, `hint` explains it before the first word, `fileWord` names a file in a
 * count, and `describe(file)` gives the `name` of a file, its `folder` and the HTML of a `mark` beside them. `draw` runs when the
 * matches change. */
export class TextSearch {
  constructor({address, hint, fileWord, describe, draw}) {
    Object.assign(this, {address, hint, fileWord, describe, draw, query: "", found: null, timer: 0, foldedKeys: new Set(), shownPassage: ""});
  }

  searchFor(query) {
    this.query = query;
    clearTimeout(this.timer);
    if (query.trim()) this.timer = setTimeout(() => this.ask(), SEARCH_DELAY_MS);
    else this.found = null;
    this.draw();
  }

  /** Asks the server for the matches, again after a change of the files. The ones before stay until the answer. */
  async ask() {
    const {query} = this;
    if (!query.trim()) return;
    // A quote the keyboard of a phone or of a Mac has curved is still a quote.
    const found = await read(`${this.address}${this.address.includes("?") ? "&" : "?"}q=${encodeURIComponent(query.replace(/[“”„«»]/g, '"'))}`).catch(error => { toast(error.message); return null; });
    if (this.query !== query || !found) return;
    this.found = found;
    this.draw();
  }

  /** What a screen reader says of the matches. */
  get summary() {
    if (!this.found) return "";
    const {n_of_matches, files} = this.found;
    return matchesText(n_of_matches) + (n_of_matches ? ` in ${plural(files.length, this.fileWord)}` : "");
  }

  toggle(key) {
    if (!this.foldedKeys.delete(key)) this.foldedKeys.add(key);
    this.draw();
  }

  /** Opens or closes the passages of every file. */
  setAllOpen(isOpen) {
    this.foldedKeys = new Set(isOpen ? [] : this.found?.files.map(({key}) => key));
    this.draw();
  }

  get listHTML() {
    if (!this.query.trim()) return `<p class="empty">${this.hint}</p>`;
    if (!this.found) return '<p class="empty">Searching…</p>';
    const {files, is_cut} = this.found;
    if (!files.length) return '<p class="empty">No matches</p>';
    return `<div class="group"><h3>${is_cut ? "The first passages. Add a word to find fewer." : this.summary}</h3><ul class="tree passages">${files.map(file => this.fileHTML(file)).join("")}</ul></div>`;
  }

  fileHTML(file) {
    const {key, side, n_of_matches, passages} = file, {name, folder, mark = ""} = this.describe(file), isOpen = !this.foldedKeys.has(key);
    return `<li><div class="line"><button type="button" class="folder" data-act="toggle-passages" data-passages="${escapeHtml(key)}" aria-expanded="${isOpen}">${CHEVRON}` +
      `<span class="name">${escapeHtml(name)}${folder ? `<small>${escapeHtml(folder)}</small>` : ""}</span>${mark}<span class="count">${n_of_matches}</span></button></div>` +
      `${isOpen ? `<ul class="tree">${passages.map(passage => this.passageHTML({key, side}, passage)).join("")}</ul>` : ""}</li>`;
  }

  passageHTML({key, side}, {part, line, column, length, pieces}) {
    const passageId = JSON.stringify([key, part, line, column]);
    return `<li><div class="line"><button type="button" class="file" data-act="open-passage" data-entry="${escapeHtml(key)}" data-side="${side ?? ""}" data-part="${escapeHtml(part)}" data-line="${line}" ` +
      `data-column="${column}" data-length="${length}" data-passage="${escapeHtml(passageId)}" aria-current="${passageId === this.shownPassage}"><span class="name">` +
      `${pieces.map((piece, index) => index % 2 ? `<mark>${escapeHtml(piece)}</mark>` : escapeHtml(piece)).join("")}</span></button></div></li>`;
  }
}
