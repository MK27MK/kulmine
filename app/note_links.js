// The links of a note: where each one leads, and the presses that open it. note_editor.js draws them.

// The note a markdown link leads to, `[text](Folder/Note.md#Heading)`; null for an address of the web.
function noteLinkOf(address) {
  if (/^([a-z][a-z\d+.-]*:|\/\/)/i.test(address)) return null;
  const [note, ...headings] = address.replace(/%[\da-f]{2}/gi, code => {
    try { return decodeURIComponent(code); } catch { return code; }
  }).split("#");
  return {target: note.replace(/\.md$/i, ""), part: headings.join("#"), address};
}

/** The attributes that let a press open a link to a note, and name the note when the text says something else. A markdown link keeps
 * its address too: in a project's file it is a path from the file's folder. */
export const linkAttributes = ({target, part, address}) =>
  ({"data-target": target, "data-part": part, ...(address && {"data-href": address}), title: `Open ${[target, part.replaceAll("#", " > ")].filter(Boolean).join(" > ")}`});

/** The class and the attributes of a link, from its address as the markdown or the HTML writes it. */
export function describeLink(written) {
  const address = written.replace(/^<|>$/g, ""), note = noteLinkOf(address);
  return note ? {className: "k-md-link k-md-wikilink", attributes: linkAttributes(note)}
    : {className: "k-md-link", attributes: {"data-href": address, title: `Open ${address}`}};
}

/** The address of a text that is a link by itself: markdown reads `www.example.com` and `ada@example.com` as links too. */
export const addressOfText = text => /^[a-z][a-z\d+.-]*:/i.test(text) ? text : text.includes("@") ? `mailto:${text}` : `https://${text}`;

/** The selector of a drawn link. */
export const LINK = "[data-href], .k-md-wikilink";
// How far the mouse moves, in pixels, before a press on a link selects text: CodeMirror's own distance for a drag.
const DRAG_DISTANCE = 10;

/** The mouse handlers of an editor that open a link. A click opens a drawn link, and leaves the cursor and the lines as they are. A
 * link whose line shows its markdown is text to edit: ⌘-click opens it. `linkAt(view, position)` gives the link whose markdown holds
 * a position, as the `dataset` of a drawn one, and `open(link)` opens it. */
export function linkHandlers({linkAt, open}) {
  let selectingEvent = null;
  // A press that moves selects text, as on any other text: the editor gets it once it has moved.
  const selectOnDrag = pressEvent => {
    const {target, clientX, clientY} = pressEvent, page = target.ownerDocument, listening = new AbortController(), {signal} = listening;
    page.addEventListener("mouseup", () => listening.abort(), {signal});
    page.addEventListener("mousemove", ({buttons, clientX: x, clientY: y}) => {
      if (buttons && Math.hypot(x - clientX, y - clientY) < DRAG_DISTANCE) return;
      listening.abort();
      if (!buttons) return;
      selectingEvent = new MouseEvent("mousedown", pressEvent);
      target.dispatchEvent(selectingEvent);
    }, {signal});
  };
  // ⇧-click extends the selection.
  const drawnLinkOf = ({target, shiftKey}) => shiftKey ? null : target.closest(LINK);
  const writtenLinkOf = ({metaKey, ctrlKey, clientX, clientY}, view) => {
    const position = metaKey || ctrlKey ? view.posAtCoords({x: clientX, y: clientY}) : null;
    return position === null ? null : linkAt(view, position);
  };
  return {
    mousedown(event, view) {
      if (event === selectingEvent) return false;
      const isOnDrawnLink = Boolean(drawnLinkOf(event));
      if (isOnDrawnLink && event.button === 0) selectOnDrag(event);
      return isOnDrawnLink || Boolean(writtenLinkOf(event, view));
    },
    click(event, view) {
      const link = drawnLinkOf(event)?.dataset ?? writtenLinkOf(event, view);
      // Ignore the second click of a double click.
      if (link && event.detail < 2) open(link);
      return Boolean(link);
    },
  };
}
