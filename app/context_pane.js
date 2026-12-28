// The pane of an open file under review, a markdown file (`context_file.js`) or the glossary (`context_glossary.js`): one column of
// parts, each approved from the ring beside its heading. Both draw the notes, keep the place and the focus through a redraw, go
// from one part to the next and answer the keys with this class.
import {escapeHtml, toolHTML} from "/actions.js";
import {GLOSSARY, approveAllHTML, isWaitingPart, nextFileHTML} from "/context_part.js";
import {APPROVED, ReviewTree, isToReview} from "/context_tree.js";
import {create, plainLines} from "/note_lines.js";
import {hideTip, toast} from "/shared.js";
import {BACK, LOADING, failureHTML, folderOf, followHeadHeight, nameOf} from "/tree.js";

export const $ = (selector, element = document) => element.querySelector(selector);
export const $$ = (selector, element = document) => [...element.querySelectorAll(selector)];

/** The drawing on a computer without a network, where the parser of the notes fails to load: the markdown as written. */
const PLAIN_DOCUMENT = {
  noteLines: plainLines,
  hasMath: () => false,
  createNoteBox() {
    const box = create("div", "is-plain");
    return {box, content: box};
  },
};
const documentReady = import("/note_document.js").catch(() => PLAIN_DOCUMENT);
const LINK = "[data-href], .k-md-wikilink";
const ARROW_KEYS = ["ArrowRight", "ArrowLeft", "ArrowUp", "ArrowDown"];
/** The room over an element that the keys lead to. */
const ROOM_ABOVE_PX = 16;

const scrollBehavior = () => matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";

// ---- Undo, Redo and Comments in the header of the open file, for a window where the file covers the title row of the screen.
// Each copies the state of the button in the title row and presses it.
const REPEATED_TOOLS = ["undo", "redo", "comments"];
const repeatedToolHTML = toolId => toolHTML(toolId, {className: "is-repeated", attributes: {"data-repeats": toolId}});

function copyToolStates() {
  const focused = document.activeElement;
  for (const repeatedTool of $$("[data-repeats]")) {
    const titleRowTool = document.getElementById(repeatedTool.dataset.repeats), {count} = titleRowTool.dataset;
    repeatedTool.disabled = titleRowTool.disabled;
    repeatedTool.setAttribute("aria-label", titleRowTool.getAttribute("aria-label"));
    repeatedTool.dataset.tip = titleRowTool.dataset.tip;
    if (count) repeatedTool.dataset.count = count;
    else delete repeatedTool.dataset.count;
  }
  // A disabled button loses the focus: it goes to the other one of the pair.
  if (focused?.dataset.repeats && focused.disabled) $("[data-repeats]:enabled", focused.parentElement)?.focus({preventScroll: true});
}

const stateObserver = new MutationObserver(copyToolStates);
for (const id of REPEATED_TOOLS) stateObserver.observe(document.getElementById(id), {attributes: true, attributeFilter: ["disabled", "data-count", "aria-label"]});

/** The path of a file that a file in `folder` links to as `address`. */
export const pathOfLink = (address, folder) => decodeURIComponent(new URL(address, `http://project/${folder ? `${encodeURI(folder)}/` : ""}`).pathname.slice(1));

const IMAGE_FILE = /\.(png|jpe?g|gif|webp|svg|bmp|avif)$/i;
/** The address of an image that a file in `folder` shows, empty for a target that is no image of the project. */
function addressOfImage(target, folder) {
  let imagePath;
  try { imagePath = pathOfLink(target, folder); } catch { return ""; }
  return IMAGE_FILE.test(imagePath) ? `/api/context/image?${new URLSearchParams({path: imagePath})}` : "";
}

/** The base of the two panes. `screen` runs the changes with `make`, gives the user's choices, writes a comment on some text of the
 * pane with `commentOn` (`writeOn` in `context_comments.js`), tints the commented passages with `tint` after a redraw, opens a file
 * with `open(path)`, or from a link with `openLink(path, key)`, and gives the next file to review with `nextPath()`. A screen with
 * more to say about a file gives `closeButton`, in place of the way back to the list, and `aboutHTML(path)`, shown above the text.
 * A pane has its `parts`, each with a `key`, and draws them in elements of the class `part` with the key as `data-section`. `tree`
 * holds the parts on the page with their elements (`context_tree.js`), and a pane approves its nodes with `approve(nodes)` and moves
 * one back to review with `sendBack(node)`. */
export class ReviewPane {
  constructor(element, screen) {
    Object.assign(this, {element, screen: {closeButton: BACK, aboutHTML: () => "", ...screen}, path: "", parts: [], tree: new ReviewTree([]), noteDocument: PLAIN_DOCUMENT,
      // The parts that keep their text in view under the filter "To review": the ones to review when the file opened, and the ones
      // the user unfolds. A part the user approves stays open, so nothing moves under the pointer.
      openKeys: new Set(), isFiltered: false,
      // The parts whose changes since the approval are hidden.
      keysWithoutChanges: new Set(),
      // Whether the pane shows the reason of a failed reading in place of the file.
      hasFailed: false, keepHeadHeight: followHeadHeight(element)});
    element.tabIndex = -1;
    element.addEventListener("click", event => { if (this.path) this.onClick(event); });
    addEventListener("keydown", event => { if (this.path && !event.isComposing && !event.defaultPrevented) this.onKey(event); });
  }

  // ---- Opening.
  /** Opens the file at `path`, at the part `key` when it is given. */
  async open(path, key) {
    const isFocusInPane = this.element.contains(document.activeElement), pressedTool = isFocusInPane && document.activeElement.dataset.repeats;
    if (this.path !== path) {
      Object.assign(this, {path, parts: [], openKeys: new Set(), keysWithoutChanges: new Set(), hasFailed: false});
      // Until the new file is here, no control of the file before it stays on the screen.
      this.element.innerHTML = this.headHTML() + LOADING;
      copyToolStates();
      if (isFocusInPane) this.focus();
    }
    try { await this.refresh(); } catch (error) {
      if (this.path === path) this.showFailure(error);
      return;
    }
    if (this.path !== path) return;
    if (key) this.reveal(key);
    // A second press of Undo belongs to the same button in the header of the new file.
    if (pressedTool) $(`[data-repeats="${pressedTool}"]`, this.element).focus({preventScroll: true});
  }

  showFailure(error) {
    const focusedControl = this.focusedControl();
    Object.assign(this, {parts: [], hasFailed: true});
    this.element.innerHTML = this.headHTML() + failureHTML(error);
    copyToolStates();
    this.restoreFocus(focusedControl);
  }

  close() { Object.assign(this, {path: "", hasFailed: false}); }

  focus() { this.element.focus({preventScroll: true}); }

  /** Loads the drawing of the notes, with the formulas when one of `texts` has some. A formula shows as written while its library
   * fails to load. */
  async loadDrawing(texts) {
    const noteDocument = await documentReady, resolveImage = target => addressOfImage(target, folderOf(this.path));
    this.noteDocument = {...noteDocument, noteLines: source => noteDocument.noteLines(source, {resolveImage})};
    if (texts.some(text => this.noteDocument.hasMath(text))) await this.noteDocument.loadKatex().catch(() => {});
  }

  // ---- Drawing.
  /** The header of the open file: its name, the `views` of its text, the tools and the main action in words. */
  headHTML({views = "", tools = "", mainAction = ""} = {}) {
    const folder = folderOf(this.path), name = this.path === GLOSSARY ? "Glossary" : nameOf(this.path);
    return `<header class="panehead">${this.screen.closeButton}<h2>${folder ? `<small>${escapeHtml(folder)}</small>` : ""}${escapeHtml(name)}</h2>${views}` +
      `<div class="headtools">${repeatedToolHTML("undo")}${repeatedToolHTML("redo")}${tools}${repeatedToolHTML("comments")}</div>${mainAction}</header>`;
  }

  /** The main action of the open file: to approve all that is left, then to go on to the next file. */
  mainActionHTML() {
    const partsToReview = this.parts.filter(isToReview);
    return partsToReview.length ? approveAllHTML(partsToReview) : nextFileHTML(this.screen.nextPath());
  }

  /** Draws the open file again. A change that replaces a control gives `focusMove`: from the control `from` names, or from none,
   * the focus goes to the first element of the selectors `to`. */
  draw(focusMove = null) {
    this.hasFailed = false;
    // The control under a tooltip may be gone after the redraw: the tooltip goes with it.
    hideTip();
    const isFocusMoved = focusMove && this.isFocusFree(focusMove.from);
    const focusedControl = this.focusedControl(), placeInView = this.placeInView(), isOnlyWaiting = this.screen.isOnlyWaiting();
    if (isOnlyWaiting !== this.isFiltered) this.openKeys = new Set();
    this.isFiltered = isOnlyWaiting;
    for (const {key} of this.parts.filter(isWaitingPart)) this.openKeys.add(key);
    this.tree = new ReviewTree(this.shownParts());
    this.drawContent();
    copyToolStates();
    this.keepHeadHeight();
    for (const link of $$(LINK, this.element)) Object.assign(link, {role: "link", tabIndex: 0});
    this.restoreView(placeInView);
    if (isFocusMoved) this.focusOn(focusMove.to.map(selector => $(selector, this.element)).find(Boolean));
    else this.restoreFocus(focusedControl);
    this.screen.tint();
  }

  /** The parts on the page, in its order. */
  shownParts() { return this.parts; }

  /** Whether the filter "To review" hides the text of a part. A file the user has approved whole shows all of its text. */
  isFolded(part) { return this.isFiltered && !this.openKeys.has(part.key) && this.parts.some(isWaitingPart); }

  /** The list of the headings at the right of a long text, `entries` of `{key, name, level, isWaiting}`. */
  outlineHTML(entries) {
    return `<nav class="outline" aria-label="Headings"><ul>${entries.map(({key, name, level, isWaiting}) => `<li style="--level: ${level}"><button type="button" data-act="go" data-key="${escapeHtml(key)}">` +
      `<span class="state${isWaiting ? " is-waiting" : ""}"></span><span>${escapeHtml(name)}${isWaiting ? '<span class="unseen">, to review</span>' : ""}</span></button></li>`).join("")}</ul></nav>`;
  }

  /** The way on, at the end of the text, after `finishedText` once every part is approved. */
  endHTML(finishedText) {
    const nextPath = this.screen.nextPath(), isFinished = this.parts.length > 0 && !this.parts.some(isToReview);
    return isFinished || nextPath ? `<footer class="end">${isFinished ? `<p>${finishedText}</p>` : ""}${nextFileHTML(nextPath)}</footer>` : "";
  }

  // ---- The place in the text and the focus, kept through a redraw.
  partOf(key) { return this.parts.find(part => part.key === key); }

  elementOf(key) { return $(`[data-section="${CSS.escape(key)}"]`, this.element); }

  /** The part the user works on: the one with the focus, or the first in view under the header. */
  currentElement() {
    const focusedElement = this.element.contains(document.activeElement) && document.activeElement.closest(".part");
    if (focusedElement) return focusedElement;
    const headBottom = $(".panehead", this.element)?.getBoundingClientRect().bottom ?? 0;
    return $$(".part", this.element).find(element => element.getBoundingClientRect().bottom > headBottom + 8) ?? null;
  }

  /** The node of the control with the focus, or the one whose controls show; null without either. */
  currentNode() {
    const ring = this.element.contains(document.activeElement) && document.activeElement.closest(".ring");
    return ring ? this.tree.nodeAt(ring.closest(".part").dataset.section, ring.dataset.element) : null;
  }

  ringOf({key, id}) { return $(id ? `.ring[data-element="${CSS.escape(id)}"]` : ".part-head .ring", this.elementOf(key) ?? create("div", "")); }

  /** The place in the window of the ring of an element, or else of a part, for `restoreView` to put it there again. */
  placeInView() {
    const node = this.currentNode(), ring = node?.id && this.ringOf(node), element = this.currentElement();
    if (!element) return null;
    return {key: node?.id ? node.key : element.dataset.section, id: ring ? node.id : "", top: (ring || element).getBoundingClientRect().top, isScrolled: this.element.scrollTop > 0};
  }

  restoreView(place) {
    if (!place?.isScrolled) return;
    const ring = place.id && this.ringOf(place), element = place.id ? ring : this.elementOf(place.key);
    if (element?.checkVisibility()) this.element.scrollTop += element.getBoundingClientRect().top - place.top;
  }

  /** The control with the focus, for `restoreFocus` to find in the pane drawn anew. */
  focusedControl() {
    const control = document.activeElement;
    if (!this.element.contains(control)) return null;
    const {act, part, key: goalKey, element: elementId} = control.dataset, name = control.getAttribute("name"), element = control.closest(".part");
    const attribute = (attributeName, text) => text === undefined ? "" : `[${attributeName}="${CSS.escape(text)}"]`;
    // Approve all gives its place in the header to the way to the next file, and an undo gives it back.
    const selector = control.matches(".ring") ? (elementId ? ".ring" : ".part-head .ring") + attribute("data-element", elementId)
      : name ? attribute("name", name) : control.matches(".panehead > .btn") ? ".panehead > .btn"
      : act ? attribute("data-act", act) + attribute("data-part", part) + attribute("data-key", goalKey) + attribute("data-element", elementId)
      : control.matches(LINK) ? LINK : "";
    return {key: element?.dataset.section, selector, position: selector ? $$(selector, element ?? this.element).indexOf(control) : -1,
      partPosition: $$(".part", this.element).indexOf(element), cursor: name ? control.selectionStart : null};
  }

  /** Puts the focus back after a redraw: on the same control, else on its part or the one now in its place, else on the pane.
   * A control that is gone never gives its focus to another one, which would run on a second press of the same key. */
  restoreFocus(focusedControl) {
    if (!focusedControl) return;
    const {key, selector, position, partPosition, cursor} = focusedControl, element = key === undefined ? null : this.elementOf(key);
    const scope = key === undefined ? this.element : element, control = scope && selector && $$(selector, scope)[position];
    this.focusOn(control || element || $$(".part", this.element)[partPosition]);
    if (control && cursor !== null) control.setSelectionRange?.(cursor, cursor);
  }

  /** Focuses a control, or a text, from which Tab goes on. An element out of sight leaves the focus to the pane. */
  focusOn(element) {
    if (element && element.tabIndex < 0) element.tabIndex = -1;
    element?.focus({preventScroll: true});
    if (!element || document.activeElement !== element) this.focus();
  }

  /** Whether the focus is on the control `selector` names, or on no control at all: a change then moves it to its result. */
  isFocusFree(selector) {
    const focused = document.activeElement;
    return focused === document.body || this.element.contains(focused) && focused.matches(`[tabindex="-1"], ${selector}`);
  }

  /** Scrolls to a part, with its text in view, and gives the focus to its `focusSelector`. By default the part itself takes the
   * focus, and Tab goes to its approval. */
  reveal(key, focusSelector = "") {
    const part = this.partOf(key);
    if (part && this.isFolded(part)) {
      this.openKeys.add(key);
      this.draw();
    }
    const element = this.elementOf(key);
    if (!element) return;
    element.scrollIntoView({block: "start", behavior: scrollBehavior()});
    this.focusOn(focusSelector ? $(focusSelector, element) : element);
  }

  /** Goes to the ring of a node, with its text in view. */
  goTo(node) {
    const {key, id} = node;
    if (!id) return this.reveal(key, ".part-head .ring");
    const isHidden = this.isFolded(node.part) || this.keysWithoutChanges.has(key) && this.ringOf(node)?.hidden;
    if (isHidden) {
      this.openKeys.add(key);
      this.keysWithoutChanges.delete(key);
      this.draw();
    }
    const ring = this.ringOf(node);
    if (!ring) return;
    const {top, bottom} = this.boxOf(node), {top: paneTop, bottom: paneBottom} = this.element.getBoundingClientRect();
    const headingBottom = paneTop + $(".panehead", this.element).offsetHeight + $(".part-head", this.elementOf(key)).offsetHeight;
    const isInView = top >= headingBottom && bottom <= paneBottom - parseFloat(getComputedStyle(this.element).paddingBottom);
    if (!isInView) this.element.scrollBy({top: top - headingBottom - ROOM_ABOVE_PX, behavior: scrollBehavior()});
    this.focusOn(ring);
  }

  /** The box of the drawn text of an element. */
  boxOf(node) { return this.ringOf(node).getBoundingClientRect(); }

  /** Goes to the next text to review, or to the previous one, from the current one on. */
  step(direction) {
    const element = this.currentElement(), section = element && this.tree.nodeAt(element.dataset.section);
    // Only from a control or a text of its own does a part count as seen.
    const hasControl = element?.contains(document.activeElement) && document.activeElement !== element;
    const node = this.tree.nextStop(this.currentNode() ?? section, direction, !hasControl);
    if (node) this.goTo(node);
  }

  /** The node a key acts on: the one whose controls show, or the part the user works on. */
  nodeForKeys() {
    const element = this.currentElement();
    return this.currentNode() ?? (element && this.tree.nodeAt(element.dataset.section));
  }

  /** Comments on a part by its heading. */
  comment(node) { return this.screen.commentOn($("[data-heading]", this.elementOf(node.key))); }

  /** Puts a key in one of the sets of the pane, or takes it out, and draws again. */
  toggle(keys, key) {
    if (!keys.delete(key)) keys.add(key);
    this.draw();
  }

  // ---- Clicks and keys.
  /** Follows a link: a term of the glossary, a file of the project from `folder` on, a heading of this file, or an address of the
   * web. */
  followLink({dataset: {href, target, part}}, folder = folderOf(this.path)) {
    if (href === undefined) return this.screen.openLink(GLOSSARY, target || part);
    if (/^(https?|mailto):/i.test(href)) return window.open(href, "_blank", "noopener");
    if (/^[a-z][a-z\d+.-]*:/i.test(href)) return toast(`This link opens in another app: ${href}`);
    const [address, heading = ""] = href.split("#");
    return address ? this.screen.openLink(pathOfLink(address, folder), "") : this.goToHeading(decodeURIComponent(heading));
  }

  goToHeading() {}

  /** Runs the actions both panes have. Returns whether the click was on one of them. */
  onClick({target}) {
    const link = target.closest(LINK);
    if (link) {
      if (getSelection().isCollapsed) this.followLink(link);
      return true;
    }
    const control = target.closest("button[data-act]");
    if (!control) return false;
    const {act, key, file, repeats, element: elementId} = control.dataset, element = control.closest(".part"), node = element && this.tree.nodeAt(element.dataset.section, elementId);
    if (repeats) document.getElementById(repeats).click();
    else if (act === "approve-all") this.approve(this.tree.nodes.filter(({id, part}) => !id && isToReview(part)));
    else if (act === "approve") this.approve([node]);
    else if (act === "unapprove") this.sendBack(node);
    else if (act === "comment") this.comment(node);
    else if (act === "changes") this.toggle(this.keysWithoutChanges, node.key);
    else if (act === "go") this.reveal(key);
    else if (act === "nextToReview") this.step(1);
    else if (act === "next-file") this.screen.open(file);
    else if (act === "retry") this.open(this.path);
    else return false;
    return true;
  }

  /** Runs the keys both panes have. Returns whether the key was one of them. */
  onKey(event) {
    const {target, metaKey, ctrlKey, altKey} = event, pressedKey = event.key.toLowerCase();
    if (metaKey || ctrlKey || altKey || target.closest?.("input, textarea, select, [contenteditable], .k-ui, [role=menu]")) return false;
    const node = this.nodeForKeys();
    if (pressedKey === "enter" && target.matches?.(LINK)) this.followLink(target);
    else if (pressedKey === "j") this.step(1);
    else if (pressedKey === "k") this.step(-1);
    else if (pressedKey === "a" && node && node.state !== APPROVED) this.approve([node]);
    else if (pressedKey === "c" && node) this.comment(node);
    else if (ARROW_KEYS.includes(event.key) && this.element.contains(target) && target.matches(".ring")) {
      const neighbour = this.tree.neighbourOf(this.currentNode(), event.key);
      if (neighbour) this.goTo(neighbour);
    } else return false;
    event.preventDefault();
    return true;
  }
}
