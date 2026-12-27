// The menu that asks the user the reason for a change they made to the agent's work: one small field beside the changed
// point, the same on every screen. The focus stays in the user's work, and the menu leaves as soon as they carry on. The
// reason goes to the collection of the user's corrections (`corrections.py`), and maintenance reads that collection.
import {iconHTML, toolHTML} from "/actions.js";
import {addStyle, attach, closeOnEscape, hideTip, post, tellFailure, uiElement} from "/shared.js";

// The menu shows once the user's hands rest, for longer when they ignored it for the same correction.
const REST_MS = 600;
const LONG_REST_MS = 3000;
const SHOWN_MS = 10000;
const CONFIRMED_MS = 1500;
const GAP_PX = 8;
const MODIFIER_KEYS = ["Shift", "Alt", "Control", "Meta", "CapsLock"];

addStyle(`
  &.k-reason { position: fixed; z-index: 10085; display: flex; align-items: center; gap: 4px; width: min(300px, calc(100vw - 16px));
    min-height: 48px; padding: 4px; border: 1px solid var(--k-line); border-radius: 12px; background: var(--k-surface);
    box-shadow: 0 8px 28px rgb(0 0 0 / .18); animation: k-ui-rise 160ms var(--k-enter); }
  &.k-reason input { flex: 1; min-width: 0; height: 40px; padding: 0 4px 0 12px; border: 0; border-radius: 8px; background: none;
    font-size: 14px; }
  &.k-reason input:focus { outline: none; }
  &.k-reason:focus-within { border-color: var(--k-ink); }
  &.k-reason kbd { margin: 0; color: var(--k-muted); opacity: 1; }
  &.k-reason:focus-within kbd { display: none; }
  &.k-reason p { display: flex; align-items: center; gap: 8px; padding: 0 12px; }
  @media (pointer: coarse) { &.k-reason input { font-size: 16px; } &.k-reason kbd { display: none; } }
  @media (prefers-reduced-motion: reduce) { &.k-reason { animation: none; } }`);

const menu = uiElement("form", "k-reason", {"aria-label": "The reason for your change"});
menu.innerHTML = `<input type="text" placeholder="Why? (optional)" aria-label="Why did you change it? Optional" autocomplete="off">
  <kbd>⌘J</kbd>${toolHTML("read", {name: "Save the reason", key: "Enter"})}<p role="status" hidden></p>`;
const [field, shortcut, saveButton, confirmation] = menu.children;

let asked = null;
let timer = 0;
let lastKeyAt = 0;
let lastAction = new DOMRect();
let focusedBefore = null;
let forgetEscape = () => {};
// The last correction whose menu the user ignored, and the last one whose menu they closed with Esc: the second never asks
// again.
let ignoredId = "", refusedId = "";

/** Asks the reason for the change with this id in the collection of corrections; an empty id takes the question away, as
 * after an undo. For a change in a text, `placeOf()` gives the box of the changed point, null once it is off the screen, and
 * the menu shows above it: the lines below are the next ones the user reads and corrects. By default the menu shows below
 * the place of the user's action: the pointer, or the control that had the focus. */
export function askReason(correctionId, placeOf = null) {
  if (menu.contains(document.activeElement)) return;
  if (!correctionId || correctionId === refusedId) return close();
  const place = lastAction;
  asked = {correctionId, placeOf: placeOf || (() => place), isTextChange: Boolean(placeOf)};
  clearTimeout(timer);
  const rest = correctionId === ignoredId ? LONG_REST_MS : REST_MS;
  timer = setTimeout(show, Math.max(0, lastKeyAt + rest - performance.now()));
}

function show() {
  showConfirmation("");
  if (!menu.isConnected) {
    attach(menu);
    forgetEscape = closeOnEscape(() => {
      refusedId = asked?.correctionId;
      close({isFocusReturned: true});
    });
  }
  putInPlace();
  closeLater(SHOWN_MS);
}

function putInPlace() {
  if (!menu.isConnected || !asked) return;
  const place = asked.placeOf();
  if (!place || place.bottom < 0 || place.top > innerHeight) {
    // The user is writing the reason: the menu stays while its point scrolls away.
    if (!menu.contains(document.activeElement)) close();
    return;
  }
  const {offsetWidth: width, offsetHeight: height} = menu;
  const above = place.top - height - GAP_PX, below = place.bottom + GAP_PX;
  const hasRoomAbove = above >= GAP_PX, hasRoomBelow = below + height + GAP_PX <= innerHeight;
  menu.style.left = `${Math.max(GAP_PX, Math.min(place.left, document.documentElement.clientWidth - width - GAP_PX))}px`;
  menu.style.top = `${(asked.isTextChange ? hasRoomAbove : !hasRoomBelow) ? Math.max(GAP_PX, above) : below}px`;
}

function closeLater(delay) {
  clearTimeout(timer);
  timer = setTimeout(close, delay);
}

function close({isFocusReturned = false} = {}) {
  clearTimeout(timer);
  asked = null;
  field.value = "";
  if (!menu.isConnected) return;
  if (isFocusReturned && menu.contains(document.activeElement)) focusedBefore?.focus({preventScroll: true});
  forgetEscape();
  hideTip();
  menu.remove();
}

function ignore() {
  if (menu.isConnected && asked) ignoredId = asked.correctionId;
  close();
}

function showConfirmation(text) {
  confirmation.hidden = !text;
  confirmation.innerHTML = text && iconHTML("check") + text;
  for (const control of [field, shortcut, saveButton]) control.hidden = Boolean(text);
}

async function save({isFocusReturned = false} = {}) {
  const reason = field.value.trim();
  if (!reason || !asked) return close({isFocusReturned});
  const {correctionId} = asked;
  clearTimeout(timer);
  try { await post("/api/corrections/explain", {id: correctionId, reason}); }
  catch (error) { return tellFailure(error); }
  if (asked?.correctionId !== correctionId) return;
  field.value = "";
  // The confirmation shows first: the focus that leaves the field saves a reason while the field shows.
  showConfirmation("Saved for the agent");
  if (isFocusReturned) focusedBefore?.focus({preventScroll: true});
  closeLater(CONFIRMED_MS);
}

menu.addEventListener("submit", event => {
  event.preventDefault();
  save({isFocusReturned: true});
});
saveButton.addEventListener("click", () => save({isFocusReturned: true}));
menu.addEventListener("focusin", event => {
  if (!menu.contains(event.relatedTarget)) focusedBefore = event.relatedTarget;
  clearTimeout(timer);
});
menu.addEventListener("focusout", event => {
  // The user goes back to their work: the reason they wrote is saved without a click.
  if (!menu.contains(event.relatedTarget) && document.hasFocus() && confirmation.hidden && asked) save();
});
// The question waits under the pointer; the confirmation leaves in any case.
menu.addEventListener("pointerenter", () => { if (confirmation.hidden) clearTimeout(timer); });
menu.addEventListener("pointerleave", () => {
  if (asked && confirmation.hidden && !menu.contains(document.activeElement)) closeLater(SHOWN_MS);
});

document.addEventListener("pointerup", event => { lastAction = new DOMRect(event.clientX, event.clientY); }, true);
document.addEventListener("pointerdown", event => {
  if (menu.isConnected && !menu.contains(event.target) && !field.value.trim()) ignore();
}, true);
document.addEventListener("keydown", event => {
  if (menu.contains(event.target) || MODIFIER_KEYS.includes(event.key)) return;
  if (event.key === "Escape" && menu.isConnected) return;
  const isCommand = event.metaKey || event.ctrlKey;
  if (isCommand && event.key.toLowerCase() === "j" && menu.isConnected && confirmation.hidden) {
    event.preventDefault();
    event.stopPropagation();
    field.focus();
    return;
  }
  lastAction = document.activeElement?.getBoundingClientRect() ?? lastAction;
  lastKeyAt = performance.now();
  // The user carries on. A key that changes the text asks again at its save.
  if (!isCommand) ignore();
}, true);
addEventListener("scroll", putInPlace, {passive: true, capture: true});
addEventListener("resize", putInPlace);
