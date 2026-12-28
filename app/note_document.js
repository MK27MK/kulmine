// A note to read: its markdown drawn by the rules of the note editor (note_editor.js), without a cursor. Every line is on the
// page at once, so the browser finds its words, a comment tints them and a control stands beside them. Each line has its number
// in the source as `data-line`, and note_lines.js leads from a selection back to the markdown.
import {EditorState, EditorView, RangeSet, focused, imageResolver, livePreview, loadKatex, theme} from "/note_editor.js";
import {create, keepPlace, placedText} from "/note_lines.js";

const PROPERTY = /^([\w-]+):\s*(.*)$/;

const documentTheme = EditorView.theme({
  "&": {display: "block !important"},
  ".cm-scroller": {display: "block !important", overflow: "visible"},
  ".cm-content": {display: "block", whiteSpace: "pre-wrap", overflowWrap: "anywhere", caretColor: "auto"},
  // A line without a character has no height, and the paragraphs around it would touch.
  ".k-md-blank:empty::before": {content: '"\\200b"'},
  ".k-md-pre": {marginBlock: "4px"},
  ".k-md-link": {cursor: "pointer"},
  ".k-md-code-line": {display: "block", minHeight: "1.5em"},
  ".k-md-task, .k-md-task input": {cursor: "default"},
  ".k-md-properties": {display: "grid", gap: "4px", padding: "12px 0", borderBlock: "1px solid var(--k-line)", fontSize: "14px", lineHeight: "20px"},
  ".k-md-property": {display: "grid", gridTemplateColumns: "minmax(80px, 128px) minmax(0, 1fr)", gap: "16px"},
  ".k-md-property > :first-child": {color: "var(--k-muted)"},
});

// An editor off the page: it adds the styles to the page once, names their classes, and answers the images that ask their view to
// measure the lines again. Of two themes the first in the list wins.
const styledEditor = new EditorView({extensions: [documentTheme, theme, EditorView.lineWrapping]});

/** Whether a note has formulas, which show as written until `loadKatex` resolves. */
export const hasMath = source => source.includes("$");
export {loadKatex};

/** The box that gives its lines the look of a note: `{box, content}`, with the lines to put in `content`. */
export function createNoteBox() {
  const box = create("div", styledEditor.themeClasses);
  box.innerHTML = '<div class="cm-scroller"><div class="cm-content"></div></div>';
  return {box, content: box.querySelector(".cm-content")};
}

/** The lines of a note in order, a table and a block of code as one element each. `resolveImage(target)` gives the address of
 * an image the note embeds. */
export function noteLines(source, {resolveImage = () => ""} = {}) {
  const state = EditorState.create({doc: source, extensions: [focused, imageResolver.of(resolveImage), livePreview]});
  const {doc} = state, lines = [];
  let line = null, openMarks = [];

  const startLine = offset => {
    line = create("div", "cm-line");
    line.dataset.line = doc.lineAt(offset).number;
    openMarks = [];
    lines.push(line);
  };
  /** The innermost element of the marks around the next piece of text, after the ones still open from the piece before it. */
  const markElement = (activeMarks, n_of_open) => {
    openMarks.length = Math.min(openMarks.length, n_of_open);
    for (const {spec} of activeMarks.slice(openMarks.length)) {
      const element = create(spec.tagName || "span", spec.class || "");
      for (const [name, text] of Object.entries(spec.attributes || {})) element.setAttribute(name, text);
      (openMarks.at(-1) || line).append(element);
      openMarks.push(element);
    }
    return openMarks.at(-1) || line;
  };

  startLine(0);
  RangeSet.spans([state.field(livePreview)], 0, doc.length, {
    span(from, to, activeMarks, n_of_open) {
      let offset = from;
      for (const [index, piece] of doc.sliceString(from, to).split("\n").entries()) {
        if (index) startLine(offset);
        if (piece) markElement(activeMarks, index ? 0 : n_of_open).append(placedText(piece, offset));
        offset += piece.length + 1;
      }
    },
    point(from, to, {spec}, activeMarks, n_of_open) {
      if (from === to && !spec.widget) {
        // The class and the attributes of a whole line.
        line.classList.add(...(spec.class || "").split(" ").filter(Boolean));
        for (const [name, text] of Object.entries(spec.attributes || {})) line.setAttribute(name, text);
      } else if (spec.block) {
        // A block takes the place of the line it starts on.
        const block = spec.widget ? blockElement(spec.widget, doc, from, to) : propertiesElement(doc, from, to);
        block.dataset.line = doc.lineAt(from).number;
        block.dataset.last = doc.lineAt(to).number;
        lines.splice(-1, 1, block);
      } else if (spec.widget) {
        const element = spec.widget.toDOM(styledEditor);
        for (const checkbox of element.querySelectorAll("input")) checkbox.disabled = true;
        keepPlace(element, {from, to});
        markElement(activeMarks, n_of_open).append(element);
      }
    },
  });
  for (const drawnLine of lines) nameHeading(drawnLine);
  return lines;
}

function nameHeading(line) {
  const [, level] = /\bk-md-h(\d)\b/.exec(line.className) || [];
  if (!level) return;
  line.setAttribute("role", "heading");
  line.setAttribute("aria-level", level);
}

/** The element of a table, a block of code, a formula or an image, with the number of its line on each row. */
function blockElement(widget, doc, from, to) {
  const block = widget.toDOM(styledEditor), firstNumber = doc.lineAt(from).number;
  const placeRow = (row, number) => {
    row.dataset.line = number;
    const {from: rowFrom, to: rowTo} = doc.line(number);
    keepPlace(row, {from: rowFrom, to: rowTo});
  };
  if (widget.kind === "code") {
    const code = block.querySelector("code");
    code.replaceChildren(...widget.data.code.split("\n").map((codeLine, index) => {
      const row = create("span", "k-md-code-line"), number = firstNumber + 1 + index, sourceLine = doc.line(Math.min(number, doc.lines));
      row.dataset.line = number;
      // The code starts after the indentation of the list item around it.
      row.append(placedText(codeLine, sourceLine.to - codeLine.length));
      return row;
    }));
  // The line under the names of the columns only aligns them.
  } else if (widget.kind === "table") [...block.querySelectorAll("tr")].forEach((row, index) => placeRow(row, firstNumber + index + (index ? 1 : 0)));
  else keepPlace(block, {from, to});
  return block;
}

/** The properties at the start of a file, one row each. The agent reads them, so they belong to the text under review. */
function propertiesElement(doc, from, to) {
  const properties = create("div", "k-md-properties");
  for (let number = doc.lineAt(from).number + 1; number < doc.lineAt(to).number; number++) {
    const {to: lineTo, text} = doc.line(number), [listMarker = ""] = /^\s*-\s+/.exec(text) || [];
    if (listMarker && properties.lastChild) {
      // An entry of a list belongs to the property over it.
      const listEntry = create("div", "");
      listEntry.dataset.line = number;
      listEntry.append(placedText(text.slice(listMarker.length), lineTo - text.length + listMarker.length));
      properties.lastChild.lastChild.append(listEntry);
      continue;
    }
    const [, name = "", words = text] = PROPERTY.exec(text) || [];
    const row = create("div", "k-md-property"), wordsElement = create("span", "");
    row.dataset.line = number;
    wordsElement.append(placedText(words, lineTo - words.length));
    row.append(Object.assign(create("span", ""), {textContent: name}), wordsElement);
    properties.append(row);
  }
  return properties;
}
