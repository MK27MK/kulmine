// The way back from a drawn note to its markdown. A drawing (note_document.js) records the place in the source of each piece of
// text it draws, and the functions here turn a selection on the page into positions in the source, or put an element at a
// position. `plainLines` draws the markdown as written, for a computer where the parser fails to load.

/** The offset in the source of each drawn text node, and `{from, to}` for an element drawn in place of a piece of markdown. */
const placeByNode = new WeakMap();

/** The elements that show a text the file has no more: a removed word, a removed line, a disabled part. */
export const ABSENT = ".k-gone, .k-disabled";

export const create = (tag, className) => Object.assign(document.createElement(tag), {className});

export const keepPlace = (node, place) => { placeByNode.set(node, place); };

/** Removes the places of every node under `root`, for a subtree with one place, like the row of a table. */
export function forgetPlaces(root) {
  const walker = document.createTreeWalker(root);
  while (walker.nextNode()) placeByNode.delete(walker.currentNode);
}

/** A text node with its place in the source. */
export function placedText(text, offset) {
  const node = document.createTextNode(text);
  keepPlace(node, offset);
  return node;
}

/** Splits a text node, and gives the second half its own place. Returns that half, or the whole node for a split at its start. */
export function splitText(node, at) {
  if (!at) return node;
  const secondHalf = node.splitText(at), offset = placeByNode.get(node);
  if (offset !== undefined) keepPlace(secondHalf, offset + at);
  return secondHalf;
}

/** The place `{from, to}` in the source of the element drawn around a node, null for text drawn as it is written. */
function placeAround(node) {
  for (let around = node.parentElement; around; around = around.parentElement) {
    const place = placeByNode.get(around);
    if (place) return place;
  }
  return null;
}

/** The place in the source of the character `at` of a text node, `{from}`, or of the element drawn in place of its markdown,
 * `{from, to, isWhole}`; null without one. */
export function placeOfText(node, at) {
  const place = placeAround(node) ?? placeByNode.get(node);
  if (place === undefined) return null;
  return typeof place === "number" ? {from: place + at} : {...place, isWhole: true};
}

function* presentTexts(root, isAbsentIncluded = false) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) if (isAbsentIncluded || !walker.currentNode.parentElement.closest(ABSENT)) yield walker.currentNode;
}

/** The positions `{from, to}` in the source of the text a range covers inside `root`, null when the range covers none of it. A
 * formula, a link to a note or a row of a table counts as a whole. `isAbsentIncluded` counts the texts of `ABSENT` too, for a removed
 * line drawn from its own version. */
export function sourceRange(range, root, {isAbsentIncluded = false} = {}) {
  const placedNodes = [];
  for (const node of presentTexts(root, isAbsentIncluded)) {
    if (!range.intersectsNode(node)) continue;
    const start = node === range.startContainer ? range.startOffset : 0, end = node === range.endContainer ? range.endOffset : node.length;
    if (end <= start) continue;
    const place = placeAround(node), offset = placeByNode.get(node);
    if (place) placedNodes.push(place);
    else if (offset !== undefined) placedNodes.push({from: offset + start, to: offset + end});
  }
  return placedNodes.length ? {from: Math.min(...placedNodes.map(({from}) => from)), to: Math.max(...placedNodes.map(({to}) => to))} : null;
}

/** The way there: the text drawn inside `root` from the positions `{from, to}` of the source, as ranges, with the same option. */
export function drawnRanges(root, {from, to}, {isAbsentIncluded = false} = {}) {
  const ranges = [];
  for (const node of presentTexts(root, isAbsentIncluded)) {
    const place = placeAround(node), offset = placeByNode.get(node);
    if (!place && offset === undefined) continue;
    const start = place ? 0 : Math.max(0, from - offset), end = place ? node.length : Math.min(node.length, to - offset);
    if (end <= start || place && (place.to <= from || to <= place.from)) continue;
    const range = document.createRange();
    range.setStart(node, start);
    range.setEnd(node, end);
    ranges.push(range);
  }
  return ranges;
}

const PAIRED_MARKS = ["**", "__", "~~", "==", "*", "_", "`"];

/** The positions that also take the marks left empty by a removal: the asterisks around a bold text, the address of a link, and
 * the bullet of an item whose whole text goes. An item that keeps some of its text keeps its bullet. */
export function withMarks(source, {from, to}) {
  let isWider = true;
  while (isWider) {
    const mark = PAIRED_MARKS.find(pair => source.endsWith(pair, from) && source.startsWith(pair, to));
    const address = source[from - 1] === "[" && /^\]\([^)\n]*\)/.exec(source.slice(to));
    // A removal from the first letter of "**Order** shipped" on takes the closing mark, so the opening one goes too.
    const isCutInTwo = pairedMark => source.slice(from, to).split(pairedMark).length % 2 === 0;
    const openingMark = PAIRED_MARKS.find(pairedMark => source.endsWith(pairedMark, from) && isCutInTwo(pairedMark));
    const closingMark = PAIRED_MARKS.find(pairedMark => source.startsWith(pairedMark, to) && isCutInTwo(pairedMark));
    isWider = Boolean(mark || address || openingMark || closingMark);
    if (mark) [from, to] = [from - mark.length, to + mark.length];
    else if (openingMark) from -= openingMark.length;
    else if (closingMark) to += closingMark.length;
    else if (address) [from, to] = [from - 1, to + address[0].length];
  }
  const lineFrom = source.lastIndexOf("\n", from - 1) + 1, isAtLineEnd = to === source.length || source[to] === "\n";
  const [bullet = ""] = /^[^\S\n]*([-*+]|\d+[.)])[^\S\n]+(\[[ xX]\][^\S\n]+)?/.exec(source.slice(lineFrom)) || [], textFrom = lineFrom + bullet.length;
  if (from <= textFrom) from = isAtLineEnd ? lineFrom : textFrom;
  return {from, to};
}

/** The innermost element drawn for a line of the source, such as the HTML block around the line; undefined without one. */
export const elementOfLine = (root, number) => [...root.querySelectorAll("[data-line]")]
  .findLast(({dataset: {line, last = line}}) => Number(line) <= number && number <= Number(last));

/** Puts an element at a position of the source, in the text drawn there, or beside a formula or a link that covers it. */
export function insertAt(root, position, element) {
  let lastText = null;
  for (const node of presentTexts(root)) {
    const place = placeAround(node), offset = placeByNode.get(node);
    if (place ? place.from >= position : offset >= position) return (place ? node.parentElement : node).before(element);
    if (!place && position < offset + node.length) return splitText(node, position - offset).before(element);
    if (!place && position === offset + node.length) return node.after(element);
    lastText = node;
  }
  if (lastText) lastText.after(element);
  else root.append(element);
}

const lineNumber = ({dataset}) => Number(dataset.line);

/** The drawn lines of a note, found by their numbers in the source. A table, a block of code and the properties are one drawn line
 * with rows inside. */
export class DrawnLines {
  constructor(lines) { this.places = lines.map(line => ({line, first: lineNumber(line), last: Number(line.dataset.last ?? line.dataset.line), innerLines: null})); }

  innerLinesOf(place) {
    place.innerLines ??= place.last > place.first ? [...place.line.querySelectorAll("[data-line]")] : [];
    return place.innerLines;
  }

  /** The drawn pieces of the source lines from `first` to `last`, without the blank lines around them: the rows alone of a block with
   * other lines too, or of every block when `isByRow`. */
  piecesOf({first, last}, isByRow = false) {
    const pieces = [];
    let low = 0, high = this.places.length;
    while (low < high) {
      const middle = (low + high) >> 1;
      if (this.places[middle].last < first) low = middle + 1;
      else high = middle;
    }
    for (const place of this.places.slice(low)) {
      if (place.first > last) break;
      const isWhole = !isByRow && place.first >= first && place.last <= last;
      const coveredRows = isWhole ? [] : this.innerLinesOf(place).filter(row => lineNumber(row) >= first && lineNumber(row) <= last);
      // An entry of a list is inside the row of its property.
      if (coveredRows.length) pieces.push(...coveredRows.filter(row => !coveredRows.includes(row.parentElement.closest("[data-line]"))));
      else pieces.push(place.line);
    }
    while (pieces[0]?.matches(".k-md-blank")) pieces.shift();
    while (pieces.at(-1)?.matches(".k-md-blank")) pieces.pop();
    return pieces;
  }

  /** The drawn lines around the end of the line `sourceLineNumber`, `{above, below}`, each null at an end of the note. Inside a
   * block, and at its foot when `isByRow`, they are rows. */
  around(sourceLineNumber, isByRow = false) {
    const placeIndex = this.places.findLastIndex(({first}) => first <= sourceLineNumber), place = this.places[placeIndex];
    if (!place) return {above: null, below: this.places[0]?.line ?? null};
    const blockRows = place.last > sourceLineNumber || isByRow ? this.innerLinesOf(place) : [];
    if (!blockRows.length) return {above: place.line, below: this.places[placeIndex + 1]?.line ?? null};
    return {above: blockRows.findLast(row => lineNumber(row) <= sourceLineNumber) ?? null, below: blockRows.find(row => lineNumber(row) > sourceLineNumber) ?? null};
  }
}

/** The markdown as written, one element for each line, with the interface of `noteLines` in note_document.js. */
export function plainLines(source) {
  let offset = 0;
  return source.split("\n").map((text, index) => {
    const line = create("div", `cm-line${text ? "" : " k-md-blank"}`);
    line.dataset.line = index + 1;
    line.append(placedText(text, offset));
    offset += text.length + 1;
    return line;
  });
}
