// An open markdown file under review, on the Context screen and on the map of the Architecture screen: one formatted document, in
// which the user approves each section beside its heading, sees the changes since their approval and comments. The user also
// disables parts of a section: each leaves the file and waits in `.kulmine/disabled.json` until it is enabled again.
import {escapeHtml, toolHTML} from "/actions.js";
import {$, $$, ReviewPane} from "/context_pane.js";
import {BULLET, TOP_OF_FILE, changedHTML, commentToolHTML, idOfPart, isToReview, isWaitingPart, nameOfSection, plainText, ringHTML} from "/context_part.js";
import {mergeLines} from "/note_changes.js";
import {create, elementOfLine, insertAt, sourceRange, withMarks} from "/note_lines.js";
import {closeOnEscape, hideToast, post, read} from "/shared.js";
import {nameOf, plural} from "/tree.js";

/** The fewest headings that make an outline of the file worth its room. */
const FEWEST_OUTLINED = 4;
/** The most characters of a disabled text in the message about it. */
const LONGEST_QUOTE = 40;

/** The first words of a part of a file, as plain text in quotation marks. */
function quoteOf(partText) {
  const quotedText = plainText(partText);
  return `“${quotedText.length > LONGEST_QUOTE ? `${quotedText.slice(0, LONGEST_QUOTE).trimEnd()}…` : quotedText}”`;
}

const indentOf = text => text.match(/^\s*/)[0].length;
/** The address GitHub gives a heading: `shipping-costs`. */
const slugOf = heading => heading.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, "").trim().replace(/\s/g, "-");

/** The selectors of the control that enables a disabled part, and of the switch of the list item that starts at `{line}`. */
const controlOf = id => `[data-part="${CSS.escape(id)}"]`;
const switchOf = ({line}) => `[data-first="${line}"]`;

/** The number of the last line of the list item that starts at line `number`: the lines below it indented deeper, blank lines
 * included when a deeper line follows them. */
function lastLineOfItem(lines, number) {
  const index = lines.findIndex(line => line.number === number), depth = indentOf(lines[index].text);
  let lastNumber = number;
  for (const {number: nextNumber, text} of lines.slice(index + 1)) {
    if (!text.trim()) continue;
    if (indentOf(text) <= depth) break;
    lastNumber = nextNumber;
  }
  return lastNumber;
}

/** Takes the line numbers off drawn lines that are out of the file, such as the approved text beside the one of now. */
function withoutNumbers(lines) {
  for (const line of lines.flatMap(line => [line, ...$$("[data-line]", line)])) delete line.dataset.line;
  return lines;
}

/** The bar that shows while the user picks the line a part goes after. */
function createPlacingBar() {
  const placingBar = create("div", "placing-bar");
  Object.assign(placingBar, {role: "status", hidden: true});
  placingBar.innerHTML = '<span>Click the line to put it after.</span><button type="button" class="btn" data-act="top">Top of the file</button>' +
    '<button type="button" class="btn" data-act="cancel">Cancel<kbd>Esc</kbd></button>';
  document.body.append(placingBar);
  return placingBar;
}

/** The switch beside a disabled part or a list item, named after its text. */
function createSwitch(isOn, partText, dataset) {
  const switchElement = create("button", "switch");
  Object.assign(switchElement, {type: "button", role: "switch", ariaChecked: String(isOn), ariaLabel: plainText(partText)});
  Object.assign(switchElement.dataset, {act: isOn ? "disable" : "enable", tip: isOn ? "Disable" : "Enable"}, dataset);
  return switchElement;
}

/** The pane of the open markdown file. Beside the options of a `ReviewPane`, a screen of instruction files sets `hasSwitches`, for
 * a switch beside each list item. */
export class FilePane extends ReviewPane {
  constructor(element, screen) {
    super(element, screen);
    // `movedParts` are the parts the user disabled or enabled on this visit, one object each for all of their changes.
    Object.assign(this, {lostParts: [], movedParts: [], placedPart: "", selectedPart: null, source: "", lineStarts: [], placingBar: createPlacingBar()});
    $("[data-act=top]", this.placingBar).addEventListener("click", () => this.enable(this.placedPart, {after_line: 0, line_text: ""}));
    $("[data-act=cancel]", this.placingBar).addEventListener("click", () => this.stopPlacing());
  }

  close() {
    this.stopPlacing();
    super.close();
  }

  async refresh() {
    const {path} = this, answer = await read(`/api/review/file?path=${encodeURIComponent(path)}`);
    await this.loadDrawing(answer.sections.map(({text}) => text));
    if (this.path === path) this.take(answer);
  }

  take({sections, lost, done}, focusMoveOf = () => null) {
    Object.assign(this, {parts: sections, lostParts: lost || []});
    this.readSource();
    this.draw(focusMoveOf(done));
  }

  /** Keeps the file's text, whose lines the server gives by section, with the offset of each line. */
  readSource() {
    const lineTexts = [];
    for (const {key, line, text, lines} of this.parts) {
      if (key !== TOP_OF_FILE) lineTexts[line - 1] = text.split("\n", 1)[0];
      for (const {number, text: lineText} of lines) lineTexts[number - 1] = lineText;
    }
    this.source = Array.from(lineTexts, lineText => lineText ?? "").join("\n");
    this.lineStarts = [0];
    for (const lineText of this.source.split("\n").slice(0, -1)) this.lineStarts.push(this.lineStarts.at(-1) + lineText.length + 1);
  }

  /** Writes to the review and shows the file as the answer has it. `focusMoveOf(done)` gives the move of the focus for `draw`. */
  async send(action, body, focusMoveOf) {
    const answer = await post(`/api/review/${action}`, {path: this.path, ...body});
    this.take(answer, focusMoveOf);
    await this.screen.readFiles();
    return answer;
  }

  // ---- Drawing.
  drawContent() {
    const {box, content} = this.noteDocument.createNoteBox(), linesBySection = this.linesBySection(), sectionsToReview = this.parts.filter(isToReview);
    const headings = this.parts.filter(({key}) => key !== TOP_OF_FILE);
    box.classList.add("document");
    content.append(...this.parts.map((section, index) => this.sectionElement(section, linesBySection[index])));
    this.element.innerHTML = this.headHTML({tools: `${sectionsToReview.length ? toolHTML("nextToReview") : ""}${toolHTML("delete", {name: "Delete file"})}`, mainAction: this.mainActionHTML()}) +
      `<div class="paper"><div class="reading">${this.screen.aboutHTML(this.path)}${this.lostPartsHTML()}${this.parts.length ? "" : '<p class="empty">This file is empty.</p>'}</div>` +
      `${headings.length < FEWEST_OUTLINED ? "" : this.outlineHTML(headings.map(section =>
        ({key: section.key, name: section.heading, level: section.text.match(/^#+/)[0].length, isWaiting: isToReview(section)})))}</div>`;
    const readingColumn = $(".reading", this.element);
    readingColumn.append(box);
    readingColumn.insertAdjacentHTML("beforeend", this.endHTML("Nothing to review in this file."));
  }

  /** The parts whose place in the file is gone: the user puts each back after a line they pick. */
  lostPartsHTML() {
    const {lostParts} = this;
    if (!lostParts.length) return "";
    return `<section class="lost"><h3>${lostParts.length === 1 ? "A disabled part lost its place" : `${lostParts.length} disabled parts lost their place`}</h3>${
      lostParts.map(part => `<div class="lost-part"><span>${escapeHtml(part.text)}</span><button type="button" class="btn" data-act="place" data-part="${escapeHtml(part.id)}">Enable…</button></div>`).join("")}</section>`;
  }

  /** The drawn lines of each section, its heading first, without the blank lines at the end. */
  linesBySection() {
    const drawnLines = this.noteDocument.noteLines(this.source);
    return this.parts.map(({key, line}, index) => {
      const firstNumber = key === TOP_OF_FILE ? 1 : line, endNumber = this.parts[index + 1]?.line ?? Infinity;
      const sectionLines = drawnLines.filter(({dataset}) => Number(dataset.line) >= firstNumber && Number(dataset.line) < endNumber);
      while (sectionLines.at(-1)?.matches(".k-md-blank")) sectionLines.pop();
      return sectionLines;
    });
  }

  sectionElement(section, lines) {
    const {key, status} = section, name = nameOfSection(section), element = create("section", "part");
    const isShowingChanges = !this.keysWithoutChanges.has(key), isFolded = this.isFolded(section);
    const canFold = this.isFiltered && !isWaitingPart(section) && this.parts.some(isWaitingPart);
    const foldTool = canFold ? toolHTML("fold", {name: isFolded ? "Show the text" : "Hide the text", label: `Text of ${name}`, attributes: {"aria-expanded": String(!isFolded)}}) : "";
    element.id = idOfPart(this.path, key);
    Object.assign(element.dataset, {kSection: "", section: key});
    element.classList.toggle("is-waiting", isToReview(section));
    element.classList.toggle("is-without-changes", !isShowingChanges);
    element.innerHTML = `<div class="part-head">${ringHTML(section, name)}<span class="part-tools">${changedHTML(section, isShowingChanges)}${commentToolHTML(section, name)}${foldTool}</span></div>` +
      '<div class="part-text"></div>';
    const textElement = $(".part-text", element), heading = key === TOP_OF_FILE ? Object.assign(create("p", "part-label"), {textContent: name}) : lines[0];
    const shownLines = status === "changed" ? mergeLines(withoutNumbers(this.noteDocument.noteLines(section.compared)), lines) : lines;
    heading.dataset.heading = "";
    $(".ring", element).after(heading);
    textElement.append(...shownLines.filter(line => line !== heading));
    while (textElement.firstElementChild?.matches(".k-md-blank")) textElement.firstElementChild.remove();
    this.addSwitches(section, textElement);
    this.addDisabledParts(section, element);
    textElement.hidden = isFolded;
    return element;
  }

  /** Puts beside each list item the switch that takes it out of the file. */
  addSwitches({lines}, textElement) {
    if (!this.screen.hasSwitches) return;
    for (const line of $$(".cm-line[data-line]", textElement)) {
      const number = Number(line.dataset.line), lineText = this.lineAt(number);
      if (BULLET.test(lineText)) line.prepend(createSwitch(true, lineText, {first: number, last: lastLineOfItem(lines, number)}));
    }
  }

  /** The drawn lines of each disabled part that took whole lines, by the part's id. They are drawn among the lines of the section,
   * so a nested list item keeps its level. */
  disabledLinesById({key, line, disabled}) {
    const firstNumber = key === TOP_OF_FILE ? 1 : line, endNumber = this.parts[this.parts.findIndex(part => part.key === key) + 1]?.line ?? Infinity;
    const wholeParts = disabled.filter(({whole_line: isWholeLine}) => isWholeLine), lineTexts = [], places = [];
    const addPartsAfter = number => {
      for (const {id, text} of wholeParts.filter(({after_line: numberAbove}) => numberAbove === number)) {
        const partLines = text.split("\n");
        places.push({id, text, first: lineTexts.length + 1, last: lineTexts.length + partLines.length});
        lineTexts.push(...partLines);
      }
    };
    if (!wholeParts.length) return {};
    addPartsAfter(firstNumber - 1);
    for (const [index, lineText] of this.source.split("\n").slice(firstNumber - 1, endNumber - 1).entries()) {
      lineTexts.push(lineText);
      addPartsAfter(firstNumber + index);
    }
    const drawnLines = this.noteDocument.noteLines(lineTexts.join("\n"));
    return Object.fromEntries(places.map(({id, text, first, last}) => {
      const partLines = drawnLines.filter(({dataset}) => Number(dataset.line) >= first && Number(dataset.line) <= last);
      // A row of a table is drawn inside the table: it shows as a line of its own.
      return [id, partLines.length ? partLines : this.noteDocument.noteLines(text)];
    }));
  }

  /** Shows the disabled parts struck through at their place. The server gives them in the file's order. */
  addDisabledParts(section, element) {
    const textElement = $(".part-text", element), linesById = this.disabledLinesById(section);
    for (const part of section.disabled) {
      const line = !part.whole_line && elementOfLine(element, part.line);
      if (line) {
        // The spaces around the words keep them apart from the text beside them.
        const words = plainText(part.text), [spaceBefore] = /^\s*/.exec(part.text), [spaceAfter] = /\s*$/.exec(part.text);
        const partButton = Object.assign(create("button", "k-disabled"), {type: "button", textContent: `${spaceBefore}${words}${spaceAfter}`, ariaLabel: `Enable ${words}`});
        Object.assign(partButton.dataset, {act: "enable", part: part.id, tip: "Enable"});
        insertAt(line, this.lineStarts[part.line - 1] + part.column, partButton);
        continue;
      }
      const block = create("div", "k-disabled"), numberAbove = part.after_line ?? part.line;
      block.append(createSwitch(false, part.text, {part: part.id}), ...withoutNumbers(linesById[part.id] ?? this.noteDocument.noteLines(part.text)));
      const lineAbove = [...textElement.children].findLast(({dataset}) => dataset.line && Number(dataset.line) <= numberAbove);
      let lineBelow = lineAbove ? lineAbove.nextElementSibling : textElement.firstElementChild;
      // The parts already there after the same line come first in the file.
      while (lineBelow?.matches(".k-disabled")) lineBelow = lineBelow.nextElementSibling;
      textElement.insertBefore(block, lineBelow);
    }
  }

  goToHeading(slug) {
    const linkedSection = this.parts.find(({heading}) => slugOf(heading) === slug);
    if (linkedSection) this.reveal(linkedSection.key);
  }

  // ---- Approving and deleting.
  approve(sections) {
    const textByKey = Object.fromEntries(sections.map(section => [section.key, section.text]));
    // A section that had an approved text gets it back on an undo, to compare with again.
    const approvedTextByKey = Object.fromEntries(sections.map(section => [section.key, section.approved]));
    return this.screen.make({
      label: `Approved ${sections.length === 1 ? nameOfSection(sections[0]) : plural(sections.length, "section")}`, key: sections[0].key,
      run: async () => {
        const answer = await this.send("approve-file", {sections: textByKey});
        this.keepEarlierApprovals(sections);
        return answer;
      },
      takeBack: () => this.send("approve-file", {sections: textByKey, approved: false, before: approvedTextByKey}),
    });
  }

  sendBack(section) {
    const {key, text} = section, before = this.earlierApprovalOf(section);
    return this.screen.make({label: `Moved ${nameOfSection(section)} back to review`, key,
      run: () => this.send("approve", {key, text, approved: false, before}), takeBack: () => this.send("approve", {key, text, approved: true})});
  }

  /** The file waits in the app's trash, out of the project, until an undo puts it back. The next file to review takes its place on
   * the screen. */
  deleteFile() {
    const {path} = this;
    return this.screen.make({
      label: `Deleted ${nameOf(path)}`, path: "",
      run: async () => {
        const nextPath = this.screen.nextPath(), answer = await post("/api/context/delete", {path});
        if (this.path === path) await this.screen.open(nextPath);
        this.screen.takeFiles(answer);
        return answer;
      },
      takeBack: async () => {
        this.screen.takeFiles(await post("/api/context/restore", {path}));
        await this.screen.open(path);
      },
    });
  }

  // ---- Disabling and enabling parts.
  lineAt(number) { return this.textBetween({line: number, column: 0}, {line: number + 1, column: 0}).replace(/\n$/, ""); }

  /** The `{line, column}` of an offset in the file's text. */
  positionOf(offset) {
    const line = this.lineStarts.findLastIndex(start => start <= offset) + 1;
    return {line, column: offset - this.lineStarts[line - 1]};
  }

  offsetOf({line, column}) { return line > this.lineStarts.length ? this.source.length : this.lineStarts[line - 1] + column; }

  textBetween(start, end) { return this.source.slice(this.offsetOf(start), this.offsetOf(end)); }

  disable(start, end) {
    // The part's id while it is out of the file, and its place while it is in.
    const part = {id: "", start, end};
    this.movedParts.push(part);
    return this.screen.make({label: `Disabled ${quoteOf(this.textBetween(start, end))}`, run: () => this.takeOut(part), takeBack: () => this.putBack(part), placeOf: () => this.placeOf(part.id)});
  }

  /** The box of a disabled part, null once the pane stops showing it. */
  placeOf(id) { return $(controlOf(id), this.element)?.closest(".k-disabled, .lost-part").getBoundingClientRect() ?? null; }

  enable(id, place) {
    // An undo gives the part a new id, which the change that disabled it needs too.
    let part = this.movedParts.find(movedPart => movedPart.id === id);
    if (!part) this.movedParts.push(part = {id});
    const disabledPart = [...this.parts.flatMap(({disabled}) => disabled), ...this.lostParts].find(({id: partId}) => partId === id);
    return this.screen.make({label: `Enabled ${quoteOf(disabledPart?.text ?? "")}`, run: () => this.putBack(part, place), takeBack: () => this.takeOut(part)});
  }

  /** Takes a part out of the file. The focus goes from the switch of its first line to the one that enables it again, and back in
   * `putBack`. */
  async takeOut(part) {
    const {start, end} = part, answer = await this.send("disable", {start, end, text: this.textBetween(start, end)},
      ({id}) => ({from: switchOf(start), to: [controlOf(id)]}));
    part.id = answer.done.id;
    return answer;
  }

  /** Puts a part back in its place, or after the line `place` names. Without its place, the user picks one: false then, for
   * nothing has changed yet. */
  async putBack(part, place = {}) {
    try {
      const answer = await this.send("enable", {id: part.id, ...place},
        done => {
          const {start} = this.textPlaceOf(done);
          return {from: controlOf(part.id), to: [...(start.column ? [] : [switchOf(start)]), `.cm-line[data-line="${start.line}"]`]};
        });
      Object.assign(part, this.textPlaceOf(answer.done));
      this.stopPlacing();
      return answer;
    } catch (error) {
      if (!error.answer?.lost) throw error;
      await this.refresh();
      this.startPlacing(part.id);
      return false;
    }
  }

  /** The place of a part that is back in the file, from its first character on. Whole lines cut from the end of a file without a last
   * line break start with the break before them. */
  textPlaceOf({start, end}) {
    const isAfterBreak = end.line > start.line && end.column > 0 && start.column === this.lineAt(start.line).length;
    return {start: isAfterBreak ? {line: start.line + 1, column: 0} : start, end};
  }

  startPlacing(id) {
    this.stopPlacing();
    hideToast();
    this.placedPart = id;
    // The line can be in a folded section, so every one shows its text until the part has its place.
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

  /** The part of the file the user has selected, `{start, end}`: words inside the text of one section, null for any others. */
  readSelection() {
    const selection = getSelection();
    if (!this.path || this.placedPart || !selection.rangeCount || selection.isCollapsed) return null;
    const range = selection.getRangeAt(0), rangesIn = selector => $$(selector, this.element).map(element => sourceRange(range, element)).filter(Boolean);
    const textRanges = rangesIn(".part-text");
    if (textRanges.length !== 1 || rangesIn("[data-heading]").length) return null;
    const {from: selectedFrom, to: selectedTo} = withMarks(this.source, textRanges[0]), start = this.positionOf(selectedFrom), end = this.positionOf(selectedTo);
    if (!this.source.slice(selectedFrom, selectedTo).trim()) return null;
    // A part that runs to the end of its last line takes that line's break too: whole lines leave no blank line.
    const isWholeLines = start.column === 0 && end.column === this.lineAt(end.line).length;
    return {start, end: isWholeLines ? {line: end.line + 1, column: 0} : end};
  }

  /** Keeps the part of the file the user has selected, for `disableSelection`. Returns whether there is one. */
  takeSelection() {
    this.selectedPart = this.readSelection();
    return Boolean(this.selectedPart);
  }

  disableSelection() { return this.disable(this.selectedPart.start, this.selectedPart.end); }

  // ---- Clicks and keys.
  onClick(event) {
    const line = event.target.closest("[data-line]");
    if (this.placedPart && line) {
      const number = Number(line.dataset.last ?? line.dataset.line);
      return this.enable(this.placedPart, {after_line: number, line_text: this.lineAt(number)});
    }
    if (super.onClick(event)) return true;
    const control = event.target.closest("button[data-act]");
    if (!control) return false;
    const {act, part, first, last} = control.dataset;
    if (act === "delete") this.deleteFile();
    else if (act === "disable") this.disable({line: Number(first), column: 0}, {line: Number(last) + 1, column: 0});
    else if (act === "enable") this.enable(part);
    else if (act === "place") this.startPlacing(part);
    else if (act === "fold") this.toggle(this.openKeys, control.closest(".part").dataset.section);
    return true;
  }

  onKey(event) { return !this.placedPart && super.onKey(event); }
}
