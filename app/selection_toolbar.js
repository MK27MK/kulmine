// The toolbar of a selected text, below its last line: the user selects a passage and presses one of its tools.
import {addStyle, attach, closeOnEscape, uiElement} from "/shared.js";
import {pin, selectedPassage} from "/passages.js";

addStyle(`
  &.k-toolbar { position: absolute; z-index: 10070; display: flex; padding: 4px; border-radius: 12px; background: var(--k-ink);
    color: var(--k-bg); box-shadow: 0 8px 28px rgb(0 0 0 / .22); }
  &.k-toolbar :focus-visible { outline-color: var(--k-bg); outline-offset: -4px; }`);

export const select = range => getSelection().setBaseAndExtent(range.startContainer, range.startOffset, range.endContainer, range.endOffset);

/** Shows the toolbar on every selection from now on. `buttons` is its HTML, and `use(tool, passage, isByKey)` runs on a press.
 * `onShow(passage)` runs before it shows, `rangeAt(x, y)` gives the text that a click at a point selects, `isKept(tool)`
 * tells a tool that leaves the text selected, and `isOffered(passage)` a text the toolbar is for. */
export function startSelectionToolbar({buttons, use, onShow = () => {}, rangeAt = () => null, isKept = () => false, isOffered = () => true}) {
  const toolbar = uiElement("div", "k-toolbar", {role: "toolbar", "aria-label": "Selected text"});
  toolbar.innerHTML = buttons;
  let selected = null;
  let forgetEscape = null;
  // The browser stays silent when the selected text leaves the page: `selectionchange` is for the user's changes.
  const removalObserver = new MutationObserver(() => { if (getSelection().isCollapsed) hide(); });

  function show(passage) {
    if (!passage || !isOffered(passage)) return hide();
    selected = passage;
    onShow(passage);
    if (!toolbar.isConnected) {
      attach(toolbar);
      forgetEscape = closeOnEscape(hide);
      removalObserver.observe(document.body, {childList: true, subtree: true});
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

  function hide() {
    if (!selected) return;
    selected = null;
    removalObserver.disconnect();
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
      const clickedRange = getSelection().isCollapsed && !event.target.closest?.("a") && rangeAt(event.clientX, event.clientY);
      if (clickedRange) select(clickedRange);
      show(selectedPassage());
    });
  });
  document.addEventListener("touchend", () => setTimeout(() => show(selectedPassage()), 300));
  document.addEventListener("keyup", event => { if (event.shiftKey || event.key.startsWith("Arrow")) show(selectedPassage()); });
  document.addEventListener("selectionchange", () => { if (selected && getSelection().isCollapsed) hide(); });
  document.addEventListener("keydown", event => {
    if (event.key !== "Tab" || event.shiftKey || !selected || toolbar.contains(document.activeElement)) return;
    event.preventDefault();
    toolbar.querySelector("button").focus();
  });

  return {element: toolbar, show, passage: () => selected};
}
