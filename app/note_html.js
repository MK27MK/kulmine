// The HTML inside a markdown file, drawn as GitHub draws it. An agent or a stranger may have written the file, and this page
// calls the app with the user's rights, so the HTML of the file stays out of the page: `tokensIn` reads it, an inert document
// nests its tags, and `drawHtml` creates each allowed element anew, with the allowed attributes alone.
// `htmlBlocks` finds the blocks of HTML of a file and `inlineHtml` the tags inside its paragraphs, for the note editor in
// `note_editor.js`.
import {create, keepPlace, placedText} from "/note_lines.js";

const words = text => text.split(" ");

// ---- The allowlist: the elements of GitHub's own (`sanitization_filter.rb` of the html-pipeline project), each with its
// attributes that change the drawing. `class`, `id`, `name`, `role` and `style` are out: the app finds its controls by them.
const ATTRIBUTES_FOR_ALL = ["align", "dir", "lang", "title"];
const CELL_ATTRIBUTES = ["colspan", "rowspan", "valign", "width", "nowrap", "scope", "abbr"];
const ATTRIBUTES_BY_TAG = {
  ...Object.fromEntries(words("h1 h2 h3 h4 h5 h6 br b i strong em pre code tt div ins del sup sub p picture ul thead tbody tfoot blockquote dl dt dd kbd q samp var hr ruby rt rp " +
    "tr s strike summary caption figure figcaption abbr bdo cite dfn mark small span wbr").map(tag => [tag, []])),
  a: ["href"], img: ["src", "alt", "width", "height"], source: ["srcset", "media"], details: ["open"], ol: ["start", "type"], li: ["value"],
  table: ["width", "border"], td: CELL_ATTRIBUTES, th: CELL_ATTRIBUTES, time: ["datetime"],
};
/** The elements GitHub takes out with their content. */
const REMOVED_TAGS = new Set(words("iframe math noembed noframes noscript plaintext script style svg xmp"));
/** The elements GitHub takes out and keeps the text of, with a space around it. */
const SPACED_TAGS = new Set(words("address article aside center fieldset footer form header hgroup main nav section"));
const TAGS_WITHOUT_CONTENT = new Set(words("area base br col embed hr img input link meta param source track wbr"));

const SIZE = /^\s*\d{1,5}(\.\d+)?\s*(%|px)?\s*$/i, KEYWORD = /^[a-z]+$/i, NUMBER = /^-?\d{1,6}$/;
const PATTERN_BY_ATTRIBUTE = {align: KEYWORD, valign: KEYWORD, dir: KEYWORD, scope: KEYWORD, width: SIZE, border: NUMBER, colspan: NUMBER, rowspan: NUMBER, start: NUMBER, value: NUMBER};
/** The addresses and the texts of an image, which take a function of their own. */
const CHECKED_APART = new Set(["href", "src", "alt", "srcset", "height"]);

// An addition and a deletion of the file would read as a change since the user's approval, which has the tags `ins` and `del`. A
// link is an element of the app, whose click handlers open it. A heading takes the look of the markdown ones.
const DRAWN_TAG_BY_TAG = {a: "span", ins: "u", del: "s", strike: "s", tt: "samp", h1: "div", h2: "div", h3: "div", h4: "div", h5: "div", h6: "div"};
const CLASS_BY_TAG = {del: "k-md-strike", s: "k-md-strike", strike: "k-md-strike", code: "k-md-code", mark: "k-md-hl", pre: "k-md-pre"};

/** The tags drawn around a text inside a paragraph, and the ones drawn there with all of their content. */
const TAGS_AROUND_TEXT = new Set(words("a abbr b bdo cite code del dfn em i ins kbd mark q s samp small span strike strong sub sup time tt var"));
const TAGS_WITH_STRUCTURE = new Set(words("details dl figure ol picture ruby table ul"));

// ---- Reading the HTML.
const inertDocument = document.implementation.createHTMLDocument("");

/** Whether this element is unknown to HTML: `<name>` in "kulmine blame <name>" is a word of the text, and shows as written. */
function isUnknown(tag) {
  if (REMOVED_TAGS.has(tag)) return false;
  try { return tag.includes("-") || inertDocument.createElement(tag) instanceof HTMLUnknownElement; }
  catch { return true; }
}

const TAG_OPENING = /<(\/?)([a-z][^\s/>]*)/iy, TAG_END = /[\s/]*>/y;
const ATTRIBUTE = /[\s/]*([^\s/>][^\s/>=]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>][^\s>]*)))?/y;
const COMMENT = /<!--(?:-?>|([\s\S]*?)(?:--!?>|$))/y, DECLARATION = /<(?:\?[\s\S]*?\?>|!\[CDATA\[[\s\S]*?\]\]>|[!?][^>]*>)/y;

function matchAt(pattern, text, position) {
  pattern.lastIndex = position;
  return pattern.exec(text);
}

/** The tag that starts at `from`, null for a `<` that starts none. Its attributes are pairs of a name and the text as written. */
function tagAt(text, from) {
  const [opening, slash, name] = matchAt(TAG_OPENING, text, from) || [];
  if (!opening) return null;
  const tag = name.toLowerCase(), isWritten = isUnknown(tag), attributes = [];
  for (let position = from + opening.length; ;) {
    const tagEnd = matchAt(TAG_END, text, position), attribute = tagEnd ? null : matchAt(ATTRIBUTE, text, position);
    if (tagEnd) {
      return {kind: isWritten ? "written" : "tag", tag, attributes, isClosing: Boolean(slash), from, to: position + tagEnd[0].length,
        hasContent: !slash && !TAGS_WITHOUT_CONTENT.has(tag) && !(isWritten && tagEnd[0].includes("/"))};
    }
    if (!attribute) return null;
    attributes.push([attribute[1].toLowerCase(), attribute[2] ?? attribute[3] ?? attribute[4] ?? ""]);
    position += attribute[0].length;
  }
}

/** The pieces of the HTML from `from` to `to`, in order: `{kind, from, to}` with the kind "text", "tag", "written" for an unknown
 * element, or "hidden" for a comment and an element whose content GitHub removes. Such an element may end as far as `limit`. */
function tokensIn(source, from, to, limit = to) {
  const text = source.slice(0, to), tokens = [];
  let textFrom = from, position = from;
  const add = token => {
    if (token.from > textFrom) tokens.push({kind: "text", from: textFrom, to: token.from});
    tokens.push(token);
    position = textFrom = token.to;
  };
  while (position < to && (position = text.indexOf("<", position)) >= 0) {
    const comment = matchAt(COMMENT, text, position), declaration = comment ? null : matchAt(DECLARATION, text, position);
    if (comment) {
      const wordsFrom = position + "<!--".length;
      add({kind: "hidden", tag: "comment", from: position, to: position + comment[0].length, isUnclosed: !comment[0].endsWith(">"),
        wordsFrom, wordsTo: wordsFrom + (comment[1] ?? "").length});
      continue;
    }
    if (declaration) {
      const end = position + declaration[0].length;
      add({kind: "hidden", tag: "comment", from: position, to: end, wordsFrom: position, wordsTo: end});
      continue;
    }
    const token = tagAt(text, position);
    if (!token) position++;
    else if (REMOVED_TAGS.has(token.tag) && !token.isClosing) {
      const closing = new RegExp(`</${token.tag}[^>]*>`, "i").exec(source.slice(token.to, limit));
      // Without its end inside the range, the caller looks for the end further on.
      if (!closing && limit === to) add({...token, isUnclosed: true});
      else {
        const end = closing ? token.to + closing.index + closing[0].length : limit;
        add({kind: "hidden", tag: token.tag, from: token.from, to: end, wordsFrom: token.from, wordsTo: end});
      }
    } else add(token);
  }
  if (textFrom < to) tokens.push({kind: "text", from: textFrom, to});
  return tokens;
}

const markupIn = (text, from, to) => tokensIn(text, from, to).filter(({kind}) => kind !== "text");

/** The tag that ends `openTag`, among the tags from `position` on; null when it stays open. */
function closingAfter(tags, {tag}, position) {
  let depth = 1;
  for (const token of tags) {
    if (token.from < position || token.tag !== tag || !token.isClosing && !token.hasContent) continue;
    depth += token.isClosing ? -1 : 1;
    if (!depth) return token;
  }
  return null;
}

// ---- The blocks of HTML of a markdown file.
const BLOCK_NODES = new Set(["HTMLBlock", "CommentBlock", "ProcessingInstructionBlock"]), CODE_NODES = new Set(["FencedCode", "CodeBlock", "InlineCode"]);
// The sections of a file as the approval script `approvals.py` splits it: a line with a `#` starts one inside a block of HTML too.
const HEADING = /^#{1,6}[ \t]/, FENCE = /^[ \t]*(```|~~~)/;

function headingOffsets(text) {
  const offsets = [];
  let offset = 0, openFence = "";
  for (const line of text.split("\n")) {
    const [, fence] = FENCE.exec(line) || [];
    if (fence) openFence = fence === openFence ? "" : openFence || fence;
    else if (!openFence && HEADING.test(line)) offsets.push(offset);
    offset += line.length + 1;
  }
  return offsets;
}

const lineEnd = (text, position) => { const end = text.indexOf("\n", position); return end < 0 ? text.length : end; };
const lineStart = (text, position) => text.lastIndexOf("\n", position - 1) + 1;

/** The end of the last line before a blank one, from `from` on. In a quote a line with its marks alone is blank. */
function endBeforeBlankLine(text, from, limit, isInQuote) {
  const blankLine = (isInQuote ? /\n[ \t>]*(?=\n|$)/ : /\n[ \t]*(?=\n|$)/).exec(text.slice(from, limit));
  return blankLine ? from + blankLine.index : limit;
}

/** The end of the block that starts at `from`: the line that closes the outermost tag opened there. Where that tag stays open up to
 * `limit`, the block ends before the first blank line. A block that opens no tag ends at `markdownEnd`, as markdown has it. */
function endOfBlock(text, from, {markdownEnd, limit, tags, isInQuote}) {
  const openTags = [];
  let hasOpened = false, isUnclosed = false, end = from;
  for (const token of tags) {
    if (token.from < from) continue;
    const isAfterClosingLine = hasOpened && !openTags.length && token.from > lineEnd(text, end);
    if (token.from >= limit || isAfterClosingLine || !hasOpened && token.from >= markdownEnd) break;
    const opener = token.isClosing ? openTags.findLastIndex(({tag}) => tag === token.tag) : -1;
    if (opener >= 0) openTags.length = opener;
    else if (token.hasContent) openTags.push(token);
    hasOpened ||= Boolean(token.hasContent) || token.kind === "hidden" && token.tag !== "comment";
    isUnclosed ||= token.kind === "hidden" && Boolean(token.isUnclosed);
    end = token.to;
  }
  if (hasOpened && !openTags.length) return {to: Math.min(lineEnd(text, end), limit), openTags};
  return {to: openTags.length || isUnclosed ? endBeforeBlankLine(text, from, limit, isInQuote) : Math.min(markdownEnd, limit), openTags};
}

/** The text from `from` to `to` with spaces in place of the marks of the quotes around it. Every position stays. */
function withoutQuoteMarks(text, from, to, n_of_quotes) {
  const marks = new RegExp(`(?<=\\n)(?:[ \\t]*>){1,${n_of_quotes}}`, "g");
  return text.slice(0, from) + text.slice(from, to).replace(marks, written => " ".repeat(written.length)) + text.slice(to);
}

/** The lines from `from` to `to` without the first `indentation` spaces of each, and `offsetOf(position)`, the offset in `text` of a
 * position of theirs. */
function unindented(text, from, to, indentation) {
  const lineTexts = [], lineStarts = [];
  let offset = from, position = 0;
  for (const line of text.slice(from, to).split("\n")) {
    const n_of_spaces = Math.min(/^[ \t]*/.exec(line)[0].length, indentation), lineText = line.slice(n_of_spaces);
    lineStarts.push({position, offset: offset + n_of_spaces});
    lineTexts.push(lineText);
    offset += line.length + 1;
    position += lineText.length + 1;
  }
  const offsetOf = target => {
    const lineAround = lineStarts.findLast(({position: lineFrom}) => lineFrom <= target);
    return lineAround.offset + target - lineAround.position;
  };
  return {markdown: lineTexts.join("\n"), offsetOf};
}

/** The blocks of HTML of a markdown text, and the lines `{from, to, align}` between a tag with an `align` and its end in a later
 * block, as around a heading. `parse(text)` gives the tree of a markdown text. A block has the pieces it is made of in
 * `segments`: HTML, and the markdown between two blank lines. */
export function htmlBlocks(text, parse) {
  const blocks = [], alignments = [], blockNodes = [], tags = [];
  if (!text.includes("<")) return {blocks, alignments};
  parse(text).iterate({enter: ({name, from, to, node}) => {
    if (CODE_NODES.has(name)) return false;
    if (name === "HTMLTag") tags.push(...markupIn(text, from, to));
    if (!BLOCK_NODES.has(name)) return;
    let n_of_quotes = 0;
    for (let around = node.parent; around; around = around.parent) if (around.name === "Blockquote") n_of_quotes++;
    const {parent} = node;
    blockNodes.push({from, to, node, n_of_quotes, containerTo: parent.to, container: `${parent.name} ${parent.from}`});
    tags.push(...markupIn(text, from, to));
    return false;
  }});
  if (!blockNodes.length) return {blocks, alignments};

  const headings = headingOffsets(text);
  let coveredTo = 0;
  const addBlock = ({node, n_of_quotes, container, containerTo}, from, markdownEnd) => {
    const nextHeading = headings.find(offset => offset > from) ?? Infinity;
    const {to, openTags} = endOfBlock(text, from, {markdownEnd, limit: Math.min(containerTo, nextHeading - 1), tags, isInQuote: n_of_quotes > 0});
    const segments = [], indentation = from - lineStart(text, from), blockText = n_of_quotes ? withoutQuoteMarks(text, from, to, n_of_quotes) : text;
    let nodesInBlock = blockNodes.filter(inside => inside.container === container && inside.to > from && inside.from < to);
    if (n_of_quotes) {
      // In a quote the markdown parser reads on past a blank line, so it gets the block again without the quote marks.
      const {markdown, offsetOf} = unindented(blockText, from, to, indentation);
      nodesInBlock = [];
      for (let inside = parse(markdown).topNode.firstChild; inside; inside = inside.nextSibling) {
        if (BLOCK_NODES.has(inside.name)) nodesInBlock.push({from: offsetOf(inside.from), to: offsetOf(inside.to)});
      }
    }
    let segmentFrom = from;
    const addMarkdown = end => { if (blockText.slice(segmentFrom, end).trim()) segments.push({from: segmentFrom, to: end, isMarkdown: true}); };
    for (const inside of nodesInBlock) {
      const htmlFrom = Math.max(inside.from, from);
      addMarkdown(Math.max(segmentFrom, lineStart(text, htmlFrom)));
      segmentFrom = Math.min(inside.to, to);
      segments.push({from: htmlFrom, to: segmentFrom});
    }
    addMarkdown(to);
    blocks.push({text: blockText, from, to, node, n_of_quotes, segments, indentation});
    coveredTo = to;
    for (const openTag of openTags) {
      const align = openTag.attributes.find(([name]) => name === "align")?.[1].toLowerCase(), closing = align && closingAfter(tags, openTag, to);
      if (closing && KEYWORD.test(align)) alignments.push({from: to + 1, to: lineStart(text, closing.from) - 1, align});
    }
  };
  for (const blockNode of blockNodes) {
    if (blockNode.from >= coveredTo) addBlock(blockNode, blockNode.from, blockNode.to);
    // The lines after the end of the outermost tag, without a blank line between them, start anew.
    while (lineEnd(text, coveredTo) + 1 < blockNode.to) {
      const from = lineEnd(text, coveredTo) + 1, end = lineEnd(text, from), textFrom = from + /^[ \t>]*/.exec(text.slice(from, end))[0].length;
      const startingNode = parse(text.slice(textFrom, end)).topNode.firstChild;
      if (startingNode?.name === "HTMLBlock") addBlock(blockNode, textFrom, endBeforeBlankLine(text, textFrom, blockNode.to, blockNode.n_of_quotes > 0));
      else if (BLOCK_NODES.has(startingNode?.name)) addBlock(blockNode, textFrom, lineEnd(text, tokensIn(text, textFrom, blockNode.to)[0].to));
      else coveredTo = end;
    }
  }
  return {blocks, alignments};
}

/** The text with the blocks of HTML blank, for a parser of markdown. Every position stays, and so do the marks of a quote. */
export function withoutBlocks(text, blocks) {
  let blankedText = "", position = 0;
  for (const {from, to, node, n_of_quotes} of blocks) {
    const blankedLines = text.slice(from, to).split("\n").map((line, index) => {
      // A list item that is blank would end before the lines under it.
      const [keptMarks] = index && n_of_quotes ? /^[ \t>]*/.exec(line) : [!index && node.parent.name === "ListItem" ? "x" : ""];
      return keptMarks + " ".repeat(line.length - keptMarks.length);
    });
    blankedText += text.slice(position, from) + blankedLines.join("\n");
    position = to;
  }
  return blankedText + text.slice(position);
}

// ---- The HTML inside a paragraph, a heading or a list item.
const NODES_OF_HTML = new Set(["HTMLTag", "Comment", "ProcessingInstruction", "Entity"]);
const NODES_AROUND_TEXT = new Set(["Emphasis", "StrongEmphasis", "Strikethrough", "Link", "Image"]);

/** The HTML inside the lines of text, one entry for each piece. Its kind tells its form: "around" is the pair of `tags` around a
 * text, "drawn" and "entity" take the place of their source, "dropped" shows nothing and "written" shows as written. */
export function inlineHtml(text, tree) {
  const tokensByLeaf = new Map(), pieces = [];
  if (!/[<&]/.test(text)) return pieces;
  tree.iterate({enter: ({name, from, to, node}) => {
    if (CODE_NODES.has(name) || name === "Table") return false;
    if (!NODES_OF_HTML.has(name)) return;
    let leaf = node.parent;
    while (NODES_AROUND_TEXT.has(leaf.name)) leaf = leaf.parent;
    const leafKey = `${leaf.from} ${leaf.to}`, [token] = name === "Entity" ? [{kind: "entity", from, to}] : tokensIn(text, from, to);
    if (!tokensByLeaf.has(leafKey)) tokensByLeaf.set(leafKey, []);
    tokensByLeaf.get(leafKey).push({...token, leafTo: leaf.to});
  }});
  for (const tokens of tokensByLeaf.values()) {
    const usedClosings = new Set();
    let drawnTo = 0;
    for (const token of tokens) {
      const {kind, tag, from, to, leafTo} = token;
      if (from < drawnTo || usedClosings.has(token)) continue;
      if (kind === "entity" || kind === "written") pieces.push({kind, from, to});
      else if (kind === "hidden") pieces.push({kind: "drawn", from, to});
      else if (token.isClosing) pieces.push({kind: "dropped", from, to});
      else if (["br", "hr", "img"].includes(tag)) pieces.push({kind: "drawn", tag, from, to});
      else {
        const closing = closingAfter(tokens, token, to);
        if (REMOVED_TAGS.has(tag) || closing && TAGS_WITH_STRUCTURE.has(tag)) {
          drawnTo = closing?.to ?? leafTo;
          pieces.push({kind: "drawn", tag, from, to: drawnTo});
        } else if (TAGS_AROUND_TEXT.has(tag)) {
          if (closing) usedClosings.add(closing);
          pieces.push({kind: "around", token, from, to: closing?.to ?? leafTo, textFrom: to, textTo: closing?.from ?? leafTo, tags: closing ? [token, closing] : [token]});
        } else pieces.push({kind: "dropped", from, to});
      }
    }
  }
  return pieces;
}

// ---- Entities, links and images.
const characterByEntity = new Map();
/** The character of an entity such as `&nbsp;`, or the text as written for an unknown name. */
export function characterOf(entity) {
  if (!characterByEntity.has(entity)) characterByEntity.set(entity, new DOMParser().parseFromString(`x${entity}`, "text/html").body.textContent.slice(1));
  return characterByEntity.get(entity);
}
export const ENTITY = /&(?:#\d{1,7}|#x[\da-f]{1,6}|[a-z][\da-z]*);/gi;

export const entityElement = entity => Object.assign(create("span", ""), {textContent: characterOf(entity)});

/** The address an HTML link may open, null for one that runs code, holds a page or opens another app. An address inside the
 * project stays as written. */
export function safeAddress(written) {
  const projectHost = "project.invalid", pathInProject = written.replace(/[\t\n\r]/g, "").trim();
  let address;
  try { address = new URL(written, `http://${projectHost}/`); } catch { return null; }
  if (!["http:", "https:", "mailto:"].includes(address.protocol)) return null;
  if (address.host !== projectHost) return address.href;
  // The browser reads "http:api" as a path of the app.
  return /^[a-z][a-z\d+.-]*:/i.test(pathInProject) ? null : pathInProject;
}

/** The address of an image as the page loads it: on the web, inside the address itself, or among the files around the note, where
 * `resolveImage` finds it. Empty for any other. */
export function imageAddress(written, resolveImage) {
  const address = written.trim();
  if (/^(https?:|data:image\/)/i.test(address)) return address;
  return !address || /^([a-z][a-z\d+.-]*:|\/\/|\\)/i.test(address) ? "" : resolveImage(address);
}

/** The image of `src`, or its `alt` text when it is missing. `onResize` runs when its height changes. */
export function imageElement({src, alt, onResize = () => {}}) {
  const missingImage = Object.assign(create("span", "k-md-image-missing"), {textContent: alt});
  if (!src) return missingImage;
  const image = Object.assign(create("img", ""), {src, alt, decoding: "async"});
  image.addEventListener("load", onResize);
  image.addEventListener("error", () => {
    (image.closest("picture") ?? image).replaceWith(missingImage);
    onResize();
  });
  return image;
}

// ---- The elements.
/** The size of an attribute without its unit, empty for a text that is no size. */
const sizeOf = written => SIZE.test(written ?? "") ? written.replace(/px|\s/gi, "") : "";

/** Creates an allowed element without its content. `readAttribute(name)` gives the text of an attribute, null without it. */
function allowedElement(tag, readAttribute, describeLink) {
  const element = create(DRAWN_TAG_BY_TAG[tag] || tag, CLASS_BY_TAG[tag] || "");
  for (const name of [...ATTRIBUTES_FOR_ALL, ...ATTRIBUTES_BY_TAG[tag]]) {
    const written = readAttribute(name), pattern = PATTERN_BY_ATTRIBUTE[name];
    if (written === null || CHECKED_APART.has(name) || pattern && !pattern.test(written)) continue;
    element.setAttribute(name, pattern === SIZE ? sizeOf(written) : written);
  }
  const [, level] = /^h([1-6])$/.exec(tag) || [];
  if (level) {
    element.className = `k-md-h k-md-h${level}`;
    element.setAttribute("role", "heading");
    element.setAttribute("aria-level", level);
  }
  const written = tag === "a" ? readAttribute("href") : null, address = written === null ? null : safeAddress(written);
  if (address) {
    const {className, attributes} = describeLink(address);
    element.className = className;
    for (const [name, text] of Object.entries(attributes)) element.setAttribute(name, text);
  }
  return element;
}

/** The form a decoration of the editor gives to an inline tag: its element, its class and its attributes. */
export function markOfTag({tag, attributes}, describeLink) {
  const readAttribute = name => attributes.find(([attributeName]) => attributeName === name)?.[1].replace(ENTITY, entity => characterOf(entity)) ?? null;
  const element = allowedElement(tag, readAttribute, describeLink);
  const names = element.getAttributeNames().filter(name => name !== "class");
  return {tagName: element.localName, class: element.className, attributes: Object.fromEntries(names.map(name => [name, element.getAttribute(name)]))};
}

/** The `<details>` the user opened or closed, by the start of their source: they stay so when the page draws itself again. */
const isOpenBySource = new Map();
const LONGEST_SOURCE_KEY = 200;

function keepOpenState(details, source, onResize) {
  const sourceKey = source.slice(0, LONGEST_SOURCE_KEY);
  details.open = isOpenBySource.get(sourceKey) ?? details.open;
  details.addEventListener("toggle", () => {
    isOpenBySource.set(sourceKey, details.open);
    onResize();
  });
}

function replaceTag(element, tag, className) {
  const replacement = create(tag, className);
  replacement.append(...element.childNodes);
  return replacement;
}

// ---- Drawing.
// In the inert document a number between two characters of Unicode's private area stands for each text. The parser of HTML
// moves and closes elements around these numbers alone, so each text keeps its place in the source.
const STAND_IN = /\uE000(\d+)\uE001/;
/** The elements whose children are elements alone, such as cells and list items. */
const PARTED = "table, thead, tbody, tfoot, tr, ul, ol, dl";

function inertMarkup({kind, tag, attributes, isClosing}, index, written) {
  if (kind === "text" && !written.trim()) return written;
  if (kind !== "tag") return `\uE000${index}\uE001`;
  if (!Object.hasOwn(ATTRIBUTES_BY_TAG, tag)) return SPACED_TAGS.has(tag) ? " " : "";
  if (isClosing) return `</${tag}>`;
  const allowedNames = [...ATTRIBUTES_FOR_ALL, ...ATTRIBUTES_BY_TAG[tag]], allowedAttributes = attributes.filter(([name]) => allowedNames.includes(name));
  return `<${tag} data-token="${index}"${allowedAttributes.map(([name, text]) => ` ${name}="${text.replaceAll('"', "&quot;")}"`).join("")}>`;
}

/** Gives each tag that has its end the place of this end, `closingFrom`. */
function markClosedTags(tokens) {
  const openTokens = [];
  for (const token of tokens) {
    const opener = token.isClosing ? openTokens.findLastIndex(({tag}) => tag === token.tag) : -1;
    if (token.hasContent) openTokens.push(token);
    if (opener < 0) continue;
    openTokens[opener].closingFrom = token.from;
    openTokens.length = opener;
  }
}

/** A drawing of some HTML of the file. `describeLink(address)` gives the class and the attributes of a link, `resolveImage(target)`
 * the address of an image, `drawMarkdown(text, placeOf)` the elements of some markdown, `placeOf(offset)` the place in the file of
 * an offset of the text, and `onResize` runs when the drawing changes its height. */
class HtmlDrawing {
  constructor({text, from, to, segments = [{from, to}], indentation = 0}, {describeLink, resolveImage, drawMarkdown, placeOf = offset => offset, onResize = () => {}}) {
    Object.assign(this, {text, indentation, describeLink, resolveImage, drawMarkdown, placeOf, onResize, tokens: []});
    for (const segment of segments) {
      const start = Math.max(segment.from, this.tokens.at(-1)?.to ?? from);
      if (start >= segment.to) continue;
      if (segment.isMarkdown) this.tokens.push({kind: "markdown", from: start, to: segment.to});
      else this.tokens.push(...tokensIn(text, start, segment.to, to));
    }
    // An element without its end that GitHub removes takes the rest of the block.
    const unclosedIndex = this.tokens.findIndex(({kind, isUnclosed}) => kind === "tag" && isUnclosed), unclosedTag = this.tokens[unclosedIndex];
    if (unclosedTag) this.tokens.splice(unclosedIndex, Infinity, {kind: "hidden", tag: unclosedTag.tag, from: unclosedTag.from, to, wordsFrom: unclosedTag.from, wordsTo: to});
    markClosedTags(this.tokens);
  }

  /** The root element: a block, or with `isInline` a part of a line. */
  root(isInline, align) {
    const markup = this.tokens.map((token, index) => inertMarkup(token, index, this.text.slice(token.from, token.to))).join("");
    const inertPage = new DOMParser().parseFromString(`<!doctype html><body>${markup}`, "text/html");
    const root = create(isInline ? "span" : "div", isInline ? "k-md-html-inline" : "k-md-html");
    // A block that opens with an unknown element is a text with a structure of its own: its lines stay.
    if (this.tokens.find(({kind}) => kind !== "text")?.kind === "written") root.classList.add("is-written");
    if (align) root.setAttribute("align", align);
    root.append(...this.contentOf(inertPage.body));
    if (!root.textContent.trim() && !root.querySelector("img, hr")) root.classList.add("is-empty");
    return root;
  }

  contentOf(inertElement) { return [...inertElement.childNodes].flatMap(node => this.nodesOf(node)); }

  /** The nodes of the page for a node of the inert document. */
  nodesOf(node) {
    if (node.nodeType === Node.TEXT_NODE) {
      // The spaces between two cells or two list items show nothing, and a mark put beside them would break the table.
      const isBetweenParts = node.parentElement.matches(`${PARTED}, details`);
      return node.data.split(STAND_IN).flatMap((piece, index) => index % 2 ? this.nodesOfToken(this.tokens[piece]) : piece && !isBetweenParts ? [document.createTextNode(piece)] : []);
    }
    const tag = node.localName;
    if (!Object.hasOwn(ATTRIBUTES_BY_TAG, tag)) return this.contentOf(node);
    if (tag === "img") return [this.imageOf(node)];
    if (tag === "picture") return this.pictureOf(node);
    if (tag === "source") return [];
    const element = allowedElement(tag, name => node.getAttribute(name), this.describeLink), token = this.tokens[node.dataset.token];
    element.append(...this.contentOf(node));
    const isClosed = token?.closingFrom !== undefined;
    // An empty text at the end of the element: a disabled part that was all of its text shows there.
    if (isClosed && !element.matches(PARTED)) element.append(placedText("", this.placeOf(token.closingFrom)));
    if (tag === "code" && node.closest("pre")) element.className = "";
    if (tag === "table") {
      const scrollBox = create("div", "k-md-html-table");
      scrollBox.append(element);
      return [scrollBox];
    }
    if (tag !== "details") return [element];
    if (isClosed) {
      keepOpenState(element, this.text.slice(token.from), this.onResize);
      return [element];
    }
    // The rest of its text stands after the block, where the element folds none of it.
    const openText = replaceTag(element, "div", "k-md-open-details");
    openText.querySelector(":scope > summary")?.replaceWith(replaceTag(openText.querySelector(":scope > summary"), "div", "k-md-summary"));
    return [openText];
  }

  nodesOfToken(token) {
    if (token.kind === "text") return this.textNodes(token.from, token.to);
    if (token.kind === "hidden") return this.hiddenText(token);
    if (token.kind === "written") {
      const writtenTag = create("span", "k-md-syntax");
      writtenTag.append(...this.writtenNodes(token.from, token.to));
      return [writtenTag];
    }
    const markdown = create("div", "k-md-nested");
    markdown.append(...this.markdownElements(token));
    return [markdown];
  }

  /** The text as written, one node for each line, since a line of a quote or of a list has a place of its own in the file. */
  writtenNodes(from, to) {
    let offset = from;
    return this.text.slice(from, to).split(/(?<=\n)/).filter(Boolean).map(line => {
      const node = placedText(line, this.placeOf(offset));
      offset += line.length;
      return node;
    });
  }

  textNodes(from, to) {
    const nodes = [], tokenBefore = this.tokens.find(({to: end}) => end === from);
    // HTML drops a line break right after `<pre>`.
    let offset = tokenBefore?.tag === "pre" && !tokenBefore.isClosing && this.text[from] === "\n" ? from + 1 : from;
    for (const {0: entity, index} of this.text.slice(from, to).matchAll(ENTITY)) {
      const entityFrom = from + index, character = entityElement(entity);
      nodes.push(...this.writtenNodes(offset, entityFrom), character);
      offset = entityFrom + entity.length;
      keepPlace(character, {from: this.placeOf(entityFrom), to: this.placeOf(offset)});
    }
    return [...nodes, ...this.writtenNodes(offset, to)];
  }

  /** GitHub shows nothing of a comment or of a script, but the agent reads both: one quiet line tells the user, and opens to the whole
   * text. */
  hiddenText({tag, wordsFrom, wordsTo}) {
    if (!this.text.slice(wordsFrom, wordsTo).trim()) return [];
    const details = create("details", "k-md-hidden"), summary = create("summary", ""), writtenText = create("span", "k-md-hidden-text");
    writtenText.append(...this.writtenNodes(wordsFrom, wordsTo));
    summary.append(Object.assign(create("span", "k-md-hidden-name"), {textContent: `Hidden ${tag}`}), " ", writtenText);
    details.append(summary);
    keepOpenState(details, this.text.slice(wordsFrom, wordsTo), this.onResize);
    return [details];
  }

  /** The markdown between two blank lines, without the indentation of the list around the block. The margin of its element stands for
   * the blank lines around it. */
  markdownElements({from, to}) {
    const blockMarkdown = this.text.slice(from, to), [blankLines] = /^(?:[ \t]*\n)*/.exec(blockMarkdown);
    const {markdown, offsetOf} = unindented(this.text, from + blankLines.length, from + blockMarkdown.trimEnd().length, this.indentation);
    return this.drawMarkdown(markdown, position => this.placeOf(offsetOf(position)));
  }

  imageOf(inertImage, sources = []) {
    const readAttribute = name => inertImage.getAttribute(name), written = readAttribute("src") ?? "", token = this.tokens[inertImage.dataset.token];
    const wrapper = create("span", "k-md-image"), image = imageElement({src: imageAddress(written, this.resolveImage), alt: readAttribute("alt") ?? written, onResize: this.onResize});
    wrapper.append(image);
    if (token) keepPlace(wrapper, {from: this.placeOf(token.from), to: this.placeOf(token.to)});
    if (image.localName !== "img") return wrapper;
    const [width, height] = [sizeOf(readAttribute("width")), sizeOf(readAttribute("height"))], align = readAttribute("align") ?? "";
    if (width) image.setAttribute("width", width);
    if (KEYWORD.test(align)) image.setAttribute("align", align);
    if (readAttribute("title")) image.title = readAttribute("title");
    // The theme gives an image the height of its own proportions, so the height of the file goes in its style.
    if (height && !`${width}${height}`.includes("%")) {
      Object.assign(image.style, width ? {aspectRatio: `${width} / ${height}`} : {height: `${height}px`, objectFit: "contain"});
    }
    if (sources.length) {
      const picture = create("picture", "");
      image.replaceWith(picture);
      picture.append(...sources, image);
    }
    return wrapper;
  }

  /** A picture with a source for each form of the screen, such as the dark one. */
  pictureOf(inertPicture) {
    const inertImage = inertPicture.querySelector("img");
    if (!inertImage) return [];
    const sources = [...inertPicture.querySelectorAll("source")].flatMap(inertSource => {
      // The first address of the list, without its width or its density.
      const [written] = (inertSource.getAttribute("srcset") ?? "").trim().split(/\s+|,(?=\s|$)/), srcset = imageAddress(written, this.resolveImage);
      return srcset ? [Object.assign(create("source", ""), {srcset, media: inertSource.getAttribute("media") ?? ""})] : [];
    });
    return [this.imageOf(inertImage, sources)];
  }
}

/** Draws HTML of the file as one element: a block of `htmlBlocks`, or the part `{text, from, to}` of a line with `isInline`. `align` is
 * the alignment of a tag that opened in an earlier block. The other options are those of `HtmlDrawing`. */
export const drawHtml = (html, {isInline = false, align = "", ...options}) => new HtmlDrawing(html, options).root(isInline, align);

// ---- The look of the editor theme: selectors split at each comma.
const MONOSPACE = "ui-monospace, SFMono-Regular, Menlo, monospace";
const inHtml = (selectors, suffix = "") => words(selectors).map(selector => `.k-md-html ${selector}${suffix}`).join(", ");
const FLOWING = "p blockquote dl ol ul pre details figure .k-md-html-table .k-md-nested .k-md-open-details";
export const htmlStyles = {
  // An empty block, like the end of a `<div>` around a heading, is as high as a blank line, so the cursor and the approval find it.
  ".k-md-html": {display: "flow-root", minHeight: "1em", whiteSpace: "normal"},
  ".k-md-html.is-written, .k-md-html .cm-line": {whiteSpace: "pre-wrap"},
  ".k-md-html-inline": {whiteSpace: "normal"},
  // After the bullet of a list item.
  ".cm-line > .k-md-html": {display: "inline-block", width: "100%", verticalAlign: "top"},
  [inHtml(FLOWING)]: {margin: "0 0 12px"},
  [inHtml(FLOWING, ":last-child")]: {marginBottom: "0"},
  [inHtml("ol ul")]: {paddingLeft: "24px"},
  ".k-md-html .k-md-h": {marginBottom: "4px"},
  ".k-md-html .k-md-pre": {whiteSpace: "pre"},
  ".k-md-html blockquote": {borderLeft: "2px solid var(--k-line)", paddingLeft: "12px", color: "var(--k-muted)"},
  ".k-md-html dt": {fontWeight: "600"},
  ".k-md-html dd": {margin: "0 0 8px", paddingLeft: "16px"},
  ".k-md-html dd:last-child": {marginBottom: "0"},
  ".k-md-html hr": {margin: "12px 0", border: "0", borderTop: "1px solid var(--k-line)"},
  ".k-md-html figcaption, .k-md-html caption": {color: "var(--k-muted)"},
  ".k-md-html-table": {overflowX: "auto"},
  ".k-md-html-table table": {borderCollapse: "collapse", fontSize: "14px", lineHeight: "20px"},
  ".k-md-html-table th, .k-md-html-table td": {borderBottom: "1px solid var(--k-line)", padding: "8px 12px 8px 0", overflowWrap: "break-word", wordBreak: "normal"},
  ".k-md-html-table th:not([valign]), .k-md-html-table td:not([valign])": {verticalAlign: "top"},
  ".k-md-html-table th:not([align])": {textAlign: "left"},
  ".k-md-nested .k-md-blank:empty::before": {content: '"\\200b"'},
  // The block hides the part of an outline outside its sides.
  ".k-md-html summary, .k-md-html-inline summary": {cursor: "pointer", outlineOffset: "-2px"},
  ".k-md-html details[open]:not(.k-md-hidden) > summary": {marginBottom: "8px"},
  ".k-md-summary": {fontWeight: "600"},
  "& kbd": {padding: "1px 4px", border: "1px solid var(--k-line)", borderRadius: "4px", fontFamily: MONOSPACE, fontSize: "12px"},
  "& sub, & sup": {fontSize: ".8em", lineHeight: "0"},
  "& mark.k-md-hl": {color: "inherit", fontWeight: "inherit", textDecoration: "none"},
  ".k-md-image-missing": {color: "var(--k-muted)"},
  ".k-md-hidden": {maxWidth: "100%", fontSize: "13px", lineHeight: "20px", color: "var(--k-muted)", textAlign: "left"},
  ".k-md-html-inline > .k-md-hidden": {display: "inline-block", verticalAlign: "middle"},
  ".k-md-hidden > summary": {overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap"},
  ".k-md-hidden[open] > summary, .k-md-hidden:has(ins) > summary, .k-md-hidden:has(del) > summary": {whiteSpace: "pre-wrap", overflowWrap: "anywhere"},
  ".k-md-hidden-name": {fontWeight: "600"},
  ".k-md-hidden-text": {fontFamily: MONOSPACE, fontSize: "12px"},
  ".k-md-align-center": {textAlign: "center"},
  ".k-md-align-right": {textAlign: "right"},
  "@media (pointer: coarse)": {".k-md-html summary, .k-md-html-inline summary": {minHeight: "44px", paddingBlock: "12px"},
    // The bullet of the list item stays beside the taller summary.
    ".k-md-bullet:has(~ .k-md-html > details:first-child), .k-md-marker:has(~ .k-md-html > details:first-child)": {paddingTop: "12px", verticalAlign: "top"}},
};
