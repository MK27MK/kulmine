// The pieces kulmine's scripts share on every page and on the Pages screen: styles that hold inside any page, a request to
// the web app, one side panel, one toast, one tooltip and one order in which Esc closes them. The icons and the names of the
// actions are in actions.js.
import {ACTIONS, drawTools, escapeHtml, iconHTML, iconUrl, rich, toolHTML} from "/actions.js";
export {escapeHtml};

/** Adds the styles of kulmine's own elements: `rules` nest in `.k-ui`, with the weight of an id, so that a page's rules
 * for its buttons and links stay out of them. `others` are the rules that cannot nest, like `@keyframes`. */
export function addStyle(rules, others = "") {
  const style = document.createElement("style");
  style.textContent = `:is(.k-ui, #k-ui) { ${rules} }\n${others}`;
  document.head.append(style);
}

/** The look of a tool, an icon alone: 40 px to press, 44 on a touch screen, around an icon of 20. */
const TOOL_STYLE = `
  .k-tool { position: relative; flex: none; display: inline-grid; place-items: center; width: 40px; height: 40px; padding: 0; border: 0;
    border-radius: 8px; background: none; color: var(--k-tool-ink, inherit); text-decoration: none; cursor: pointer; }
  .k-tool svg { display: block; width: 20px; height: 20px; max-width: none; margin: 0; fill: none; stroke: currentColor; stroke-width: 1.5px;
    stroke-linecap: round; stroke-linejoin: round; }
  .k-tool svg * { fill: inherit; stroke: inherit; stroke-width: inherit; vector-effect: non-scaling-stroke; }
  .k-tool svg.k-solid { fill: currentColor; stroke: none; }
  .k-tool:disabled { opacity: .4; cursor: default; }
  .k-tool:active:not(:disabled) { transform: scale(.96); }
  .k-tool[data-count]::after { content: attr(data-count); position: absolute; top: 2px; right: 0; box-sizing: border-box; min-width: 16px; padding: 0 4px;
    border-radius: 8px; background: var(--k-ink); color: var(--k-bg); font: 500 11px/16px system-ui, sans-serif; text-align: center; white-space: nowrap; }
  /* A badge with a word stands over the icon, which stays in sight. */
  .k-tool[data-count$="new"]::after { top: -4px; right: -4px; }
  @media (hover: hover) and (pointer: fine) {
    .k-tool:hover:not(:disabled) { background: color-mix(in srgb, currentColor 10%, transparent); color: inherit; transition: background-color var(--k-fast); } }
  @media (pointer: coarse) { .k-tool { width: 44px; height: 44px; } }`;

/** A window where the side panel leaves no useful room beside it, so the panel covers the page. */
const NARROW_WINDOW = "(max-width: 480px)";

// The colours are the page's own tokens, else neutral ones that follow its light or dark scheme.
addStyle(`
  all: revert; box-sizing: border-box; letter-spacing: normal; text-align: left; --k-tool-ink: currentColor;
  color: var(--k-ink); font: 14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif;
  /* Select All takes the words of the page alone: at kulmine's before the body it would even stop. */
  -webkit-user-select: none; user-select: none;
  /* A drawn markdown (.k-markdown) keeps the styles of its own renderer, note_document.js. */
  :where(:is(h2, h3, p, ul, li, a, button, input, textarea, section, header, div, span, kbd):not(.k-markdown, .k-markdown *)) {
    all: revert; box-sizing: border-box; margin: 0; padding: 0; color: inherit; font: inherit; letter-spacing: inherit; }
  :where(ul) { list-style: none; }
  svg { display: block; width: 20px; height: 20px; max-width: none; margin: 0; fill: none; stroke: currentColor; stroke-width: 1.5px;
    stroke-linecap: round; stroke-linejoin: round; }
  svg.k-solid { fill: currentColor; stroke: none; }
  svg * { fill: inherit; stroke: inherit; stroke-width: inherit; vector-effect: non-scaling-stroke; }
  &:focus-visible, :focus-visible { outline: 2px solid var(--k-ink); outline-offset: 2px; }
  ::placeholder { color: var(--k-muted); opacity: 1; }

  ${TOOL_STYLE}

  /* 9999 is the highest layer in common use: above it a page's own header leaves the panel's Close button free. */
  &.k-ui-panel { position: fixed; top: 0; right: 0; bottom: 0; z-index: 10060; width: 400px; display: flex;
    flex-direction: column; background: var(--k-bg); border-left: 1px solid var(--k-line); box-shadow: -12px 0 32px rgb(0 0 0 / .16);
    -webkit-user-select: text; user-select: text; }
  @media ${NARROW_WINDOW} { &.k-ui-panel { width: 100vw; border-left: 0; } }
  .k-ui-head { display: flex; align-items: center; justify-content: space-between; padding: 8px 8px 8px 16px;
    border-bottom: 1px solid var(--k-line); }
  .k-ui-head h2 { font-size: 16px; font-weight: 600; text-wrap: balance; }
  .k-ui-list { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain; padding: 16px; display: flex;
    flex-direction: column; gap: 12px; }
  .k-ui-empty { color: var(--k-muted); }

  &.k-ui-tip { position: fixed; z-index: 10080; padding: 4px 8px; border-radius: 6px; background: var(--k-ink); color: var(--k-bg);
    font-size: 12px; line-height: 16px; white-space: nowrap; pointer-events: none; }
  &.k-ui-tip.k-ui-first { animation: k-ui-appear 125ms var(--k-enter); }
  kbd { margin-left: 8px; font: 12px/1 system-ui, sans-serif; opacity: .7; }
  code { font: 13px/20px ui-monospace, Menlo, monospace; }

  &.k-ui-toast { position: fixed; z-index: 10075; width: fit-content; margin: 0 auto; display: flex; align-items: center; gap: 12px;
    max-width: calc(100vw - 16px); }
  /* The region stays on the page while it is empty: a screen reader tells only the changes of a region it already knows. */
  &.k-ui-toast:not(:empty) { min-height: 48px; padding: 4px 4px 4px 16px; border: 1px solid transparent; border-radius: 12px;
    background: var(--k-ink); color: var(--k-bg); animation: k-ui-rise 200ms var(--k-enter); }
  &.k-ui-toast span:only-child { padding-right: 12px; }
  &.k-ui-toast button { flex: none; height: 40px; padding: 0 12px; border: 0; border-radius: 8px; cursor: pointer;
    background: color-mix(in srgb, currentColor 16%, transparent); }
  &.k-ui-toast button:focus-visible { outline-color: var(--k-bg); outline-offset: -4px; }
  @media (hover: none), (pointer: coarse) { &.k-ui-toast button { height: 44px; } &.k-ui-toast kbd { display: none; } }

  @media (prefers-reduced-motion: reduce) { &.k-ui-tip.k-ui-first, &.k-ui-toast:not(:empty) { animation: none; } }
  @media (forced-colors: active) { &.k-ui-tip { border: 1px solid; } .k-tool[aria-pressed="true"] { background: Highlight; color: HighlightText; } }
  [hidden] { display: none !important; }
  @media print { & { display: none !important; } }`, `
  :root { --k-bg: var(--bg, light-dark(#f7f7f7, #17181b)); --k-surface: var(--surface, light-dark(#fff, #222327));
    --k-ink: var(--ink, var(--fg, light-dark(#161a22, #ecebe6))); --k-muted: var(--muted, light-dark(#5b6372, #a4a6ab));
    --k-line: var(--line, light-dark(#d9dde4, #35373c)); --k-field: var(--field, light-dark(#858b97, #75787e)); --k-accent: var(--accent, light-dark(#2563eb, #8ab4f8));
    --k-enter: cubic-bezier(0.32, 0.72, 0, 1); --k-fast: 120ms; }
  @media (prefers-reduced-motion: reduce) { :root { --k-fast: 0s; } }
  ${TOOL_STYLE}
  /* The browser draws a blue cross in a search field: this is the app's own icon, 40 px wide to press, 44 on a touch screen. */
  :is(.searchbox, .k-ui) [type="search"]::-webkit-search-cancel-button { appearance: none; -webkit-appearance: none; width: 40px; height: 38px;
    margin: 0; background: var(--k-muted); mask: ${iconUrl("close")} center / 16px no-repeat; cursor: pointer; }
  @media (hover: hover) and (pointer: fine) { :is(.searchbox, .k-ui) [type="search"]::-webkit-search-cancel-button:hover { background: var(--k-ink); } }
  @media (pointer: coarse) { :is(.searchbox, .k-ui) [type="search"]::-webkit-search-cancel-button { width: 44px; } }
  @media (forced-colors: active) { :is(.searchbox, .k-ui) [type="search"]::-webkit-search-cancel-button { background: CanvasText; forced-color-adjust: none; } }
  @keyframes k-ui-appear { from { opacity: 0; } }
  @keyframes k-ui-rise { from { opacity: 0; transform: translateY(8px); } }`);

/** An element of kulmine's on the page, out of reach of the page's styles. */
export function uiElement(tag, className, attributes = {}) {
  const element = document.createElement(tag);
  element.className = `k-ui ${className}`;
  // The page checks count the page's own font sizes only.
  element.dataset.uiIgnore = "type";
  for (const [name, text] of Object.entries(attributes)) element.setAttribute(name, text);
  return element;
}

/** Puts elements of kulmine's on the page, after its body: inside it the page's layout would move them, and they would
 * change the page's layout. */
export const attach = (...elements) => document.documentElement.append(...elements);

/** The answer of the web app to a request. A failure carries the reason the app gives, with its whole `answer`, or that the
 * app is not running. A message may hold `code`, which `rich` draws. An answer without content, for a version the screen already
 * has, is null. */
async function answerTo(path, options) {
  const response = await fetch(path, options).catch(() => { throw new Error("kulmine's web app is not running. Run `kulmine open` in a terminal."); });
  if (response.status === 204) return null;
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error(answer.error || `kulmine's web app failed with error ${response.status}.`), {answer});
  return answer;
}

/** Reads from the web app. */
export const read = path => answerTo(path, {cache: "no-store"});

/** Writes to the web app. */
export const post = (path, body, options = {}) => answerTo(path, {method: "POST",
  headers: {"Content-Type": "application/json", "X-Kulmine-App": "1"}, body: JSON.stringify(body), ...options});

// ---- The mark for later.
/** Shows on the clock button of a passage whether the passage is marked for later. */
export function showMark(button, isMarked) {
  const actionName = ACTIONS[isMarked ? "read" : "later"].name;
  button.innerHTML = iconHTML(isMarked ? "marked" : "later");
  button.setAttribute("aria-label", actionName);
  button.dataset.tip = actionName;
}

// ---- Esc closes the surface opened last.
const closers = [];

/** Runs `close` on Esc until the returned function is called, which each surface does as it closes. */
export function closeOnEscape(close) {
  closers.push(close);
  return () => { if (closers.includes(close)) closers.splice(closers.indexOf(close), 1); };
}

document.addEventListener("keydown", event => {
  if (event.key !== "Escape" || !closers.length) return;
  event.preventDefault();
  closers.at(-1)();
});

// ---- The bars of the page itself: a header, a sidebar or some buttons that stay in the window while the page scrolls.
// The height of kulmine's own bar.
const BAR_PX = 48;

/** The pixels the page's own bars take at the `edge` of the window, "top" or "bottom": `{left, right, depth}`, from the
 * sides and from the edge. A layer that fills the window counts for nothing, because it leaves no free part. */
export function takenAt(edge) {
  const {clientWidth} = document.documentElement;
  // The sidebar of the projects moves the page, and the middle of the page, to the right. The dock stays in the middle of the window.
  const pageStart = parseFloat(getComputedStyle(document.documentElement).paddingLeft);
  const taken = {left: 0, right: 0, depth: 0};
  // The box with the page's news, `.k-news`, rises above kulmine's strip by itself, and a tooltip moves out of the way of the toast.
  for (const pageBar of document.body.querySelectorAll(":not(.k-news, [role=tooltip])")) {
    // A row of buttons can stick to the bottom of a scrolled text, as the decisions on a note do. A heading that sticks to the top
    // only passes there.
    const {position, bottom: bottomOffset} = getComputedStyle(pageBar), isAtBottom = position === "sticky" && bottomOffset !== "auto";
    const isBar = position === "fixed" || edge === "bottom" && isAtBottom;
    if (!isBar || !pageBar.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
    const {left, top, right, bottom, width} = pageBar.getBoundingClientRect();
    const [nearEdgeOffset, farEdgeOffset] = edge === "top" ? [top, bottom] : [innerHeight - bottom, innerHeight - top];
    if (nearEdgeOffset >= BAR_PX || farEdgeOffset <= 0 || !width) continue;
    // A bar in the middle of the page, like the app's dock, leaves its sides too small to use.
    const isCentred = [0, pageStart].some(start => Math.abs(left + right - start - clientWidth) < BAR_PX);
    if (width > clientWidth / 2 || isCentred) taken.depth = Math.max(taken.depth, farEdgeOffset < innerHeight / 2 ? farEdgeOffset : 0);
    else if (left + right > clientWidth) taken.right = Math.max(taken.right, clientWidth - left);
    else taken.left = Math.max(taken.left, right);
  }
  return taken;
}

// ---- The side panel: one at a time, opened by the button `opener`.
let panel = null;

// The keys and a screen reader skip a page the panel covers.
const narrowWindow = matchMedia(NARROW_WINDOW);
const disableCoveredPage = () => { document.body.inert = Boolean(panel) && narrowWindow.matches; };
narrowWindow.addEventListener("change", disableCoveredPage);

/** Opens the panel under `title` and returns its element; `onClose` runs when it closes, for any reason. */
export function openPanel({title, opener, onClose}) {
  closePanel();
  const focusedBefore = document.activeElement;
  const element = uiElement("aside", "k-ui-panel", {"aria-label": title});
  element.innerHTML = `<header class="k-ui-head"><h2>${escapeHtml(title)}</h2>${toolHTML("close")}</header>`;
  const closeAndReturn = () => closePanel({isFocusReturned: true});
  element.querySelector("button").addEventListener("click", closeAndReturn);
  attach(element);
  opener.setAttribute("aria-expanded", "true");
  panel = {element, opener, focusedBefore, onClose, forgetEscape: closeOnEscape(closeAndReturn)};
  disableCoveredPage();
  return element;
}

export function closePanel({isFocusReturned = false} = {}) {
  if (!panel) return;
  const {element, opener, focusedBefore, onClose, forgetEscape} = panel;
  panel = null;
  disableCoveredPage();
  forgetEscape();
  element.remove();
  opener.setAttribute("aria-expanded", "false");
  // A narrow window hides some openers with the list they belong to.
  if (isFocusReturned) (opener.checkVisibility() ? opener : focusedBefore)?.focus({preventScroll: true});
  onClose?.();
}

/** Whether a key goes to a field with a text, which types it or undoes its own typing. */
export const isInTextField = ({target}) => Boolean(target.closest?.("input:not([type=radio], [type=checkbox]), textarea, [contenteditable]"));

// ---- The toast.
const TOAST_MS = 6000;
const toastBox = uiElement("div", "k-ui-toast", {role: "status"});
attach(toastBox);
let toastTimer = 0;
let undoOfToast = null;

/** Tells the user about a change. While the toast shows, its button and ⌘Z run `undo`, which takes the change back. Returns
 * a function that hides this toast. */
export function toast(text, undo = null) {
  const message = document.createElement("span");
  message.innerHTML = rich(text);
  toastBox.replaceChildren(message);
  undoOfToast = undo;
  if (undo) {
    toastBox.insertAdjacentHTML("beforeend", '<button type="button">Undo<kbd>⌘Z</kbd></button>');
    toastBox.querySelector("button").addEventListener("click", undoToast);
  }
  placeToast();
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hideToast, TOAST_MS);
  return () => { if (message.isConnected) hideToast(); };
}

/** Puts the toast above the page's own bars, whose size changes with the window. */
function placeToast() {
  if (!toastBox.hasChildNodes()) return;
  // The strip of the marks gives in `--k-dock` the height it reaches, the page's own bars included.
  const {left, right, depth} = takenAt("bottom");
  Object.assign(toastBox.style, {left: `${left + 8}px`, right: `${right + 8}px`, bottom: `calc(16px + var(--k-dock, ${depth}px))`});
}
addEventListener("resize", placeToast);

/** Opens the address of a link in a new tab, except one that runs code. A browser opens no file from a web page, but a page of this
 * project has an address in the web app too, at the same place of the page. */
export async function openAddress(address) {
  const {protocol, hash} = new URL(address, location.href);
  if (["javascript:", "data:", "vbscript:"].includes(protocol)) throw new Error("This link runs code, so it stays closed.");
  if (protocol !== "file:") return void open(address, "_blank", "noopener");
  const file = address.slice(0, address.length - hash.length), [, folder, path] = file.match(/\/\.kulmine\/(pages|local)\/(.+)/) ?? [];
  const page = path && (folder === "local" ? `@local/${path}` : path);
  const response = page && await fetch(`/api/page-data?page=${page}`).catch(() => null);
  if (!response?.ok || (await response.json()).file !== file) throw new Error("The browser blocks a web page from opening a local file.");
  open(`/pages/${page}${hash}`, "_blank", "noopener");
}

/** Tells the user that a write to the page's store failed. */
export const tellFailure = error => toast(`Not saved. ${error.message}`);

export function hideToast() {
  clearTimeout(toastTimer);
  toastBox.replaceChildren();
  undoOfToast = null;
}

function undoToast() {
  const undo = undoOfToast;
  hideToast();
  undo();
}

document.addEventListener("keydown", event => {
  const isUndo = (event.metaKey || event.ctrlKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === "z";
  // The undo of a text field, and the page's own undo, come first.
  if (!isUndo || !undoOfToast || event.defaultPrevented || isInTextField(event)) return;
  event.preventDefault();
  undoToast();
});

// ---- The tooltip of a control with `data-tip`, and with its shortcut in `data-key`. The first of a group waits; the ones
// after it show at once.
const TIP_DELAY_MS = 400;
const tip = uiElement("div", "k-ui-tip", {role: "tooltip"});
let tipOwner = null;
let tipTimer = 0;
let lastTipAt = -Infinity;
const isFirstTip = () => !tip.isConnected && performance.now() - lastTipAt > TIP_DELAY_MS;
// A bar of icons without words, marked `data-tip-bar`: its tooltips never wait, and they show outside the whole bar.
const tipBarOf = control => control.closest("[data-tip-bar]");

function showTip(control, isAnimated = false) {
  clearTimeout(tipTimer);
  // The menu or the window the control has opened takes the place of its tooltip.
  const isOpen = control.matches('[aria-haspopup][aria-expanded="true"]');
  if (!control.isConnected || !control.dataset.tip || isOpen) return;
  tip.classList.toggle("k-ui-first", isAnimated);
  tipOwner = control;
  tip.innerHTML = escapeHtml(control.dataset.tip) + (control.dataset.key ? `<kbd>${escapeHtml(control.dataset.key)}</kbd>` : "");
  attach(tip);
  const box = control.getBoundingClientRect();
  const right = document.documentElement.clientWidth - tip.offsetWidth - 8;
  tip.style.left = `${Math.max(8, Math.min(right, box.left + box.width / 2 - tip.offsetWidth / 2))}px`;
  const {top: barTop, bottom: barBottom} = (tipBarOf(control) || control).getBoundingClientRect();
  const below = barBottom + 4;
  tip.style.top = `${below + tip.offsetHeight > innerHeight - 8 ? barTop - tip.offsetHeight - 4 : below}px`;
}

export function hideTip() {
  clearTimeout(tipTimer);
  if (tip.isConnected) lastTipAt = performance.now();
  tip.remove();
}

// The point of the last click: a control drawn there after the click stays without its tooltip until the pointer moves.
let clickedPoint = null;
let isLastInputKey = false;

document.addEventListener("pointerover", event => {
  const control = event.pointerType === "touch" ? null : event.target.closest?.("[data-tip]");
  if (!control) return hideTip();
  if (clickedPoint?.x === event.clientX && clickedPoint.y === event.clientY) return;
  if (control === tipOwner && tip.isConnected) return;
  clearTimeout(tipTimer);
  const isFirst = isFirstTip();
  tipTimer = setTimeout(() => showTip(control, isFirst), isFirst && !tipBarOf(control) ? TIP_DELAY_MS : 0);
});
document.addEventListener("pointerdown", event => {
  clickedPoint = {x: event.clientX, y: event.clientY};
  isLastInputKey = false;
  hideTip();
}, true);
document.addEventListener("keydown", () => { isLastInputKey = true; }, true);
// A control that a screen focuses by itself, as when it opens a file, says its name to a screen reader alone.
document.addEventListener("focusin", event => { if (isLastInputKey && event.target.matches("[data-tip]:focus-visible")) showTip(event.target); });
document.addEventListener("focusout", hideTip);
document.addEventListener("scroll", hideTip, {passive: true, capture: true});
addEventListener("resize", hideTip);

drawTools(document);
