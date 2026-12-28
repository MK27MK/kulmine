// The menu that asks the user the reason for a change they made to the agent's work: one small field above the toast, the same
// on every screen. The focus stays in the user's work, and an empty field leaves as soon as they carry on. The reason goes to the
// collection of the user's corrections (`corrections.py`), and maintenance reads that collection.
import {addStyle, attach, closeOnEscape, post, takenAt, tellFailure, uiElement} from "/shared.js";

// The menu shows once the user's hands rest, for longer when they ignored it for the same correction.
const REST_MS = 600;
const LONG_REST_MS = 3000;
const SHOWN_MS = 10000;
const CONFIRMED_MS = 1500;
const GAP_PX = 8;
const UNDER_TITLE_ROW_PX = 64;
const MODIFIER_KEYS = ["Shift", "Alt", "Control", "Meta", "CapsLock"];

addStyle(`
  &.k-reason { position: fixed; z-index: 10085; display: flex; align-items: center; gap: 4px; width: min(300px, calc(100vw - 16px));
    min-height: 50px; padding: 4px; border: 1px solid var(--k-field); border-radius: 12px; background: var(--k-surface);
    box-shadow: 0 8px 28px rgb(0 0 0 / .18); animation: k-ui-rise 160ms var(--k-enter); }
  &.k-reason:has(input:focus-visible) { outline: 2px solid var(--k-ink); outline-offset: -1px; }
  &.k-reason input { flex: 1; min-width: 0; height: 40px; padding: 0 4px 0 12px; border: 0; border-radius: 8px; background: none; }
  &.k-reason input:focus { outline: none; }
  &.k-reason kbd { margin: 0 12px 0 0; color: var(--k-muted); opacity: 1; }
  &.k-reason button { flex: none; height: 40px; padding: 0 12px; border: 0; border-radius: 8px; background: var(--k-ink); color: var(--k-bg);
    cursor: pointer; }
  &.k-reason:focus-within kbd, &.k-reason:not(:focus-within) button { display: none; }
  &.k-reason p:not(:empty) { padding: 0 12px; }
  @media (hover: hover) and (pointer: fine) { &.k-reason button:hover { opacity: .88; } }
  @media (hover: none), (pointer: coarse) { &.k-reason kbd { display: none; } }
  @media (pointer: coarse) { &.k-reason input { height: 44px; font-size: 16px; } &.k-reason button { height: 44px; } }
  @media (prefers-reduced-motion: reduce) { &.k-reason { animation: none; } }`);

const menu = uiElement("form", "k-reason", {"aria-label": "The reason for your change"});
menu.innerHTML = `<input type="text" placeholder="Why? (optional)" aria-label="Why did you change it? Optional" autocomplete="off">
  <kbd>⌘J</kbd><button type="submit">Save</button><p role="status"></p>`;
const [field, shortcut, saveButton, confirmation] = menu.children;
const toastBox = document.querySelector(".k-ui-toast");

let asked = null;
let timer = 0;
let lastKeyAt = 0;
// The user's last action: the control they pressed, null for a click on the text, and its box or the clicked point at that moment.
// It is null after a key without a focused control.
let lastAction = null;
let focusedBefore = null;
let forgetEscape = () => {};
// The last correction whose menu the user ignored, and the last one whose menu they closed with Esc: the second never asks
// again.
let ignoredId = "", refusedId = "";

/** Asks the reason for the change with this id in the collection of corrections; an empty id takes the question away, as
 * after an undo. `placeOf()` gives the box of the changed point, null once it is off the screen; by default it is the box of the
 * user's action, the control they pressed or the point they clicked. The menu leaves that point in sight. */
export async function askReason(correctionId, placeOf = null) {
  if (menu.contains(document.activeElement)) return;
  const action = lastAction;
  await saveWritten();
  // The save failed: the reason stays in the field, beside its change.
  if (field.value.trim()) return;
  if (!correctionId || correctionId === refusedId) return close();
  asked = {correctionId, placeOf: placeOf || (() => boxOfAction(action))};
  clearTimeout(timer);
  const rest = correctionId === ignoredId ? LONG_REST_MS : REST_MS;
  timer = setTimeout(show, Math.max(0, lastKeyAt + rest - performance.now()));
}

/** The box of the control the user pressed, where it is now. A control the change took away, or a clicked point, keeps its box until
 * the window changes size. */
function boxOfAction(action) {
  if (action?.control?.checkVisibility()) return action.control.getBoundingClientRect();
  return action?.windowWidth === innerWidth ? action.box : null;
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

/** Puts the menu at the bottom of the window, above the toast and in the column of the change. Over a change at
 * that height it moves right above the change. */
function putInPlace() {
  if (!menu.isConnected) return;
  // The place of the toast at rest: it slides into it.
  const toastTop = toastBox.hasChildNodes() ? toastBox.offsetTop : Infinity;
  // The keyboard of a touch screen covers the bottom of the window.
  const {offsetTop, height: visibleHeight} = visualViewport, {left, right, depth} = takenAt("bottom");
  const menuFloorPx = Math.min(toastTop, innerHeight - depth, offsetTop + visibleHeight) - GAP_PX;
  const highestPx = menuFloorPx - menu.offsetHeight, place = asked?.placeOf();
  const isOverPlace = place && place.bottom > highestPx && place.top < menuFloorPx;
  const menuWidth = menu.offsetWidth, {clientWidth} = document.documentElement, rightBarPx = clientWidth - right;
  const centrePx = place ? (place.left + place.right) / 2 : (left + rightBarPx) / 2;
  // A change inside a bar, such as the file open over the map, keeps the menu inside that bar.
  const [roomLeft, roomRight] = right && centrePx > rightBarPx ? [rightBarPx, clientWidth] : centrePx < left ? [0, left] : [left, rightBarPx];
  const leftPx = Math.max(roomLeft + GAP_PX, Math.min(centrePx - menuWidth / 2, roomRight - GAP_PX - menuWidth));
  Object.assign(menu.style, {left: `${leftPx}px`, top: `${isOverPlace ? Math.max(UNDER_TITLE_ROW_PX, place.top - GAP_PX - menu.offsetHeight) : highestPx}px`});
}

/** Closes the menu after `delay`. A reason in the field keeps it open. */
function closeLater(delay) {
  clearTimeout(timer);
  timer = setTimeout(() => { if (!field.value.trim()) close(); }, delay);
}

/** Saves the reason in the field, when there is one, for the change asked about. */
async function saveWritten() {
  if (asked && field.value.trim() && !isConfirmed()) await save();
}

function close({isFocusReturned = false} = {}) {
  clearTimeout(timer);
  asked = null;
  field.value = "";
  if (!menu.isConnected) return;
  if (isFocusReturned && menu.contains(document.activeElement)) focusedBefore?.focus({preventScroll: true});
  forgetEscape();
  menu.remove();
}

function ignore() {
  if (menu.isConnected && asked) ignoredId = asked.correctionId;
  close();
}

const isConfirmed = () => Boolean(confirmation.textContent);

function showConfirmation(text) {
  confirmation.textContent = text;
  for (const control of [field, shortcut, saveButton]) control.hidden = Boolean(text);
}

async function save({isFocusReturned = false} = {}) {
  const reason = field.value.trim();
  if (!reason || !asked) return close({isFocusReturned});
  const {correctionId} = asked;
  clearTimeout(timer);
  try { await post("/api/corrections/explain", {id: correctionId, reason}, {keepalive: true}); }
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
menu.addEventListener("focusin", event => {
  if (!menu.contains(event.relatedTarget)) focusedBefore = event.relatedTarget;
  clearTimeout(timer);
});
menu.addEventListener("focusout", event => {
  // The user goes back to their work: the reason they wrote is saved without a click.
  if (!menu.contains(event.relatedTarget) && document.hasFocus() && !isConfirmed() && asked) save();
});
// The question waits under the pointer; the confirmation leaves in any case.
menu.addEventListener("pointerenter", () => { if (!isConfirmed()) clearTimeout(timer); });
menu.addEventListener("pointerleave", () => {
  if (asked && !isConfirmed() && !menu.contains(document.activeElement)) closeLater(SHOWN_MS);
});

document.addEventListener("pointerup", event => {
  const control = event.target.closest?.("button, a, input, [role=button]") ?? null;
  lastAction = {control, box: control?.getBoundingClientRect() ?? new DOMRect(event.clientX, event.clientY), windowWidth: innerWidth};
}, true);
document.addEventListener("pointerdown", event => {
  if (menu.isConnected && !menu.contains(event.target) && !field.value.trim()) ignore();
}, true);
document.addEventListener("keydown", event => {
  if (menu.contains(event.target) || MODIFIER_KEYS.includes(event.key)) return;
  if (event.key === "Escape" && menu.isConnected) return;
  const isCommand = event.metaKey || event.ctrlKey;
  if (isCommand && event.key.toLowerCase() === "j" && menu.isConnected && !isConfirmed()) {
    event.preventDefault();
    event.stopPropagation();
    field.focus();
    return;
  }
  const focused = document.activeElement;
  lastAction = focused && focused !== document.body ? {control: focused, box: focused.getBoundingClientRect(), windowWidth: innerWidth} : null;
  lastKeyAt = performance.now();
  // The user carries on: a written reason is saved. A key that changes the text asks again at its save.
  if (!isCommand && field.value.trim()) saveWritten();
  else if (!isCommand) ignore();
}, true);
for (const view of [window, visualViewport]) view.addEventListener("resize", putInPlace);
// A toast that shows after the menu pushes it up. The menu stays there when the toast leaves, under the pointer of a user on their way to it.
new ResizeObserver(() => { if (toastBox.hasChildNodes()) putInPlace(); }).observe(toastBox);
// A closed or reloaded page takes its reason along.
addEventListener("pagehide", saveWritten);
