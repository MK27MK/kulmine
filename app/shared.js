// The pieces kulmine's scripts share on every page and on the home page: styles that hold inside any page, a request to
// the web app, the icons, one side panel, one toast, one tooltip and one order in which Esc closes them.

/** Adds the styles of kulmine's own elements: `rules` nest in `.k-ui`, with the weight of an id, so that a page's rules
 * for its buttons and links stay out of them. `others` are the rules that cannot nest, like `@keyframes`. */
export function addStyle(rules, others = "") {
  const style = document.createElement("style");
  style.textContent = `:is(.k-ui, #k-ui) { ${rules} }\n${others}`;
  document.head.append(style);
}

// The colours are the page's own tokens, else neutral ones that follow its light or dark scheme.
addStyle(`
  all: revert; box-sizing: border-box; letter-spacing: normal; text-align: left;
  color: var(--k-ink); font: 14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif;
  /* Select All takes the words of the page alone: at kulmine's before the body it would even stop. */
  -webkit-user-select: none; user-select: none;
  :where(h2, h3, p, ul, li, a, button, input, textarea, section, header, div, span, kbd) {
    all: revert; box-sizing: border-box; margin: 0; padding: 0; color: inherit; font: inherit; letter-spacing: inherit; }
  :where(ul) { list-style: none; }
  svg { display: block; width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round;
    stroke-linejoin: round; }
  svg.k-ui-solid { fill: currentColor; stroke: none; }
  svg * { fill: inherit; stroke: inherit; }
  &:focus-visible, :focus-visible { outline: 2px solid var(--k-ink); outline-offset: 2px; }
  ::placeholder { color: var(--k-muted); opacity: 1; }

  .k-ui-icon { position: relative; flex: none; display: grid; place-items: center; width: 40px; height: 40px; border: 0;
    border-radius: 8px; background: none; cursor: pointer; }
  .k-ui-icon:disabled { opacity: .4; cursor: default; }
  .k-ui-icon:active:not(:disabled) { transform: scale(.96); }
  @media (hover: hover) and (pointer: fine) {
    .k-ui-icon:hover:not(:disabled) { background: color-mix(in srgb, currentColor 10%, transparent); transition: background-color 120ms; }
  }

  /* 9999 is the highest layer in common use: above it a page's own header leaves the panel's Close button free. */
  &.k-ui-panel { position: fixed; top: 0; right: 0; bottom: 0; z-index: 10060; width: min(400px, 100vw); display: flex;
    flex-direction: column; background: var(--k-bg); border-left: 1px solid var(--k-line); box-shadow: -12px 0 32px rgb(0 0 0 / .16);
    -webkit-user-select: text; user-select: text; }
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

  &.k-ui-toast { position: fixed; z-index: 10075; width: fit-content; margin: 0 auto; display: flex; align-items: center; gap: 12px;
    min-height: 48px; padding: 4px 4px 4px 16px; border-radius: 12px; background: var(--k-ink); color: var(--k-bg);
    animation: k-ui-rise 200ms var(--k-enter); }
  &.k-ui-toast:empty { display: none; }
  &.k-ui-toast span:only-child { padding-right: 12px; }
  &.k-ui-toast button { flex: none; height: 40px; padding: 0 12px; border: 0; border-radius: 8px; cursor: pointer;
    background: color-mix(in srgb, currentColor 16%, transparent); }
  &.k-ui-toast button:focus-visible { outline-color: var(--k-bg); outline-offset: -4px; }

  @media (pointer: coarse) { .k-ui-icon { width: 44px; height: 44px; } }
  @media (prefers-reduced-motion: reduce) { &.k-ui-tip.k-ui-first, &.k-ui-toast { animation: none; } }
  [hidden] { display: none !important; }
  @media print { & { display: none !important; } }`, `
  :root { --k-bg: var(--bg, light-dark(#f7f7f7, #17181b)); --k-surface: var(--surface, light-dark(#fff, #222327));
    --k-ink: var(--ink, var(--fg, light-dark(#161a22, #ecebe6))); --k-muted: var(--muted, light-dark(#5b6372, #a4a6ab));
    --k-line: var(--line, light-dark(#d9dde4, #35373c)); --k-accent: var(--accent, light-dark(#2563eb, #8ab4f8));
    --k-enter: cubic-bezier(0.32, 0.72, 0, 1); }
  @keyframes k-ui-appear { from { opacity: 0; } }
  @keyframes k-ui-rise { from { opacity: 0; transform: translateY(8px); } }`);

export const escapeHtml = text => String(text ?? "").replace(/[&<>"']/g,
  character => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[character]);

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
 * app is not running. An answer without content, for a version the screen already has, is null. */
async function answerTo(path, options) {
  const response = await fetch(path, options).catch(() => { throw new Error("kulmine's web app is not running"); });
  if (response.status === 204) return null;
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error(answer.error || `the web app answered ${response.status}`), {answer});
  return answer;
}

/** Reads from the web app. */
export const read = path => answerTo(path, {cache: "no-store"});

/** Writes to the web app. */
export const post = (path, body, options = {}) => answerTo(path, {method: "POST",
  headers: {"Content-Type": "application/json", "X-Kulmine-App": "1"}, body: JSON.stringify(body), ...options});

// ---- Icons.
const PATHS = {
  comment: "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z",
  later: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7.5V12l3 2",
  marked: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm-1 5h2v4.5l3 2-1.1 1.7-3.9-2.6z",
  note: "M14 3H6.5A1.5 1.5 0 0 0 5 4.5v15A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V8zM14 3v5h5M12 11.5v6M9 14.5h6",
  read: "m5 12.5 4.5 4.5L19 7.5",
  save: "M6 3.5h12v17l-6-4.6-6 4.6z",
  back: "M19 12H5m6-6-6 6 6 6",
  previous: "m15 18-6-6 6-6",
  next: "m9 18 6-6-6-6",
  list: "M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01",
  close: "M6 6l12 12M18 6 6 18",
};
export const icon = name =>
  `<svg viewBox="0 0 24 24" aria-hidden="true"${name === "marked" ? ' class="k-ui-solid"' : ""}><path fill-rule="evenodd" d="${PATHS[name]}"/></svg>`;

/** The HTML of an icon button: `label` is its tooltip and its name for a screen reader, `shortcut` its key, `popup` its
 * `aria-haspopup`. */
export const iconButton = (name, label, {shortcut = "", popup = ""} = {}) =>
  `<button type="button" class="k-ui-icon" data-act="${name}" aria-label="${escapeHtml(label)}" data-tip="${escapeHtml(label)}"`
  + `${shortcut && ` data-key="${escapeHtml(shortcut)}"`}${popup && ` aria-haspopup="${popup}"`}>${icon(name)}</button>`;

/** Shows on the clock button of a passage whether the passage is marked for later. */
export function showMark(button, isMarked) {
  button.innerHTML = icon(isMarked ? "marked" : "later");
  button.setAttribute("aria-pressed", String(isMarked));
  button.dataset.tip = isMarked ? "Remove the mark" : "Mark for later";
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
  // The sidebar of the projects moves the page, and the middle of the page, to the right.
  const pageStart = parseFloat(getComputedStyle(document.documentElement).paddingLeft);
  const taken = {left: 0, right: 0, depth: 0};
  // The box with the page's news, `.k-news`, rises above kulmine's strip by itself.
  for (const pageBar of document.body.querySelectorAll(":not(.k-news)")) {
    if (getComputedStyle(pageBar).position !== "fixed" || !pageBar.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
    const {left, top, right, bottom, width} = pageBar.getBoundingClientRect();
    const [nearEdgeOffset, farEdgeOffset] = edge === "top" ? [top, bottom] : [innerHeight - bottom, innerHeight - top];
    if (nearEdgeOffset >= BAR_PX || farEdgeOffset <= 0 || !width) continue;
    // A bar in the middle of the page, like the app's dock, leaves its sides too small to use.
    const isCentred = Math.abs(left + right - pageStart - clientWidth) < BAR_PX;
    if (width > clientWidth / 2 || isCentred) taken.depth = Math.max(taken.depth, farEdgeOffset < innerHeight / 2 ? farEdgeOffset : 0);
    else if (left + right > clientWidth) taken.right = Math.max(taken.right, clientWidth - left);
    else taken.left = Math.max(taken.left, right);
  }
  return taken;
}

// ---- The side panel: one at a time, opened by the button `opener`.
let panel = null;

/** Opens the panel under `title` and returns its element; `onClose` runs when it closes, for any reason. */
export function openPanel({title, opener, onClose}) {
  closePanel();
  const element = uiElement("aside", "k-ui-panel", {"aria-label": title});
  element.innerHTML = `<header class="k-ui-head"><h2>${escapeHtml(title)}</h2>${iconButton("close", "Close", {shortcut: "Esc"})}</header>`;
  const closeAndReturn = () => closePanel({isFocusReturned: true});
  element.querySelector("button").addEventListener("click", closeAndReturn);
  attach(element);
  opener.setAttribute("aria-expanded", "true");
  panel = {element, opener, onClose, forgetEscape: closeOnEscape(closeAndReturn)};
  return element;
}

export function closePanel({isFocusReturned = false} = {}) {
  if (!panel) return;
  const {element, opener, onClose, forgetEscape} = panel;
  panel = null;
  forgetEscape();
  element.remove();
  opener.setAttribute("aria-expanded", "false");
  if (isFocusReturned) opener.focus({preventScroll: true});
  onClose?.();
}

// ---- The toast.
const TOAST_MS = 6000;
const toastBox = uiElement("div", "k-ui-toast", {role: "status"});
let toastTimer = 0;
let undoOfToast = null;

/** Tells the user about a change. While the toast shows, its button and ⌘Z run `undo`, which takes the change back. Returns
 * a function that hides this toast. */
export function toast(text, undo = null) {
  const message = document.createElement("span");
  message.textContent = text;
  toastBox.replaceChildren(message);
  undoOfToast = undo;
  if (undo) {
    toastBox.insertAdjacentHTML("beforeend", '<button type="button">Undo<kbd>⌘Z</kbd></button>');
    toastBox.querySelector("button").addEventListener("click", undoToast);
  }
  // The strip of the marks gives in `--k-dock` the height it reaches, the page's own bars included.
  const {left, right, depth} = takenAt("bottom");
  Object.assign(toastBox.style, {left: `${left + 8}px`, right: `${right + 8}px`, bottom: `calc(16px + var(--k-dock, ${depth}px))`});
  if (!toastBox.isConnected) attach(toastBox);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hideToast, TOAST_MS);
  return () => { if (message.isConnected) hideToast(); };
}

/** Tells the user that a write to the page's store failed. */
export const tellFailure = error => toast(`Not saved: ${error.message}`);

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
  if (!isUndo || !undoOfToast || event.defaultPrevented || event.target.closest?.("input, textarea, [contenteditable]")) return;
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
  if (!control.isConnected || !control.dataset.tip) return;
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

document.addEventListener("pointerover", event => {
  const control = event.pointerType === "touch" ? null : event.target.closest?.("[data-tip]");
  if (!control) return hideTip();
  if (control === tipOwner && tip.isConnected) return;
  clearTimeout(tipTimer);
  const isFirst = isFirstTip();
  tipTimer = setTimeout(() => showTip(control, isFirst), isFirst && !tipBarOf(control) ? TIP_DELAY_MS : 0);
});
document.addEventListener("pointerdown", hideTip);
document.addEventListener("focusin", event => { if (event.target.matches("[data-tip]:focus-visible")) showTip(event.target); });
document.addEventListener("focusout", hideTip);
document.addEventListener("scroll", hideTip, {passive: true, capture: true});
