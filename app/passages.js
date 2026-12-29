// The passages of a page the user can point at: a paragraph, a heading with its section, a list entry, a table row, a card,
// a figure, a definition, a term with a note, or the text they selected.
// A passage is `{kind, anchor, elements, range}`: `anchor` is the element a control stands beside (the heading of a
// section), `elements` are the ones the passage covers, `range` is the text of a selection or a term.
// `describe` turns a passage into the words kept in the page's store, `findPassages` turns them back into the passages
// after an agent rewrote the page, and `placeBeside` finds the free place next to a passage for a control of kulmine's.
import {FORMULA, textOfFormula} from "/formula_text.js";
import {ABSENT} from "/note_lines.js";
import {addStyle, attach, uiElement} from "/shared.js";

export const HEADINGS = "h1, h2, h3, h4, h5, h6";
export const PICTURES = "img, svg, canvas, video, iframe";
const CONTROLS = "button, input, select, textarea, label, [role=button], [contenteditable]";
const KULMINE = ".k-ui, .k-note";
// The parts the user works with instead of reading them, and the hints of the shared component about them: no passage
// starts there.
export const WORKED = `${CONTROLS}, nav, [data-k-reply], .k-news, .k-hint`;
export const UNREAD = `script, style, template, noscript, ${KULMINE}`;
// KaTeX repeats each formula in MathML for screen readers.
const UNDRAWN = `${UNREAD}, .katex-mathml`;
const UNSEEN = `${UNDRAWN}, ${ABSENT}`;
export const BLOCKS = "address, article, aside, blockquote, caption, dd, details, div, dl, dt, figcaption, figure, footer, h1, h2, h3, h4, "
  + "h5, h6, header, li, main, nav, ol, p, pre, section, summary, table, td, th, tr, ul";
export const SMALLEST_FIGURE = 64;
const SMALL_CARD_LENGTH = 240;

// ---- The passage around a point of the page.
/** The smallest passage around `element`, or null over blank space and over a control the user works with. */
export function passageAt(element) {
  // Outside the body are kulmine's own elements, and the elements their own click removed.
  if (!document.body.contains(element) || element.closest(WORKED)) return null;
  let found = null;
  for (let around = element; around && around !== document.body; around = around.parentElement) {
    const passage = passageFrom(around);
    if (passage && (!found || isSmallCard(passage))) found = passage;
  }
  return found;
}

/** Every passage of the page, in reading order. */
export function allPassages() {
  const passageByAnchor = new Map();
  const collect = parent => {
    for (const element of parent.children) {
      if (element.matches(`${UNSEEN}, ${WORKED}`)) continue;
      const passage = passageFrom(element);
      if (passage && !passageByAnchor.has(passage.anchor)) passageByAnchor.set(passage.anchor, passage);
      if (!passage || !isSmallCard(passage)) collect(element);
    }
  };
  collect(document.body);
  return [...passageByAnchor.values()];
}

// A card with a name, a number and a line of text is one passage: a part of it says little alone.
const isSmallCard = ({kind, anchor}) => kind === "card" && textOf([anchor]).length <= SMALL_CARD_LENGTH
  && !anchor.querySelector("li, tr, dt, pre, details");

function passageFrom(element) {
  const tag = element.localName;
  const whole = kind => ({kind, anchor: element, elements: [element]});
  if (element.ownerSVGElement || element.closest(".katex")) return null;
  if (element.matches(HEADINGS)) return {kind: "section", anchor: element, elements: sectionUnder(element)};
  if (tag === "details") return {kind: "section", anchor: element.querySelector("summary") || element, elements: [element]};
  if (tag === "dt" || tag === "dd") {
    const elements = definitionAround(element);
    return {kind: "definition", anchor: elements[0], elements};
  }
  if (tag === "table") return whole("table");
  // The row of column names stands for its table.
  if (tag === "tr") return element.querySelector("td") ? whole("row") : passageFrom(element.closest("table"));
  if (tag === "li") return whole("entry");
  if (tag === "blockquote") return whole("quote");
  if (tag === "pre") return whole("code");
  if (tag === "figure") return whole("figure");
  if (element.matches(PICTURES)) {
    const {width, height} = element.getBoundingClientRect();
    return Math.min(width, height) < SMALLEST_FIGURE || element.closest("figure") ? null : whole("figure");
  }
  // A cell, a caption and the text inside a list entry or a quote belong to the element around them.
  if (element.matches("td, th, caption, summary")
    || element.parentElement.closest(`li, td, th, caption, blockquote, dd, dt, figure, summary, p, ${HEADINGS}`)) return null;
  if (tag === "p" || element.matches(".katex-display")) return whole("paragraph");
  if (isCard(element)) return whole("card");
  return hasOwnText(element) && !getComputedStyle(element).display.startsWith("inline") ? whole("paragraph") : null;
}

const hasOwnText = element => [...element.childNodes].some(node => node.nodeType === Node.TEXT_NODE && node.data.trim());
const isClear = color => /^(transparent|rgba\(.*, 0\))$/.test(color);

// Whether the element draws a box: a fill of its own, a shadow, or a border on two sides or more.
function isSurface(element) {
  const style = getComputedStyle(element);
  if (style.display.startsWith("inline")) return false;
  const n_of_borders = ["Top", "Right", "Bottom", "Left"].filter(side =>
    parseFloat(style[`border${side}Width`]) > 0 && style[`border${side}Style`] !== "none").length;
  if (n_of_borders >= 2 || style.boxShadow !== "none") return true;
  if (isClear(style.backgroundColor)) return false;
  let around = element.parentElement;
  while (around && isClear(getComputedStyle(around).backgroundColor)) around = around.parentElement;
  return !around || getComputedStyle(around).backgroundColor !== style.backgroundColor;
}

// A surface that holds the page's title or several of its topics is the page itself.
const isCard = element => !element.matches("main, header, footer") && isSurface(element)
  && !element.querySelector("h1") && element.querySelectorAll("h2").length < 2
  && Boolean(element.textContent.trim() || element.querySelector(PICTURES));

// The heading and every element after it up to the next heading of its level. The section starts at the heading's wrapper
// when that wrapper only opens the section: a header, the box around the page's title, or a box that adds a number to the
// heading.
function sectionUnder(heading) {
  let start = heading;
  for (let around = heading.parentElement; !around.matches("body, main, section, article"); around = around.parentElement) {
    const headings = around.querySelectorAll(HEADINGS);
    const addsLittle = !around.querySelector("p, ul, ol, dl, table, figure, pre, blockquote")
      && textOf([around]).length <= textOf([heading]).length + 24;
    if (headings[0] !== heading || !(around.localName === "header" || headings.length === 1 && (heading.localName === "h1" || addsLittle))) break;
    start = around;
  }
  const startsAnother = element =>
    (element.matches(HEADINGS) ? element : element.querySelector(HEADINGS))?.localName <= heading.localName;
  const elements = [start];
  for (let next = start.nextElementSibling; next && !startsAnother(next); next = next.nextElementSibling) {
    if (!next.matches(`${UNSEEN}, ${WORKED}`)) elements.push(next);
  }
  return elements;
}

/** The heading of the smallest section around the passage: its own heading for a section. */
export const headingOver = ({anchor}) => [...document.querySelectorAll(HEADINGS)].findLast(heading =>
  (heading === anchor || heading.compareDocumentPosition(anchor) & Node.DOCUMENT_POSITION_FOLLOWING)
  && sectionUnder(heading).some(element => element.contains(anchor)));

// One or more terms (`dt`) with the descriptions (`dd`) after them.
function definitionAround(element) {
  const startsDefinition = part => part.localName === "dt" && part.previousElementSibling?.localName !== "dt";
  let first = element;
  while (!startsDefinition(first) && first.previousElementSibling) first = first.previousElementSibling;
  const elements = [first];
  for (let next = first.nextElementSibling; next && !startsDefinition(next); next = next.nextElementSibling) elements.push(next);
  return elements;
}

const passageOfRange = (kind, range) => {
  const start = range.startContainer;
  const anchor = start.nodeType === Node.ELEMENT_NODE ? start : start.parentElement;
  return {kind, anchor, elements: [anchor], range};
};

/** The passage the user selected, or null when the selection is empty or outside the page's text. */
export function selectedPassage() {
  const selection = getSelection();
  const range = selection.rangeCount && !selection.isCollapsed && drawnIn(selection.getRangeAt(0));
  const passage = range && passageOfRange("selection", range);
  return !passage || passage.anchor.closest(`${KULMINE}, input, textarea, [contenteditable]`) ? null : passage;
}

// The range from its first to its last word, null without any: a triple click ends at the start of the next element. A selection of
// removed words alone is a passage too, also when the browser starts it at the end of the text before them.
function drawnIn(range) {
  const hasWords = node => partIn(range, node).trim(), presentNodes = textNodesIn(range).filter(hasWords);
  const nodes = presentNodes.length ? presentNodes
    : [...textNodes(range.commonAncestorContainer, UNDRAWN)].filter(node => range.intersectsNode(node) && hasWords(node));
  if (!nodes.length) return null;
  const drawn = range.cloneRange();
  if (nodes[0] !== range.startContainer) drawn.setStart(nodes[0], 0);
  if (nodes.at(-1) !== range.endContainer) drawn.setEnd(nodes.at(-1), nodes.at(-1).length);
  return drawn;
}

/** The passage of an element's whole text, as if the user had selected it: nobody can select the words of a button. */
export function passageOfText(element) {
  const range = document.createRange();
  range.selectNodeContents(element);
  return passageOfRange("selection", range);
}

/** The passage of a term, from its link on the page. */
export function passageOfTerm(link) {
  const range = document.createRange();
  range.selectNodeContents(link);
  return {...passageOfRange("term", range), anchor: link, name: link.dataset.term};
}

const isOverlapping = (first, second) => first.compareBoundaryPoints(Range.START_TO_END, second) > 0
  && first.compareBoundaryPoints(Range.END_TO_START, second) < 0;
export const isSamePassage = (first, second) => first.kind === second.kind && (!first.range ? first.anchor === second.anchor
  : quoteOf(first) === quoteOf(second) && (first.kind === "term" || isOverlapping(first.range, second.range)));

const startOf = ({anchor, range}) => {
  const start = document.createRange();
  if (range) start.setStart(range.startContainer, range.startOffset);
  else start.setStartBefore(anchor);
  return start;
};
/** Sorts passages in the order of the page. */
export const byPlaceOnPage = (first, second) => startOf(first).compareBoundaryPoints(Range.START_TO_START, startOf(second));

// ---- The words of a passage, and the way back to it.
export const QUOTE_LENGTH = 600;

function* textNodes(root, unseen = UNSEEN) {
  if (root.nodeType === Node.TEXT_NODE) return yield root;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: node => node.parentElement.closest(unseen) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
  });
  while (walker.nextNode()) yield walker.currentNode;
}

/** Whether the page sets an inline element apart from the words beside it: with a margin, or as a box of its own. */
export function isApart(element) {
  const {display, marginLeft, marginRight} = getComputedStyle(element);
  return !["inline", "contents"].includes(display) || parseFloat(marginLeft) > 0 || parseFloat(marginRight) > 0;
}

const isApartFrom = (node, other) => {
  for (let around = node.parentElement; !around.contains(other); around = around.parentElement) if (isApart(around)) return true;
  return false;
};

const elementAt = node => node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
const formulaAround = node => elementAt(node).closest(".katex") || elementAt(node).closest(FORMULA);
const isBlank = piece => !piece.replace(/[\s\u200B]/g, "");

// The same pieces of text with each formula as one piece, in the order of its symbols on the page. One symbol selected in a
// formula stays alone.
function inPageOrder(pieces) {
  const ordered = [];
  for (let start = 0, end; start < pieces.length; start = end) {
    const formula = formulaAround(pieces[start][0]);
    end = start + 1;
    while (formula && end < pieces.length && formula.contains(pieces[end][0])) end++;
    const piecesTogether = pieces.slice(start, end);
    const formulaText = formula && piecesTogether.filter(([, piece]) => !isBlank(piece)).length > 1 && textOfFormula(formula);
    ordered.push(...(formulaText ? [[formula, formulaText]] : piecesTogether));
  }
  return ordered;
}

// The ways to read the text of a page, in the order `rangeOf` tries them: the pieces as KaTeX draws them, which is also the
// way to a mark older than the second one, the formulas in the order of the page, and the MathML text of a formula, which
// the quote of an older comment may hold.
const AS_DRAWN = {unseen: UNSEEN, isInPageOrder: false};
const IN_PAGE_ORDER = {unseen: UNSEEN, isInPageOrder: true};
const WITH_MATHML = {unseen: UNREAD, isInPageOrder: false};
const READINGS = [AS_DRAWN, IN_PAGE_ORDER, WITH_MATHML];

// The pieces of text under `root`, or of its part in `range`, each with the node it comes from.
function piecesUnder(root, {unseen, isInPageOrder}, range = null) {
  // Inside a removed text the selected words are the ones of that text.
  const isInRemovedText = range && unseen === UNSEEN && elementAt(root).closest(ABSENT);
  const pieces = [...textNodes(root, isInRemovedText ? UNDRAWN : unseen)].filter(node => !range || range.intersectsNode(node)).map(node => [node, partIn(range, node)]);
  return isInPageOrder ? inPageOrder(pieces) : pieces;
}
const squeezedText = pieces => squeezed(pieces.map(([, piece]) => piece).join(""));

// Joins pieces of text, each with the node it comes from, as they are read: with one space between two blocks, and between
// two words the page keeps apart.
function joined(pieces) {
  let text = "";
  let nodeBefore = null;
  for (const [node, piece] of pieces) {
    const isInBlockBefore = nodeBefore && nodeBefore.parentElement.closest(BLOCKS) === node.parentElement.closest(BLOCKS);
    const isWordAfterWord = /[\p{L}\p{N}]$/u.test(text) && /^[\p{L}\p{N}]/u.test(piece);
    const isSpaced = !isInBlockBefore || isWordAfterWord && (isApartFrom(node, nodeBefore) || isApartFrom(nodeBefore, node));
    text += (isSpaced ? " " : "") + piece;
    nodeBefore = node;
  }
  return text.replace(/\s+/g, " ").trim();
}

/** The words of the elements on one line, with one space between two blocks. */
export const textOf = (elements, reading = IN_PAGE_ORDER) => joined(elements.flatMap(element => piecesUnder(element, reading)));

const textNodesIn = range => piecesUnder(range.commonAncestorContainer, AS_DRAWN, range).map(([node]) => node);
/** The text of a node inside the range, the whole of it without a range. */
export const partIn = (range, node) => node.data.slice(node === range?.startContainer ? range.startOffset : 0,
  node === range?.endContainer ? range.endOffset : undefined);
const textIn = (range, reading) => joined(piecesUnder(range.commonAncestorContainer, reading, range));

/** The words shown for a passage: its text, a section's heading, a term's name, a picture's description. */
export function wordsOf(passage, reading = IN_PAGE_ORDER) {
  if (passage.range) return passage.name || textIn(passage.range, reading);
  const text = textOf(passage.kind === "section" ? [passage.anchor] : passage.elements, reading);
  if (text || passage.kind !== "figure") return text;
  const picture = passage.anchor.matches(PICTURES) ? passage.anchor : passage.anchor.querySelector(PICTURES);
  return picture?.getAttribute("alt") || picture?.getAttribute("aria-label") || "";
}

/** The first words of a passage, short enough for the name of its controls. */
export const firstWords = words => words.length > 60 ? `${words.slice(0, 60).trimEnd()}…` : words;

const quoteOf = (passage, reading) => wordsOf(passage, reading).slice(0, QUOTE_LENGTH);
const sectionOf = passage => passage.anchor.closest("[data-k-section]")?.id || "";

/** The words that find the passage again; `nth`, counted from 0, tells it from the passages before it in its section with
 * the same words. */
export function describe(passage) {
  const {kind, anchor, range} = passage;
  const quote = quoteOf(passage);
  const section = sectionOf(passage);
  const twins = range ? [] : allPassages().filter(other => other.kind === kind && sectionOf(other) === section && quoteOf(other) === quote);
  const nth = range ? n_of_occurrences_before(range, quote, section) : twins.findIndex(twin => twin.anchor === anchor);
  return {kind, quote, section, nth: Math.max(0, nth)};
}

// How many times the section of a selection holds the quote before the selection starts.
function n_of_occurrences_before({startContainer, startOffset}, quote, section) {
  const root = document.getElementById(section) || document.body;
  const needle = squeezed(quote);
  // The reading in which `rangeOf` will find the quote.
  const reading = READINGS.find(reading => squeezedText(piecesUnder(root, reading)).includes(needle));
  if (!reading) return 0;
  const rangeBeforeSelection = document.createRange();
  rangeBeforeSelection.setStart(root, 0);
  rangeBeforeSelection.setEnd(startContainer, startOffset);
  const selectedFormula = reading.isInPageOrder && formulaAround(startContainer);
  if (selectedFormula) rangeBeforeSelection.setEndBefore(selectedFormula);
  return squeezedText(piecesUnder(root, reading, rangeBeforeSelection)).split(needle).length - 1;
}

const squeezed = text => text.replace(/\s+/g, "");
const wordSet = text => new Set(text.toLocaleLowerCase().match(/[\p{L}\p{N}]+/gu) || []);
// The text with one sign for every number; a digit after a letter, as in Q3, belongs to a name.
const numberless = text => squeezed(text.replace(/(?<![\p{L}\d.,])[-+−]?\d[\d.,]*/gu, "0"));
const isPartOfPassage = kind => kind === "term" || kind === "selection";

/** The passages that descriptions stand for on the page as it is now, null for each that is gone. */
export function findPassages(descriptions) {
  if (!descriptions.length) return [];
  const candidates = allPassages().map(passage => ({passage, kind: passage.kind, quote: quoteOf(passage), quoteAsDrawn: quoteOf(passage, AS_DRAWN),
    section: sectionOf(passage)}));
  return descriptions.map(description => {
    const {kind, quote, section, nth = 0} = description;
    const link = kind === "term" && [...document.querySelectorAll("a.k-term")].find(term => term.dataset.term === quote);
    if (link) return passageOfTerm(link);
    const range = isPartOfPassage(kind) && rangeOf(quote, section, nth);
    if (range) return passageOfRange(kind, range);
    const closest = closestTo(description, candidates);
    return (closest[nth] || closest.at(-1))?.passage || null;
  });
}

/** The candidates a description stands for, each with its `kind`, its `quote` and its `section`: those with its words, wherever they
 * moved, else with the same words around other numbers, else with most of the words. */
export function closestTo({kind, quote, section}, candidates) {
  const preferring = (passages, isBetter) => passages.some(isBetter) ? passages.filter(isBetter) : passages;
  const inPlace = passages => preferring(preferring(passages, passage => passage.kind === kind), passage => passage.section === section);
  // The quote of an older mark holds the symbols of a formula as KaTeX draws them.
  const same = candidates.filter(candidate => [candidate.quote, candidate.quoteAsDrawn ?? candidate.quote].some(words => squeezed(words) === squeezed(quote))
    && (quote || candidate.kind === kind));
  if (same.length) return inPlace(same);

  const words = wordSet(quote);
  const isPart = isPartOfPassage(kind);
  const shareOf = candidate => {
    const others = wordSet(candidate.quote);
    const n_of_shared = [...words].filter(word => others.has(word)).length;
    return isPart ? n_of_shared / words.size : 2 * n_of_shared / (words.size + others.size);
  };
  const withMostWords = (passages, leastShare) => {
    const shares = passages.map(shareOf);
    const highestShare = Math.max(leastShare, ...shares);
    return passages.filter((_, index) => shares[index] === highestShare);
  };
  const renumbered = /\p{L}/u.test(quote) ? candidates.filter(candidate => numberless(candidate.quote) === numberless(quote)) : [];
  if (renumbered.length) {
    const closest = withMostWords(inPlace(renumbered), 0);
    // Of "Check 1", "Check 2" and "Check 3" only the number tells which one is gone.
    return new Set(closest.map(passage => squeezed(passage.quote))).size === 1 ? closest : [];
  }
  // A few words in common are chance.
  return words.size < (isPart ? 8 : 4) ? [] : inPlace(withMostWords(candidates, 0.6));
}

/** Whether the page's own scripts hold most words of the quote: they may draw the passage only at times, like an interview,
 * which shows one question after the other, and join it from several strings and counts. The blocks kulmine writes in a
 * page keep its past versions and the notes of its terms. */
export function isInScripts(page, quote) {
  const words = [...wordSet(quote)].filter(word => /\p{L}/u.test(word));
  const scripts = [...page.querySelectorAll('script:not([id^="kulmine-"])')].map(script => script.textContent);
  const wordsOfScripts = wordSet(scripts.join(" "));
  return words.length > 0 && words.filter(word => wordsOfScripts.has(word)).length >= 0.8 * words.length;
}

/** Looks descriptions up in the HTML of a page that is not open: `order` grows with their place on the page, and `isGone`
 * tells a passage that the page no longer holds. */
export function lookUp(page, descriptions) {
  const inScripts = descriptions.map(({quote}) => isInScripts(page, quote));
  page.querySelectorAll(`${UNSEEN}, nav`).forEach(element => element.remove());
  const key = words => squeezed(words).toLocaleLowerCase();
  const text = key(page.body.textContent);
  const elements = [...page.body.querySelectorAll(BLOCKS)];
  // The text of two cells reads as one word without a space between them.
  elements.forEach(element => element.append(" "));
  const blocks = elements.map(anchor => ({section: sectionOf({anchor}),
    quote: anchor.textContent.replace(/\s+/g, " ").trim().slice(0, QUOTE_LENGTH)}));
  return descriptions.map((description, index) => {
    const exactly = text.indexOf(key(description.quote));
    if (exactly >= 0) return {order: exactly, isGone: false};
    const [closest] = closestTo(description, blocks);
    if (closest) return {order: text.indexOf(key(closest.quote)), isGone: false};
    // A formula reads differently in the HTML, where it is still LaTeX.
    return {order: Infinity, isGone: !inScripts[index] && /\p{L}{3}/u.test(description.quote)};
  });
}

/** The `nth` occurrence of `quote`, counted from 0, in its section, else anywhere on the page, whitespace ignored; null when
 * the page no longer holds it. */
export function rangeOf(quote, section, nth = 0) {
  const needle = squeezed(quote);
  if (!needle) return null;
  const roots = [section && document.getElementById(section), document.body].filter(Boolean);
  for (const reading of READINGS) {
    for (const root of roots) {
      const pieces = piecesUnder(root, reading);
      const piecesAroundNeedle = squeezedText(pieces).split(needle);
      if (piecesAroundNeedle.length === 1) continue;
      // Where an agent removed occurrences of the quote, the last one left is the closest.
      const start = piecesAroundNeedle.slice(0, Math.min(nth + 1, piecesAroundNeedle.length - 1)).join(needle).length;
      const range = document.createRange();
      const [first, firstOffset] = pointAt(pieces, start);
      const [last, lastOffset] = pointAt(pieces, start + needle.length - 1);
      // A formula is found whole.
      if (first.nodeType === Node.ELEMENT_NODE) range.setStartBefore(first);
      else range.setStart(first, firstOffset);
      if (last.nodeType === Node.ELEMENT_NODE) range.setEndAfter(last);
      else range.setEnd(last, lastOffset + 1);
      return range;
    }
  }
  return null;
}

// The node and the offset of the text's `index`-th character, spaces left out of the count.
function pointAt(pieces, index) {
  for (const [node, piece] of pieces) {
    const {length} = squeezed(piece);
    if (index >= length) { index -= length; continue; }
    for (let offset = 0; ; offset++) if (/\S/.test(piece[offset]) && index-- === 0) return [node, offset];
  }
}

// ---- The way to a passage, and the outline that shows how far it goes.
/** Scrolls to the passage, once the page shows the parts that hide it: a closed <details>, a tab with its name on the
 * address. Answers whether the passage shows. */
export async function goTo(passage) {
  const {anchor} = passage;
  const partsAround = [];
  for (let around = anchor; around !== document.body; around = around.parentElement) partsAround.push(around);
  for (const part of partsAround) if (part.localName === "details" && !part.querySelector(":scope > summary")?.contains(anchor)) part.open = true;
  for (const part of partsAround) {
    if (anchor.checkVisibility()) break;
    if (!part.id || getComputedStyle(part).display !== "none") continue;
    const opener = document.querySelector(`[aria-controls="${CSS.escape(part.id)}"]`);
    if (opener) opener.click();
    else if (location.hash !== `#${part.id}`) {
      const changed = new Promise(resolve => addEventListener("hashchange", resolve, {once: true}));
      location.hash = part.id;
      await changed;
    }
  }
  if (!anchor.checkVisibility()) return false;
  // Inside a box that scrolls by itself, like the open file of a screen, the middle of the box is clear of its header.
  const isScrollBox = part => part.scrollHeight > part.clientHeight && /auto|scroll/.test(getComputedStyle(part).overflowY);
  if (partsAround.some(isScrollBox)) {
    anchor.scrollIntoView({block: "center", inline: "nearest", behavior: "instant"});
    return true;
  }
  anchor.scrollIntoView({block: "nearest", inline: "nearest", behavior: "instant"});
  // A quarter of the window above the passage, clear of the headers that stick to its top.
  const {top} = passage.range ? passage.range.getBoundingClientRect() : anchor.getBoundingClientRect();
  scrollBy({top: top - innerHeight / 4, behavior: "instant"});
  return true;
}

/** Puts an absolutely positioned element of kulmine's at a place of the window, from where it scrolls with the page, and on
 * a `layer` of the page. */
export const pin = (element, {left, top, layer = ""}) =>
  Object.assign(element.style, {left: `${left + scrollX}px`, top: `${top + scrollY}px`, zIndex: layer});

// The z-index of the outermost box around the element that has one. On the layer of its passage an element of kulmine's
// goes below the page's sticky header together with the text.
function layerOf(element) {
  let layer = 0;
  for (let around = element; around !== document.body; around = around.parentElement) {
    const {zIndex} = getComputedStyle(around);
    if (zIndex !== "auto") layer = Number(zIndex);
  }
  return layer;
}

const OUTLINE_GAP = 4;
addStyle(`
  &.k-outline { position: absolute; border-radius: 8px; pointer-events: none;
    outline: 2px solid color-mix(in srgb, var(--k-ink) 32%, transparent); }`);

/** An outline of kulmine's, drawn around one passage at a time. */
export function createOutline() {
  const box = uiElement("div", "k-outline");
  return {
    show(passage) {
      const {left, top, right, bottom} = boxOfPassage(passage);
      if (right <= left) return box.remove();
      // Beside the window's edge the outline stays inside it, so the page never scrolls sideways.
      const from = Math.max(2, left - OUTLINE_GAP);
      const to = Math.min(document.documentElement.clientWidth - 2, right + OUTLINE_GAP);
      Object.assign(box.style, {width: `${to - from}px`, height: `${bottom - top + 2 * OUTLINE_GAP}px`});
      pin(box, {left: from, top: top - OUTLINE_GAP, layer: layerOf(passage.anchor)});
      if (!box.isConnected) attach(box);
    },
    hide: () => box.remove(),
  };
}

// ---- The free place beside a passage. Boxes are in the window's coordinates.
// The shapes a control takes: three buttons side by side, one above the other, or one above the other in a narrow margin.
const SHAPES = {row: {width: 84, height: 28}, column: {width: 28, height: 84}, slim: {width: 16, height: 72}};
const GAP = 8;

/** The place of a control of kulmine's beside the passage, `{shape, left, top, right, bottom, clockBox, layer, ink, isPinned}`:
 * the margin beside its first line, else the free end of a line. It never covers text, a picture or a neighbour of the
 * passage. `clockBox` is the box of its middle button, the clock, beside the line itself and clear of the boxes of `taken`,
 * the clocks of other passages. The place is null when the passage is hidden or has no free place. `ink` is the text colour
 * of that area, and a pinned passage stays in the window while the page scrolls. */
export function placeBeside(passage, taken = []) {
  const {kind, anchor} = passage;
  const own = kind === "section" ? [anchor] : passage.elements;
  const clip = clipAround(anchor);
  const box = overlapOf(boxOf(own), clip);
  if (!box) return null;
  const lines = own.flatMap(element => linesIn(element, kind === "entry")).filter(line => overlapOf(line, clip));
  const pictures = own.flatMap(element => [element, ...element.querySelectorAll("*")])
    .filter(element => element.matches(`${PICTURES}, ${CONTROLS}`)).map(element => element.getBoundingClientRect());
  const firstLine = kind === "figure" || !lines.length ? {...box, bottom: box.top + SHAPES.row.height} : lines[0];
  const lastBottom = Math.max(...lines.map(line => line.bottom));
  const lastLine = lines.length ? boxAround(lines.filter(line => line.bottom > lastBottom - 4)) : firstLine;
  const barriers = [...lines, ...pictures, ...neighboursOf(anchor, own, box), ...markersBeside(kind === "entry" && anchor)];

  const page = document.documentElement.clientWidth;
  const outer = [kind === "entry" ? outermostList(anchor) : passage.elements[0], ...surfacesAround(anchor)]
    .map(element => element.getBoundingClientRect());
  // The margins on each side start at the passage and go outwards: the padding of its card, then the room outside it.
  const leftEdges = [box.left, ...outer.map(({left}) => left).filter(left => left < box.left), 0];
  const rightEdges = [box.right, ...outer.map(({right}) => right).filter(right => right > box.right), page];
  function* margin(side, shapes) {
    const edges = side === "left" ? leftEdges : rightEdges;
    for (const shape of shapes) {
      const {width} = SHAPES[shape];
      for (let index = 1; index < edges.length; index++) {
        const room = Math.abs(edges[index] - edges[index - 1]);
        if (room < width + (shape === "slim" ? 0 : GAP)) continue;
        const gap = Math.min(GAP, (room - width) / 2);
        yield [shape, side === "left" ? edges[index - 1] - gap - width : edges[index - 1] + gap, firstLine];
      }
    }
  }
  const padding = parseFloat(getComputedStyle(anchor).paddingRight);
  const lineEnd = ["row", lastLine.right + GAP, lastLine, box.right + GAP / 2];
  function* places() {
    if (kind === "card") yield ["row", box.right - padding - SHAPES.row.width, firstLine];
    // The left margin first, so that the controls of a page line up, away from the scrollbar at the window's right edge.
    yield* margin("left", ["row", "column"]);
    yield* margin("right", ["row", "column"]);
    // The last line of a table row may be a cell in the middle of it.
    if (kind !== "row") yield lineEnd;
    yield* margin("left", ["slim"]);
    yield* margin("right", ["slim"]);
    if (kind === "row") yield lineEnd;
  }
  for (const [shape, left, line, limit = page] of places()) {
    const {width, height} = SHAPES[shape];
    const top = (line.top + line.bottom - height) / 2;
    const place = {shape, left, top, right: left + width, bottom: top + height};
    const clockBox = shape === "row" ? {...place, left: left + width / 3, right: left + width * 2 / 3}
      : {...place, top: top + height / 3, bottom: top + height * 2 / 3};
    // Only the icons have to clear the lines above and below, which may be closer than a button is tall.
    const icons = {...place, top: top + 4, bottom: place.bottom - 4};
    if (left < 0 || place.right > Math.min(limit, page) || top + scrollY < 0 || barriers.some(barrier => overlapOf(barrier, icons))
      || taken.some(takenBox => overlapOf(takenBox, clockBox))) continue;
    return {...place, clockBox, layer: layerOf(anchor), ink: inkAt(place, anchor), isPinned: isPinned(anchor)};
  }
  return null;
}

// The text colour of the smallest box around the passage that contains the place, so readable on that box's background.
function inkAt(place, anchor) {
  const contains = ({left, top, right, bottom}) => left <= place.left && top <= place.top && right >= place.right && bottom >= place.bottom;
  let around = anchor;
  while (around !== document.body && !contains(around.getBoundingClientRect())) around = around.parentElement;
  return getComputedStyle(around).color;
}

function isPinned(element) {
  for (let around = element; around !== document.body; around = around.parentElement) {
    if (["sticky", "fixed"].includes(getComputedStyle(around).position)) return true;
  }
  return false;
}

const boxAround = boxes => ({left: Math.min(...boxes.map(box => box.left)), top: Math.min(...boxes.map(box => box.top)),
  right: Math.max(...boxes.map(box => box.right)), bottom: Math.max(...boxes.map(box => box.bottom))});

// The box around the elements that show, all zeros when none does.
function boxOf(elements) {
  const boxes = elements.map(element => element.getBoundingClientRect()).filter(({width, height}) => width && height);
  return boxes.length ? boxAround(boxes) : {left: 0, top: 0, right: 0, bottom: 0};
}

/** Whether the text of a range lies under a point of the window. */
export const isPointIn = (range, {clientX, clientY}) => [...range.getClientRects()]
  .some(({left, top, right, bottom}) => left <= clientX && clientX <= right && top <= clientY && clientY <= bottom);

/** The box of a whole passage. */
export const boxOfPassage = ({range, elements}) => range ? range.getBoundingClientRect() : boxOf(elements);

/** The part two boxes have in common, null when it is a pixel or less. */
export function overlapOf(first, second) {
  const part = {left: Math.max(first.left, second.left), top: Math.max(first.top, second.top),
    right: Math.min(first.right, second.right), bottom: Math.min(first.bottom, second.bottom)};
  return part.right - part.left > 1 && part.bottom - part.top > 1 ? part : null;
}

// The boxes of the element's lines of text. An entry leaves out the entries of the lists inside it.
function linesIn(element, isEntry) {
  const range = document.createRange();
  return [...textNodes(element)].filter(node => node.data.trim() && (!isEntry || node.parentElement.closest("li") === element))
    .flatMap(node => { range.selectNodeContents(node); return [...range.getClientRects()]; });
}

/** The part of the window that shows the element through the ancestors that scroll or cut it. */
export function clipAround(element) {
  const clip = {left: 0, top: -Infinity, right: document.documentElement.clientWidth, bottom: Infinity};
  for (let around = element.parentElement; around && around !== document.body; around = around.parentElement) {
    if (getComputedStyle(around).overflowX === "visible") continue;
    const box = around.getBoundingClientRect();
    clip.left = Math.max(clip.left, box.left);
    clip.right = Math.min(clip.right, box.right);
    if (around.scrollHeight <= around.clientHeight + 1) continue;
    clip.top = Math.max(clip.top, box.top);
    clip.bottom = Math.min(clip.bottom, box.bottom);
  }
  return clip;
}

function surfacesAround(element) {
  const surfaces = [];
  for (let around = element.parentElement; around && around !== document.body; around = around.parentElement) {
    if (isSurface(around)) surfaces.push(around);
  }
  return surfaces;
}

function outermostList(entry) {
  let list = entry.parentElement;
  for (let outer = list.parentElement.closest("li"); outer; outer = list.parentElement.closest("li")) list = outer.parentElement;
  return list;
}

// The left padding of each list around an entry, which holds the bullets or the numbers.
function markersBeside(entry) {
  const boxes = [];
  for (let list = entry && entry.parentElement; list; list = list.parentElement.closest("ul, ol")) {
    const {left, top, bottom} = list.getBoundingClientRect();
    boxes.push({left, top, bottom, right: left + parseFloat(getComputedStyle(list).paddingLeft)});
  }
  return boxes;
}

// The boxes beside the passage: one for each sibling on the way up to the body.
function neighboursOf(anchor, own, box) {
  const boxes = [];
  for (let inside = anchor; inside !== document.body; inside = inside.parentElement) {
    for (const sibling of inside.parentElement.children) {
      if (sibling === inside || own.includes(sibling) || sibling.matches(UNSEEN)) continue;
      const {position} = getComputedStyle(sibling);
      const sides = sibling.getBoundingClientRect();
      const isBehind = sides.left <= box.left && sides.right >= box.right && sides.top <= box.top && sides.bottom >= box.bottom;
      if (position === "fixed" || !sides.width || !sides.height || isBehind) continue;
      if (position !== "sticky") boxes.push(sides);
      // A side column that sticks to the window passes beside every line; a sticky header only passes by.
      else if (sides.width < innerWidth / 2) boxes.push({left: sides.left, right: sides.right, top: -Infinity, bottom: Infinity});
    }
  }
  return boxes;
}
