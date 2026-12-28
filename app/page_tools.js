// kulmine's tools on a page of the web app: comments for the agent, marks for later, and passages saved as notes of the
// user's KB. The web app adds them to every page it serves under /pages/, so a page has them with any version
// of the shared component, or none.
// The bar at the top of the page opens the marks and the comments. A selection shows a toolbar with the three tools, and so
// does a tap on a passage; the pointer over a passage shows them beside it, where they cover nothing of the page.
import {toolHTML} from "/actions.js";
import {addStyle, hideTip, showMark, takenAt, toast, uiElement} from "/shared.js";
import {allPassages, boxOfPassage, createOutline, firstWords, isSamePassage, overlapOf, passageAt, passageOfTerm, passageOfText, pin,
  placeBeside, wordsOf} from "/passages.js";
import {createStore} from "/page_store.js";
import {startComments} from "/comments.js";
import {startMarks} from "/later.js";
import {select, startSelectionToolbar} from "/selection_toolbar.js";
import "/updates.js";

addStyle(`
  /* A surface of its own keeps the bar readable on a page of any colour. */
  &.k-bar { position: absolute; display: flex; margin: 4px max(8px, env(safe-area-inset-right, 0px)) 0; border: 1px solid var(--k-line);
    border-radius: 9px; background: var(--k-surface); }

  /* Out of use the control keeps its place in the order of the Tab key, unseen in a corner of the window. Its buttons are
     smaller than the other tools, to fit in the margin of the page's text. */
  &.k-beside { position: fixed; left: 0; top: 0; display: flex; opacity: 0; pointer-events: none; }
  &.k-beside.k-on { position: absolute; opacity: 1; pointer-events: auto; }
  &.k-beside.k-column, &.k-beside.k-slim { flex-direction: column; }
  &.k-beside .k-tool { width: 28px; height: 28px; opacity: .6; }
  &.k-beside.k-slim .k-tool { width: 16px; height: 24px; border-radius: 4px; }
  &.k-beside .k-tool:focus-visible { opacity: 1; outline-color: currentColor; outline-offset: 0; }
  &.k-beside svg { width: 16px; height: 16px; }
  &.k-beside.k-slim svg { width: 14px; height: 14px; }
  @media (hover: hover) and (pointer: fine) { &.k-beside .k-tool:hover { opacity: 1; } }
  @media (pointer: coarse) { &.k-bar { margin-top: 1px; } }`, `
  /* The page moves aside for the panel, so that the commented passage stays in sight. */
  @media (min-width: 860px) { :root:has(> .k-ui-panel) { padding-right: 400px !important; } }
  @media print { html { padding-block: 0 !important; } }`);

// ---- The bar.
const bar = uiElement("div", "k-bar", {role: "toolbar", "aria-label": "kulmine", "data-tip-bar": ""});
bar.innerHTML = ["marks", "comments"].map(action => toolHTML(action, {attributes: {"aria-expanded": "false"}})).join("");
// It lies in the room the web app keeps above the page's body, and comes first on the way of the Tab key.
document.body.before(bar);
const [marksButton, commentsButton] = bar.children;
// A header or a button that the page keeps at the top of the window would cover the bar.
function placeBar() {
  const {right: rightPx, depth: topPx} = takenAt("top");
  Object.assign(bar.style, {right: `${rightPx}px`, top: `${topPx}px`});
}
placeBar();
for (const change of ["load", "resize"]) addEventListener(change, placeBar);
// A page that fills the window and never scrolls ends below it now: it scrolls to its last lines.
const root = document.documentElement;
if ([root, document.body].some(element => ["hidden", "clip"].includes(getComputedStyle(element).overflowY))) root.style.overflowY = "auto";

const store = createStore(decodeURIComponent(location.pathname.slice("/pages/".length)));
const comments = startComments({store, button: commentsButton});
const marks = startMarks({store, button: marksButton});
store.start();

// ---- The tools of a passage, the same in the toolbar and beside the passage.
const PASSAGE_BUTTONS = toolHTML("comment") + toolHTML("later") + toolHTML("note", {attributes: {"aria-haspopup": "dialog"}});

function showPassageIn(tools, passage) {
  showMark(tools.querySelector('[data-act="later"]'), marks.isMarked(passage));
  // A comment reaches the agent with the words of its passage, and a picture may have none.
  tools.querySelector('[data-act="comment"]').disabled = !wordsOf(passage);
}

function use(tool, passage, isByKey = false) {
  // A comment stands on a text: of a section on its heading, of a definition on its term.
  if (tool === "comment") {
    // The page moves aside for the panel, away from the control.
    hideControl();
    comments.write(passage.range ? passage : passageOfText(passage.anchor));
  }
  if (tool === "later") marks.toggle(passage).then(showMarks);
  if (tool === "note") openNote(passage, isByKey);
  showMarks();
}

// The notes of this visit, `{passage, note, isByKey, anchor}`: a passage pressed again shows the draft the user left.
const proposals = [];
// The functions of note_preview.js and page_markdown.js, once loaded.
let noteFunctions = null;
const loadNotes = () => Promise.all([import("/note_preview.js"), import("/page_markdown.js"), store.ready])
  .then(([preview, converter]) => { noteFunctions = {...preview, ...converter}; }).catch(() => {});

async function openNote(passage, isByKey) {
  // Decided before the wait: a second press during a slow first load opens the note too.
  const shown = proposals.find(({anchor}) => noteFunctions.isShownBeside(anchor));
  if (shown && isSamePassage(shown.passage, passage)) return noteFunctions.hideNote();
  await loadNotes();
  // Chrome never asks again for a script it failed to load.
  if (!noteFunctions) return toast("The note failed to open. Run `kulmine open` in a terminal, then reload the page.");
  const {passageNote, noteFrom, showNote} = noteFunctions;
  let proposal = proposals.find(({passage: proposed}) => isSamePassage(proposed, passage));
  if (!proposal) {
    proposal = {note: passageNote(noteFrom(passage, store.file))};
    proposal.anchor = anchorOf(proposal);
    proposals.push(proposal);
  }
  Object.assign(proposal, {passage, isByKey});
  showNote(proposal.note, proposal.anchor);
}

// The preview opens beside the whole passage. A passage taller than a third of the window leaves it too little room: there
// only the first lines stay in sight, or the last ones of a selected text.
const LINES_IN_SIGHT_PX = 72;

// The preview's anchor is an element of the page: this one stands in for a passage.
const anchorOf = proposal => ({
  getBoundingClientRect() {
    const {passage} = proposal;
    const {left, top, bottom} = boxOfPassage(passage);
    const isPassageTall = bottom - top > innerHeight / 3;
    const inWindow = y => Math.min(Math.max(y, 0), innerHeight);
    return {left, top: inWindow(isPassageTall && passage.range ? bottom - LINES_IN_SIGHT_PX : top),
      bottom: inWindow(isPassageTall && !passage.range ? top + LINES_IN_SIGHT_PX : bottom)};
  },
  contains: () => false,
  matches: () => false,
  setAttribute() {},
  // Esc returns the focus to the button, for a note opened from the keyboard.
  focus() {
    if (!proposal.isByKey) return;
    const {passage} = proposal;
    if (passage.range) {
      select(passage.range);
      selectionToolbar.show(passage);
    } else {
      showControl(passage);
      outline.show(passage);
    }
    (passage.range ? selectionToolbar.element : control).querySelector('[data-act="note"]').focus();
  },
});

let showMarkOfTerm = () => {};
function showMarks() {
  if (selectionToolbar.passage()) showPassageIn(selectionToolbar.element, selectionToolbar.passage());
  if (pointed) showPassageIn(control, pointed);
  hideCoveredClocks();
  showMarkOfTerm();
}
store.onChange(showMarks);

// A term waits for its definition: the clock is in the preview of its note.
if (document.querySelector("a.k-term")) {
  import("/note_preview.js").then(({offerMarks}) => {
    showMarkOfTerm = () => offerMarks({
      isMarked: link => marks.isMarked(passageOfTerm(link)),
      toggle: link => use("later", passageOfTerm(link)),
    });
    showMarkOfTerm();
  });
}

// ---- The toolbar of a selection or of a tapped passage.
const selectionToolbar = startSelectionToolbar({
  buttons: PASSAGE_BUTTONS,
  use,
  onShow(passage) {
    hideControl();
    showPassageIn(selectionToolbar.element, passage);
    if (!passage.range) outline.show(passage);
    loadNotes();
  },
  onHide: () => outline.hide(),
  // A click on a text marked for later selects it again, so that the toolbar can take the mark away.
  rangeUnder: marks.textUnder,
  // A second click on the mark takes it away; a comment and a note go on in a field.
  isKept: tool => tool === "later",
});

// On a phone the panel the bar opens covers the page: the toolbar of the page would lie over it.
bar.addEventListener("click", () => selectionToolbar.hide());

// ---- The control beside the passage under the pointer. The keyboard reaches it after the bar: ↑ and ↓ take it from
// passage to passage.
const SHOW_MS = 120;
const HIDE_MS = 800;
// Its buttons are smaller than a finger or a hand wants, because the page's text around them comes first.
const control = uiElement("div", "k-beside", {role: "toolbar", "data-ui-ignore": "type hit"});
control.innerHTML = PASSAGE_BUTTONS;
bar.after(control);
const outline = createOutline();
const pointer = {x: 0, y: 0};
let pointed = null;
let timer = 0;

const boxesOfClocks = () => marks.clocks().map(({element}) => element.getBoundingClientRect());

/** The place of the control whose middle button lies on a clock: the clock may have moved in the window since it was drawn. */
function placeOnClock({element, place}) {
  const {left, top} = element.getBoundingClientRect();
  return {...place, left: place.left + left - place.clockBox.left, top: place.top + top - place.clockBox.top};
}

/** Hides the clocks under the control, and shows the others. */
function hideCoveredClocks() {
  const controlBox = control.getBoundingClientRect();
  for (const {element} of marks.clocks()) {
    element.style.visibility = pointed && overlapOf(controlBox, element.getBoundingClientRect()) ? "hidden" : "";
  }
}

/** Puts the control beside the passage, on its clock when it is marked, and answers whether it has a place there. */
function showControl(passage) {
  clearTimeout(timer);
  const clock = marks.clocks().find(({passage: marked}) => isSamePassage(marked, passage));
  const place = clock ? placeOnClock(clock) : placeBeside(passage, boxesOfClocks());
  if (!place) {
    hideControl();
    return false;
  }
  pointed = passage;
  control.className = `k-ui k-beside k-on k-${place.shape}`;
  control.style.color = place.ink;
  control.setAttribute("aria-label", firstWords(wordsOf(passage)) || "Passage");
  // The control comes before the page's body, so it needs the next layer to lie over the passage and its clock.
  pin(control, {...place, layer: place.layer + 1});
  hideCoveredClocks();
  showPassageIn(control, passage);
  return true;
}

function hideControl() {
  clearTimeout(timer);
  pointed = null;
  control.className = "k-ui k-beside";
  control.removeAttribute("style");
  hideCoveredClocks();
  outline.hide();
}

function distanceToControl() {
  if (!pointed) return Infinity;
  const {left, top, right, bottom} = control.getBoundingClientRect();
  return Math.hypot(Math.max(left - pointer.x, 0, pointer.x - right), Math.max(top - pointer.y, 0, pointer.y - bottom));
}

// The control stays while the pointer is on its way to it, over other passages and over blank space.
function unlessApproached(change, delay) {
  clearTimeout(timer);
  const distance = distanceToControl();
  timer = setTimeout(() => distanceToControl() < distance - 1 ? unlessApproached(change, delay) : change(), delay);
}

document.addEventListener("pointermove", ({clientX, clientY}) => Object.assign(pointer, {x: clientX, y: clientY}), {passive: true});
document.addEventListener("pointerover", event => {
  if (event.pointerType !== "touch" && !event.buttons && !selectionToolbar.passage() &&!control.contains(document.activeElement)) pointAt(event.target);
});

/** Takes the control to the passage around `target`, the element under the pointer. */
function pointAt(target) {
  if (control.contains(target)) return clearTimeout(timer);
  const clock = marks.clocks().find(({element}) => element.contains(target));
  if (clock) return showControl(clock.passage);
  const passage = passageAt(target);
  if (!passage) unlessApproached(hideControl, HIDE_MS);
  else if (pointed && isSamePassage(passage, pointed)) clearTimeout(timer);
  else unlessApproached(() => showControl(passage), SHOW_MS);
}

/** Keeps the control beside its passage when the passage moves in the window, until another one lies under the pointer. */
function follow() {
  if (!pointed) return;
  const isInUse = control.contains(document.activeElement);
  if (showControl(pointed) && isInUse) outline.show(pointed);
  if (!isInUse) pointAt(document.elementFromPoint(pointer.x, pointer.y));
}
addEventListener("resize", follow);
// With the page itself the control scrolls along, without it in a part of the page that scrolls by itself.
document.addEventListener("scroll", event => { if (event.target !== document) follow(); }, {passive: true, capture: true});

let isTouch = false;
document.addEventListener("pointerdown", event => {
  isTouch = event.pointerType === "touch";
  if (!control.contains(event.target)) hideControl();
}, {capture: true});
// A tap has no pointer over the page, and a finger wants larger buttons than the margin holds: it shows the toolbar under the
// passage, and a second tap takes the toolbar away.
document.addEventListener("click", event => {
  const shownPassage = selectionToolbar.passage();
  if (event.defaultPrevented || shownPassage?.range || event.target.closest("a, .k-ui, .k-note")) return;
  const passage = passageAt(event.target);
  if (!isTouch) return passage && showControl(passage);
  if (!passage || shownPassage && isSamePassage(shownPassage, passage)) selectionToolbar.hide();
  else selectionToolbar.show(passage);
});
// After the Esc that closes a note the control has the focus again, so it stays.
document.addEventListener("keydown", event => { if (!event.defaultPrevented && !control.contains(event.target)) hideControl(); });

// The control takes the focus from the keyboard only, so that it follows the pointer after a click too.
control.addEventListener("mousedown", event => event.preventDefault());
control.addEventListener("click", event => {
  const tool = event.target.closest("button")?.dataset.act;
  if (!tool) return;
  use(tool, pointed, event.detail === 0);
  // The same button takes the mark away, or closes the note. A comment has hidden the control.
  if (pointed) showControl(pointed);
});
control.addEventListener("pointerenter", () => {
  outline.show(pointed);
  loadNotes();
});
control.addEventListener("pointerleave", () => { if (!control.matches(":focus-within")) outline.hide(); });
control.addEventListener("focusin", () => {
  if (!pointed) stepFrom(-1, 1);
});
control.addEventListener("focusout", event => { if (!control.contains(event.relatedTarget)) hideControl(); });
control.addEventListener("keydown", event => {
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    const passages = allPassages();
    stepFrom(passages.findIndex(passage => pointed && isSamePassage(passage, pointed)), event.key === "ArrowDown" ? 1 : -1);
  } else if (event.key === "Escape") commentsButton.focus();
  else return;
  event.preventDefault();
  event.stopPropagation();
});

// The closest part of the page around the element that the user can scroll by itself, null without any.
function scrollerAround(element) {
  for (let around = element.parentElement; around !== document.body; around = around.parentElement) {
    if (around.scrollHeight > around.clientHeight + 1 && ["auto", "scroll"].includes(getComputedStyle(around).overflowY)) return around;
  }
  return null;
}

// Scrolls to the passage when the control has a place beside it, and answers whether it has. Of a passage scrolled out of
// its list only the scroll tells: a list that moved for nothing goes back.
function bringIntoView(passage) {
  const {anchor} = passage;
  if (!placeBeside(passage)) {
    const scroller = scrollerAround(anchor);
    if (!scroller) return false;
    const {scrollTop} = scroller;
    const middleOf = element => { const {top, bottom} = element.getBoundingClientRect(); return (top + bottom) / 2; };
    scroller.scrollBy({top: middleOf(anchor) - middleOf(scroller), behavior: "instant"});
    if (!placeBeside(passage)) {
      scroller.scrollTo({top: scrollTop, behavior: "instant"});
      return false;
    }
  }
  const {top, bottom} = anchor.getBoundingClientRect();
  if (top < 0 || bottom > innerHeight) anchor.scrollIntoView({block: "center", behavior: "instant"});
  return true;
}

// Takes the control to the next passage with a place for it; the first one is the first in the window.
function stepFrom(index, step) {
  const passages = allPassages();
  const isAhead = passage => index >= 0 || passage.anchor.getBoundingClientRect().bottom > 0;
  for (let next = index + step; passages[next]; next += step) {
    const passage = passages[next];
    if (!isAhead(passage) || !passage.anchor.checkVisibility() || !bringIntoView(passage) || !showControl(passage)) continue;
    // The tooltip has said its words at the first passage.
    if (index >= 0) hideTip();
    return outline.show(passage);
  }
}
