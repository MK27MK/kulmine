// A markdown editor that works like Obsidian's Live Preview: every line shows formatted, and only the lines the
// cursor is on show their markdown. Math goes between `$…$` (inline) and `$$…$$` (display) and renders with KaTeX.
// Built on CodeMirror 6 and the Lezer markdown parser, loaded from esm.sh. Import this module with `import()`: without a
// network it fails, and note_preview.js and kb_note.js show the note in a plain text area.
import {differences} from "/note_changes.js";
import {drawLines} from "/note_drawing.js";
import {drawHtml, entityElement, htmlBlocks, htmlStyles, imageAddress, imageElement, inlineHtml, markOfTag, withoutBlocks} from "/note_html.js";
import {forgetPlaces} from "/note_lines.js";

const ESM = "https://esm.sh/";
const PINS = "?deps=@codemirror/state@6.7.6,@codemirror/view@6.44.3,@codemirror/language@6.13.1,@lezer/common@1.5.1";
/** One more package of the editor, `@codemirror/merge@6.12.1`, built on the same copies of the packages below. */
export const editorPackage = name => import(`${ESM}${name}${PINS}`);
const [{EditorState, StateField, StateEffect, EditorSelection, Facet, Prec, RangeSet, Transaction}, {EditorView, Decoration, WidgetType, keymap, placeholder},
  {history, historyKeymap, defaultKeymap}, {parser: markdownParser, GFM}] = await Promise.all([
  import(`${ESM}@codemirror/state@6.7.6`),
  // Pinned to its own dependency alone: with a longer list esm.sh builds a second copy of the view, and the merge view of
  // the KB screen would not recognize these extensions.
  import(`${ESM}@codemirror/view@6.44.3?deps=@codemirror/state@6.7.6`),
  editorPackage("@codemirror/commands@6.11.2"),
  editorPackage("@lezer/markdown@1.8.3"),
]);
export {Decoration, EditorSelection, EditorState, EditorView, Prec, RangeSet, StateEffect, StateField, WidgetType, keymap};

const KATEX = "https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.18.11/";
const parser = markdownParser.configure(GFM);

// ---- KaTeX: the page's own copy when it has one, else one loaded here. On a page without a doctype KaTeX throws at every
// formula, so there the math shows as written.
const canRenderMath = document.compatMode === "CSS1Compat";
let katexReady = null;
export function loadKatex() {
  if (window.katex || !canRenderMath) return Promise.resolve();
  if (katexReady) return katexReady;
  katexReady = new Promise((resolve, reject) => {
    const pageScript = [...document.scripts].find(script => /katex(\.min)?\.js/.test(script.src));
    if (pageScript) {
      // A deferred script of the page may still be on its way.
      pageScript.addEventListener("load", () => resolve());
      pageScript.addEventListener("error", reject);
      setTimeout(() => window.katex ? resolve() : null, 0);
      return;
    }
    if (![...document.styleSheets].some(sheet => /katex/.test(sheet.href || ""))) {
      const css = document.createElement("link");
      css.rel = "stylesheet";
      css.href = `${KATEX}katex.min.css`;
      document.head.append(css);
    }
    const script = document.createElement("script");
    script.src = `${KATEX}katex.min.js`;
    script.onload = () => resolve();
    script.onerror = reject;
    document.head.append(script);
  });
  return katexReady;
}

function renderMath(element, tex, display) {
  // KaTeX sets its own sizes and spacing for typesetting, off the interface's scales on purpose.
  element.dataset.uiIgnore = "grid same-class gap type baseline edge";
  if (canRenderMath && window.katex) {
    window.katex.render(tex, element, {displayMode: display, throwOnError: false, output: "htmlAndMathml"});
  } else {
    element.textContent = display ? `$$${tex}$$` : `$${tex}$`;
    element.classList.add("k-md-math-source");
  }
}

// ---- Where the math is: `$$…$$` first, then `$…$`, never inside code. Obsidian's rule for inline math: no space
// right inside either `$`, and no digit right after the closing one, so "$5 and $10" stays text.
const DISPLAY_MATH = /\$\$([\s\S]+?)\$\$/g;
const INLINE_MATH = /(?<![\\$])\$(?![\s$])((?:\\.|[^$\\\n])+?)(?<![\s\\])\$(?![\d$])/g;
// A link's note, its part (`#Heading`, `#Heading#Subheading`, `#^block`) and its alias; `[[#Heading]]` stays in its note.
const WIKILINK = /!?\[\[(?!\]\]|\|)([^\]|#^\n]*)(#[^\]|\n]*|\^[^\]|\n]*)?(?:\|([^\]\n]+))?\]\]/g;
const HIGHLIGHT = /==(?![\s=])([^=\n]+?)(?<!\s)==/g;

const CODE_NODES = ["FencedCode", "CodeBlock", "InlineCode", "HTMLBlock", "CommentBlock"], TAG_NODES = ["HTMLTag", "Comment", "ProcessingInstruction"];

/** The positions `[from, to]` of the nodes of a tree with one of these names, the outermost ones alone. */
function rangesOf(tree, nodeNames) {
  const ranges = [];
  tree.iterate({enter: node => {
    if (nodeNames.includes(node.name)) {
      ranges.push([node.from, node.to]);
      return false;
    }
  }});
  return ranges;
}

function outside(ranges, from, to) {
  return !ranges.some(([start, end]) => from < end && to > start);
}

function findAll(pattern, text, blocked, map) {
  const found = [];
  for (const match of text.matchAll(pattern)) {
    const from = match.index;
    const to = from + match[0].length;
    if (outside(blocked, from, to)) found.push(map(match, from, to));
  }
  return found;
}

// The document parsed three times: to find the blocks of HTML, which `drawHtml` draws; with these blank, to find the code, where
// nothing is math; and with the math blanked out too, so markdown never reads a `_` or `*` inside a formula as emphasis. Blanking
// keeps every position where it was.
function analyze(source) {
  const {blocks: html, alignments} = htmlBlocks(source, markdown => parser.parse(markdown)), text = withoutBlocks(source, html);
  const treeWithMath = parser.parse(text), code = rangesOf(treeWithMath, CODE_NODES), tags = rangesOf(treeWithMath, TAG_NODES);
  // A `$` in the address of a link opens no formula, while the `<` of a formula may read as a tag.
  const isOutsideTags = ({from, to}) => !tags.some(([tagFrom, tagTo]) => tagFrom < from && from < tagTo || tagFrom < to && to < tagTo);
  const display = findAll(DISPLAY_MATH, text, code, (match, from, to) => ({from, to, tex: match[1].trim(), display: true})).filter(isOutsideTags);
  const inline = findAll(INLINE_MATH, text, [...code, ...display.map(formula => [formula.from, formula.to])],
    (match, from, to) => ({from, to, tex: match[1], display: false})).filter(isOutsideTags);
  const math = [...display, ...inline].sort((first, second) => first.from - second.from);
  let masked = text;
  for (const {from, to} of math) {
    masked = masked.slice(0, from + 1) + masked.slice(from + 1, to - 1).replace(/[^\n]/g, "x") + masked.slice(to - 1);
  }
  const blocked = [...code, ...math.map(formula => [formula.from, formula.to])];
  const wikilinks = findAll(WIKILINK, masked, blocked, (match, from, to) => ({from, to, ...wikilinkOf(match)})).filter(isOutsideTags);
  const highlights = findAll(HIGHLIGHT, masked, [...blocked, ...wikilinks.map(link => [link.from, link.to])],
    (match, from, to) => ({from, to})).filter(isOutsideTags);
  const tree = parser.parse(masked);
  return {tree, math, wikilinks, highlights, html, alignments, tags: inlineHtml(masked, tree)};
}

// ---- Links to other notes.
// A wikilink with no alias shows its note and parts as Obsidian does, `Note > Heading`.
function wikilinkOf([whole, note, part = "", alias = ""]) {
  const target = note.trim(), names = part.split("#").map(name => name.trim()).filter(Boolean);
  return {target, part: names.join("#"), alias: alias.trim(), embed: whole.startsWith("!"),
    label: alias.trim() || [target.replace(/^skills\/([^/]+)\/SKILL$/, "$1"), ...names].filter(Boolean).join(" > ")};
}

// The note a markdown link leads to, `[text](Folder/Note.md#Heading)`; null for an address of the web.
function noteLinkOf(url) {
  if (/^([a-z][a-z\d+.-]*:|\/\/)/i.test(url)) return null;
  const [note, ...names] = url.replace(/^<|>$/g, "").replace(/%[\da-f]{2}/gi, code => {
    try { return decodeURIComponent(code); } catch { return code; }
  }).split("#");
  return {target: note.replace(/\.md$/i, ""), part: names.join("#"), address: url.replace(/^<|>$/g, "")};
}

// The attributes that let the click handler open a link, and name its note when the text says something else. A markdown link
// keeps its address too: in a project's file it is a path from the file's folder.
const linkAttributes = ({target, part, address}) =>
  ({"data-target": target, "data-part": part, ...(address && {"data-href": address}), title: `Open ${[target, part.replaceAll("#", " > ")].filter(Boolean).join(" > ")}`});

function wikilinkElement(link) {
  const element = document.createElement("span");
  element.className = "k-md-link k-md-wikilink";
  element.textContent = link.label;
  // A link has the size of the text around it, smaller inside a table.
  element.dataset.uiIgnore = "same-class";
  for (const [name, text] of Object.entries(linkAttributes(link))) element.setAttribute(name, text);
  return element;
}

// The characters Obsidian reads as spaces when it compares a link's heading with the note's.
const comparable = heading => heading.normalize("NFC").replace(/[!"#$%&()*+,.:;<=>?@^`{|}~/[\]\\\r\n]/g, " ").replace(/\s+/g, " ")
  .trim().toLowerCase();

/* Where the part a link names starts in the note, as Obsidian finds it: the block `^id` closes, or the heading, each
   further heading under the one before it; null when the note has no such part. */
export function partPosition(text, part) {
  if (part.startsWith("^")) return blockPosition(text, part);
  const names = part.split("#").map(comparable);
  let position = null, level = 0;
  parser.parse(text).iterate({enter: node => {
    const heading = /^(?:ATX|Setext)Heading(\d)$/.exec(node.name);
    if (!heading || !names.length || Number(heading[1]) <= level) return;
    // A heading may be a line underlined with `===` or `---`.
    if (comparable(text.slice(node.from, node.to).replace(/\n[=-]+\s*$/, "")) !== names[0]) return;
    names.shift();
    position = node.from;
    level = Number(heading[1]);
  }});
  return names.length ? null : position;
}

function blockPosition(text, id) {
  const lines = text.split("\n");
  let number = lines.findIndex(line => line.trimEnd().toLowerCase().split(/\s+/).at(-1) === id.toLowerCase());
  if (number < 0) return null;
  // An id alone on its line names the block above it.
  if (lines[number].trim().toLowerCase() === id.toLowerCase()) do number--; while (number > 0 && !lines[number].trim());
  // A list entry starts on its own line, any other block after a blank one.
  while (number > 0 && lines[number - 1].trim() && !/^\s*([-*+]|\d+[.)])\s/.test(lines[number])) number--;
  return lines.slice(0, Math.max(number, 0)).reduce((position, line) => position + line.length + 1, 0);
}

// ---- Widgets: the text a line shows in place of its markdown when the cursor is elsewhere.
class WikilinkWidget extends WidgetType {
  constructor(link) { super(); this.link = link; }
  eq({link}) { return link.target === this.link.target && link.part === this.link.part && link.label === this.link.label; }
  toDOM() { return wikilinkElement(this.link); }
  ignoreEvent() { return false; }
}

class MathWidget extends WidgetType {
  // The formula drawn as text before KaTeX arrives differs from the typeset one, so the editor draws it again.
  constructor(tex, display, block) { super(); Object.assign(this, {tex, display, block, isTypeset: Boolean(window.katex)}); }
  eq(other) {
    return other.tex === this.tex && other.display === this.display && other.block === this.block && other.isTypeset === this.isTypeset;
  }
  toDOM() {
    const element = document.createElement(this.block ? "div" : "span");
    element.className = this.display ? "k-md-math k-md-math-display" : "k-md-math";
    renderMath(element, this.tex, this.display);
    return element;
  }
  ignoreEvent() { return false; }
}

class BulletWidget extends WidgetType {
  eq() { return true; }
  toDOM() {
    const element = document.createElement("span");
    element.className = "k-md-bullet";
    element.textContent = "•";
    // A list's bullet marks an item; it joins no facts on one line.
    element.dataset.uiIgnore = "separator";
    return element;
  }
  ignoreEvent() { return false; }
}

// ---- Images: `![[file.png]]` and `![[file.png|300]]` as Obsidian writes them, `![alt](path)` as markdown does.
const IMAGE_FILE = /\.(png|jpe?g|gif|webp|svg|bmp|avif)$/i;
const IMAGE_SIZE = /^(\d+)(?:x(\d+))?$/;

// The width and height an alias such as `300` or `300x200` asks for, or none for an alias that is a caption.
function imageSize(alias) {
  const size = IMAGE_SIZE.exec(alias.trim());
  return size ? {width: Number(size[1]), height: size[2] ? Number(size[2]) : 0} : {width: 0, height: 0};
}

/** An image of the markdown. `align` is the alignment of the HTML tag around its line. */
class ImageWidget extends WidgetType {
  constructor(src, alt, size, {block = false, align = ""} = {}) { super(); Object.assign(this, {src, alt, size, block, align}); }
  eq(other) {
    return other.src === this.src && other.alt === this.alt && other.block === this.block && other.align === this.align
      && other.size.width === this.size.width && other.size.height === this.size.height;
  }
  toDOM(view) {
    const wrapper = document.createElement(this.block ? "div" : "span");
    wrapper.className = this.block ? `k-md-image k-md-image-block${alignmentClass(this.align)}` : "k-md-image";
    // The image's height is known only once it loads: the editor measures its lines again then.
    const image = imageElement({src: this.src, alt: this.alt, onResize: () => view.requestMeasure()});
    if (this.src && this.size.width) image.width = this.size.width;
    if (this.src && this.size.height) image.height = this.size.height;
    wrapper.append(image);
    return wrapper;
  }
  ignoreEvent() { return false; }
}

const alignmentClass = align => align ? ` k-md-align-${align}` : "";

// ---- An HTML file or a PDF of the KB inside a note, `![[Simulation.html]]` or `![[Paper.pdf|600]]`: the number is the height.
const FRAMED_FILE = /\.(html?|pdf)$/i;

class FrameWidget extends WidgetType {
  constructor(src, name, height, block) { super(); Object.assign(this, {src, name, height, block}); }
  eq(other) {
    return other.src === this.src && other.name === this.name && other.height === this.height && other.block === this.block;
  }
  toDOM() {
    const wrapper = document.createElement(this.block ? "div" : "span");
    wrapper.className = "k-md-frame";
    const frame = document.createElement("iframe");
    frame.src = this.src;
    frame.title = this.name;
    frame.loading = "lazy";
    if (this.height) frame.style.height = `${this.height}px`;
    wrapper.append(frame);
    return wrapper;
  }
  ignoreEvent() { return true; }
}

// ---- Callouts: a quote that opens with `[!warning] Title`, in Obsidian's types.
const CALLOUT = /^(\s*>\s*)\[!([\w-]+)\]([+-]?)[ \t]*/;
const HUE_BY_CALLOUT = {note: "blue", info: "blue", todo: "blue", abstract: "cyan", summary: "cyan", tldr: "cyan", tip: "cyan",
  hint: "cyan", important: "cyan", success: "green", check: "green", done: "green", question: "orange", help: "orange",
  faq: "orange", warning: "orange", caution: "orange", attention: "orange", failure: "red", fail: "red", missing: "red",
  danger: "red", error: "red", bug: "red", example: "purple", quote: "grey", cite: "grey"};

class CalloutTitleWidget extends WidgetType {
  constructor(title) { super(); this.title = title; }
  eq(other) { return other.title === this.title; }
  toDOM() {
    const element = document.createElement("span");
    element.textContent = this.title;
    return element;
  }
  ignoreEvent() { return false; }
}

class RuleWidget extends WidgetType {
  eq() { return true; }
  toDOM() {
    const element = document.createElement("span");
    element.className = "k-md-hr";
    return element;
  }
  ignoreEvent() { return false; }
}

class CheckboxWidget extends WidgetType {
  constructor(checked, at) { super(); Object.assign(this, {checked, at}); }
  eq(other) { return other.checked === this.checked && other.at === this.at; }
  toDOM(view) {
    // The box sits in a wrapper whose pseudo-element gives it a 24 px hit area, the most a line of text leaves.
    const wrapper = document.createElement("span");
    wrapper.className = "k-md-task";
    wrapper.dataset.uiIgnore = "hit";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = this.checked;
    box.setAttribute("aria-label", this.checked ? "Done" : "To do");
    wrapper.append(box);
    wrapper.addEventListener("mousedown", event => event.preventDefault());
    wrapper.addEventListener("click", event => {
      event.preventDefault();
      view.dispatch({changes: {from: this.at + 1, to: this.at + 2, insert: this.checked ? " " : "x"}});
    });
    return wrapper;
  }
  ignoreEvent() { return true; }
}

/** The plain elements of a markdown text, drawn by the decorations of the editor without a cursor. `placement` holds the `placeOf` and
 * the `numberOf` of `drawLines`, for a part of a file, and `view` the editor around it. */
export function drawMarkdown(source, {resolveImage, view = null, placement = {}}) {
  const state = EditorState.create({doc: source, extensions: [focused, imageResolver.of(resolveImage), livePreview]}), {doc} = state;
  // A drawing changes no text: a click on its checkboxes stays without effect.
  const readingView = {requestMeasure: () => view?.requestMeasure(), dispatch() {}};
  return drawLines({doc, view: readingView, readSpans: spans => RangeSet.spans([state.field(livePreview)], 0, doc.length, spans), ...placement});
}

/** A widget that draws markdown or HTML with images inside. It draws again when one of them has another address, as after the note
 * moves to another folder, and when KaTeX arrives. */
class DrawingWidget extends WidgetType {
  constructor(kind, resolveImage) {
    super();
    Object.assign(this, {kind, resolveImage, addressByTarget: new Map(), isTypeset: Boolean(window.katex)});
  }
  addressOf(target) {
    const address = this.resolveImage(target);
    this.addressByTarget.set(target, address);
    return address;
  }
  hasSameImages(other) {
    return other.isTypeset === this.isTypeset
      && [...this.addressByTarget, ...other.addressByTarget].every(([target, address]) => this.resolveImage(target) === address);
  }
}

/** Some HTML of the file, `{text, from, to}` with the fields of `drawHtml`, `depth` list items deep. */
class HtmlWidget extends DrawingWidget {
  constructor(html, resolveImage, {isInline = false, align = "", depth = 0} = {}) {
    super("html", resolveImage);
    Object.assign(this, {html, isInline, align, depth, key: JSON.stringify([html, isInline, align, depth])});
  }
  eq(other) { return other.key === this.key && this.hasSameImages(other); }
  toDOM(view) { return this.draw(view, {}); }
  /** `placement` gives the place in the file of an offset of this HTML. */
  draw(view, placement) {
    const resolveImage = target => this.addressOf(target);
    const element = drawHtml(this.html, {isInline: this.isInline, align: this.align, placeOf: placement.placeOf, describeLink, resolveImage, onResize: () => view.requestMeasure(),
      drawMarkdown: (markdown, placeOf) => drawMarkdown(markdown, {resolveImage, view, placement: {numberOf: () => 0, ...placement, placeOf}})});
    if (this.depth) element.style.marginLeft = `${this.depth * 24}px`;
    return element;
  }
  // The summary of a `<details>` opens it, and any other click puts the cursor in the HTML.
  ignoreEvent({target}) { return Boolean(target.closest?.("summary")) && !target.closest("[data-href], .k-md-wikilink"); }
}

/** The class and the attributes of a link of the HTML, in the form of the links of the markdown. */
function describeLink(address) {
  const note = noteLinkOf(address);
  return note ? {className: "k-md-link k-md-wikilink", attributes: linkAttributes(note)} : {className: "k-md-link", attributes: {"data-href": address}};
}

class EntityWidget extends WidgetType {
  constructor(entity) { super(); this.entity = entity; }
  eq(other) { return other.entity === this.entity; }
  toDOM() { return entityElement(this.entity); }
  ignoreEvent() { return false; }
}

class BlockWidget extends DrawingWidget {
  constructor(kind, data, resolveImage = () => "") { super(kind, resolveImage); Object.assign(this, {data, key: JSON.stringify(data)}); }
  eq(other) { return other.kind === this.kind && other.key === this.key && this.hasSameImages(other); }
  toDOM(view) {
    const block = this.draw(view);
    if (this.data.depth) block.style.marginLeft = `${this.data.depth * 24}px`;
    return block;
  }
  draw(view) {
    if (this.kind === "code") {
      const pre = document.createElement("pre");
      pre.className = "k-md-pre";
      const code = document.createElement("code");
      code.textContent = this.data.code;
      pre.append(code);
      return pre;
    }
    const wrap = document.createElement("div");
    wrap.className = "k-md-table-wrap";
    const table = document.createElement("table");
    table.className = "k-md-table";
    this.data.rows.forEach((row, index) => {
      const tr = table.insertRow();
      for (const [column, cell] of row.entries()) {
        const td = document.createElement(index === 0 ? "th" : "td");
        if (this.data.align[column]) td.style.textAlign = this.data.align[column];
        td.append(...drawCell(cell, {resolveImage: target => this.addressOf(target), view}));
        tr.append(td);
      }
    });
    wrap.append(table);
    return wrap;
  }
  ignoreEvent() { return false; }
}

/** The characters that open a mark, a link, a tag or an address. */
const MARKUP = /[*_~=`$[\]<&\\:@]|www\./;
// A cell holds a single line of text: these two characters keep a list, a heading or a tag from starting a block.
const CELL_START = "\u200b ";

/** The nodes of the markdown of a table cell. Its row has one place in the source, so they have none. */
function drawCell(cell, options) {
  if (!MARKUP.test(cell)) return [cell];
  const [cellLine] = drawMarkdown(CELL_START + cell, options);
  cellLine.firstChild.data = cellLine.firstChild.data.slice(CELL_START.length);
  forgetPlaces(cellLine);
  return [...cellLine.childNodes];
}

function tableData(text) {
  const split = line => line.trim().replace(/^\||(?<!\\)\|$/g, "").split(/(?<!\\)\|/).map(cell => cell.trim().replaceAll("\\|", "|"));
  const lines = text.split("\n").filter(line => line.trim());
  const align = (lines[1] ? split(lines[1]) : []).map(cell =>
    cell.startsWith(":") && cell.endsWith(":") ? "center" : cell.endsWith(":") ? "right" : cell.startsWith(":") ? "left" : "");
  return {rows: [lines[0], ...lines.slice(2)].filter(Boolean).map(split), align};
}

// The note's properties: the fields between the two `---` lines at its start.
const PROPERTIES = /^---\n[\w-]+:[\s\S]*?\n---(?=\n|$)/;
const endOfProperties = text => PROPERTIES.exec(text)?.[0].length ?? 0;

// ---- The decorations, rebuilt from the document, the selection and the focus on every change.
const setFocus = StateEffect.define();
const katexLoaded = StateEffect.define();
/** Finds the images of the shown note again, as after the note moves to another folder. */
export const refreshImages = StateEffect.define();

// The address of an image a note embeds, from the embed's target; empty when the image cannot be shown.
export const imageResolver = Facet.define({combine: resolvers => resolvers[0] || (() => "")});

export const focused = StateField.define({
  create: () => false,
  update: (hasFocus, transaction) => {
    for (const effect of transaction.effects) if (effect.is(setFocus)) hasFocus = effect.value;
    return hasFocus;
  },
});

// How many list items an item is inside, itself included.
function depthOfItem(item) {
  let depth = 0;
  for (let around = item; around; around = around.parent) if (around.name === "ListItem") depth++;
  return depth;
}

function buildDecorations(state) {
  const text = state.doc.toString();
  const resolveImage = state.facet(imageResolver);
  const {tree, math, wikilinks, highlights, html, alignments, tags} = analyze(text);
  const active = new Set();
  if (state.field(focused)) {
    for (const range of state.selection.ranges) {
      const first = state.doc.lineAt(range.from).number;
      const last = state.doc.lineAt(range.to).number;
      for (let line = first; line <= last; line++) active.add(line);
    }
  }
  const lineOf = pos => state.doc.lineAt(pos).number;
  // An element shows its markdown when the cursor is on any of its lines.
  const editing = (from, to) => {
    for (let line = lineOf(from); line <= lineOf(to); line++) if (active.has(line)) return true;
    return false;
  };
  // Marks and line classes go to `ranges`; replacements to `replacements`, which must not overlap.
  const ranges = [];
  const replacements = [];
  const replace = (from, to, spec = {}) => replacements.push(Decoration.replace(spec).range(from, to));
  const hide = (from, to) => { if (to > from) replace(from, to); };
  const mark = (from, to, className) => { if (to > from) ranges.push(Decoration.mark({class: className}).range(from, to)); };
  const lineClass = (pos, className) => ranges.push(Decoration.line({class: className}).range(state.doc.lineAt(pos).from));
  const wholeLines = (from, to) => state.doc.lineAt(from).from === from && state.doc.lineAt(to).to === to;
  const blockReplace = (from, to, widget) => replace(from, to, {widget, block: true});
  const after = (pos, char) => text[pos] === char ? pos + 1 : pos;
  // An image shows in place of its markdown; while the cursor is on its line, the markdown shows with the image under
  // the line, as in Obsidian.
  const showImage = (from, to, src, alt, size) => {
    const align = alignments.findLast(alignment => alignment.from <= from && to <= alignment.to)?.align ?? "";
    if (editing(from, to)) {
      const widget = new ImageWidget(src, alt, size, {block: true, align});
      ranges.push(Decoration.widget({widget, block: true, side: 1}).range(state.doc.lineAt(to).to));
      return;
    }
    const block = wholeLines(from, to);
    replace(from, to, {widget: new ImageWidget(src, alt, size, {block, align}), block});
  };
  // The look of a tag of HTML or of a link goes around an image too, which stands at its first or at its last character.
  const markAround = (from, to, spec) => { if (to > from) ranges.push(Decoration.mark({...spec, inclusive: true}).range(from, to)); };

  // The properties serve the search: they show, as written, only when the cursor is on them.
  const propertiesTo = endOfProperties(text);
  if (propertiesTo && !editing(0, propertiesTo)) replace(0, propertiesTo, {block: true});
  for (let line = 1; propertiesTo && line <= lineOf(propertiesTo); line++) lineClass(state.doc.line(line).from, "k-md-syntax");

  for (let line = 1; line <= state.doc.lines; line++) {
    const {from, length} = state.doc.line(line);
    if (!length) lineClass(from, "k-md-blank");
  }

  const depthByLine = new Map();
  tree.iterate({enter: node => {
    const {name, from, to} = node;
    if (to <= propertiesTo) return false;
    const heading = /^ATXHeading(\d)$/.exec(name);
    if (heading) {
      lineClass(from, `k-md-h k-md-h${heading[1]}`);
      const headerMark = node.node.getChild("HeaderMark");
      if (headerMark && !editing(from, to)) hide(headerMark.from, after(headerMark.to, " "));
      else if (headerMark) mark(headerMark.from, headerMark.to, "k-md-syntax");
      return;
    }
    if (name === "FencedCode" || name === "Table") {
      if (editing(from, to)) {
        for (let line = lineOf(from); line <= lineOf(to); line++) {
          ranges.push(Decoration.line({class: name === "Table" ? "k-md-source-table" : "k-md-source-code"})
            .range(state.doc.line(line).from));
        }
        return false;
      }
      // A block inside a list item starts after the item's indentation, which each of its lines repeats.
      const {from: blockFrom} = state.doc.lineAt(from), indentation = text.slice(blockFrom, from);
      if (indentation.trim() || !wholeLines(blockFrom, to)) return false;
      const sourceLines = text.slice(blockFrom, to).split("\n").map(line => line.startsWith(indentation) ? line.slice(indentation.length) : line.trimStart());
      const isClosed = /^\s*(`{3,}|~{3,})\s*$/.test(sourceLines.at(-1)), depth = depthOfItem(node.node);
      blockReplace(blockFrom, to, name === "Table" ? new BlockWidget("table", {...tableData(sourceLines.join("\n")), depth}, resolveImage)
        : new BlockWidget("code", {code: sourceLines.slice(1, isClosed ? -1 : undefined).join("\n"), depth}));
      return false;
    }
    if (name === "HTMLTag" || name === "Comment" || name === "ProcessingInstruction" || name === "Entity") return false;
    if (name === "Blockquote") {
      const firstLine = state.doc.lineAt(from), callout = CALLOUT.exec(firstLine.text);
      const type = callout?.[2].toLowerCase();
      const className = callout ? `k-md-callout k-md-callout-${HUE_BY_CALLOUT[type] || "blue"}` : "k-md-quote";
      for (let line = lineOf(from); line <= lineOf(to); line++) lineClass(state.doc.line(line).from, className);
      if (!callout) return;
      lineClass(firstLine.from, "k-md-callout-title");
      const typeFrom = firstLine.from + callout[1].length, typeTo = firstLine.from + callout[0].length;
      if (editing(from, to)) mark(typeFrom, typeTo, "k-md-syntax");
      // A callout without a title shows its type.
      else if (typeTo === firstLine.to) replace(typeFrom, typeTo, {widget: new CalloutTitleWidget(type[0].toUpperCase() + type.slice(1))});
      else hide(typeFrom, typeTo);
      return;
    }
    if (name === "QuoteMark") {
      if (!editing(from, to)) hide(from, after(to, " "));
      else mark(from, to, "k-md-syntax");
      return;
    }
    if (name === "HorizontalRule") {
      if (!editing(from, to)) replace(from, to, {widget: new RuleWidget()});
      return;
    }
    if (name === "ListItem") {
      const depth = depthOfItem(node.node);
      for (let line = lineOf(from); line <= lineOf(to); line++) depthByLine.set(line, depth);
      return;
    }
    if (name === "ListMark") {
      // The marker takes the item's indentation and the space after it, and hangs in the room `k-md-item` leaves.
      const {from: lineFrom, text: lineText} = state.doc.lineAt(from), indented = lineText.slice(0, from - lineFrom);
      const markerFrom = from - /\s*$/.exec(indented)[0].length, markerTo = after(to, " ");
      if (editing(from, to)) {
        mark(markerFrom, markerTo, "k-md-marker");
        mark(from, to, "k-md-syntax");
      } else if (node.node.parent.getChild("Task")) hide(markerFrom, markerTo);
      else if (/^[-*+]$/.test(state.doc.sliceString(from, to))) replace(markerFrom, markerTo, {widget: new BulletWidget()});
      else {
        hide(markerFrom, from);
        mark(from, markerTo, "k-md-marker");
      }
      return;
    }
    if (name === "TaskMarker") {
      const checked = /x/i.test(state.doc.sliceString(from, to));
      if (checked) {
        const line = state.doc.lineAt(from);
        mark(to, line.to, "k-md-done");
      }
      if (!editing(from, to)) {
        replace(from, after(to, " "), {widget: new CheckboxWidget(checked, from)});
      } else mark(from, to, "k-md-syntax");
      return;
    }
    const inlineMarks = {Emphasis: ["k-md-em", "EmphasisMark"], StrongEmphasis: ["k-md-strong", "EmphasisMark"],
      Strikethrough: ["k-md-strike", "StrikethroughMark"], InlineCode: ["k-md-code", "CodeMark"]};
    if (inlineMarks[name]) {
      const [className, markName] = inlineMarks[name];
      mark(from, to, className);
      const shown = editing(from, to);
      for (const child of node.node.getChildren(markName)) {
        if (shown) mark(child.from, child.to, "k-md-syntax");
        else hide(child.from, child.to);
      }
      return name === "InlineCode" ? false : undefined;
    }
    if (name === "Link") {
      const linkMarks = node.node.getChildren("LinkMark");
      const url = node.node.getChild("URL");
      const isFootnote = !url && text[from + 1] === "^";
      // Without an address the brackets are text, like those of the interval [0, 1].
      if (linkMarks.length < 2 || !url && !isFootnote) return;
      const labelFrom = linkMarks[0].to;
      const labelTo = linkMarks[1].from;
      if (editing(from, to)) {
        mark(labelFrom, labelTo, "k-md-link");
        mark(linkMarks[1].from, to, "k-md-syntax");
        mark(from, labelFrom, "k-md-syntax");
        return;
      }
      if (isFootnote) {
        hide(from, labelFrom + 1);
        mark(labelFrom + 1, labelTo, "k-md-footnote");
        hide(labelTo, to);
        return false;
      }
      hide(from, labelFrom);
      const {className, attributes} = describeLink(state.doc.sliceString(url.from, url.to));
      markAround(labelFrom, labelTo, {class: className, attributes});
      hide(labelTo, to);
      return;
    }
    if (name === "Image") {
      const linkMarks = node.node.getChildren("LinkMark");
      const url = node.node.getChild("URL");
      if (linkMarks.length < 2 || !url) return false;
      const [alt, alias] = state.doc.sliceString(linkMarks[0].to, linkMarks[1].from).split("|");
      const path = state.doc.sliceString(url.from, url.to).replace(/^<|>$/g, "");
      const src = imageAddress(path, resolveImage);
      if (src) showImage(from, to, src, alt.trim() || path, imageSize(alias || ""));
      return false;
    }
    if (name === "URL" && node.node.parent && !["Link", "Image"].includes(node.node.parent.name)) {
      ranges.push(Decoration.mark({class: "k-md-link", attributes: {"data-href": state.doc.sliceString(from, to)}}).range(from, to));
      return;
    }
    if (name === "Escape" && !editing(from, to)) hide(from, from + 1);
  }});

  for (const [line, depth] of depthByLine) {
    const {from, text: lineText} = state.doc.line(line);
    ranges.push(Decoration.line({class: "k-md-item", attributes: {style: `--depth: ${depth}`}}).range(from));
    // A further line of an item starts under its first word. The first line's own indentation is in its marker.
    if (!active.has(line) && !LIST_START.test(lineText)) hide(from, from + /^\s*/.exec(lineText)[0].length);
  }

  for (const {from, to, align} of alignments) {
    for (let line = lineOf(from); line <= lineOf(Math.max(from, to)); line++) lineClass(state.doc.line(line).from, `k-md-align-${align}`);
  }
  for (const block of html) {
    const {from, to, segments, node} = block;
    if (editing(from, to)) {
      for (let line = lineOf(from); line <= lineOf(to); line++) lineClass(state.doc.line(line).from, "k-md-source-html");
      continue;
    }
    // The widget holds the text of its block alone, so an edit elsewhere in the note leaves it as it is.
    const blockHtml = {...block, node: null, text: block.text.slice(from, to), from: 0, to: to - from,
      segments: segments.map(segment => ({...segment, from: segment.from - from, to: segment.to - from}))};
    const align = alignments.findLast(alignment => alignment.from <= from && to <= alignment.to)?.align ?? "", {from: lineFrom} = state.doc.lineAt(from);
    // After the bullet of a list item or the mark of a quote, the block stands in their line.
    if (text.slice(lineFrom, from).trim()) replace(from, to, {widget: new HtmlWidget(blockHtml, resolveImage, {align})});
    else blockReplace(from, to, new HtmlWidget(blockHtml, resolveImage, {align, depth: depthOfItem(node)}));
  }
  for (const {kind, tag, from, to, textFrom, textTo, token, tags: pairOfTags} of tags) {
    const isEdited = editing(from, to);
    if (kind === "around") {
      const {class: className, ...spec} = markOfTag(token, describeLink);
      markAround(textFrom, textTo, className ? {...spec, class: className} : spec);
      for (const written of pairOfTags) isEdited ? mark(written.from, written.to, "k-md-syntax") : hide(written.from, written.to);
    } else if (isEdited || kind === "written") mark(from, to, "k-md-syntax");
    // The end of a line breaks it already.
    else if (kind === "dropped" || tag === "br" && /^[ \t]*(\n|$)/.test(text.slice(to))) hide(from, to);
    else if (kind === "entity") replace(from, to, {widget: new EntityWidget(text.slice(from, to))});
    else replace(from, to, {widget: new HtmlWidget({text: text.slice(from, to), from: 0, to: to - from}, resolveImage, {isInline: true})});
  }

  for (const formula of math) {
    if (editing(formula.from, formula.to)) {
      mark(formula.from, formula.to, "k-md-math-source");
      continue;
    }
    const block = formula.display && wholeLines(formula.from, formula.to);
    replace(formula.from, formula.to, {widget: new MathWidget(formula.tex, formula.display, block), block});
  }
  for (const link of wikilinks) {
    const framedSrc = link.embed && FRAMED_FILE.test(link.target) && !editing(link.from, link.to) ? resolveImage(link.target) : "";
    if (framedSrc) {
      const block = wholeLines(link.from, link.to);
      replace(link.from, link.to, {widget: new FrameWidget(framedSrc, link.target, imageSize(link.alias).width, block), block});
      continue;
    }
    const src = link.embed && IMAGE_FILE.test(link.target) ? resolveImage(link.target) : "";
    if (src) {
      if (editing(link.from, link.to)) mark(link.from, link.to, "k-md-link");
      const size = imageSize(link.alias);
      showImage(link.from, link.to, src, link.alias && !size.width ? link.alias : link.target, size);
      continue;
    }
    if (editing(link.from, link.to)) {
      mark(link.from, link.to, "k-md-link");
      continue;
    }
    replace(link.from, link.to, {widget: new WikilinkWidget(link)});
  }
  for (const {from, to} of highlights) {
    mark(from, to, "k-md-hl");
    if (!editing(from, to)) {
      hide(from, from + 2);
      hide(to - 2, to);
    } else {
      mark(from, from + 2, "k-md-syntax");
      mark(to - 2, to, "k-md-syntax");
    }
  }
  return Decoration.set([...ranges, ...outermost(replacements)], true);
}

// Replacements may not overlap: of two that do, the one starting first, or else the longer one, stays.
function outermost(replacements) {
  const sorted = replacements.sort((first, second) => first.from - second.from || second.to - first.to);
  const kept = [];
  let end = -1;
  for (const replacement of sorted) {
    if (replacement.from < end) continue;
    kept.push(replacement);
    end = replacement.to;
  }
  return kept;
}

export const livePreview = StateField.define({
  create: state => buildDecorations(state),
  update: (decorations, transaction) =>
    transaction.docChanged || transaction.selection || transaction.effects.some(e => e.is(setFocus) || e.is(katexLoaded) || e.is(refreshImages))
      ? buildDecorations(transaction.state) : decorations,
  provide: field => EditorView.decorations.from(field),
});

// ---- The look: the colours every part of kulmine on a page shares, the text in the page's font like Obsidian, not
// monospace.
export const theme = EditorView.theme({
  // A screen that shows notes to read sets a larger text than the preview beside a passage.
  "&": {fontSize: "var(--k-note-size, 14px)", color: "inherit", backgroundColor: "transparent"},
  "&.cm-focused": {outline: "none"},
  ".cm-scroller": {fontFamily: "inherit", lineHeight: "1.5", overflow: "auto"},
  ".cm-placeholder": {color: "var(--k-muted)"},
  // A long line of code scrolls in its own box, and the text around it stays.
  ".cm-content": {minWidth: "0", padding: "0", caretColor: "currentColor"},
  ".cm-line": {padding: "0"},
  ".cm-cursor": {borderLeftColor: "currentColor"},
  // A blank line only sets two blocks apart, at one height with the cursor on it or without.
  ".k-md-blank": {lineHeight: "1em"},
  // A heading stands closer to its own text than to the text above it.
  ".k-md-h": {fontWeight: "600", lineHeight: "1.4", paddingTop: "8px !important"},
  ".k-md-h:first-child": {paddingTop: "0 !important"},
  ".k-md-h1": {fontSize: "1.75em", lineHeight: "1.3"},
  ".k-md-h2": {fontSize: "1.25em"},
  ".k-md-syntax": {color: "var(--k-muted)"},
  ".k-md-em": {fontStyle: "italic"},
  ".k-md-strong": {fontWeight: "600"},
  ".k-md-strike, .k-md-done": {textDecoration: "line-through", color: "var(--k-muted)"},
  ".k-md-hl": {backgroundColor: "color-mix(in srgb, #facc15 35%, transparent)", borderRadius: "2px"},
  ".k-md-code": {fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", fontSize: "13px",
    backgroundColor: "color-mix(in srgb, currentColor 8%, transparent)", borderRadius: "4px", padding: "1px 4px"},
  ".k-md-link": {color: "var(--k-accent)", textDecoration: "underline", textUnderlineOffset: "2px", cursor: "text"},
  ".k-md-wikilink": {textDecoration: "none", cursor: "pointer"},
  ".k-md-footnote": {fontSize: "12px", lineHeight: "1", verticalAlign: "super", color: "var(--k-muted)"},
  ".k-md-item": {paddingLeft: "calc(var(--depth) * 24px) !important"},
  ".k-md-bullet, .k-md-marker": {display: "inline-block", minWidth: "24px", marginLeft: "-24px", color: "var(--k-muted)"},
  ".k-md-task": {position: "relative", display: "inline-grid", placeItems: "center start", width: "24px", marginLeft: "-24px",
    verticalAlign: "-3px", cursor: "pointer"},
  ".k-md-task::before": {content: '""', position: "absolute", left: "50%", top: "50%", width: "24px", height: "24px",
    transform: "translate(-50%, -50%)"},
  ".k-md-task input": {width: "16px", height: "16px", margin: "0", cursor: "pointer", pointerEvents: "none"},
  ".k-md-quote": {borderLeft: "2px solid var(--k-line)", paddingLeft: "12px !important", color: "var(--k-muted)"},
  ".k-md-image img": {maxWidth: "100%", height: "auto", verticalAlign: "bottom", borderRadius: "4px"},
  ".k-md-image-block": {display: "block", padding: "4px 0"},
  ".k-md-frame": {display: "block", padding: "4px 0"},
  ".k-md-frame iframe": {display: "block", width: "100%", height: "480px", border: "1px solid var(--k-line)",
    borderRadius: "8px", backgroundColor: "#fff"},
  ".k-md-callout": {"--hue": "#4a7bd8", borderLeft: "3px solid var(--hue)", paddingLeft: "12px !important",
    backgroundColor: "color-mix(in srgb, var(--hue) 9%, transparent)"},
  ".k-md-callout-title": {fontWeight: "650", color: "color-mix(in srgb, var(--hue) 75%, currentColor)"},
  ".k-md-callout-cyan": {"--hue": "#1595a3"}, ".k-md-callout-green": {"--hue": "#2f9152"},
  ".k-md-callout-orange": {"--hue": "#c7781a"}, ".k-md-callout-red": {"--hue": "#cc4040"},
  ".k-md-callout-purple": {"--hue": "#8259c9"}, ".k-md-callout-grey": {"--hue": "#808080"},
  ".k-md-hr": {display: "inline-block", width: "100%", height: "0", borderTop: "1px solid var(--k-line)",
    verticalAlign: "middle"},
  ".k-md-math-source, .k-md-source-code, .k-md-source-table, .k-md-source-html": {
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", fontSize: "13px"},
  ".k-md-math-display": {display: "block", overflowX: "auto", overflowY: "hidden", padding: "4px 0"},
  ".k-md-math .katex-display": {margin: "0"},
  ".k-md-pre": {margin: "0", padding: "12px 16px", borderRadius: "8px", overflowX: "auto",
    backgroundColor: "color-mix(in srgb, currentColor 6%, transparent)",
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", fontSize: "13px", lineHeight: "1.5"},
  ".k-md-table-wrap": {overflowX: "auto", padding: "4px 0"},
  ".k-md-table": {borderCollapse: "collapse", fontSize: "14px", lineHeight: "20px"},
  // The editor breaks words anywhere, which would shrink a column to a few letters.
  ".k-md-table th, .k-md-table td": {borderBottom: "1px solid var(--k-line)", padding: "8px 24px 8px 0", textAlign: "left", verticalAlign: "top",
    overflowWrap: "break-word", wordBreak: "normal"},
  ...htmlStyles,
});

// The arrow keys step into a block shown rendered (display math, a table, a code block) instead of jumping past it:
// the cursor lands on the block's first or last line, which shows its markdown.
function enterBlock(forward) {
  return view => {
    const {state} = view;
    const range = state.selection.main;
    if (!range.empty) return false;
    const line = state.doc.lineAt(range.head);
    const nextNumber = line.number + (forward ? 1 : -1);
    if (nextNumber < 1 || nextNumber > state.doc.lines) return false;
    const next = state.doc.line(nextNumber);
    let target = null;
    state.field(livePreview).between(next.from, next.to, (from, to, decoration) => {
      if (!decoration.spec.block) return;
      if (forward && from === next.from) target = from;
      if (!forward && to === next.to) target = to;
    });
    if (target === null) return false;
    view.dispatch({selection: EditorSelection.cursor(target), scrollIntoView: true});
    return true;
  };
}

// ---- Writing markdown: Enter carries a list or a quote on to the next line, ⌘B and ⌘I put the marks around the selection.
const LIST_START = /^(\s*(?:>\s?)*)(?:([-*+])|(\d+)([.)]))(\s+)(\[[ xX]\]\s+)?/;
const QUOTE_START = /^\s*(?:>\s?)+/;

function continueList(view) {
  const {state} = view, {main} = state.selection;
  const line = state.doc.lineAt(main.head), start = LIST_START.exec(line.text), quote = start ? null : QUOTE_START.exec(line.text);
  const marker = start || quote;
  if (!main.empty || !marker || main.head < line.from + marker[0].length) return false;
  if (line.text.length === marker[0].length) {
    // Enter on an empty entry ends the list.
    view.dispatch({changes: {from: line.from, to: line.to}, userEvent: "delete"});
    return true;
  }
  const next = quote ? quote[0] : `${start[1]}${start[2] || `${Number(start[3]) + 1}${start[4]}`}${start[5]}${start[6] ? "[ ] " : ""}`;
  view.dispatch(state.replaceSelection(`\n${next}`), {scrollIntoView: true, userEvent: "input"});
  return true;
}

// ---- Tab and Shift+Tab move a list item under the item above it and back out, with the lines and the items inside it. Outside
// a list they move the focus, as on the rest of the page; in a list, Esc and then Tab does.
/** The innermost list item around a node of the tree, null outside a list. */
function listItemAround(node) {
  let ancestor = node;
  while (ancestor && ancestor.name !== "ListItem") ancestor = ancestor.parent;
  return ancestor;
}

/** The parts of the first line of a list item: the `>` of a quote around it, its indentation, its mark and its number. */
function startOf(state, listItem) {
  const {text} = state.doc.lineAt(listItem.from), quote = QUOTE_START.exec(text)?.[0] ?? "";
  const [, indentation, mark, number] = /^(\s*)([-*+]|(\d+)[.)])/.exec(text.slice(quote.length));
  return {quote, indentation, mark, number: number && Number(number)};
}

/** The changes that put a list item one level deeper or, with `isDeeper` false, one level back; none where the list has no such
 * level. `numberByPosition` keeps the last number given in a list, for the next item that moves there. */
function levelChanges(state, listItem, isDeeper, numberByPosition) {
  const itemAbove = isDeeper ? listItem.prevSibling : listItemAround(listItem.parent);
  if (itemAbove?.name !== "ListItem") return [];
  const {quote, indentation, mark, number} = startOf(state, listItem), startAbove = startOf(state, itemAbove), changes = [];
  const usesTabs = /^\t+([-*+]|\d+[.)])\s/m.test(state.doc.toString());
  const addedIndentation = !isDeeper ? "" : usesTabs ? "\t" : " ".repeat(startAbove.mark.length + 1);
  const removedLength = isDeeper ? 0 : indentation.length - startAbove.indentation.length;
  for (let lineNumber = state.doc.lineAt(listItem.from).number; lineNumber <= state.doc.lineAt(listItem.to).number; lineNumber++) {
    const {from, text} = state.doc.line(lineNumber), at = from + quote.length, ownIndentation = /^\s*/.exec(text.slice(quote.length))[0];
    if (text.trim()) changes.push({from: at, to: at + Math.min(removedLength, ownIndentation.length), insert: addedIndentation});
  }
  if (number === undefined) return changes;
  const itemBefore = isDeeper ? itemAbove.getChild("OrderedList")?.getChildren("ListItem").at(-1) : itemAbove;
  const numberBefore = numberByPosition.get(itemAbove.from) ?? (itemBefore && startOf(state, itemBefore).number) ?? 0;
  numberByPosition.set((isDeeper ? listItem : itemAbove).from, numberBefore + 1);
  return [...changes, {from: listItem.from, to: listItem.from + mark.length - 1, insert: String(numberBefore + 1)}];
}

const moveListItems = isDeeper => view => {
  const {state} = view, {from, to} = state.selection.main, {tree} = analyze(state.doc.toString());
  const selectedItems = [];
  for (let lineNumber = state.doc.lineAt(from).number; lineNumber <= state.doc.lineAt(to).number; lineNumber++) {
    const {from: lineFrom, text} = state.doc.line(lineNumber), textFrom = lineFrom + /^[\s>]*/.exec(text)[0].length;
    const listItem = listItemAround(tree.resolveInner(textFrom, 1));
    if (!listItem) continue;
    // Markdown counts a line without indentation under an item as the item's, but the user sees it outside the list.
    const {quote, indentation} = startOf(state, listItem);
    if (listItem.from !== textFrom && textFrom - lineFrom <= quote.length + indentation.length) continue;
    // An item moves with the ones inside it.
    if (!selectedItems.some(selected => selected.from <= listItem.from && listItem.to <= selected.to)) selectedItems.push(listItem);
  }
  if (!selectedItems.length) return false;
  const numberByPosition = new Map();
  const changes = state.changes(selectedItems.flatMap(listItem => levelChanges(state, listItem, isDeeper, numberByPosition)));
  if (!changes.empty) view.dispatch({changes, selection: state.selection.map(changes, 1), scrollIntoView: true, userEvent: "input.indent"});
  return true;
};

const wrapWith = mark => view => {
  const {state} = view;
  view.dispatch(state.changeByRange(range => {
    const {from, to} = range, {length} = mark;
    const isWrapped = state.sliceDoc(from - length, from) === mark && state.sliceDoc(to, to + length) === mark;
    return isWrapped
      ? {changes: [{from: from - length, to: from}, {from: to, to: to + length}], range: EditorSelection.range(from - length, to - length)}
      : {changes: [{from, insert: mark}, {from: to, insert: mark}], range: EditorSelection.range(from + length, to + length)};
  }), {userEvent: "input"});
  return true;
};

// The link to a note whose markdown holds `position`, or null.
function noteLinkAt(state, position) {
  const holds = ({from, to}) => from <= position && position <= to;
  const {tree, wikilinks} = analyze(state.doc.toString());
  const wikilink = wikilinks.find(holds);
  if (wikilink) return wikilink;
  for (let node = tree.resolveInner(position, -1); node; node = node.parent) {
    const url = node.name === "Link" && node.getChild("URL");
    if (url) return noteLinkOf(state.doc.sliceString(url.from, url.to));
  }
  return null;
}

// Saves the files of a paste or a drop with `onFile` and embeds them at `position`, a page or a PDF on a line of its own.
// Returns whether there were any.
function embedFiles(view, files, position, onFile) {
  const media = [...files || []].filter(file => /^image\/|^application\/pdf$|^text\/html$/.test(file.type));
  if (!onFile || !media.length) return false;
  Promise.all(media.map(onFile)).then(names => {
    const savedNames = names.filter(Boolean), at = Math.min(position, view.state.doc.length), line = view.state.doc.lineAt(at);
    if (!savedNames.length) return;
    const isFramed = savedNames.some(name => FRAMED_FILE.test(name));
    const embeds = (isFramed && at > line.from ? "\n" : "") + savedNames.map(name => `![[${name}]]`).join("\n") + (isFramed && at < line.to ? "\n" : "");
    view.dispatch({changes: {from: at, insert: embeds}, selection: EditorSelection.cursor(at + embeds.length)});
  });
  return true;
}

/** The extensions of a note's editor. `onChange(text)` follows every edit, `onLink({target, part}, byKey)` opens the note a
 * link leads to, `onAddress(address)` a web page or a file, `resolveImage(target)` gives the address of an image, a page or
 * a PDF the shown note embeds, `onFile(file)` saves a pasted one and gives its name, and `snippets` are extensions that
 * come before the editor's own keys. */
export function noteExtensions({label, onChange, onLink, onAddress, resolveImage = () => "", onFile = null, snippets = []}) {
  const isFollowing = event => event.metaKey || event.ctrlKey;
  const followAt = (view, position, byKey) => {
    const link = position === null ? null : noteLinkAt(view.state, position);
    if (link) onLink(link, byKey);
    return Boolean(link);
  };
  return [
    snippets,
    imageResolver.of(target => resolveImage(target)),
    focused, livePreview, theme, history(), EditorView.lineWrapping, placeholder("Write the note…"),
    EditorView.contentAttributes.of({"aria-label": label, "aria-description": "In a list, Tab indents the item: press Esc, then Tab to leave the note.", spellcheck: "true", autocorrect: "on", autocapitalize: "sentences"}),
    EditorView.focusChangeEffect.of((_, focusing) => setFocus.of(focusing)),
    // Obsidian's key for the link at the cursor.
    keymap.of([{key: "Alt-Enter", run: view => followAt(view, view.state.selection.main.head, true)},
      {key: "ArrowDown", run: enterBlock(true)}, {key: "ArrowUp", run: enterBlock(false)},
      {key: "Enter", run: continueList}, {key: "Mod-b", run: wrapWith("**")}, {key: "Mod-i", run: wrapWith("*")},
      {key: "Tab", run: moveListItems(true), shift: moveListItems(false)}, ...defaultKeymap, ...historyKeymap]),
    EditorView.updateListener.of(update => { if (update.docChanged) onChange(update.state.doc.toString()); }),
    // As in Obsidian, a click opens a link to a note and ⌘-click a web address, or a link whose line shows its
    // markdown; any other click puts the cursor there.
    EditorView.domEventHandlers({
      paste: (event, view) => {
        const {from, to} = view.state.selection.main;
        // Text copied from a word processor arrives with its picture too: the text wins.
        if (event.clipboardData?.getData("text/plain") || !embedFiles(view, event.clipboardData?.files, to, onFile)) return false;
        if (from !== to) view.dispatch({changes: {from, to}});
        return true;
      },
      drop: (event, view) => {
        const position = view.posAtCoords({x: event.clientX, y: event.clientY}) ?? view.state.doc.length;
        return embedFiles(view, event.dataTransfer?.files, position, onFile);
      },
      mousedown: (event, view) => {
        if (event.target.closest(".k-md-wikilink")) return true;
        if (!isFollowing(event)) return false;
        const link = event.target.closest("[data-href]");
        if (link) onAddress(link.dataset.href);
        return Boolean(link) || followAt(view, view.posAtCoords({x: event.clientX, y: event.clientY}), false);
      },
      click: event => {
        const link = event.target.closest(".k-md-wikilink");
        if (link) onLink({target: link.dataset.target, part: link.dataset.part}, false);
        return Boolean(link);
      },
    }),
  ];
}

/** Draw the math of an editor made with `noteExtensions` once KaTeX arrives. */
export const drawMath = view => loadKatex().then(() => view.dispatch({effects: katexLoaded.of(null)})).catch(() => {});

/** The change of an editor that turns `before`, its text from `offset` on, into `after`, without the characters the two share at
 * their start and at their end. */
function shortestChange(before, after, offset) {
  let n_of_equal_first = 0, n_of_equal_last = 0;
  const shortest = Math.min(before.length, after.length);
  while (n_of_equal_first < shortest && before[n_of_equal_first] === after[n_of_equal_first]) n_of_equal_first++;
  while (n_of_equal_last < shortest - n_of_equal_first && before.at(-1 - n_of_equal_last) === after.at(-1 - n_of_equal_last)) n_of_equal_last++;
  return {from: offset + n_of_equal_first, to: offset + before.length - n_of_equal_last, insert: after.slice(n_of_equal_first, after.length - n_of_equal_last)};
}

/** Brings a text from the knowledge base (KB) into an editor. Only the lines that differ change, so the cursor stays with its
 * words, and the user's undo skips it. */
export function putText(view, text) {
  // Each line with its line break, the last one without.
  const linesOf = wholeText => wholeText.split(/(?<=\n)/);
  const shownLines = linesOf(view.state.doc.toString()), lines = linesOf(text), offsets = [0];
  for (const line of shownLines) offsets.push(offsets.at(-1) + line.length);
  const changes = differences(shownLines, lines).map(({before, after}) =>
    shortestChange(shownLines.slice(...before).join(""), lines.slice(...after).join(""), offsets[before[0]]));
  if (changes.length) view.dispatch({annotations: Transaction.addToHistory.of(false), changes});
}

/** Open an editor in `parent`, with the options of `noteExtensions`. */
export function createNoteEditor({parent, ...options}) {
  const extensions = noteExtensions(options);
  const view = new EditorView({parent, state: EditorState.create({doc: "", extensions})});
  const states = new Map();
  let key = null;
  // Brings the line at `position` to the top of the note. CodeMirror's own scrolling would move the page as well, and
  // the lines above are measured only once drawn, so the place is read again until it holds.
  const scrollTo = (position, n_of_tries = 4) => view.requestMeasure({
    read: () => view.lineBlockAt(position).top,
    write: top => {
      if (!n_of_tries || Math.abs(view.scrollDOM.scrollTop - top) < 1) return;
      view.scrollDOM.scrollTop = top;
      scrollTo(position, n_of_tries - 1);
    },
  });
  drawMath(view);
  return {
    view,
    /** Show the note of `id`, keeping each note's own undo history and cursor: at the `place` it was left, at the `part`
     * a link names, or at the position `at`, its start when it has none. Returns whether the note has that part. */
    show(id, text, {part = "", place = null, at = 0} = {}) {
      if (key !== null) states.set(key, view.state);
      key = id;
      const saved = states.get(id);
      view.setState(saved && saved.doc.toString() === text ? saved : EditorState.create({doc: text, extensions}));
      view.scrollDOM.scrollTop = 0;
      const position = part ? partPosition(text, part) : !place && Math.min(at, text.length) || null;
      // The state was kept with the focus the editor had then.
      const effects = [setFocus.of(view.hasFocus)];
      if (place) effects.push(place);
      view.dispatch({effects, selection: position === null ? undefined : EditorSelection.cursor(position)});
      if (position !== null) scrollTo(position);
      return !part || position !== null;
    },
    /** Where the shown note is scrolled to, for a later `show`. */
    place: () => view.scrollSnapshot(),
    /** Replace the text of the shown note, as when the KB's copy arrives. */
    replace: text => putText(view, text),
    /** Find the shown note's images again, as after the note moves to another folder. */
    refresh() {
      view.dispatch({effects: refreshImages.of(null)});
    },
    /** Take the keyboard at the end of the note, or with `at` "cursor" where the note's cursor is. */
    focus(at = "end") {
      view.focus();
      if (at === "end") view.dispatch({selection: EditorSelection.cursor(view.state.doc.length)});
    },
  };
}
