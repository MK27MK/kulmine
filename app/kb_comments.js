// The comments on the notes of the knowledge base (KB) screen, with the panel and the toolbar of the other screens (`comments.js`,
// `selection_toolbar.js`). A comment stands on some words of one version of a note, My KB's or AI KB's, in the note open alone or in
// the comparison of the two. The web app keeps the comments out of the KB (`kb_comments.py`).
import {toolHTML} from "/actions.js";
import {startComments} from "/comments.js";
import {NAME, otherSide} from "/kb_tree.js";
import {drawnRanges, sourceRange} from "/note_lines.js";
import {closestPlace, placeOf, placesOf, wordsAt} from "/note_passages.js";
import {createStore} from "/page_store.js";
import {isPointIn} from "/passages.js";
import {startSelectionToolbar} from "/selection_toolbar.js";
import {addStyle, closePanel, openAddress, read, toast} from "/shared.js";

/** The Google Docs key for a comment, since in an editor a letter alone is text. */
const COMMENT_KEY = "⌥⌘M";
/** From this width on the note moves aside for the panel, 400 px wide (`workspace.css`). */
const ROOM_FOR_PANEL = matchMedia("(min-width: 860px)"), PANEL_PX = 400;
/** A click in an editor waits this long before it opens a thread: a second click, or a key, edits the text. */
const EDIT_WAIT_MS = 300;

addStyle("", `
  .k-commented { background-color: var(--k-comment); }
  .k-commented-block { box-shadow: inset 0 0 0 100vmax var(--k-comment); }`);

const nameOfNote = ({side, path, is_gone: isGone, is_private: isPrivate}) =>
  `${path.replace(/\.md$/i, "")}${isGone ? ", no longer" : ""} in ${NAME[side]}${isPrivate ? ", private" : ""}`;

/** The store of the comments, each with the name of its note as its `place`. */
function createNoteStore() {
  const store = createStore("", "/api/kb/comments");
  const named = ({comments = {}, ...collections}) =>
    ({...collections, comments: Object.fromEntries(Object.entries(comments).map(([id, comment]) => [id, {...comment, place: nameOfNote(comment)}]))});
  return {...store, onChange: listener => store.onChange(collections => listener(named(collections)))};
}

// ---- The comparison in one column. `pane.drawnParts` lists its lines, each `{element, shiftBySide, passage}`: `shiftBySide` holds the
// sides with that line, and the characters between its place in the text it was drawn from and its place on that side.
/** The words the user has selected there, `{side, quote, nth}`, null for none. The words of one version alone give its side, and the ones
 * of both belong to My KB. */
function selectedWords(pane, range) {
  const touchedParts = pane.drawnParts.filter(({element}) => range.intersectsNode(element)), placesBySide = {mine: [], ai: []};
  for (const {element, shiftBySide} of touchedParts) {
    const place = sourceRange(range, element, {isAbsentIncluded: !("ai" in shiftBySide)});
    if (place) for (const [side, shift] of Object.entries(shiftBySide)) placesBySide[side].push({from: place.from + shift, to: place.to + shift});
  }
  const isOnlyIn = side => touchedParts.some(({shiftBySide}) => side in shiftBySide && !(otherSide(side) in shiftBySide));
  const side = placesBySide.ai.length && isOnlyIn("ai") ? "ai" : "mine", places = placesBySide[side];
  if (!places.length) return null;
  // A selection over some removed words and the ones beside them, which stand in the line of AI KB, is a passage of My KB as written.
  const removedPlaces = isOnlyIn("mine") ? placesBySide.mine : [];
  const wholePlace = removedPlaces.length && placesOf(pane.note.mine.body, range.toString()).find(({from, to}) => removedPlaces.some(removed => from < removed.to && removed.from < to));
  if (wholePlace) return {side: "mine", ...wordsAt(pane.note.mine.body, wholePlace.from, wholePlace.to)};
  const words = wordsAt(pane.note[side].body, Math.min(...places.map(({from}) => from)), Math.max(...places.map(({to}) => to)));
  return words && {side, ...words};
}

/** The drawn text of a passage there, as ranges. */
function rangesOfPassage(pane, side, place) {
  return pane.drawnParts.filter(({shiftBySide}) => side in shiftBySide).flatMap(({element, shiftBySide}) =>
    drawnRanges(element, {from: place.from - shiftBySide[side], to: place.to - shiftBySide[side]}, {isAbsentIncluded: !("ai" in shiftBySide)}));
}

/** The changed lines around a passage, for words of My KB that AI KB replaced. */
function changedLinesAt(pane, side, place) {
  const number = pane.note[side].body.slice(0, place.from).split("\n").length - 1;
  return pane.drawnParts.find(({passage}) => passage && passage[side][0] <= number && number < passage[side][1])?.element;
}

/** Starts the comments of the screen. `panes()` are the open files, `activePane()` the one of the active tile, `model()` the files of
 * the KB, `select(selected, {view})` opens one, and `differs(entry)` tells whether its versions differ in one of the kinds the user
 * ticked. */
export function startNoteComments({panes, activePane, button, model, select, differs}) {
  const store = createNoteStore();
  // The comments of every note and the comment being written, still without an id.
  let shownComments = [];
  // The passages tinted in the comparison in one column, each with its pane and its ranges.
  let tintedPassages = [];

  // ---- The note of a comment.
  const isOn = ({side, path, note}, {key, [side]: pathThere}) => Boolean(pathThere) && (pathThere === path || Boolean(note) && note === key);
  const isShown = (pane, comment, side) => comment.side === side || pane.view !== "compare" && !pane.entry.kinds;
  const editorOf = (pane, side) => pane.shownEditors.find(shown => shown.side === side)?.editor;
  const commentsOn = (pane, side) => pane.note ? shownComments.filter(comment => isOn(comment, pane.entry) && isShown(pane, comment, side)) : [];

  function tint() {
    for (const pane of panes()) for (const {side, editor} of pane.shownEditors) editor.dispatch({effects: pane.showComments.of(commentsOn(pane, side))});
    tintedPassages = panes().filter(({drawnParts}) => drawnParts.length).flatMap(pane => ["mine", "ai"].flatMap(side => commentsOn(pane, side)).flatMap(comment => {
      const place = placeOf(pane.note[comment.side].body, comment);
      return place ? [{pane, comment, ranges: rangesOfPassage(pane, comment.side, place)}] : [];
    }));
    if (window.Highlight) CSS.highlights.set("k-comment", new Highlight(...tintedPassages.flatMap(({ranges}) => ranges)));
  }

  /** Brings the passage of a comment on the note of `pane` into view. Returns whether the note still has it. */
  async function reveal(pane, comment) {
    const shown = pane.shownEditors.find(({side}) => isShown(pane, comment, side)), source = shown?.editor.state.doc.toString() ?? pane.note[comment.side].body;
    const place = placeOf(source, comment) ?? closestPlace(source, comment.quote);
    if (!place) return false;
    if (shown) {
      await pane.scrollTo(shown.editor, place.from);
      return true;
    }
    const range = rangesOfPassage(pane, comment.side, place)[0], element = range?.startContainer.parentElement ?? changedLinesAt(pane, comment.side, place);
    if (!element) return false;
    for (let details = element.closest("details"); details; details = details.parentElement.closest("details")) details.open = true;
    element.scrollIntoView({block: "center", behavior: "instant"});
    return true;
  }

  const passages = {
    describe: ({pane, side, quote, nth}) => ({kind: "selection", side, path: pane.note[side].path, note: /^(path|ai):/.test(pane.entry.key) ? "" : pane.entry.key, quote, nth}),
    tint(comments) {
      shownComments = comments;
      tint();
    },
    async show(comment) {
      const entry = comment.is_gone ? null : model().files.find(file => isOn(comment, file));
      if (!entry) return tellMissing(`This note is no longer in ${NAME[comment.side]}`);
      if (!ROOM_FOR_PANEL.matches) closePanel();
      const openPane = panes().find(({note, entry: openEntry, view}) => note && openEntry.key === entry.key && (view === "compare" || isShown({view, entry: openEntry}, comment, view)));
      if (!openPane) await select({key: entry.key}, {view: differs(entry) ? null : comment.side});
      const pane = openPane ?? activePane();
      if (!pane.note || !await reveal(pane, comment)) return tellMissing("This passage is no longer in the note");
      return pane.element.getBoundingClientRect();
    },
  };

  function tellMissing(message) {
    toast(message);
    return null;
  }

  // ---- The panel.
  /** Follows a link of an answer: to a note of the version the comment is on, else of the other one. */
  async function openLink(link) {
    const {href, target, part = ""} = link.dataset;
    if (target === undefined) return openAddress(href).catch(error => toast(error.message));
    const {side, path} = shownComments.find(({id}) => id === link.closest("[data-comment]").dataset.comment);
    for (const linkedSide of [side, otherSide(side)]) {
      const reached = await read(`/api/kb/reached?${new URLSearchParams({side: linkedSide, note: path, target})}`).catch(() => null);
      if (!reached?.key) continue;
      if (!ROOM_FOR_PANEL.matches) closePanel();
      return select({key: reached.key}, {view: differs(model().entryByKey.get(reached.key)) ? null : linkedSide, part});
    }
    toast(`${target} is in neither KB`);
  }

  // In a narrow window the open note covers the title row: its menu has the comments there (`kb_screen.js`).
  const findButton = () => [button, ...activePane().element.querySelectorAll("[data-menu]")].find(control => control.checkVisibility()) ?? activePane().element;
  const comments = startComments({store, button, passages, findButton, openLink});

  // ---- The toolbar of a selected text.
  function selectedInEditor(pane, {side, editor}) {
    const {from, to} = editor.state.selection.main, words = wordsAt(editor.state.doc.toString(), from, to);
    return words && {kind: "selection", pane, anchor: editor.contentDOM, elements: [editor.contentDOM], side, ...words,
      isLost: () => editor.state.selection.main.empty,
      // The editor draws its lines anew when it loses the focus, so the range is read each time.
      get range() {
        const range = document.createRange(), [start, end] = [editor.domAtPos(from), editor.domAtPos(to)];
        range.setStart(start.node, start.offset);
        range.setEnd(end.node, end.offset);
        return range;
      }};
  }

  function findSelected() {
    const selection = getSelection(), {anchorNode, isCollapsed} = selection, pane = panes().find(({element}) => element.contains(anchorNode));
    // The agent never reads a private note, so it would never see the comment.
    if (!anchorNode || isCollapsed || !pane?.note || pane.entry.private) return null;
    const shown = pane.shownEditors.find(({editor}) => editor.contentDOM.contains(anchorNode));
    if (shown) return selectedInEditor(pane, shown);
    // `selectedPassage` of passages.js skips the removed words, which here are text of My KB.
    const range = selection.getRangeAt(0), words = selectedWords(pane, range);
    const anchor = range.startContainer.nodeType === Node.TEXT_NODE ? range.startContainer.parentElement : range.startContainer;
    return words && {kind: "selection", pane, anchor, elements: [anchor], range, ...words};
  }

  const toolbar = startSelectionToolbar({
    buttons: toolHTML("comment", {key: COMMENT_KEY}), findSelected,
    use: (_, passage) => comments.write(passage, () => editorOf(passage.pane, passage.side) ?? passage.pane.element),
  });

  addEventListener("keydown", event => {
    if (event.code !== "KeyM" || !event.altKey || event.shiftKey || !(event.metaKey || event.ctrlKey)) return;
    // The toolbar follows the pointer and the arrow keys: Select all leaves it closed.
    if (!toolbar.passage()) toolbar.show(findSelected());
    if (!toolbar.passage()) return;
    event.preventDefault();
    event.stopPropagation();
    toolbar.element.querySelector('[data-act="comment"]').click();
  }, true);

  // ---- A click on a tinted passage opens its thread. In an editor it also puts the cursor there, so the focus stays in the text, and the
  // panel stays closed where it would cover the note or change its layout.
  let openingTimer = 0;
  const forgetOpening = () => clearTimeout(openingTimer);
  function watch(pane) {
    pane.element.addEventListener("keydown", forgetOpening, true);
    pane.element.addEventListener("click", event => {
      forgetOpening();
      if (event.detail > 1 || !getSelection().isCollapsed || event.target.closest("a, button, input, textarea, summary, [data-href], .k-md-wikilink")) return;
      const shown = pane.shownEditors.find(({editor}) => editor.contentDOM.contains(event.target));
      if (!shown) {
        const tinted = tintedPassages.find(({pane: tintedPane, comment, ranges}) => tintedPane === pane && comment.id && ranges.some(range => isPointIn(range, event)));
        if (tinted) comments.openThread(tinted.comment);
        return;
      }
      const {side, editor} = shown, comment = pane.commentAt(editor, editor.posAtCoords({x: event.clientX, y: event.clientY}, false));
      const hasRoom = ROOM_FOR_PANEL.matches && pane.keepsLayoutAt(pane.element.clientWidth - PANEL_PX);
      if (!comment?.id || !comments.isOpen() && !hasRoom) return;
      openingTimer = setTimeout(() => {
        if (getSelection().isCollapsed) comments.openThread(comment, {isFocused: false, findTyped: () => editorOf(pane, side) ?? pane.element});
      }, EDIT_WAIT_MS);
    });
  }

  let isStarted = false;
  return {
    /** Opens a thread at a click on its passage in `pane`. */
    watch,
    /** Reads the comments, now and while the screen shows. The screen starts again when the user connects another KB. */
    start() {
      if (!isStarted) store.start();
      isStarted = true;
    },
    /** Tints the passages again after the pane drew itself anew. The passage of a comment the user is writing stays in view: the panel
     * may have changed the layout around it. */
    refresh() {
      tint();
      const draft = shownComments.find(({id}) => !id), pane = draft && panes().find(({note, entry}) => note && isOn(draft, entry));
      if (pane && comments.isOpen()) reveal(pane, draft);
    },
  };
}
