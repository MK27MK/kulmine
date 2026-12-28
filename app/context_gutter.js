// The gutter of an open file under review, at the left of its text: the line along the text still to review, and the ring of each
// element. The tools of an element stand at the right of the text. The controls lie over the page at the height of the drawn text,
// so nothing moves when they show, and one column holds them for a paragraph, a row of a table and a block of code alike.
import {APPROVED} from "/context_tree.js";
import {create} from "/note_lines.js";

/** The height of a control for a finger. */
const FINGER_HEIGHT_PX = 44;
/** The least and the greatest height of a control for the mouse: as high as its text where that fits, so the pointer meets the next
 * control right below. */
const LEAST_MOUSE_HEIGHT_PX = 24, GREATEST_MOUSE_HEIGHT_PX = 40;
/** The free end of the line at each side of a run of text. */
const LINE_INSET_PX = 2;
/** The bottom of the ring beside a heading, where the line of a whole section starts. */
const HEADING_RING_BOTTOM_PX = 34;

const fingerPointer = matchMedia("(pointer: coarse)");

/** The box of the first drawn words of a piece with the box `pieceBox`, or the top of the piece for a picture. */
function firstLineBox(piece, pieceBox) {
  const walker = document.createTreeWalker(piece, NodeFilter.SHOW_TEXT), range = document.createRange();
  while (walker.nextNode()) {
    if (!walker.currentNode.data.trim()) continue;
    range.selectNodeContents(walker.currentNode);
    const [lineBox] = range.getClientRects();
    // The words that a formula keeps for a screen reader have no room on the page.
    if (lineBox?.height > 4 && lineBox.top >= pieceBox.top - 1 && lineBox.bottom <= pieceBox.bottom + 1) return lineBox;
  }
  return new DOMRect(pieceBox.left, pieceBox.top, pieceBox.width, Math.min(pieceBox.height, FINGER_HEIGHT_PX));
}

/** The controls of the open file in `pane`. `take` gives them the drawn text, `measure` puts them beside it, and `current` is the
 * node whose controls show: the last one under the pointer, tapped, or with the focus. */
export class Gutter {
  constructor(pane) {
    Object.assign(this, {pane, current: null, litNode: null, tabStopByKey: new Map(), lastPoint: "", isPointerDown: false, isTouch: false});
    this.sizeObserver = new ResizeObserver(sizeChanges => { if (sizeChanges.filter(({target}) => this.hasNewSize(target)).length) this.measure(); });
    this.forget();
    pane.addEventListener("pointerdown", ({pointerType}) => Object.assign(this, {isPointerDown: true, isTouch: pointerType === "touch"}), true);
    for (const type of ["pointerup", "pointercancel"]) addEventListener(type, () => { this.isPointerDown = false; }, true);
    pane.addEventListener("pointermove", event => this.followPointer(event));
    pane.addEventListener("pointerleave", ({pointerType}) => { if (pointerType !== "touch" && !this.isPointerDown) this.show(this.nodeOf(document.activeElement)); });
    pane.addEventListener("click", event => this.followTap(event));
    pane.addEventListener("focusin", ({target}) => {
      const node = this.nodeOf(target);
      if (!node) return;
      if (target.closest("[data-element]")) this.setTabStop(node);
      this.show(node);
    });
    for (const type of ["pointerover", "focusin"]) pane.addEventListener(type, ({target}) => this.light(this.ringNodeOf(target)));
    for (const type of ["pointerout", "focusout"]) pane.addEventListener(type, ({relatedTarget}) => this.light(this.ringNodeOf(relatedTarget)));
    fingerPointer.addEventListener("change", () => this.measure());
  }

  /** Forgets the drawn text, before another file takes its place. */
  forget() {
    this.sizeObserver.disconnect();
    Object.assign(this, {tree: null, sections: [], sectionByElement: new Map(), sectionByKey: new Map(), entryByNode: new Map(), sizeByText: new WeakMap(), current: null, litNode: null});
  }

  // ---- The drawn text.
  /** Takes the open file drawn anew. A section of `sections` has its `key`, its `element`, the element of its `text`, the layer of
   * its `controls`, and its `entries`: the drawn `pieces` of an element with its `node`, its `ring` and its `tools`. The entry of a
   * disabled part has its tools alone. */
  take(tree, sections) {
    const {current} = this;
    this.forget();
    Object.assign(this, {tree, sections, current: current && tree.nodeAt(current.key, current.id)});
    this.sectionByElement = new Map(sections.map(section => [section.element, section]));
    this.sectionByKey = new Map(sections.map(section => [section.key, section]));
    for (const {key, entries} of sections) {
      const nodes = entries.flatMap(entry => entry.node ?? []);
      for (const entry of entries) if (entry.node) this.entryByNode.set(entry.node, entry);
      const tabStop = nodes.find(({id}) => id === this.tabStopByKey.get(key)) ?? nodes.find(({isWaitingText}) => isWaitingText) ?? nodes[0];
      if (tabStop) this.setTabStop(tabStop);
    }
    this.measure();
    this.markControls(this.current, true);
    for (const {text} of sections) {
      this.hasNewSize(text);
      this.sizeObserver.observe(text);
    }
  }

  hasNewSize(text) {
    const size = `${text.offsetWidth} ${text.offsetHeight}`, isNew = this.sizeByText.get(text) !== size;
    this.sizeByText.set(text, size);
    return isNew;
  }

  /** Puts every control beside its text. It reads all the places first and writes after, so the browser lays the page out once. */
  measure() {
    const placedEntries = [];
    for (const section of this.sections) {
      const {element, text, entries} = section, {top: sectionTop} = element.getBoundingClientRect(), textTop = text.offsetTop;
      for (const entry of entries) {
        const shownPieces = entry.pieces.map(piece => ({piece, box: piece.getBoundingClientRect()})).filter(({box}) => box.height);
        entry.isShown = shownPieces.length > 0;
        if (entry.isShown) {
          const {top: lineTop, height: lineHeight} = firstLineBox(shownPieces[0].piece, shownPieces[0].box);
          Object.assign(entry, {top: Math.min(...shownPieces.map(({box}) => box.top)) - sectionTop, bottom: Math.max(...shownPieces.map(({box}) => box.bottom)) - sectionTop,
            centre: lineTop + lineHeight / 2 - sectionTop});
        }
        placedEntries.push({entry, textTop});
      }
    }
    for (const {entry, textTop} of placedEntries) {
      const place = entry.isShown && this.placeOfControls(entry, textTop);
      for (const control of [entry.ring, ...entry.tools].filter(Boolean)) {
        control.hidden = !place;
        if (place) Object.assign(control.style, {top: `${place.top}px`, height: `${place.height}px`});
      }
    }
    this.drawLines();
  }

  /** The place of the controls of an entry, centred on its first line and below the heading of the section. */
  placeOfControls({top, bottom, centre}, textTop) {
    if (fingerPointer.matches) return {top: Math.max(textTop, centre - FINGER_HEIGHT_PX / 2), height: FINGER_HEIGHT_PX};
    const height = Math.max(LEAST_MOUSE_HEIGHT_PX, Math.min(GREATEST_MOUSE_HEIGHT_PX, bottom - top, 2 * (centre - textTop)));
    return {top: centre - height / 2, height};
  }

  // ---- The line along the text to review.
  drawLines() {
    for (const line of this.pane.querySelectorAll(".review-line")) line.remove();
    for (const section of this.sections) this.drawLinesOf(section, "review-line", ({isWaitingText}) => isWaitingText);
    if (this.litNode) this.drawLitLines();
  }

  /** Draws a line along each run of elements whose node `isCovered`. The line of a section that waits whole starts at its ring. */
  drawLinesOf({controls, entries}, className, isCovered) {
    const shownEntries = entries.filter(({node, isShown}) => node && isShown), runs = [];
    const isWholeSection = shownEntries.every(({node}) => node.isWaitingText && isCovered(node));
    let isRunOpen = false;
    for (const {node, top, bottom} of shownEntries) {
      if (isCovered(node) && isRunOpen) runs.at(-1).bottom = Math.max(runs.at(-1).bottom, bottom);
      else if (isCovered(node)) runs.push({top: isWholeSection ? HEADING_RING_BOTTOM_PX : top + LINE_INSET_PX, bottom});
      isRunOpen = isCovered(node);
    }
    for (const {top, bottom} of runs) {
      const line = create("span", className);
      Object.assign(line.style, {top: `${top}px`, height: `${Math.max(0, bottom - LINE_INSET_PX - top)}px`});
      // The dark line covers the light one, and the rings cover both.
      const lineBelow = [...controls.querySelectorAll(":scope > .review-line")].at(-1);
      if (lineBelow) lineBelow.after(line);
      else controls.prepend(line);
    }
  }

  /** Darkens the line along all the text that a press on the ring of `node` would approve. */
  light(node) {
    if (node === this.litNode) return;
    for (const line of this.pane.querySelectorAll(".review-line.is-lit")) line.remove();
    this.litNode = node;
    if (node) this.drawLitLines();
  }

  drawLitLines() {
    const {litNode, tree} = this;
    if (litNode.state === APPROVED) return;
    const litKeys = new Set(tree.coveredBy(litNode).map(({key}) => key));
    for (const key of litKeys) {
      const section = this.sectionByKey.get(key);
      if (section) this.drawLinesOf(section, "review-line is-lit", node => node.isWaitingText && litNode.covers(node));
    }
  }

  // ---- The current element.
  /** The node of a control, of the text drawn for an element, or of the ring beside a heading; null for anything else. */
  nodeOf(target) {
    const section = this.sectionByElement.get(target?.closest?.(".part"));
    if (!section) return null;
    const control = target.closest("[data-element]");
    if (control) return this.tree.nodeAt(section.key, control.dataset.element);
    if (target.closest(".part-head .ring")) return this.tree.nodeAt(section.key);
    return section.entries.find(({node, pieces}) => node && pieces.some(piece => piece.contains(target)))?.node ?? null;
  }

  ringNodeOf(target) { return target?.closest?.(".ring") ? this.nodeOf(target) : null; }

  /** The element at the height of a point, in its text as in the gutter beside it. Between two elements the last one stays. */
  nodeAtPoint({target, clientY}) {
    const partElement = target.closest?.(".part"), section = this.sectionByElement.get(partElement);
    if (!section) return null;
    if (target.closest(".part-head, [data-element]")) return this.nodeOf(target.closest(".ring, [data-element]"));
    const pointTop = clientY - partElement.getBoundingClientRect().top, shownEntries = section.entries.filter(({isShown}) => isShown);
    const distanceTo = ({top, bottom}) => Math.max(top - pointTop, pointTop - bottom, 0);
    const entry = shownEntries.find(({top, bottom}) => pointTop >= top && pointTop < bottom);
    if (entry) return entry.node ?? null;
    if (this.current?.element && this.current.key === section.key) return this.current;
    return shownEntries.reduce((nearest, shownEntry) => !nearest || distanceTo(shownEntry) < distanceTo(nearest) ? shownEntry : nearest, null)?.node ?? null;
  }

  followPointer(event) {
    const {pointerType, clientX, clientY} = event, point = `${clientX} ${clientY}`;
    // The browser repeats the last place of the pointer when the keys move the text under it.
    if (pointerType === "touch" || this.isPointerDown || point === this.lastPoint) return;
    this.lastPoint = point;
    this.show(this.nodeAtPoint(event));
  }

  /** Shows the controls of the element the user taps. A tap on a link or on a control, or one that ends a selection, does its own
   * job alone. */
  followTap(event) {
    if (!this.isTouch || event.target.closest("button, a, input, [role=link]") || !getSelection().isCollapsed) return;
    this.show(this.nodeAtPoint(event));
  }

  show(node) {
    if (node === this.current) return;
    this.markControls(this.current, false);
    this.current = node;
    this.markControls(node, true);
  }

  markControls(node, isCurrent) {
    const entry = this.entryByNode.get(node);
    for (const control of entry ? [entry.ring, ...entry.tools] : []) control.classList.toggle("is-current", isCurrent);
  }

  /** Leaves the controls of one element of a section in the Tab order: the arrow keys lead to the others. */
  setTabStop(tabStop) {
    this.tabStopByKey.set(tabStop.key, tabStop.id);
    for (const {node, ring, tools} of this.sectionByKey.get(tabStop.key).entries) {
      if (node) for (const control of [ring, ...tools]) control.tabIndex = node === tabStop ? 0 : -1;
    }
  }

  /** The drawn pieces of an element, or none for a section. */
  piecesOf(node) { return this.entryByNode.get(node)?.pieces ?? []; }
}
