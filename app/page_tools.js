// kulmine's tools on a page of the web app: comments for the agent, marks for later, and passages saved as notes of the
// user's Obsidian vault. The web app adds them to every page it serves under /pages/, so a page has them with any version
// of the shared component, or none.
// The bar at the top of the page opens the comments and the marks. A selection shows a toolbar with the three tools, and
// the pointer over a passage shows the last two beside it, where they cover nothing of the page.
import {addStyle, attach, closeOnEscape, hideTip, icon, iconButton, post, showMark, takenAt, toast, uiElement} from "/shared.js";
import {allPassages, boxOfPassage, createOutline, isSamePassage, passageAt, passageOfTerm, pin, placeBeside, selectedPassage,
  wordsOf} from "/passages.js";
import {startComments} from "/comments.js";
import {startMarks} from "/later.js";

addStyle(`
  /* They stand before the body: could their text be selected, Select All would stop at it. */
  &.k-bar, &.k-beside { -webkit-user-select: none; user-select: none; }

  &.k-bar { position: absolute; display: flex; gap: 8px; padding: 8px max(16px, env(safe-area-inset-right, 0px)) 0; }
  &.k-bar button { height: 40px; display: flex; align-items: center; gap: 8px; padding: 0 12px; border: 1px solid var(--k-line);
    border-radius: 999px; background: var(--k-surface); font-weight: 600; cursor: pointer; }
  &.k-bar button:active { transform: scale(.96); }
  /* The line, taller than the badge, puts the digits on the baseline of the label. */
  .k-count { min-width: 20px; height: 20px; padding: 0 4px; border-radius: 999px; background: var(--k-ink); color: var(--k-bg);
    font-size: 12px; line-height: 21.5px; text-align: center; font-variant-numeric: tabular-nums; }
  .k-count:empty { display: none; }

  &.k-toolbar { position: absolute; z-index: 10070; display: flex; padding: 4px; border-radius: 12px; background: var(--k-ink);
    color: var(--k-bg); box-shadow: 0 8px 28px rgb(0 0 0 / .22); }
  &.k-toolbar :focus-visible { outline-color: var(--k-bg); outline-offset: -4px; }

  /* Out of use the control keeps its place in the order of the Tab key, unseen in a corner of the window. */
  &.k-beside { position: fixed; left: 0; top: 0; display: flex; opacity: 0; pointer-events: none; }
  &.k-beside.k-on { position: absolute; opacity: 1; pointer-events: auto; }
  &.k-beside.k-column, &.k-beside.k-slim { flex-direction: column; }
  &.k-beside .k-ui-icon { width: 28px; height: 28px; opacity: .6; }
  &.k-beside.k-slim .k-ui-icon { width: 16px; height: 24px; border-radius: 4px; }
  &.k-beside .k-ui-icon:focus-visible { opacity: 1; outline-color: currentColor; outline-offset: 0; }
  &.k-beside svg { width: 16px; height: 16px; }
  &.k-beside.k-slim svg { width: 14px; height: 14px; }
  @media (hover: hover) and (pointer: fine) {
    &.k-bar button:hover { background: color-mix(in srgb, var(--k-ink) 6%, var(--k-surface)); transition: background-color 120ms; }
    &.k-beside .k-ui-icon:hover { opacity: 1; }
  }
  @media (pointer: coarse) { &.k-bar { padding-top: 4px; } &.k-bar button { height: 44px; } }
  @media (max-width: 359px) { &.k-bar button span:not(.k-count) { display: none; } }`, `
  @media print { html { padding-block: 0 !important; } }`);

// ---- The bar.
const bar = uiElement("div", "k-bar");
bar.innerHTML = [["comment", "Comments"], ["later", "For later"]].map(([name, label]) =>
  `<button type="button" aria-expanded="false">${icon(name)}<span>${label}</span><span class="k-count"></span></button>`).join("");
// It lies in the room the web app keeps above the page's body, and comes first on the way of the Tab key.
document.body.before(bar);
const [commentsButton, laterButton] = bar.children;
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

// ---- The page's store: the collections of page_data.py, read again every few seconds while the page shows, so the
// agent's answers appear without a reload.
const POLL_MS = 4000;
const page = decodeURIComponent(location.pathname.slice("/pages/".length));
const listeners = [];
let lastJson = "";
let lastSave = Promise.resolve();
let n_of_saves = 0;
let n_of_saves_under_way = 0;
let tellReady;

const store = {
  path: page,
  // The address of the page's file on this computer.
  file: "",
  collections: {},
  ready: new Promise(resolve => { tellReady = resolve; }),
  onChange: listener => listeners.push(listener),
  /** Applies one operation to a document of the page, after the writes before it. */
  save(collection, operation, id, doc) {
    n_of_saves += 1;
    n_of_saves_under_way += 1;
    const saved = lastSave.then(() => post("/api/page-data", {page, collection, operation, id, doc}))
      .finally(() => { n_of_saves_under_way -= 1; }).then(answer => receive(answer.collections));
    lastSave = saved.catch(() => {});
    return saved;
  },
};

function receive(collections) {
  const json = JSON.stringify(collections);
  if (json === lastJson) return;
  lastJson = json;
  store.collections = collections;
  listeners.forEach(listener => listener(collections));
}

async function poll() {
  if (n_of_saves_under_way) return;
  const n_of_saves_before = n_of_saves;
  const response = await fetch(`/api/page-data?page=${encodeURIComponent(page)}`, {cache: "no-store"}).catch(() => null);
  if (!response?.ok) return;
  const {collections, file} = await response.json();
  store.file = file;
  // A write that went out meanwhile makes this answer an old one.
  if (n_of_saves === n_of_saves_before) receive(collections);
  tellReady();
}

const comments = startComments({store, button: commentsButton});
const marks = startMarks({store, button: laterButton});
poll();
setInterval(() => { if (document.visibilityState === "visible") poll(); }, POLL_MS);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") poll(); });

// ---- The tools of a passage, the same in the toolbar and beside the passage.
const PASSAGE_BUTTONS = iconButton("later", "Mark for later") + iconButton("note", "Save as note", {popup: "dialog"});

const showMarkIn = (tools, passage) => showMark(tools.querySelector('[data-act="later"]'), marks.isMarked(passage));

function use(tool, passage, isByKey = false) {
  if (tool === "comment") comments.write(passage);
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
  if (!noteFunctions) return toast("The note cannot open: reload the page once kulmine's web app runs again");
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
      showToolbar(passage);
    } else {
      showControl(passage);
      outline.show(passage);
    }
    (passage.range ? toolbar : control).querySelector('[data-act="note"]').focus();
  },
});

let showMarkOfTerm = () => {};
function showMarks() {
  if (selected) showMarkIn(toolbar, selected);
  if (pointed) showMarkIn(control, pointed);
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

// ---- The toolbar of a selection, below its last line.
const toolbar = uiElement("div", "k-toolbar", {role: "toolbar", "aria-label": "Selected text"});
toolbar.innerHTML = iconButton("comment", "Comment") + PASSAGE_BUTTONS;
let selected = null;
let forgetEscape = null;
const select = range => getSelection().setBaseAndExtent(range.startContainer, range.startOffset, range.endContainer, range.endOffset);

function showToolbar(passage) {
  if (!passage) return hideToolbar();
  hideControl();
  selected = passage;
  showMarkIn(toolbar, passage);
  loadNotes();
  if (!toolbar.isConnected) {
    attach(toolbar);
    forgetEscape = closeOnEscape(hideToolbar);
  }
  const {top, bottom} = passage.range.getBoundingClientRect();
  const {right} = [...passage.range.getClientRects()].at(-1);
  const {offsetWidth: width, offsetHeight: height} = toolbar;
  const below = bottom + 8;
  const above = top - height - 8;
  pin(toolbar, {
    left: Math.max(8, Math.min(right - width / 2, document.documentElement.clientWidth - width - 8)),
    top: below + height < innerHeight ? below : above > 0 ? above : innerHeight - height - 8,
  });
}

function hideToolbar() {
  if (!selected) return;
  selected = null;
  toolbar.remove();
  forgetEscape();
}

toolbar.addEventListener("mousedown", event => event.preventDefault());
// Safari drops the selection when the focus moves.
toolbar.addEventListener("focusin", () => select(selected.range));
toolbar.addEventListener("click", event => {
  const tool = event.target.closest("button")?.dataset.act;
  if (!tool) return;
  const passage = selected;
  // A second click on the mark takes it away; a comment and a note go on in a field. Safari sends the keys to the field only
  // when the selection is cleared before the focus moves there.
  if (tool !== "later") {
    getSelection().removeAllRanges();
    hideToolbar();
  }
  use(tool, passage, event.detail === 0);
});
document.addEventListener("mouseup", event => {
  if (event.target.closest?.(".k-ui, .k-note")) return;
  setTimeout(() => {
    // A click on a text marked for later selects it again, so that the toolbar can take the mark away.
    const text = getSelection().isCollapsed && !event.target.closest?.("a") && marks.textAt(event.clientX, event.clientY);
    if (text) select(text);
    showToolbar(selectedPassage());
  });
});
document.addEventListener("touchend", () => setTimeout(() => showToolbar(selectedPassage()), 300));
document.addEventListener("keyup", event => { if (event.shiftKey || event.key.startsWith("Arrow")) showToolbar(selectedPassage()); });
document.addEventListener("selectionchange", () => { if (selected && getSelection().isCollapsed) hideToolbar(); });
document.addEventListener("keydown", event => {
  if (event.key !== "Tab" || event.shiftKey || !selected || toolbar.contains(document.activeElement)) return;
  event.preventDefault();
  toolbar.querySelector("button").focus();
});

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

/** Puts the control beside the passage, on its clock when it is marked, and answers whether it has a place there. */
function showControl(passage) {
  clearTimeout(timer);
  const clock = marks.clocks().find(({passage: marked}) => isSamePassage(marked, passage));
  const place = clock ? {...clock.place, left: clock.element.getBoundingClientRect().left, top: clock.element.getBoundingClientRect().top}
    : placeBeside(passage, boxesOfClocks());
  if (!place) {
    hideControl();
    return false;
  }
  pointed = passage;
  control.className = `k-ui k-beside k-on k-${place.shape}`;
  control.style.color = place.ink;
  control.setAttribute("aria-label", wordsOf(passage).slice(0, 80) || "Passage");
  // The control comes before the page's body, so it needs the next layer to lie over the passage and its clock.
  pin(control, {...place, layer: place.layer + 1});
  showMarkIn(control, passage);
  return true;
}

function hideControl() {
  clearTimeout(timer);
  pointed = null;
  control.className = "k-ui k-beside";
  control.removeAttribute("style");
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
  if (event.pointerType !== "touch" && !event.buttons && !selected && !control.contains(document.activeElement)) pointAt(event.target);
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

document.addEventListener("pointerdown", event => { if (!control.contains(event.target)) hideControl(); });
// A tap has no pointer over the page: it shows the control of the passage it lands on.
document.addEventListener("click", event => {
  if (selected || event.target.closest("a, .k-ui, .k-note")) return;
  const passage = passageAt(event.target);
  if (passage) showControl(passage);
});
// After the Esc that closes a note the control has the focus again, so it stays.
document.addEventListener("keydown", event => { if (!event.defaultPrevented && !control.contains(event.target)) hideControl(); });

// The control takes the focus from the keyboard only, so that it follows the pointer after a click too.
control.addEventListener("mousedown", event => event.preventDefault());
control.addEventListener("click", event => {
  const tool = event.target.closest("button")?.dataset.act;
  if (!tool) return;
  use(tool, pointed, event.detail === 0);
  // The same button takes the mark away, or closes the note.
  showControl(pointed);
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
  } else if (event.key === "Escape") laterButton.focus();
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
