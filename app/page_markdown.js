// A passage of a page as a note of the user's KB: `noteFrom` proposes its title and its text in Markdown.
// Headings, lists, links, code, tables, emphasis and math stay; a citation becomes a footnote with its source, and a term
// that has a note becomes a link to it. Controls stay out, and a chart or a picture of the page leaves a link to its place there.
import {BLOCKS, HEADINGS, PICTURES, SMALLEST_FIGURE, UNREAD, WORKED, headingOver, isApart, partIn, passageAt, textOf, wordsOf} from "/passages.js";

const INLINE = "a, abbr, b, bdi, bdo, br, cite, code, data, del, dfn, em, i, ins, kbd, mark, math, output, q, s, samp, small, span, "
  + `strike, strong, sub, sup, time, u, var, wbr, ${PICTURES}`;
const BOLD = "b, strong, dfn";
const CELL = "td, th";
const MARK_BY_TAG = {b: "**", strong: "**", dfn: "**", em: "*", i: "*", cite: "*", var: "*", mark: "==", del: "~~", s: "~~", strike: "~~"};
const DIVIDER_BY_ALIGNMENT = {center: ":-:", right: "--:", end: "--:"};

const MAX_TITLE_LENGTH = 80;
const MAX_WORDS_OF_NAME = 5;

// ---- The proposal.
/** The title and the text of a note about the passage, and the `whole` passage, its heading included, for a note with another
 * title. Both texts end with a link to the page, at the address `file`. */
export function noteFrom(passage, file) {
  const words = wordsOf(passage);
  // A few words selected in a text name the note, and the passage around them makes its text.
  const isName = passage.range && hasLetters(words) && words.split(" ").length <= MAX_WORDS_OF_NAME
    && passage.anchor.closest(BLOCKS)?.contains(passage.range.endContainer) && !passage.anchor.closest("pre, .katex");
  const source = isName && passageAt(passage.anchor) || passage;
  const name = nameIn(source);
  const heading = name || headingOver(passage);
  const title = isName ? words : heading ? textOf([heading]) : document.title;
  // The title is not repeated in the text, except where it opens a sentence or a row.
  const isRepeated = name && !name.matches(`${BOLD}, ${CELL}`) && textOf([name]) === title;
  const link = `[${document.title.replace(/[[\]]/g, "\\$&")}](${file})`;
  const textWithout = left => [markdownOf(nodesOf(source), rangeOf(source), left, file), link].filter(Boolean).join("\n\n");
  const whole = textWithout(null);
  return {title: titleFrom(title), text: isRepeated ? textWithout(name) : whole, whole};
}

const hasLetters = text => /\p{L}/u.test(text);

// The number of a section or a step belongs to the page.
function titleFrom(text) {
  const words = text.replace(/^(\d+[.)]|0\d)\s+(?=\S)/, "");
  return (words.length <= MAX_TITLE_LENGTH ? words : words.slice(0, MAX_TITLE_LENGTH + 1).replace(/\s+\S*$/, "")).replace(/[\s.:;,]+$/, "");
}

// The part of a passage that names it: a heading, a defined term, a caption, the first cell of a row, or the words in bold
// at its start.
function nameIn({kind, anchor, range}) {
  if (range) return null;
  const name = kind === "section" || kind === "definition" ? anchor : kind === "row" ? anchor.cells[0]
    : anchor.querySelector(`${HEADINGS}, caption, figcaption`) || boldStart(anchor);
  const words = name ? textOf([name]) : "";
  return hasLetters(words) && words.length <= MAX_TITLE_LENGTH ? name : null;
}

function boldStart(element) {
  const bold = element.querySelector(BOLD);
  if (!bold) return null;
  const before = document.createRange();
  before.setStart(element, 0);
  before.setEndBefore(bold);
  return before.toString().trim() ? null : bold;
}

function nodesOf({kind, anchor, elements, range}) {
  if (range) return nodesIn(range);
  if (kind === "row") return [anchor.closest("table")];
  return kind === "entry" ? [...anchor.childNodes] : elements;
}

// The part to keep of a passage's nodes, null for all of them: a row leaves the other rows of its table out.
function rangeOf({kind, anchor, range = null}) {
  if (kind !== "row") return range;
  const row = document.createRange();
  row.selectNode(anchor);
  return row;
}

// The nodes around a selected text. A list, a table, a code block or a centred formula keeps its form, however little of it
// is selected.
function nodesIn(range) {
  const container = range.commonAncestorContainer;
  const around = container.nodeType === Node.ELEMENT_NODE ? container : container.parentElement;
  const whole = around.closest("pre, .katex-display") || around.closest("code, kbd, samp, .katex, a")
    || around.matches("table, thead, tbody, tfoot, tr") && around.closest("table");
  if (whole) return [whole];
  return around.matches("ul, ol, dl, blockquote") ? [around] : [...around.childNodes];
}

// ---- The text of the page, plain inside Markdown.
// A formula stays between `\(…\)`, `\[…\]` or `$$…$$` until KaTeX draws it.
const LATEX = /\\\(([\s\S]+?)\\\)|\\\[([\s\S]+?)\\\]|\$\$([\s\S]+?)\$\$/g;
// Two marks of a kind around some words, which Markdown would read as emphasis, a highlight or a formula.
const PAIRED_MARKS = /\*+(?=[^\s*])[^*]*\*+|(?<![\p{L}\p{N}_])_+(?=[^\s_])[^_]*_+(?![\p{L}\p{N}_])|~~(?=\S)[^~]*~~|==(?=\S)[^=]*==|\$(?=[^\s$])[^$]*(?<=\S)\$(?!\d)/gu;
// A link, an HTML tag, an entity and a hashtag. A `[[Note]]` written in a page is a link in the note too.
const SINGLE_MARKS = /\](?=\()|<(?=[a-z/!?])|&(?=#?\w+;)|(?<![^\s(])#(?=\p{N}*\p{L})/giu;

const escaped = text => text.replace(/[\u00AD\u200B]/g, "").replace(/\s+/g, " ").replace(/\\(?=[^\p{L}\p{N}\s])/gu, "\\\\")
  .replace(/`/g, "\\`").replace(PAIRED_MARKS, part => part.replace(/[*_~=$]/g, "\\$&")).replace(SINGLE_MARKS, "\\$&");

function plain(text) {
  let written = "";
  let last = 0;
  for (const {0: whole, 1: inLine, 2: display, 3: dollars, index} of text.matchAll(LATEX)) {
    written += escaped(text.slice(last, index)) + (inLine ? `$${inLine.trim()}$` : `$$${(display || dollars).trim()}$$`);
    last = index + whole.length;
  }
  return written + escaped(text.slice(last));
}

// The gap beside an element the page sets apart: a thin space, which no text holds once `escaped`. Before a comma or after
// a bracket it goes.
const GAP = "\u2009";
const NEEDLESS_GAP = /(?<=[ \n([{«“‘]|^)\u2009+|\u2009+(?=[ \n,.;:!?)\]}»”’]|$)/g;

// The marks go around the words and leave out the spaces beside them.
const wrapped = (text, before, after = before) =>
  text.replace(/^(\s*)(\S[\s\S]*?)(\s*)$/, (_, start, words, end) => start + before + words + after + end);
const descriptionOf = picture => picture.getAttribute("alt") || picture.getAttribute("aria-label") || picture.querySelector("title")?.textContent || "";
const address = url => url.replaceAll("(", "%28").replaceAll(")", "%29");
const isList = block => /^(- |\d+\. )/.test(block);
const isParagraph = block => !isList(block) && !/^(```|\$\$\n|[|>]|#{1,6} |---$)/.test(block);

// ---- The writer.
/** The Markdown of the nodes, or of their part in `range`; the element `left` stays out, and a picture links to the page at the
 * address `file`. */
function markdownOf(nodes, range, left, file) {
  let part = range;
  // The entries of the page's references that the text cites, `{label, source}` by entry.
  const footnotes = new Map();

  function isOut(node) {
    if (node === left || part && !part.intersectsNode(node)) return true;
    if (node.nodeType !== Node.ELEMENT_NODE) return node.nodeType !== Node.TEXT_NODE;
    // A tab out of view is still part of the page.
    return node.matches(`${UNREAD}, ${WORKED}, [aria-hidden=true]`)
      || getComputedStyle(node).display === "none" && !node.matches("section[id], [role=tabpanel]");
  }

  const isLarge = element => Math.min(element.getBoundingClientRect().width, element.getBoundingClientRect().height) >= SMALLEST_FIGURE
    // In a tab out of view a picture has no size yet.
    || !element.checkVisibility() && Boolean(descriptionOf(element) || element.closest("figure"));
  // A chart may be made of boxes, which the page then names as one picture. A small one is a sign among the words.
  const isPicture = node => node.matches(PICTURES) || node.matches("[role=img]") && isLarge(node);

  const isInline = node => node.nodeType === Node.TEXT_NODE || isPicture(node)
    || node.matches(INLINE) && !node.matches(".katex-display") && !node.querySelector(`${BLOCKS}, .katex-display`);
  const isInCell = node => Boolean(node.parentElement.closest(CELL));

  function rawText(node) {
    if (isOut(node)) return "";
    if (node.nodeType === Node.TEXT_NODE) return partIn(part, node);
    return node.localName === "br" ? "\n" : [...node.childNodes].map(rawText).join("");
  }

  // Writes with the limit of the range lifted.
  function inFull(write) {
    const partBefore = part;
    part = null;
    const written = write();
    part = partBefore;
    return written;
  }

  // ---- Text and the elements inside a line.
  function inline(node) {
    if (isOut(node)) return "";
    if (node.nodeType === Node.TEXT_NODE) return plain(rawText(node));
    const tag = node.localName;
    if (tag === "br") return "\n";
    if (node.matches(".katex, math")) return formula(node);
    const gap = gapAround(node);
    if (isPicture(node)) return gap + picture(node) + gap;
    if (node.matches("code, kbd, samp")) return gap + codeSpan(node) + gap;
    const words = [...node.childNodes].map(inline).join("");
    if (tag === "a") return gap + link(node, words) + gap;
    if (tag === "sup" || tag === "sub") return words.trim().startsWith("[^") ? words : wrapped(words, `<${tag}>`, `</${tag}>`);
    const mark = MARK_BY_TAG[tag];
    const isMarked = mark && !Object.keys(MARK_BY_TAG).some(other => MARK_BY_TAG[other] === mark && node.parentElement.closest(other));
    return gap + (isMarked ? wrapped(words, mark) : words) + gap;
  }

  // An element the page sets apart from its neighbours stays apart, beside them or on a line of its own.
  function gapAround(element) {
    if (!isApart(element)) return "";
    const {display, flexDirection, gridTemplateColumns} = getComputedStyle(element.parentElement);
    const isInRow = display.endsWith("flex") ? flexDirection.startsWith("row") : display.endsWith("grid") && gridTemplateColumns.includes(" ");
    return isInRow || getComputedStyle(element).display.startsWith("inline") ? GAP : "\n";
  }

  function texOf(element) {
    const tex = (element.querySelector('annotation[encoding="application/x-tex"]') || element).textContent.trim();
    // A `|` ends the cell of a table.
    return isInCell(element) ? tex.replace(/\\\|/g, "\\Vert ").replace(/\|/g, "\\vert ") : tex;
  }
  const formula = element => `$${texOf(element).replace(/\s+/g, " ")}$`;

  function codeSpan(element) {
    const code = rawText(element).replace(/\s+/g, " ").trim();
    return code && (code.includes("`") ? `\`\` ${code} \`\`` : `\`${code}\``);
  }

  function picture(element) {
    const words = escaped(descriptionOf(element));
    if (/^https?:/.test(element.src) && !element.src.startsWith(location.origin)) return `![${words}](${address(element.src)})`;
    // An empty description tells that a picture is only an ornament.
    if (!isLarge(element) || element.getAttribute("alt") === "") return "";
    const place = element.closest("[id]")?.id || headingOver({anchor: element})?.id;
    return `[${words ? `Figure: ${words.replace(/[[\]]/g, "\\$&")}` : "Figure"}](${file}${place ? `#${encodeURIComponent(place)}` : ""})`;
  }

  function link(element, words) {
    const {href, dataset} = element;
    const target = element.getAttribute("href") || "";
    if (element.matches("a.k-term")) return dataset.exists === "true" ? wikilink(new URL(href).searchParams.get("file"), words) : words;
    // The sign beside a reference that leads back to its citation says nothing in a note.
    if (target.startsWith("#")) return citation(target, words) ?? (/[\p{L}\p{N}]/u.test(words) ? words : "");
    if (!/^(https?|mailto|obsidian):/.test(href) || href.startsWith(location.origin)) return words;
    const isBare = element.textContent.trim().replace(/\/$/, "") === href.replace(/\/$/, "");
    return isBare ? href : wrapped(words, "[", `](${address(href)})`);
  }

  function wikilink(path, words) {
    const name = path.split("/").at(-1);
    return wrapped(words, name.toLowerCase() === words.trim().toLowerCase() ? "[[" : `[[${name}|`, "]]");
  }

  // The label carries the page's name, so that the footnotes of two pages can share a note.
  function citation(target, words) {
    const entry = document.getElementById(decodeURIComponent(target.slice(1)));
    const number = /\d+/.exec(words)?.[0];
    if (entry?.localName !== "li" || !number || hasLetters(words)) return null;
    if (!footnotes.has(entry)) {
      const page = decodeURIComponent(location.pathname).split("/").at(-1).replace(/\.html$/, "").replace(/\s+/g, "-");
      const footnote = {label: `[^${page}-${number}]`};
      footnotes.set(entry, footnote);
      footnote.source = inFull(() => line(entry));
    }
    return footnotes.get(entry).label;
  }

  const linesOf = nodesOfLine => nodesOfLine.map(inline).join("").replace(NEEDLESS_GAP, "").replaceAll(GAP, " ")
    .replace(/ *\n\s*/g, "\n").replace(/ {2,}/g, " ").trim();
  const line = element => linesOf([...element.childNodes]).replaceAll("\n", " ");
  const boldLine = element => wrapped(line(element).replaceAll("**", ""), "**");
  // The signs that open a list, a quote, a heading or a rule at the start of a line are words of the page here.
  const paragraph = run => linesOf(run).replace(/^(?=>|([-+*]+|#{1,6}|=+)(\s|$))/gm, "\\").replace(/^(\d+)(?=[.)]\s)/gm, "$1\\");

  // ---- Blocks.
  /** The blocks of the nodes: each run of text and inline elements makes a paragraph. */
  function blocksOf(siblings) {
    const blocks = [];
    let run = [];
    const endRun = () => {
      if (run.length) blocks.push(isInCell(run[0]) ? linesOf(run) : paragraph(run));
      run = [];
    };
    for (const node of siblings) {
      if (isOut(node)) continue;
      const written = isInline(node) ? [] : blocksFrom(node).filter(Boolean);
      // An element with nothing to write, like the bar of a chart, leaves the texts beside it on one line.
      if (!written.length) run.push(node);
      else {
        endRun();
        blocks.push(...written);
      }
    }
    endRun();
    return blocks.filter(Boolean);
  }

  function blocksFrom(element) {
    const tag = element.localName;
    if (element.matches(".katex-display")) return [isInCell(element) ? formula(element) : `$$\n${texOf(element)}\n$$`];
    if (element.matches(HEADINGS)) return line(element) ? [`${"#".repeat(Number(tag[1]))} ${line(element)}`] : [];
    if (tag === "summary" || tag === "dt") return [boldLine(element)];
    if (tag === "ul" || tag === "ol") return entriesOf(element);
    if (tag === "dl") return definitionsOf(element);
    if (tag === "pre") return codeBlock(element);
    if (tag === "table") return tableOf(element);
    if (tag === "hr") return ["---"];
    const blocks = blocksOf(element.childNodes);
    return tag === "blockquote" && blocks.length ? [blocks.join("\n\n").replace(/^/gm, "> ").replace(/ $/gm, "")] : blocks;
  }

  // A list inside an entry follows its text at once, any other block after a blank line.
  const entryFrom = (marker, blocks) =>
    marker + blocks.reduce((text, block) => text + (isList(block) ? "\n" : "\n\n") + block).replace(/\n(?=.)/g, "\n\t");

  function entriesOf(list) {
    const entries = [];
    [...list.children].forEach((element, index) => {
      // The entries the text cites are its footnotes.
      const blocks = isOut(element) || footnotes.has(element) ? [] : blocksOf(element.localName === "li" ? element.childNodes : [element]);
      if (blocks.length) entries.push(entryFrom(list.localName === "ol" ? `${list.start + index}. ` : "- ", blocks));
    });
    return [entries.join("\n")];
  }

  function definitionsOf(list) {
    const definitions = [];
    let tagBefore = "";
    for (const element of list.querySelectorAll("dt, dd")) {
      if (element.closest("dl") !== list || isOut(element)) continue;
      const tag = element.localName;
      if (!definitions.length || tag === "dt" && tagBefore === "dd") definitions.push({terms: [], blocks: []});
      if (tag === "dt") definitions.at(-1).terms.push(boldLine(element));
      else definitions.at(-1).blocks.push(...blocksOf(element.childNodes));
      tagBefore = tag;
    }
    const entries = definitions.map(({terms, blocks}) => {
      const start = [terms.join(", ")];
      if (blocks.length && isParagraph(blocks[0])) start.push(blocks.shift());
      return [start.filter(Boolean).join(": "), ...blocks].filter(Boolean);
    });
    return [entries.filter(({length}) => length).map(blocks => entryFrom("- ", blocks)).join("\n")];
  }

  function codeBlock(element) {
    const code = rawText(element).replace(/^\n/, "").trimEnd();
    if (!code) return [];
    const [, language = ""] = /\blang(?:uage)?-([\w+#-]+)/.exec(`${element.className} ${element.querySelector("code")?.className}`) || [];
    const ticks = "`".repeat(Math.max(2, ...(code.match(/`+/g) || []).map(({length}) => length)) + 1);
    return [`${ticks}${language}\n${code}\n${ticks}`];
  }

  function tableOf(table) {
    const [first] = table.rows;
    const names = table.tHead?.rows[0] || (first && [...first.cells].every(cell => cell.localName === "th") ? first : null);
    const bodyRows = [...table.rows].filter(row => row !== names && rawText(row).trim());
    if (!bodyRows.length && !(names && rawText(names).trim())) return [];
    const caption = table.caption && !isOut(table.caption) ? blocksOf(table.caption.childNodes) : [];
    const cells = [names, ...bodyRows].map(() => []);
    const alignments = [];
    [names, ...bodyRows].forEach((row, rowIndex) => {
      let column = 0;
      for (const cell of row?.cells || []) {
        while (cells[rowIndex][column] !== undefined) column++;
        // The other places of a cell that covers more than one stay empty.
        for (const covered of cells.slice(rowIndex, rowIndex + cell.rowSpan)) covered.splice(column, cell.colSpan, ...Array(cell.colSpan).fill(""));
        cells[rowIndex][column] = inFull(() => blocksOf(cell.childNodes)).join("\n").replace(/\n+\t*/g, "<br>").replaceAll("|", "\\|");
        if (row !== names) alignments[column] ??= getComputedStyle(cell).textAlign;
      }
    });
    const columns = [...Array(Math.max(...cells.map(({length}) => length))).keys()];
    const lineOf = texts => `| ${columns.map(texts).join(" | ")} |`;
    return [...caption, [lineOf(column => cells[0][column] ?? ""), lineOf(column => DIVIDER_BY_ALIGNMENT[alignments[column]] || "---"),
      ...cells.slice(1).map(row => lineOf(column => row[column] ?? ""))].join("\n")];
  }

  const blocks = blocksOf(nodes);
  const levelOf = block => /^#{1,6}(?= )/.exec(block)?.[0].length || Infinity;
  while (blocks.length && levelOf(blocks.at(-1)) < Infinity) blocks.pop();
  // The title of the note is its first level: the highest heading of the text takes the second.
  const highest = Math.min(...blocks.map(levelOf));
  const levelled = blocks.map(block => block.replace(/^#{1,6}(?= )/, ({length}) => "#".repeat(Math.min(6, length - highest + 2))));
  const sources = [...footnotes.values()].map(({label, source}) => `${label}: ${source}`).join("\n");
  return [...levelled, sources].filter(Boolean).join("\n\n");
}
