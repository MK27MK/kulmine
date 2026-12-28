// A markdown text drawn as plain elements from the decorations of the note editor (`note_editor.js`): the whole of a note to read
// (`note_document.js`), and the markdown inside a block of HTML or a table cell of the editor itself.
import {create, keepPlace, placedText} from "/note_lines.js";

const PROPERTY = /^([\w-]+):\s*(.*)$/;

/** The lines of a text in order, a table, a block of code and a block of HTML as one element each. `readSpans(spans)` reads the
 * decorations from the first character to the last, as `RangeSet.spans` does. `view` stands for the editor, which measures its lines
 * when an image loads. For a part of a file, `placeOf(offset)` gives the place in the file of an offset of `doc`, and
 * `numberOf(place)` the number of the line there. */
export function drawLines({doc, readSpans, view, placeOf = offset => offset, numberOf = place => doc.lineAt(place).number}) {
  const lines = [], drawing = {doc, view, placeOf, numberOf};
  let line = null, openMarks = [];

  const startLine = offset => {
    line = create("div", "cm-line");
    line.dataset.line = numberOf(placeOf(offset));
    openMarks = [];
    lines.push(line);
  };
  /** The innermost element of the marks around the next piece of text, after the ones still open from the piece before it. The
   * innermost mark comes first in `activeMarks`, and `n_of_open` counts the outermost ones. */
  const markElement = (activeMarks, n_of_open) => {
    openMarks.length = Math.min(openMarks.length, n_of_open);
    for (const {spec} of activeMarks.slice(0, activeMarks.length - openMarks.length).reverse()) {
      const element = create(spec.tagName || "span", spec.class || "");
      for (const [name, text] of Object.entries(spec.attributes || {})) element.setAttribute(name, text);
      (openMarks.at(-1) || line).append(element);
      openMarks.push(element);
    }
    return openMarks.at(-1) || line;
  };

  startLine(0);
  readSpans({
    span(from, to, activeMarks, n_of_open) {
      let offset = from;
      for (const [index, piece] of doc.sliceString(from, to).split("\n").entries()) {
        if (index) startLine(offset);
        if (piece) markElement(activeMarks, index ? 0 : n_of_open).append(placedText(piece, placeOf(offset)));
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
        const block = spec.widget ? blockElement(spec.widget, drawing, from, to) : propertiesElement(drawing, from, to);
        block.dataset.line = numberOf(placeOf(from));
        block.dataset.last = numberOf(placeOf(to));
        lines.splice(-1, 1, block);
      } else if (spec.widget) {
        markElement(activeMarks, n_of_open).append(widgetElement(spec.widget, drawing, from, to));
        // The block of HTML of a list item or of a quote stands in the line of its bullet or of its mark.
        if (doc.sliceString(from, to).includes("\n")) line.dataset.last = numberOf(placeOf(to));
      }
    },
  });
  for (const drawnLine of lines) {
    const [, level] = /\bk-md-h(\d)\b/.exec(drawnLine.className) || [];
    if (!level) continue;
    drawnLine.setAttribute("role", "heading");
    drawnLine.setAttribute("aria-level", level);
  }
  return lines;
}

/** The element of a widget with its place. A widget of HTML gives each of its texts a place of its own. */
function widgetElement(widget, {view, placeOf, numberOf}, from, to) {
  if (widget.kind === "html") return widget.draw(view, {placeOf: offset => placeOf(from + offset), numberOf});
  const element = widget.toDOM(view);
  for (const checkbox of element.querySelectorAll("input")) checkbox.disabled = true;
  keepPlace(element, {from: placeOf(from), to: placeOf(to)});
  return element;
}

/** The element of a table, a block of code, a block of HTML, a formula or an image, with the number of its line on each row. */
function blockElement(widget, drawing, from, to) {
  const {doc, view, placeOf, numberOf} = drawing, firstNumber = doc.lineAt(from).number;
  if (widget.kind !== "code" && widget.kind !== "table") return widgetElement(widget, drawing, from, to);
  const block = widget.toDOM(view);
  if (widget.kind === "code") {
    block.querySelector("code").replaceChildren(...widget.data.code.split("\n").map((codeLine, index) => {
      const row = create("span", "k-md-code-line"), sourceLine = doc.line(Math.min(firstNumber + 1 + index, doc.lines));
      row.dataset.line = numberOf(placeOf(sourceLine.from));
      // The code starts after the indentation of the list item around it.
      row.append(placedText(codeLine, placeOf(sourceLine.to - codeLine.length)));
      return row;
    }));
    return block;
  }
  const [table] = block.getElementsByTagName("table");
  for (const [index, row] of [...table.rows].entries()) {
    // The delimiter row only aligns the columns.
    const sourceLine = doc.line(firstNumber + index + (index ? 1 : 0));
    row.dataset.line = numberOf(placeOf(sourceLine.from));
    keepPlace(row, {from: placeOf(sourceLine.from), to: placeOf(sourceLine.to)});
  }
  return block;
}

/** The properties at the start of a file, one row each. The agent reads them, so they belong to the text under review. */
function propertiesElement({doc, placeOf, numberOf}, from, to) {
  const properties = create("div", "k-md-properties");
  for (let number = doc.lineAt(from).number + 1; number < doc.lineAt(to).number; number++) {
    const {from: lineFrom, to: lineTo, text} = doc.line(number), [listMarker = ""] = /^\s*-\s+/.exec(text) || [];
    if (listMarker && properties.lastChild) {
      // An entry of a list belongs to the property over it.
      const listEntry = create("div", "");
      listEntry.dataset.line = numberOf(placeOf(lineFrom));
      listEntry.append(placedText(text.slice(listMarker.length), placeOf(lineTo - text.length + listMarker.length)));
      properties.lastChild.lastChild.append(listEntry);
      continue;
    }
    const [, name = "", words = text] = PROPERTY.exec(text) || [];
    const row = create("div", "k-md-property"), wordsElement = create("span", "");
    row.dataset.line = numberOf(placeOf(lineFrom));
    wordsElement.append(placedText(words, placeOf(lineTo - words.length)));
    row.append(Object.assign(create("span", ""), {textContent: name}), wordsElement);
    properties.append(row);
  }
  return properties;
}
