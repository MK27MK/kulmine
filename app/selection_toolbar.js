// The toolbar of a selected text, below its last line: the user selects a passage and presses one of its tools. A page shows the
// same toolbar under a passage the user taps.
import {addStyle, attach, closeOnEscape, uiElement} from "/shared.js";
import {clipAround, pin, selectedPassage} from "/passages.js";

addStyle(`
  &.k-toolbar { position: absolute; z-index: 10070; display: flex; padding: 3px; border: 1px solid transparent; border-radius: 12px;
    background: var(--k-ink); color: var(--k-bg); box-shadow: 0 8px 28px rgb(0 0 0 / .18); }
  &.k-toolbar :focus-visible { outline-color: var(--k-bg); outline-offset: -4px; }`);

const GAP_PX = 8;

export const select = range => getSelection().setBaseAndExtent(range.startContainer, range.startOffset, range.endContainer, range.endOffset);

/** Shows the toolbar on every selection from now on. `buttons` is its HTML, and `use(tool, passage, isByKey)` runs on a press:
 * `isByKey` tells a key press from a click. `onShow(passage)` runs before it shows and `onHide()` after it hides, `rangeUnder(click)` gives the text that a click
 * selects, `isKept(tool)` tells a tool that leaves the text selected, and `isOffered(passage)` a text the toolbar is for.
 * `findSelected()` gives the selected passage. One in an editor, which draws its lines anew, says with `isLost()` when its text is no
 * longer selected. */
export function startSelectionToolbar({buttons, use, onShow = () => {}, onHide = () => {}, rangeUnder = () => null, isKept = () => false,
  isOffered = () => true, findSelected = selectedPassage}) {
  const toolbar = uiElement("div", "k-toolbar", {role: "toolbar", "data-tip-bar": ""});
  toolbar.innerHTML = buttons;
  let shownPassage = null;
  let forgetEscape = null;
  // The focus on the toolbar may clear the selection of an editor, which still knows its passage.
  const isSelectionLost = () => Boolean(shownPassage?.range)
    && (shownPassage.isLost && toolbar.contains(document.activeElement) ? shownPassage.isLost() : getSelection().isCollapsed);
  // The browser stays silent when the passage leaves the page: `selectionchange` is for the user's changes.
  const removalObserver = new MutationObserver(() => { if (isSelectionLost() || !shownPassage.anchor.isConnected) hide(); });

  function show(passage) {
    if (!passage || !isOffered(passage)) return hide();
    shownPassage = passage;
    onShow(passage);
    toolbar.setAttribute("aria-label", passage.range ? "Selected text" : "Passage");
    if (!toolbar.isConnected) {
      attach(toolbar);
      forgetEscape = closeOnEscape(hide);
      removalObserver.observe(document.body, {childList: true, subtree: true});
    }
    putBesidePassage();
  }

  /** Puts the toolbar below its passage, or above it at the foot of the window. A passage scrolled out of its pane hides it. */
  function putBesidePassage() {
    if (!shownPassage) return;
    const passage = shownPassage, {left, top, bottom} = (passage.range || passage.anchor).getBoundingClientRect();
    const {offsetWidth: width, offsetHeight: height} = toolbar;
    const below = bottom + GAP_PX;
    const above = top - height - GAP_PX;
    // Around the last word of a selection, where the pointer is, and at the start of a tapped passage.
    const start = passage.range ? ([...passage.range.getClientRects()].at(-1)?.right ?? left) - width / 2 : left;
    pin(toolbar, {
      left: Math.max(GAP_PX, Math.min(start, document.documentElement.clientWidth - width - GAP_PX)),
      top: below + height < innerHeight ? below : above > 0 ? above : innerHeight - height - GAP_PX,
    });
    const visibleArea = clipAround(passage.anchor);
    toolbar.style.visibility = bottom <= visibleArea.top || top >= visibleArea.bottom ? "hidden" : "";
  }
  addEventListener("resize", putBesidePassage);
  // With the page itself the toolbar scrolls along, without it in a pane that scrolls by itself.
  document.addEventListener("scroll", ({target}) => { if (target !== document) putBesidePassage(); }, {passive: true, capture: true});

  function hide() {
    if (!shownPassage) return;
    shownPassage = null;
    removalObserver.disconnect();
    toolbar.remove();
    forgetEscape();
    onHide();
  }

  // Without a selection the toolbar of a tapped passage stays.
  function followSelection() {
    const passage = findSelected();
    if (passage || shownPassage?.range) show(passage);
  }

  toolbar.addEventListener("mousedown", event => event.preventDefault());
  // Safari drops the selection when the focus moves. In an editor a new one would take the focus back.
  toolbar.addEventListener("focusin", () => { if (shownPassage.range && !shownPassage.isLost) select(shownPassage.range); });
  toolbar.addEventListener("click", event => {
    const tool = event.target.closest("button")?.dataset.act;
    if (!tool) return;
    const passage = shownPassage;
    // Safari sends the keys to the field a tool opens only when the selection is cleared before the focus moves there.
    if (!isKept(tool)) {
      getSelection().removeAllRanges();
      hide();
    }
    use(tool, passage, event.detail === 0);
  });
  document.addEventListener("mouseup", event => {
    if (event.target.closest?.(".k-ui, .k-note")) return;
    setTimeout(() => {
      const clickedRange = getSelection().isCollapsed && !event.target.closest?.("a") && rangeUnder(event);
      if (clickedRange) select(clickedRange);
      followSelection();
    });
  });
  document.addEventListener("touchend", () => setTimeout(followSelection, 300));
  document.addEventListener("keyup", event => { if (event.shiftKey || event.key.startsWith("Arrow")) followSelection(); });
  document.addEventListener("selectionchange", () => { if (isSelectionLost()) hide(); });
  document.addEventListener("keydown", event => {
    // In a list of a note, Tab indents the item.
    if (event.key !== "Tab" || event.shiftKey || event.defaultPrevented || !shownPassage || toolbar.contains(document.activeElement)) return;
    event.preventDefault();
    toolbar.querySelector("button:enabled").focus();
  });

  return {element: toolbar, show, hide, passage: () => shownPassage};
}
