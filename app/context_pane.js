// The pane of an open file under review, a markdown file (`context_file.js`) or the glossary (`context_glossary.js`): one column of
// parts, each approved from the ring beside its heading. Both draw the notes, keep the place and the focus through a redraw, go
// from one part to the next and answer the keys with this class.
import {escapeHtml} from "/actions.js";
import {GLOSSARY, isToReview, isWaitingPart} from "/context_part.js";
import {create, plainLines} from "/note_lines.js";
import {hideTip, toast} from "/shared.js";
import {BACK, folderOf, nameOf} from "/tree.js";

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

/** The path of a file that a file in `folder` links to as `address`. */
export const pathOfLink = (address, folder) => decodeURIComponent(new URL(address, `http://project/${folder ? `${folder}/` : ""}`).pathname.slice(1));

/** The base of the two panes. `screen` runs the changes with `make`, gives the user's choices, writes a comment on an element of
 * the pane with `commentOn`, tints the commented passages with `tint` after a redraw, opens a file with `open(path)`, or from a
 * link with `openLink(path, key)`, and gives the next file to review with `nextPath()`. A screen with more to say about a file
 * gives `closeButton`, in place of the way back to the list, and `aboutHTML(path)`, shown above the text.
 * A pane has its `parts`, each with a `key`, and draws them in elements of the class `part` with the key as `data-section`. */
export class ReviewPane {
  constructor(element, screen) {
    Object.assign(this, {element, screen: {closeButton: BACK, aboutHTML: () => "", ...screen}, path: "", parts: [], noteDocument: PLAIN_DOCUMENT,
      // The parts that keep their text in view under the filter "To review": the ones to review when the file opened, and the ones
      // the user unfolds. A part the user approves stays open, so nothing moves under the pointer.
      openKeys: new Set(), isFiltered: false,
      // The parts whose changes since the approval are hidden.
      keysWithoutChanges: new Set()});
    element.tabIndex = -1;
    element.addEventListener("click", event => { if (this.path) this.onClick(event); });
    addEventListener("keydown", event => { if (this.path && !event.isComposing && !event.defaultPrevented) this.onKey(event); });
  }

  // ---- Opening.
  /** Opens the file at `path`, at the part `key` when it is given. */
  async open(path, key) {
    if (this.path !== path) {
      Object.assign(this, {path, parts: [], openKeys: new Set(), keysWithoutChanges: new Set()});
      // Until the new file is here, no control of the file before it stays on the screen.
      this.element.innerHTML = `${this.headHTML("")}<p class="empty" role="status">Loading…</p>`;
    }
    try { await this.refresh(); } catch (error) {
      if (this.path === path) this.showFailure(error);
      return;
    }
    if (key && this.path === path) this.reveal(key);
  }

  showFailure(error) {
    this.parts = [];
    this.element.innerHTML = `${this.headHTML("")}<div class="empty" role="alert"><p>${escapeHtml(error.message)}</p>` +
      '<button type="button" class="btn" data-act="retry">Try again</button></div>';
  }

  close() { this.path = ""; }

  /** Loads the drawing of the notes, with the formulas when one of `texts` has some. A formula shows as written while its library
   * fails to load. */
  async loadDrawing(texts) {
    this.noteDocument = await documentReady;
    if (texts.some(text => this.noteDocument.hasMath(text))) await this.noteDocument.loadKatex().catch(() => {});
  }

  // ---- Drawing.
  headHTML(tools) {
    const folder = folderOf(this.path), name = this.path === GLOSSARY ? "Glossary" : nameOf(this.path);
    return `<header class="panehead">${this.screen.closeButton}<h2>${folder ? `<small>${escapeHtml(folder)}</small>` : ""}${escapeHtml(name)}</h2>${tools}</header>`;
  }

  draw() {
    // The control under a tooltip may be gone after the redraw: the tooltip goes with it.
    hideTip();
    const focusedControl = this.focusedControl(), placeInView = this.placeInView(), isOnlyWaiting = this.screen.isOnlyWaiting();
    if (isOnlyWaiting !== this.isFiltered) this.openKeys = new Set();
    this.isFiltered = isOnlyWaiting;
    for (const {key} of this.parts.filter(isWaitingPart)) this.openKeys.add(key);
    this.drawContent();
    this.element.style.setProperty("--head-height", `${$(".panehead", this.element).offsetHeight}px`);
    for (const link of $$(LINK, this.element)) Object.assign(link, {role: "link", tabIndex: 0});
    this.restoreView(placeInView);
    this.restoreFocus(focusedControl);
    this.screen.tint();
  }

  /** Whether the filter "To review" hides the text of a part. A file the user has approved whole shows all of its text. */
  isFolded(part) { return this.isFiltered && !this.openKeys.has(part.key) && this.parts.some(isWaitingPart); }

  /** The list of the headings at the right of a long text, `entries` of `{key, name, level, isWaiting}`. */
  outlineHTML(entries) {
    return `<nav class="outline" aria-label="Headings"><ul>${entries.map(({key, name, level, isWaiting}) => `<li style="--level: ${level}"><button type="button" data-act="go" data-key="${escapeHtml(key)}">` +
      `<span class="state${isWaiting ? " is-waiting" : ""}"></span><span>${escapeHtml(name)}${isWaiting ? '<span class="unseen">, to review</span>' : ""}</span></button></li>`).join("")}</ul></nav>`;
  }

  /** The way on, at the end of the text. */
  endHTML() {
    const nextPath = this.screen.nextPath(), isFinished = this.parts.length > 0 && !this.parts.some(isToReview);
    if (!isFinished && !nextPath) return "";
    return `<footer class="end">${isFinished ? "<p>Nothing to review in this file.</p>" : ""}${nextPath ? `<button type="button" class="btn" data-act="next-file" data-file="${escapeHtml(nextPath)}">` +
      `Next: ${escapeHtml(nextPath === GLOSSARY ? "Glossary" : nameOf(nextPath))}</button>` : ""}</footer>`;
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

  placeInView() {
    const element = this.currentElement();
    return element && {key: element.dataset.section, top: element.getBoundingClientRect().top, isScrolled: this.element.scrollTop > 0};
  }

  restoreView(place) {
    const element = place?.isScrolled && this.elementOf(place.key);
    if (element) this.element.scrollTop += element.getBoundingClientRect().top - place.top;
  }

  focusedControl() {
    const control = document.activeElement;
    if (!this.element.contains(control)) return null;
    const {act, first} = control.dataset, name = control.getAttribute("name");
    const selector = control.matches(".ring") ? ".ring" : name ? `[name="${name}"]` : act ? `[data-act="${act}"]${first ? `[data-first="${first}"]` : ""}` : "";
    return {key: control.closest(".part")?.dataset.section, selector, cursor: name ? control.selectionStart : null};
  }

  restoreFocus(focusedControl) {
    if (!focusedControl) return;
    const {key, selector, cursor} = focusedControl, scope = key === undefined ? this.element : this.elementOf(key);
    const control = scope && (selector && $(selector, scope) || $(".ring", scope)) || this.element;
    control.focus({preventScroll: true});
    if (cursor !== null) control.setSelectionRange?.(cursor, cursor);
  }

  /** Scrolls to a part, with its text in view. */
  reveal(key) {
    const part = this.partOf(key);
    if (part && this.isFolded(part)) {
      this.openKeys.add(key);
      this.draw();
    }
    const element = this.elementOf(key);
    if (!element) return;
    element.scrollIntoView({block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"});
    $(".ring", element)?.focus({preventScroll: true});
  }

  /** Goes to the next part to review, or to the previous one, from the current part on. After the last it starts again. */
  step(direction) {
    const shownKeys = $$(".part", this.element).map(({dataset}) => dataset.section), current = this.currentElement();
    const keysAhead = shownKeys.slice(shownKeys.indexOf(current?.dataset.section) + (current?.contains(document.activeElement) ? 1 : 0));
    const isKeyToReview = key => { const part = this.partOf(key); return part && isToReview(part); };
    const nextKey = direction > 0 ? keysAhead.find(isKeyToReview) ?? shownKeys.find(isKeyToReview)
      : shownKeys.slice(0, shownKeys.indexOf(current?.dataset.section)).findLast(isKeyToReview);
    if (nextKey !== undefined) this.reveal(nextKey);
  }

  /** Puts a key in one of the sets of the pane, or takes it out, and draws again. */
  toggle(keys, key) {
    if (!keys.delete(key)) keys.add(key);
    this.draw();
  }

  // ---- Clicks and keys.
  /** Follows a link: a term of the glossary, a file of the project, a heading of this file, or an address of the web. */
  followLink({dataset: {href, target, part}}) {
    if (href === undefined) return this.screen.openLink(GLOSSARY, target || part);
    if (/^(https?|mailto):/i.test(href)) return window.open(href, "_blank", "noopener");
    if (/^[a-z][a-z\d+.-]*:/i.test(href)) return toast(`This link opens in another app: ${href}`);
    const [address, heading = ""] = href.split("#");
    return address ? this.screen.openLink(pathOfLink(address, folderOf(this.path)), "") : this.goToHeading(decodeURIComponent(heading));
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
    const {act, key, file} = control.dataset, element = control.closest(".part"), part = element && this.partOf(element.dataset.section);
    if (act === "approve-all") this.approve(this.parts.filter(isToReview));
    else if (act === "approve") this.approve([part]);
    else if (act === "unapprove") this.sendBack(part);
    else if (act === "comment") this.screen.commentOn($("[data-heading]", element));
    else if (act === "changes") this.toggle(this.keysWithoutChanges, part.key);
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
    const element = this.currentElement(), part = element && this.partOf(element.dataset.section);
    if (pressedKey === "enter" && target.matches?.(LINK)) this.followLink(target);
    else if (pressedKey === "j") this.step(1);
    else if (pressedKey === "k") this.step(-1);
    else if (pressedKey === "a" && part && isToReview(part)) this.approve([part]);
    else if (pressedKey === "c" && part) this.screen.commentOn($("[data-heading]", element));
    else return false;
    event.preventDefault();
    return true;
  }
}
