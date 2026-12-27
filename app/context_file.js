// An open markdown file under review, on the Context screen and on the map of the Architecture screen: one card for each section,
// which the user approves, compares with the text they approved before and comments on. The user also disables parts of a
// section: each leaves the file and waits in `.kulmine/disabled.json` until it is enabled again.
import {closeOnEscape, escapeHtml, hideTip, post, read} from "/shared.js";
import {approveAllHTML, changeHTML, changesBetween, commentButtonHTML, decisionHTML, iconButton, idOfPart, isToReview, isWaitingPart, statusHTML} from "/context_card.js";
import {BACK, ICON, folderOf, nameOf, plural} from "/tree.js";

const BULLET = /^(\s*)([-*+]|\d+[.)])\s/, FENCE = /^\s*(```|~~~)/;
const TOP_OF_FILE = "(top of the file)";

const $ = (selector, element = document) => element.querySelector(selector);
const indentOf = text => text.match(/^\s*/)[0].length;

const changedLinesHTML = (approvedText, currentText) => changesBetween(approvedText.split("\n"), currentText.split("\n"))
  .map(({tag, part}) => `<${tag || "div"}>${escapeHtml(part) || " "}</${tag || "div"}>`).join("");

// ---- A section's lines, with their checkboxes and their disabled parts.
/** The index of the last line of the instruction that starts at `index`: the lines below it indented deeper, blank lines
 * included when a deeper line follows them. */
function lastLineOfItem(lines, index) {
  const depth = indentOf(lines[index].text);
  let last = index;
  for (let next = index + 1; next < lines.length; next++) {
    if (!lines[next].text.trim()) continue;
    if (indentOf(lines[next].text) <= depth) break;
    last = next;
  }
  return last;
}

const disabledBlockHTML = part => `<div class="ghost">${part.text.split("\n").map((text, index) =>
  `<div class="ln">${index ? "" : `<label class="tick" data-ui-ignore="hit"><input type="checkbox" data-act="enable" data-part="${escapeHtml(part.id)}" aria-label="Enable this part"></label>`}` +
  `${escapeHtml(text) || " "}</div>`).join("")}</div>`;

/** A line's text with the disabled parts inside it, struck through at their column. */
function lineTextHTML(text, parts) {
  let html = "", drawnTo = 0;
  for (const part of parts.sort((firstPart, secondPart) => firstPart.column - secondPart.column)) {
    const column = Math.min(part.column, text.length);
    html += `${escapeHtml(text.slice(drawnTo, column))}<button type="button" class="off" data-act="enable" data-part="${escapeHtml(part.id)}" data-tip="Enable" ` +
      `aria-label="Enable ${escapeHtml(part.text)}">${escapeHtml(part.text)}</button>`;
    drawnTo = column;
  }
  return html + escapeHtml(text.slice(drawnTo));
}

function linesHTML({lines, disabled: parts}) {
  const blocks = parts.filter(part => part.whole_line), inlineParts = parts.filter(part => !part.whole_line);
  let html = blocks.filter(part => !lines.some(line => line.number <= part.after_line)).map(disabledBlockHTML).join(""), isInCode = false;
  lines.forEach((line, index) => {
    const isFence = FENCE.test(line.text), bullet = !isInCode && !isFence && BULLET.exec(line.text);
    if (isFence) isInCode = !isInCode;
    const partsOfLine = inlineParts.filter(part => part.line === line.number);
    let text = lineTextHTML(line.text, partsOfLine);
    if (bullet) {
      const indent = bullet[1].length;
      text = `${escapeHtml(line.text.slice(0, indent))}<label class="tick" data-ui-ignore="hit"><input type="checkbox" checked data-act="disable" data-first="${line.number}" ` +
        `data-last="${lines[lastLineOfItem(lines, index)].number}" aria-label="Disable this instruction"></label>` +
        lineTextHTML(line.text.slice(indent), partsOfLine.map(part => ({...part, column: part.column - indent})));
    }
    html += `<div class="ln" data-line="${line.number}"><span class="t">${text || " "}</span></div>`;
    const nextLine = lines[index + 1];
    html += blocks.filter(part => part.after_line >= line.number && (!nextLine || part.after_line < nextLine.number)).map(disabledBlockHTML).join("");
  });
  return html ? `<div class="lines" tabindex="-1">${html}</div>` : '<p class="label">No text under this heading</p>';
}

function sectionHTML(path, section) {
  const headingsAbove = section.key.split(" › ").slice(0, -1);
  return `<article class="card${isToReview(section) ? " review" : ""}" id="${escapeHtml(idOfPart(path, section.key))}" data-k-section data-section="${escapeHtml(section.key)}"><header class="cardhead"><div>` +
    `${headingsAbove.length ? `<p class="trail">${escapeHtml(headingsAbove.join(" › "))}</p>` : ""}<h3><span data-heading>${escapeHtml(section.key === TOP_OF_FILE ? "Top of the file" : section.heading)}</span>${statusHTML(section)}</h3></div>` +
    `<div class="actions"><span class="count">Line ${section.line}</span>${commentButtonHTML(section)}${decisionHTML(section)}</div></header>` +
    // A changed section shows its text like any other, to disable or place parts in, with the change since the approval under it.
    `${linesHTML(section)}${section.status === "changed" ? changeHTML(`<div class="changed-lines">${changedLinesHTML(section.approved, section.text)}</div>`) : ""}</article>`;
}

/** The bar that shows while the user picks the line a part goes after. */
function createPlacingBar() {
  const placingBar = document.createElement("div");
  Object.assign(placingBar, {className: "placing-bar", role: "status", hidden: true});
  placingBar.innerHTML = '<span>Click the line above its new place.</span><button type="button" class="btn" data-act="top">Top of the file</button>' +
    '<button type="button" class="btn" data-act="cancel">Cancel<kbd>Esc</kbd></button>';
  document.body.append(placingBar);
  return placingBar;
}

/** The pane of the open file. `screen` runs the changes with `make`, gives the user's choices, writes a comment on an element of
 * the pane with `commentOn` and tints the commented passages with `tint` after a redraw. A screen with more to say about a file
 * gives `closeButton`, in place of the way back to the list, and `aboutHTML(path)`, shown above the sections. */
export class FilePane {
  constructor(element, screen) {
    Object.assign(this, {element, screen: {closeButton: BACK, aboutHTML: () => "", ...screen}, path: "", sections: [], lostParts: [], placedPart: "", selectedPart: null,
      placingBar: createPlacingBar()});
    element.addEventListener("click", event => { if (this.path) this.onClick(event); });
    element.addEventListener("change", ({target}) => { if (this.path && target.dataset.act) this.onTick(target); });
    $("[data-act=top]", this.placingBar).addEventListener("click", () => this.enable(this.placedPart, {after_line: 0, line_text: ""}));
    $("[data-act=cancel]", this.placingBar).addEventListener("click", () => this.stopPlacing());
  }

  async open(path, key) {
    this.path = path;
    await this.refresh();
    if (key && this.path === path) this.reveal(key);
  }

  close() {
    this.stopPlacing();
    this.path = "";
  }

  async refresh() {
    const {path} = this, answer = await read(`/api/review/file?path=${encodeURIComponent(path)}`);
    if (this.path === path) this.take(answer);
  }

  take({sections, lost}) {
    Object.assign(this, {sections, lostParts: lost || []});
    this.draw();
  }

  /** Writes to the review and shows the file as the answer has it. */
  async send(action, body) {
    const answer = await post(`/api/review/${action}`, {path: this.path, ...body});
    this.take(answer);
    await this.screen.readFiles();
    return answer;
  }

  // ---- Drawing.
  draw() {
    // The control under a tooltip may be gone after the redraw: the tooltip goes with it.
    hideTip();
    const {scrollTop} = this.element;
    const shownSections = this.screen.isOnlyWaiting() ? this.sections.filter(isWaitingPart) : this.sections;
    const folder = folderOf(this.path);
    const cards = shownSections.map(section => sectionHTML(this.path, section)).join("") || `<p class="empty">${this.sections.length ? "You approved every section of this file." : "This file is empty."}</p>`;
    this.element.innerHTML = `<header class="panehead">${this.screen.closeButton}<h2>${folder ? `<small>${escapeHtml(folder)}</small>` : ""}${escapeHtml(nameOf(this.path))}</h2>` +
      `${iconButton("delete", ICON.trash, "Delete this file")}${approveAllHTML(this.sections.filter(isToReview))}</header>` +
      `<div class="paper">${this.screen.aboutHTML(this.path)}${this.lostPartsHTML()}<div class="cards">${cards}</div></div>`;
    this.element.scrollTop = scrollTop;
    this.screen.tint();
  }

  /** The parts whose place in the file is gone: the user puts each back after a line they pick. */
  lostPartsHTML() {
    const {lostParts} = this;
    if (!lostParts.length) return "";
    return `<section class="lost"><h3>${lostParts.length === 1 ? "A disabled part lost its place" : `${lostParts.length} disabled parts lost their place`}</h3>${
      lostParts.map(part => `<div class="lost-part"><span>${escapeHtml(part.text)}</span><button type="button" class="btn" data-act="place" data-part="${escapeHtml(part.id)}">Put back…</button></div>`).join("")}</section>`;
  }

  cardOf(key) { return $(`[data-section="${CSS.escape(key)}"]`, this.element); }

  /** Scrolls to a section the user searched for, which the filter may hide. */
  reveal(key) {
    if (!this.cardOf(key)) this.screen.showOnlyWaiting(false);
    const card = this.cardOf(key);
    card?.classList.add("is-found");
    card?.scrollIntoView({block: "start"});
  }

  // ---- Approving and deleting.
  sectionOf(key) { return this.sections.find(section => section.key === key); }

  approve(sections) {
    const textByKey = Object.fromEntries(sections.map(section => [section.key, section.text]));
    // A section that had an approved text gets it back on an undo, to compare with again.
    const approvedTextByKey = Object.fromEntries(sections.map(section => [section.key, section.approved]));
    return this.screen.make({
      label: sections.length === 1 ? `Approved ${sections[0].heading}` : `Approved ${plural(sections.length, "section")}`,
      run: () => this.send("approve-file", {sections: textByKey}),
      takeBack: async () => {
        for (const [key, text] of Object.entries(textByKey)) await this.send("approve", {key, text, approved: false, before: approvedTextByKey[key]});
      },
    });
  }

  sendBack({key, text, heading}) {
    return this.screen.make({label: `${heading} is back to review`,
      run: () => this.send("approve", {key, text, approved: false}), takeBack: () => this.send("approve", {key, text, approved: true})});
  }

  /** The file waits in the app's trash, out of the project, until an undo puts it back. */
  deleteFile() {
    const {path} = this;
    return this.screen.make({
      label: `Deleted ${nameOf(path)}`, path: "",
      run: async () => {
        const answer = await post("/api/context/delete", {path});
        await this.screen.open("");
        this.screen.takeFiles(answer);
        return answer.correction;
      },
      takeBack: async () => {
        this.screen.takeFiles(await post("/api/context/restore", {path}));
        await this.screen.open(path);
      },
    });
  }

  // ---- Disabling and enabling parts.
  lineAt(number) { return this.sections.flatMap(section => section.lines).find(line => line.number === number)?.text ?? ""; }

  /** The text the file holds from `start` to `end` ({line, column}), as the pane shows it. */
  textBetween(start, end) {
    const lineTexts = [];
    for (let number = start.line; number <= end.line; number++) {
      lineTexts.push(this.lineAt(number).slice(number === start.line ? start.column : 0, number === end.line ? end.column : undefined));
    }
    return lineTexts.join("\n");
  }

  disable(start, end, name) {
    // The part's id while it is out of the file, and its place while it is in.
    const part = {id: "", start, end};
    return this.screen.make({label: `Disabled ${name}`, run: () => this.takeOut(part), takeBack: () => this.putBack(part), placeOf: () => this.placeOf(part.id)});
  }

  /** The box of a disabled part, null once the pane stops showing it. */
  placeOf(id) { return $(`[data-part="${CSS.escape(id)}"]`, this.element)?.closest(".ghost, .off, .lost-part").getBoundingClientRect() ?? null; }

  enable(id, place) {
    const part = {id};
    return this.screen.make({label: "Enabled it again", run: () => this.putBack(part, place), takeBack: () => this.takeOut(part)});
  }

  /** Takes a part out of the file and returns the id of the correction this makes. */
  async takeOut(part) {
    const {start, end} = part, {done, correction} = await this.send("disable", {start, end, text: this.textBetween(start, end)});
    part.id = done.id;
    return correction;
  }

  /** Puts a part back in its place, or after the line `place` names. Without its place, the user picks one: false then, for
   * nothing has changed yet. */
  async putBack(part, place = {}) {
    try {
      Object.assign(part, (await this.send("enable", {id: part.id, ...place})).done);
      this.stopPlacing();
      return "";
    } catch (error) {
      if (!error.answer?.lost) throw error;
      await this.refresh();
      this.startPlacing(part.id);
      return false;
    }
  }

  startPlacing(id) {
    this.stopPlacing();
    this.placedPart = id;
    // The line can be in an approved section, so every one shows until the part has its place.
    this.wasOnlyWaiting = this.screen.isOnlyWaiting();
    this.screen.showOnlyWaiting(false);
    document.body.classList.add("placing");
    this.placingBar.hidden = false;
    this.forgetEscape = closeOnEscape(() => this.stopPlacing());
  }

  stopPlacing() {
    if (!this.placedPart) return;
    this.placedPart = "";
    this.forgetEscape();
    document.body.classList.remove("placing");
    this.placingBar.hidden = true;
    this.screen.showOnlyWaiting(this.wasOnlyWaiting);
  }

  /** The column of a selection's end inside a line, counted on the file's text, which lacks the struck parts. */
  columnAt(lineElement, node, offset) {
    const textElement = $(".t", lineElement), whole = document.createRange();
    whole.selectNodeContents(textElement);
    const lengthOf = range => {
      const copy = range.cloneContents();
      for (const struck of copy.querySelectorAll(".off")) struck.remove();
      return copy.textContent.length;
    };
    const side = whole.comparePoint(node, offset);
    if (side) return side < 0 ? 0 : lengthOf(whole);
    const before = document.createRange();
    before.setStart(textElement, 0);
    before.setEnd(node, offset);
    return lengthOf(before);
  }

  readSelection() {
    const selection = getSelection();
    if (!this.path || this.placedPart || !selection.rangeCount || selection.isCollapsed) return null;
    const range = selection.getRangeAt(0);
    const lineOf = node => (node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement).closest(".ln[data-line]");
    const firstLine = lineOf(range.startContainer), lastLine = lineOf(range.endContainer);
    if (!firstLine || !lastLine || firstLine.closest("article") !== lastLine.closest("article")) return null;
    const start = {line: Number(firstLine.dataset.line), column: this.columnAt(firstLine, range.startContainer, range.startOffset)};
    const end = {line: Number(lastLine.dataset.line), column: this.columnAt(lastLine, range.endContainer, range.endOffset)};
    if (!this.textBetween(start, end).trim()) return null;
    // A selection that runs to the end of its last line takes that line's break too: whole lines leave no blank line.
    const isWholeLines = start.column === 0 && end.column === this.lineAt(end.line).length;
    return {start, end: isWholeLines ? {line: end.line + 1, column: 0} : end};
  }

  /** Keeps the part of the file the user has selected, for `disableSelection`. Returns whether there is one. */
  takeSelection() {
    this.selectedPart = this.readSelection();
    return Boolean(this.selectedPart);
  }

  disableSelection() { return this.disable(this.selectedPart.start, this.selectedPart.end, "the selection"); }

  // ---- Clicks.
  onTick({dataset}) {
    if (dataset.act === "enable") this.enable(dataset.part);
    else if (dataset.act === "disable") this.disable({line: Number(dataset.first), column: 0}, {line: Number(dataset.last) + 1, column: 0}, "the instruction");
  }

  onClick(event) {
    const card = event.target.closest("[data-section]"), section = card && this.sectionOf(card.dataset.section);
    if (this.placedPart && section) {
      const line = event.target.closest(".ln[data-line]"), isHeading = event.target.closest("h3");
      const place = line ? {after_line: Number(line.dataset.line), line_text: this.lineAt(Number(line.dataset.line))}
        : isHeading ? {after_line: section.line, line_text: section.text.split("\n")[0]} : null;
      if (place) return this.enable(this.placedPart, place);
    }
    const control = event.target.closest("button[data-act]");
    if (!control) return;
    const {act, part} = control.dataset;
    if (act === "approve-all") this.approve(this.sections.filter(isToReview));
    else if (act === "delete") this.deleteFile();
    else if (act === "approve") this.approve([section]);
    else if (act === "unapprove") this.sendBack(section);
    else if (act === "comment") this.screen.commentOn($("[data-heading]", card));
    else if (act === "enable") this.enable(part);
    else if (act === "place") this.startPlacing(part);
  }
}
