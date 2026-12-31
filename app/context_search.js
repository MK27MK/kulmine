// The search of the files under review, on the Context and the Architecture screens: the files whose path matches at once, then
// the sections and terms the server finds.
import {escapeHtml, iconHTML} from "/actions.js";
import {GLOSSARY, marksHTML, nameOfSection, plainText} from "/context_part.js";
import {read, toast} from "/shared.js";
import {comparable, folderOf, nameOf} from "/tree.js";

const SEARCH_DELAY_MS = 200;
const N_OF_SHOWN_FILES = 20;

export const fileRowHTML = (path, {icon = iconHTML("note"), label = nameOf(path), details = "", marks = "", part = "", isOpen = false} = {}) =>
  `<li><div class="line"><button type="button" class="file" data-file="${escapeHtml(path)}" data-part="${escapeHtml(part)}" aria-current="${isOpen}">${icon}` +
  `<span class="name">${escapeHtml(label)}${details}</span>${marks}</button></div></li>`;

export const smallHTML = text => text ? `<small>${escapeHtml(text)}</small>` : "";

/** A group of matches under its title, "" without matches. */
export const matchGroupHTML = (title, matchRows) => matchRows.length ? `<div class="group matches"><h3>${title}</h3><ul class="tree">${matchRows.join("")}</ul></div>` : "";

/** The search of the Files tab, over one `side` of the review, "harness" or "context". `draw` runs when the matches change. */
export class Search {
  constructor({side, draw}) { Object.assign(this, {side, draw, query: "", matches: [], isSearching: false, timer: 0}); }

  get isActive() { return Boolean(this.query.trim()); }

  /** Whether a text holds every word of the search. */
  isIn(text) { return comparable(this.query).split(/\s+/).filter(Boolean).every(word => comparable(text).includes(word)); }

  searchFor(query) {
    Object.assign(this, {query, matches: [], isSearching: Boolean(query.trim())});
    clearTimeout(this.timer);
    this.draw();
    if (!this.isSearching) return;
    this.timer = setTimeout(async () => {
      const {matches} = await read(`/api/review/search?side=${this.side}&q=${encodeURIComponent(query)}`).catch(error => { toast(error.message); return {matches: []}; });
      if (this.query !== query) return;
      Object.assign(this, {matches, isSearching: false});
      this.draw();
    }, SEARCH_DELAY_MS);
  }

  /** The matches among `files` and in their text, then the HTML of the screen's own groups in `otherGroups`. */
  matchesHTML(files, otherGroups = "") {
    const fileRows = files.filter(({path}) => path !== GLOSSARY && this.isIn(path)).slice(0, N_OF_SHOWN_FILES)
      .map(file => fileRowHTML(file.path, {details: smallHTML(folderOf(file.path)), marks: marksHTML(file)}));
    const partRows = this.matches.map(match => fileRowHTML(match.path, {part: match.key, label: nameOfSection(match), icon: iconHTML(match.path === GLOSSARY ? "glossary" : "note"),
      details: smallHTML(match.path === GLOSSARY ? "Glossary" : match.path) + smallHTML(plainText(match.line))}));
    const groups = matchGroupHTML("Files", fileRows) + matchGroupHTML(this.side === "harness" ? "Sections" : "Sections and terms", partRows) + otherGroups;
    return groups || `<p class="empty">${this.isSearching ? "Searching…" : "No matches"}</p>`;
  }
}
