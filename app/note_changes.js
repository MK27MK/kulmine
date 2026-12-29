// The changes between two versions of a note, marked in the drawn page: the added words, the removed words beside
// them, and whole lines where little of the old text remains. It works on the drawn elements, so a table, a list and a code
// block keep their look, and the marks never touch the markdown.
import {create, keepPlace, placeOfText, placedText, splitText} from "/note_lines.js";

// A number with its separators, an address and a word with an apostrophe are one word each.
const WORDS = /\s+|[\p{L}\p{N}_]+(?:[.,:/'’-][\p{L}\p{N}_]+)*|[^\s\p{L}\p{N}_]/gu;
/** The share of its words a line keeps to be the same line, changed. */
const SAME_LINE = 0.4;
/** Above this many pairs to compare, a passage counts as replaced: the comparison would hold the page. */
const MOST_PAIRS = 4_000_000;

/** The pairs of equal entries of two lists, by index, in order: their longest common subsequence. */
export function commonPairs(before, after) {
  let start = 0, endBefore = before.length, endAfter = after.length;
  const pairs = [], tail = [];
  while (start < endBefore && start < endAfter && before[start] === after[start]) pairs.push([start, start++]);
  while (endBefore > start && endAfter > start && before[endBefore - 1] === after[endAfter - 1]) tail.push([--endBefore, --endAfter]);
  const n_of_before = endBefore - start, n_of_after = endAfter - start;
  if (n_of_before && n_of_after && n_of_before * n_of_after <= MOST_PAIRS) {
    const lengths = Array.from({length: n_of_before + 1}, () => new Uint32Array(n_of_after + 1));
    for (let row = n_of_before - 1; row >= 0; row--) {
      for (let column = n_of_after - 1; column >= 0; column--) {
        lengths[row][column] = before[start + row] === after[start + column] ? lengths[row + 1][column + 1] + 1
          : Math.max(lengths[row + 1][column], lengths[row][column + 1]);
      }
    }
    for (let row = 0, column = 0; row < n_of_before && column < n_of_after;) {
      if (before[start + row] === after[start + column]) pairs.push([start + row++, start + column++]);
      else if (lengths[row + 1][column] >= lengths[row][column + 1]) row++;
      else column++;
    }
  }
  return [...pairs, ...tail.reverse()];
}

/** The stretches where two lists differ: `{before: [from, to], after: [from, to]}`, one of the two empty at times. */
export function differences(before, after) {
  const found = [];
  let atBefore = 0, atAfter = 0;
  for (const [indexBefore, indexAfter] of [...commonPairs(before, after), [before.length, after.length]]) {
    if (indexBefore > atBefore || indexAfter > atAfter) found.push({before: [atBefore, indexBefore], after: [atAfter, indexAfter]});
    [atBefore, atAfter] = [indexBefore + 1, indexAfter + 1];
  }
  return found;
}

const ROWS = "tr, .k-md-code-line, .k-md-property", WHOLE = ".k-md-math, .k-md-image, .k-md-frame";
const signature = element => [element.localName, element.className, element.textContent, ...[...element.querySelectorAll("img")].map(({src}) => src)].join(" ");
const isBlank = element => !element.textContent.trim() && !element.querySelector("img, iframe, .k-md-hr");
const headingOf = element => /k-md-h\d/.exec(element.className)?.[0];
const wordsOf = element => (element.textContent.match(WORDS) || []).filter(word => word.trim());

/** Whether a line is an earlier one with other words, rather than a new line in its place. */
function isSameLine(before, now) {
  if (before.localName !== now.localName || headingOf(before) !== headingOf(now) || now.matches(WHOLE)) return false;
  const wordsBefore = wordsOf(before), wordsNow = wordsOf(now);
  return 2 * commonPairs(wordsBefore, wordsNow).length >= SAME_LINE * (wordsBefore.length + wordsNow.length);
}

/** Marks in `linesNow` the changes since `linesBefore`, and returns the lines to show in order: the present ones, with the
 * removed ones among them. */
export function mergeLines(linesBefore, linesNow) {
  const before = linesBefore.filter(line => !isBlank(line)), now = linesNow.filter(line => !isBlank(line));
  /** The removed lines by the present line they stood before; the last ones of the text under null. */
  const goneBefore = new Map();
  for (const {before: [goneFrom, goneTo], after: [cameFrom, cameTo]} of differences(before.map(signature), now.map(signature))) {
    // The removed lines stand over the new lines that take their place.
    let next = goneFrom, firstNewLine = null;
    const leave = (end, follower) => {
      if (end > next) goneBefore.set(follower, before.slice(next, end));
      next = end;
    };
    for (let index = cameFrom; index < cameTo; index++) {
      const twin = before.slice(next, goneTo).findIndex(line => isSameLine(line, now[index]));
      if (twin < 0) {
        now[index].classList.add("k-came");
        firstNewLine ??= now[index];
        continue;
      }
      leave(next + twin, firstNewLine ?? now[index]);
      firstNewLine = null;
      markInside(before[next++], now[index]);
    }
    leave(goneTo, firstNewLine ?? now[cameTo] ?? null);
  }
  const goneAt = line => (goneBefore.get(line) || []).map(gone => { gone.classList.add("k-gone"); return gone; });
  return [...linesNow.flatMap(line => [...goneAt(line), line]), ...goneAt(null)];
}

/** Marks the changes between two versions of one paragraph, list item or table row, `piecesNow` since `piecesBefore`, and
 * places the removed lines on the page among the present ones. Returns all the pieces in order. */
export function mergeVersions(piecesBefore, piecesNow) {
  if (piecesBefore.length === 1 && piecesNow.length === 1 && piecesBefore[0].localName === piecesNow[0].localName) {
    markInside(piecesBefore[0], piecesNow[0]);
    return piecesNow;
  }
  const pieces = mergeLines(piecesBefore, piecesNow);
  let above = null;
  for (const piece of pieces) {
    if (!piecesNow.includes(piece)) above ? above.after(piece) : piecesNow[0].before(piece);
    above = piece;
  }
  return pieces;
}

function markInside(before, now) {
  const [rowsBefore, rowsNow] = [before, now].map(block => [...block.querySelectorAll(ROWS)]);
  // A block of HTML may hold a text beside its table.
  if (rowsNow.length && !now.matches(".k-md-html")) {
    let above = null;
    for (const row of mergeLines(rowsBefore, rowsNow)) {
      if (!rowsNow.includes(row)) above ? above.after(row) : rowsNow[0].before(row);
      above = row;
    }
  // A cell of a new column has no earlier text, so all of its words are new.
  } else if (now.cells) [...now.cells].forEach((cell, column) => markWords(before.cells[column] ?? create("td", ""), cell));
  else markWords(before, now);
}

/** The words of a line with their place in its text nodes. A formula is one word: its parts mean nothing alone. */
function* placedWords(parent) {
  for (const node of parent.childNodes) {
    if (node.nodeType === Node.TEXT_NODE) for (const {0: word, index: at} of node.data.matchAll(WORDS)) yield {node, at, word};
    else if (node.matches(WHOLE)) yield {node, at: 0, word: node.querySelector("img, iframe")?.src || node.textContent, shownWord: node.querySelector("img")?.alt || node.textContent};
    else yield* placedWords(node);
  }
}

function markWords(before, now) {
  const wordsBefore = [...placedWords(before)], wordsNow = [...placedWords(now)];
  const changes = differences(wordsBefore.map(({word}) => word), wordsNow.map(({word}) => word)).reduce((joined, change) => {
    // Two changes with a space between them read as one.
    const last = joined.at(-1);
    if (last && wordsNow.slice(last.after[1], change.after[0]).every(({word}) => !word.trim())) {
      last.before[1] = change.before[1];
      last.after[1] = change.after[1];
      return joined;
    }
    return [...joined, change];
  }, []);
  // From the last to the first: a mark splits its text node, and the places before the split stay.
  for (const {before: [goneFrom, goneTo], after: [cameFrom, cameTo]} of changes.reverse()) {
    const removed = create("del", "k-gone"), goneWords = wordsBefore.slice(goneFrom, goneTo);
    for (const [index, goneWord] of goneWords.entries()) {
      if (index && blockAround(goneWords[index - 1].node) !== blockAround(goneWord.node)) removed.append(" ");
      removed.append(removedWord(goneWord));
    }
    let follower = wordsNow[cameTo] ? startAt(wordsNow[cameTo]) : null;
    for (const word of wordsNow.slice(cameFrom, cameTo).reverse()) follower = markAdded(word);
    if (!removed.textContent.trim()) continue;
    if (follower) follower.before(removed);
    else now.append(removed);
  }
  // A change inside a closed `<details>` would stay out of sight.
  for (const details of now.querySelectorAll("details:has(ins, del)")) details.open = true;
}

/** A removed word with its place in the version it comes from. A formula, a link or the row of a table has one place as a whole. */
function removedWord({node, at, word, shownWord = word}) {
  const {from, isWhole} = placeOfText(node, at) ?? {};
  if (from === undefined) return document.createTextNode(shownWord);
  if (!isWhole) return placedText(shownWord, from);
  const whole = Object.assign(create("span", ""), {textContent: shownWord});
  keepPlace(whole, placeOfText(node, at));
  return whole;
}

const blockAround = node => node.parentElement.closest("td, th, li, dt, dd, div, p, summary");

/** The node that starts at a word, split off its text node when others stand before it. */
const startAt = ({node, at}) => at ? splitText(node, at) : node;

/** Marks an added word, in the mark of the word after it when they touch. */
function markAdded(word) {
  const start = startAt(word);
  if (start.nodeType === Node.TEXT_NODE && start.data.length > word.word.length) splitText(start, word.word.length);
  const nextNode = start.nextSibling, mark = nextNode?.localName === "ins" ? nextNode : create("ins", "");
  if (mark !== nextNode) start.before(mark);
  mark.prepend(start);
  return mark;
}
