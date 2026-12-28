// An open markdown file under review, on the Context screen and on the map of the Architecture screen: one formatted document. The
// user approves each section beside its heading and each element of a section beside its text, sees the changes since their approval
// and comments. The user also disables parts of a section: each leaves the file and waits in `.kulmine/disabled.json` until the user
// enables it again.
import {escapeHtml, toolHTML} from "/actions.js";
import {Gutter} from "/context_gutter.js";
import {$, $$, ReviewPane} from "/context_pane.js";
import {TOP_OF_FILE, changedHTML, commentToolHTML, idOfPart, isWaitingPart, nameOfElement, nameOfSection, plainText, ringHTML} from "/context_part.js";
import {isToReview} from "/context_tree.js";
import {mergeVersions} from "/note_changes.js";
import {DrawnLines, create, elementOfLine, insertAt, sourceRange, withMarks} from "/note_lines.js";
import {closeOnEscape, hideToast, post, read} from "/shared.js";
import {nameOf, plural} from "/tree.js";

/** The fewest headings that make an outline of the file worth its room. */
const FEWEST_OUTLINED = 4;
/** The most characters of a disabled text in the message about it. */
const LONGEST_QUOTE = 40;
/** The kinds of element drawn as rows of one block. */
const ROW_KINDS = ["row", "property"];
/** A blank line or a line that only divides, like `---`. */
const DIVIDER = /^\s*(?:([-*_])(?:\s*\1){2,}\s*)?$/;
/** A line of tags that are invisible by themselves, like `<div align="center">`. */
const UNSEEN_TAG = /^\s*(?:<\/?(?:a|article|aside|br|center|div|footer|header|hr|main|nav|p|section|span|wbr)(?:\s(?:"[^"]*"|'[^']*'|[^>"'])*)?\/?>\s*)+$/i;
/** The lines to draw above the approved text of an element for its look, by its kind. The approved text lacks the list item
 * around a nested one, or the column names of a row, while they wait for the user. */
const LINES_AROUND = {
  item([firstLine = ""], {depth}) {
    const [indentation] = /^\s*/.exec(firstLine), columnOf = level => Math.floor(indentation.length * level / depth);
    return Array.from({length: depth}, (_, level) => `${" ".repeat(columnOf(level))}- x`);
  },
  row(rowLines) {
    const n_of_columns = rowLines.length === 1 ? rowLines[0].trim().replace(/^\||(?<!\\)\|$/g, "").split(/(?<!\\)\|/).length : 0;
    return n_of_columns ? ["", "---"].map(cellText => `|${` ${cellText} |`.repeat(n_of_columns)}`) : [];
  },
};
const BLOCKS_WITH_ROWS = ".k-md-table-wrap, .k-md-properties, .k-md-pre";

/** The first words of a part of a file, as plain text in quotation marks. */
function quoteOf(partText) {
  const quotedText = plainText(partText);
  return `“${quotedText.length > LONGEST_QUOTE ? `${quotedText.slice(0, LONGEST_QUOTE).trimEnd()}…` : quotedText}”`;
}

/** The address GitHub gives a heading: `shipping-costs`. */
const slugOf = heading => heading.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, "").trim().replace(/\s/g, "-");

/** The selectors of the control that enables a disabled part, and of the one that disables the element at the line `{line}`. */
const enableToolOf = id => `[data-part="${CSS.escape(id)}"]`;
const disableToolOf = ({line}) => `[data-first="${line}"]`;

/** Takes the line numbers off drawn lines that are out of the file, such as the approved text beside the current text. */
function withoutNumbers(lines) {
  for (const line of lines.flatMap(line => [line, ...$$("[data-line]", line)])) delete line.dataset.line;
  return lines;
}

/** The drawn lines of an element without the dividers and the invisible tags around its text. */
function withoutDividers(lines) {
  const isUnseen = line => line.matches(".k-md-html") && !line.textContent.trim() && !$("img, input", line);
  const isText = line => !line.matches(".k-md-blank") && !$(":scope > .k-md-hr", line) && !isUnseen(line);
  return lines.some(isText) ? lines.slice(lines.findIndex(isText), lines.findLastIndex(isText) + 1) : lines;
}

/** The table, the properties or the block of code around a drawn row, null for a line of its own. */
const blockAround = piece => piece?.parentElement?.closest(BLOCKS_WITH_ROWS) ?? null;

/** Puts drawn pieces that the file has no more in `textElement`, between the pieces `above` and `below`: a row stays in its table,
 * and any other piece is a line of its own. */
function insertAbsent(pieces, {above, below}, textElement) {
  const block = blockAround(pieces[0]), isFirstRow = Boolean($("th", pieces[0]));
  const isInSameBlock = piece => block && blockAround(piece)?.className === block.className;
  if (isInSameBlock(above) && !isFirstRow) {
    // An entry of a list is inside its property, and the next property follows that one.
    const rowAbove = pieces[0].matches(".k-md-property") ? above.closest(".k-md-property") : above;
    return rowAbove.after(...pieces);
  }
  if (isInSameBlock(below)) return below.before(...pieces);
  let shownLines = pieces;
  if (block) {
    const newBlock = block.cloneNode(false), innerBlock = $("table, code", block)?.cloneNode(false);
    if (innerBlock) newBlock.append(innerBlock);
    (innerBlock ?? newBlock).append(...pieces);
    shownLines = [newBlock];
  }
  if (above) lineAround(above, textElement).after(...shownLines);
  else textElement.prepend(...shownLines);
}

/** The line of `textElement` that holds a drawn piece. */
const lineAround = (piece, textElement) => [...textElement.children].find(line => line.contains(piece));

/** Draws a blank line at each side of the pieces out of the file where their version has one, `lineAbove` or `lineBelow`, and the
 * page shows none. */
function keepApart(pieces, {lineAbove, lineBelow}, textElement, className) {
  const firstLine = lineAround(pieces[0], textElement), lastLine = lineAround(pieces.at(-1), textElement);
  const isGapMissing = (versionLine, neighbour) => versionLine?.trim() === "" && neighbour && !neighbour.matches(".k-md-blank");
  const createGap = () => create("div", `cm-line k-md-blank ${className}`);
  if (isGapMissing(lineAbove, firstLine.previousElementSibling)) firstLine.before(createGap());
  if (isGapMissing(lineBelow, lastLine.nextElementSibling)) lastLine.after(createGap());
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

/** The pane of the open markdown file. Beside the options of a `ReviewPane`, a screen of instruction files sets `canDisable`, for
 * a tool that disables each element. */
export class FilePane extends ReviewPane {
  constructor(element, screen) {
    super(element, screen);
    // `movedParts` are the parts the user disabled or enabled on this visit, one object each for all of their changes.
    // `earlierTextsByPart` has the approved texts of a section before the user approved it, for the ring to compare with them again
    // when it takes the approval back.
    Object.assign(this, {lostParts: [], movedParts: [], placedPart: "", selectedPart: null, source: "", lineStarts: [], placingBar: createPlacingBar(),
      gutter: new Gutter(element), drawnSections: [], earlierTextsByPart: new Map()});
    $("[data-act=top]", this.placingBar).addEventListener("click", () => this.enable(this.placedPart, {after_line: 0, line_text: ""}));
    $("[data-act=cancel]", this.placingBar).addEventListener("click", () => this.stopPlacing());
  }

  close() {
    this.stopPlacing();
    this.gutter.forget();
    this.gutter.tabStopByKey.clear();
    super.close();
  }

  async refresh() {
    const {path} = this, answer = await read(`/api/review/file?path=${encodeURIComponent(path)}`);
    await this.loadDrawing(answer.sections.map(({text}) => text));
    if (this.path === path) this.take(answer);
  }

  take({sections, lost, done}, focusMoveOf = () => null) {
    const parentKeys = new Set(sections.map(({parent}) => parent));
    for (const section of sections) {
      section.hasOwnText = section.elements.length > 0 || !parentKeys.has(section.key);
      const earlierTexts = this.earlierTextsByPart.get(this.addressOf(section.key));
      if (earlierTexts && section.status === "approved") earlierTexts.approvedText = section.text;
    }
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
    const reviewedFile = await post(`/api/review/${action}`, {path: this.path, ...body});
    this.take(reviewedFile, focusMoveOf);
    await this.screen.readFiles();
    return reviewedFile;
  }

  // ---- Drawing.
  drawContent() {
    const {box, content} = this.noteDocument.createNoteBox(), linesBySection = this.linesBySection(), sectionsToReview = this.parts.filter(isToReview);
    const headings = this.parts.filter(({key}) => key !== TOP_OF_FILE);
    box.classList.add("document");
    box.classList.toggle("has-element-tools", Boolean(this.screen.canDisable));
    this.drawnSections = [];
    content.append(...this.parts.map((section, index) => this.sectionElement(section, linesBySection[index])));
    this.element.innerHTML = this.headHTML({tools: `${sectionsToReview.length ? toolHTML("nextToReview") : ""}${toolHTML("delete", {name: "Delete file"})}`, mainAction: this.mainActionHTML()}) +
      `<div class="paper"><div class="reading">${this.screen.aboutHTML(this.path)}${this.lostPartsHTML()}${this.parts.length ? "" : '<p class="empty">This file is empty.</p>'}</div>` +
      `${headings.length < FEWEST_OUTLINED ? "" : this.outlineHTML(headings.map(section =>
        ({key: section.key, name: nameOfSection(section), level: section.text.match(/^#+/)[0].length, isWaiting: isToReview(section)})))}</div>`;
    const readingColumn = $(".reading", this.element);
    readingColumn.append(box);
    readingColumn.insertAdjacentHTML("beforeend", this.endHTML("Nothing to review in this file."));
    this.gutter.take(this.tree, this.drawnSections);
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
    const {key, elements, is_first_review: isFirstReview} = section, name = nameOfSection(section), element = create("section", "part");
    const isShowingChanges = !this.keysWithoutChanges.has(key), isFolded = this.isFolded(section);
    const hasChanges = elements.some(({before, status}) => before || !isFirstReview && status === "new");
    const canFold = this.isFiltered && elements.length > 0 && !isWaitingPart(section) && this.parts.some(isWaitingPart);
    const foldTool = canFold ? toolHTML("fold", {name: isFolded ? "Show the text" : "Hide the text", label: `Text of ${name}`, attributes: {"aria-expanded": String(!isFolded)}}) : "";
    element.id = idOfPart(this.path, key);
    Object.assign(element.dataset, {kSection: "", section: key});
    element.classList.toggle("is-without-changes", !isShowingChanges);
    element.innerHTML = `<div class="part-head">${ringHTML(this.tree.nodeAt(key), name)}<span class="part-tools">${hasChanges ? changedHTML(isShowingChanges) : ""}${commentToolHTML(section, name)}${foldTool}</span></div>` +
      `<div class="part-controls" role="group" aria-label="Parts of ${escapeHtml(name)}"></div><div class="part-text"></div>`;
    const textElement = $(".part-text", element), heading = key === TOP_OF_FILE ? Object.assign(create("p", "part-label"), {textContent: name}) : lines[0];
    heading.dataset.heading = "";
    $(".ring", element).after(heading);
    const textLines = lines.filter(line => line !== heading), drawnLines = new DrawnLines(textLines);
    textElement.append(...textLines);
    while (textElement.firstElementChild?.matches(".k-md-blank")) textElement.firstElementChild.remove();
    const controls = $(".part-controls", element);
    const entries = [...this.drawElements(section, drawnLines, textElement), ...this.drawDisabledParts(section, drawnLines, element)];
    this.drawControls(entries, controls);
    this.drawnSections.push({key, element, text: textElement, controls, entries});
    textElement.hidden = isFolded;
    return element;
  }

  /** Marks the changes in the drawn text of a section, with its removed elements among the present ones. Returns the drawn pieces of
   * each element with its node, in the order of the page. */
  drawElements({key, elements, compared, is_first_review: isFirstReview}, drawnLines, textElement) {
    const drawnVersion = compared !== null && elements.some(({before}) => before) ? new DrawnLines(this.noteDocument.noteLines(compared)) : null;
    const versionLines = compared?.split("\n") ?? [];
    const piecesOf = element => element.first ? withoutDividers(drawnLines.piecesOf(element, ROW_KINDS.includes(element.kind))) : [];
    let above = null;
    return elements.map((element, position) => {
      const {id, kind, status, before} = element, piecesNow = piecesOf(element);
      const linesBefore = before ? versionLines.slice(before.first - 1, before.last) : [], isRowInTable = kind === "row" && Boolean(before) && drawnVersion.piecesOf(before, true)[0].matches("tr");
      const linesAround = isRowInTable ? [] : LINES_AROUND[kind]?.(linesBefore, element) ?? [];
      const drawnBefore = linesAround.length ? new DrawnLines(this.noteDocument.noteLines([...linesAround, ...linesBefore].join("\n"))) : drawnVersion;
      const extentBefore = linesAround.length ? {first: linesAround.length + 1, last: linesAround.length + linesBefore.length} : before;
      const piecesBefore = before && drawnBefore ? withoutDividers(drawnBefore.piecesOf(extentBefore, ROW_KINDS.includes(kind))) : [];
      let pieces = piecesNow;
      if (status === "removed" && piecesBefore.length) {
        const elementBelow = elements.slice(position + 1).find(({first}) => first);
        insertAbsent(piecesBefore, {above, below: elementBelow ? piecesOf(elementBelow)[0] : null}, textElement);
        for (const piece of withoutNumbers(piecesBefore)) piece.classList.add("k-gone");
        keepApart(piecesBefore, {lineAbove: versionLines[before.first - 2], lineBelow: versionLines[before.last]}, textElement, "k-gone");
        pieces = piecesBefore;
      } else if (piecesBefore.length && piecesNow.length) pieces = mergeVersions(withoutNumbers(piecesBefore), piecesNow);
      else if (status === "new" && !isFirstReview) for (const piece of piecesNow) piece.classList.add("k-came");
      above = pieces.at(-1) ?? above;
      return {node: this.tree.nodeAt(key, id), pieces};
    });
  }

  /** Draws the ring and the tools of each entry, and gives them to it. A disabled part has its enable tool alone. */
  drawControls(entries, controls) {
    controls.innerHTML = entries.map(({node, disabledPart, pieces}) => {
      if (disabledPart) return toolHTML("enable", {className: "element-tool", label: `Enable ${quoteOf(disabledPart.text)}`, attributes: {"data-part": disabledPart.id}});
      const name = this.nameOfNode(node), attributes = {"data-element": node.id}, extent = this.screen.canDisable && pieces.length ? this.extentOf(node, pieces) : null;
      return ringHTML(node, name, {className: "element-ring", attributes}) +
        (extent ? toolHTML("disable", {className: "element-tool", label: `Disable ${name}`, attributes: {...attributes, "data-first": extent.first, "data-last": extent.last}}) : "");
    }).join("");
    const drawnControls = [...controls.children];
    for (const entry of entries) {
      entry.ring = entry.node ? drawnControls.shift() : null;
      entry.tools = drawnControls[0]?.matches(".element-tool") ? [drawnControls.shift()] : [];
    }
  }

  /** The lines of the file an element goes with, `{first, last}`: its own, drawn as `pieces`, and those of the elements inside it,
   * without the dividers around them. Null for a removed one and for the column names, since the rows of their table need them. */
  extentOf(node, pieces) {
    const {kind, first: firstNumber, last: lastNumber} = node.element, isHtml = kind === "html";
    const isDivider = number => DIVIDER.test(this.lineAt(number)) || !isHtml && UNSEEN_TAG.test(this.lineAt(number));
    if (!firstNumber || kind === "row" && lastNumber > firstNumber) return null;
    let first = firstNumber, last = Math.max(...this.tree.coveredBy(node).map(({element}) => element.last ?? 0));
    if (isHtml) {
      // Its own tags may look like the ones around it, so the drawn block tells where it ends.
      const presentPieces = pieces.filter(({dataset}) => dataset.line), {line: lastLine, last: endOfBlock = lastLine} = presentPieces.at(-1).dataset;
      [first, last] = [Number(presentPieces[0].dataset.line), Number(endOfBlock)];
    }
    while (first < last && isDivider(first)) first++;
    while (last > first && isDivider(last)) last--;
    return {first, last};
  }

  /** The drawn pieces of each disabled part that took whole lines, by the part's id. They are drawn among the lines of the section,
   * so a nested list item keeps its level and a row its table. */
  disabledPiecesById({key, line, disabled}) {
    const firstNumber = key === TOP_OF_FILE ? 1 : line, endNumber = this.parts[this.parts.findIndex(part => part.key === key) + 1]?.line ?? Infinity;
    const wholeParts = disabled.filter(({whole_line: isWholeLine}) => isWholeLine), lineTexts = [], places = [];
    const addPartsAfter = number => {
      for (const {id, text} of wholeParts.filter(({after_line: numberAbove}) => numberAbove === number)) {
        const partLines = text.split("\n");
        places.push({id, first: lineTexts.length + 1, last: lineTexts.length + partLines.length});
        lineTexts.push(...partLines);
      }
    };
    if (!wholeParts.length) return {};
    addPartsAfter(firstNumber - 1);
    for (const [index, lineText] of this.source.split("\n").slice(firstNumber - 1, endNumber - 1).entries()) {
      lineTexts.push(lineText);
      addPartsAfter(firstNumber + index);
    }
    const drawnLines = new DrawnLines(this.noteDocument.noteLines(lineTexts.join("\n")));
    return Object.fromEntries(places.map(({id, first, last}) => [id, drawnLines.piecesOf({first, last})]));
  }

  /** Shows the disabled parts struck through at their place, in the file's order, as the server gives them. Returns the entries of
   * those that took whole lines. */
  drawDisabledParts(section, drawnLines, element) {
    const textElement = $(".part-text", element), piecesById = this.disabledPiecesById(section), entries = [];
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
      const pieces = piecesById[part.id] ?? this.noteDocument.noteLines(part.text), {above, below} = drawnLines.around(part.after_line ?? part.line, Boolean(blockAround(pieces[0])));
      // The parts already there after the same line come first in the file. The text leaves out the blank lines at its start.
      const firstLine = textElement.firstElementChild;
      let lastAbove = above && textElement.contains(above) ? above : firstLine?.matches(".k-disabled") ? firstLine : null;
      while (lastAbove?.nextElementSibling?.matches(".k-disabled")) lastAbove = lastAbove.nextElementSibling;
      insertAbsent(pieces, {above: lastAbove, below}, textElement);
      for (const piece of withoutNumbers(pieces)) piece.classList.add("k-disabled");
      const lineNumberAbove = part.after_line ?? part.line;
      keepApart(pieces, {lineAbove: this.lineAt(lineNumberAbove), lineBelow: this.lineAt(lineNumberAbove + 1)}, textElement, "k-disabled");
      entries.push({disabledPart: part, pieces});
    }
    return entries;
  }

  goToHeading(slug) {
    const linkedSection = this.parts.find(({heading}) => slugOf(heading) === slug);
    if (linkedSection) this.reveal(linkedSection.key);
  }

  // ---- The current element.
  currentNode() { return this.gutter.current ?? super.currentNode(); }

  boxOf(node) {
    const boxes = this.gutter.piecesOf(node).map(piece => piece.getBoundingClientRect()).filter(({height}) => height);
    return {top: Math.min(...boxes.map(({top}) => top)), bottom: Math.max(...boxes.map(({bottom}) => bottom))};
  }

  /** Comments on the text of an element, or on a section by its heading. A removed element has no text left to comment on. */
  comment(node) {
    const pieces = this.gutter.piecesOf(node).filter(piece => !piece.matches(".k-gone"));
    if (!pieces.length) return super.comment(node);
    return this.screen.commentOn(pieces[0], {lastPiece: pieces.at(-1), openerSelector: `.ring[data-element="${CSS.escape(node.id)}"]`});
  }

  // ---- Approving and deleting.
  nameOfNode({part, element}) {
    if (!element) return nameOfSection(part);
    return `${element.status === "removed" ? "the removal of " : ""}${nameOfElement(element)}`;
  }

  addressOf(key) { return `${this.path}\n${key}`; }

  /** Keeps the texts the user had approved in each section before an approval, `textsByKey` as the server gives them. Until the whole
   * section is approved, the texts before the first of its approvals stay the ones to compare with. */
  keepEarlierTexts(textsByKey) {
    for (const [key, texts] of Object.entries(textsByKey)) {
      const earlierTexts = this.earlierTextsByPart.get(this.addressOf(key)), {text, status} = this.partOf(key) ?? {};
      if (!earlierTexts || earlierTexts.approvedText !== undefined && earlierTexts.approvedText !== text) {
        this.earlierTextsByPart.set(this.addressOf(key), {texts, approvedText: status === "approved" ? text : undefined});
      }
    }
  }

  approve(nodes) {
    const sections = this.tree.textsOf(nodes, true);
    let textsBefore = {};
    return this.screen.make({
      label: `Approved ${nodes.length === 1 ? this.nameOfNode(nodes[0]) : plural(nodes.length, "section")}`, key: nodes[0].key,
      run: async () => {
        const answer = await this.send("approve", {sections, approved: true});
        textsBefore = answer.done.replaced;
        this.keepEarlierTexts(textsBefore);
        return answer;
      },
      takeBack: () => this.send("restore-approvals", {approvals: textsBefore}),
    });
  }

  sendBack(node) {
    const sections = this.tree.textsOf([node], false);
    const earlier = Object.fromEntries(Object.keys(sections).flatMap(key => {
      const earlierTexts = this.earlierTextsByPart.get(this.addressOf(key));
      return earlierTexts ? [[key, earlierTexts.texts]] : [];
    }));
    let textsBefore = {};
    return this.screen.make({
      label: `Moved ${this.nameOfNode(node)} back to review`, key: node.key,
      run: async () => {
        const answer = await this.send("approve", {sections, approved: false, earlier});
        textsBefore = answer.done.replaced;
        return answer;
      },
      takeBack: () => this.send("restore-approvals", {approvals: textsBefore}),
    });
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
  placeOf(id) {
    const entry = this.drawnSections.flatMap(({entries}) => entries).find(({disabledPart}) => disabledPart?.id === id);
    const place = entry?.pieces[0] ?? $(enableToolOf(id), this.element)?.closest(".k-disabled, .lost-part");
    return place?.isConnected ? place.getBoundingClientRect() : null;
  }

  enable(id, place) {
    // An undo gives the part a new id, and the change that disabled the part needs that id too.
    let part = this.movedParts.find(movedPart => movedPart.id === id);
    if (!part) this.movedParts.push(part = {id});
    const disabledPart = [...this.parts.flatMap(({disabled}) => disabled), ...this.lostParts].find(({id: partId}) => partId === id);
    return this.screen.make({label: `Enabled ${quoteOf(disabledPart?.text ?? "")}`, run: () => this.putBack(part, place), takeBack: () => this.takeOut(part)});
  }

  /** Takes a part out of the file. The focus goes from its disable tool to its enable tool, and back in `putBack`. */
  async takeOut(part) {
    const {start, end} = part, answer = await this.send("disable", {start, end, text: this.textBetween(start, end)},
      ({id}) => ({from: disableToolOf(start), to: [enableToolOf(id)]}));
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
          return {from: enableToolOf(part.id), to: [...(start.column ? [] : [disableToolOf(start)]), `.cm-line[data-line="${start.line}"]`]};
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
