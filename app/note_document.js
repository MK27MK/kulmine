// A note to read: its markdown drawn by the rules of the note editor (note_editor.js), without a cursor. Every line is on the
// page at once, so the browser finds its words, a comment tints them and a control stands beside them. Each line has its number
// in the source as `data-line`, and note_lines.js leads from a selection back to the markdown.
import {EditorView, drawMarkdown, loadKatex, theme} from "/note_editor.js";
import {create} from "/note_lines.js";

const documentTheme = EditorView.theme({
  "&": {display: "block !important"},
  ".cm-scroller": {display: "block !important", overflow: "visible"},
  ".cm-content": {display: "block", whiteSpace: "pre-wrap", overflowWrap: "anywhere", caretColor: "auto"},
  // A line without a character has no height, and the paragraphs around it would touch.
  ".k-md-blank:empty::before": {content: '"\\200b"'},
  // A tag alone on its lines, like the end of a `<div>` around a heading, takes the room of one blank line with the one under it.
  ".k-md-html.is-empty + .k-md-blank": {display: "none"},
  ".k-md-pre": {marginBlock: "4px"},
  ".k-md-link": {cursor: "pointer"},
  ".k-md-code-line": {display: "block", minHeight: "1.5em"},
  ".k-md-task, .k-md-task input": {cursor: "default"},
  ".k-md-properties": {display: "grid", gap: "4px", padding: "12px 0", borderBlock: "1px solid var(--k-line)", fontSize: "14px", lineHeight: "20px"},
  ".k-md-property": {display: "grid", gridTemplateColumns: "minmax(80px, 128px) minmax(0, 1fr)", gap: "16px"},
  ".k-md-property > :first-child": {color: "var(--k-muted)"},
});

// A detached EditorView: it adds the styles to the page once and names their classes. Of two themes the first in the list wins.
const styledEditor = new EditorView({extensions: [documentTheme, theme, EditorView.lineWrapping]});

/** Whether a note has formulas, which show as written until `loadKatex` resolves. */
export const hasMath = source => source.includes("$");
export {loadKatex};

/** The box that gives its lines the look of a note: `{box, content}`, with the lines to put in `content`. */
export function createNoteBox() {
  const noteBox = create("div", styledEditor.themeClasses);
  noteBox.innerHTML = '<div class="cm-scroller"><div class="cm-content"></div></div>';
  return {box: noteBox, content: noteBox.querySelector(".cm-content")};
}

/** The lines of a note in order, a table, a block of code and a block of HTML as one element each. `resolveImage(target)` gives the
 * address of an image the note embeds. */
export const noteLines = (source, {resolveImage = () => ""} = {}) => drawMarkdown(source, {resolveImage});
