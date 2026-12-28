// Loads a screen or a page again once an update has changed the web app, so that the user always works with its current code.
// The reload waits while the user writes, selects a text or has a menu open, and it keeps the scrolled positions.
// kulmine's desktop app asks here for unsaved text and for the positions before it restarts (`Windows.swift`).
import {isInTextField, read} from "/shared.js";

const CHECK_MS = 60_000;
// The next check while an update waits for the user to finish.
const RETRY_MS = 3_000;
// The time a screen has to draw the content that a scrolled position needs.
const RETURN_MS = 3_200;
const FRAME_MS = 16;
const PLACE_KEY = "kulmine.place";
const desktopApp = window.webkit?.messageHandlers?.kulmine;
const isPage = location.pathname.startsWith("/pages/");
const TEXT_FIELDS = "input:not([type=radio], [type=checkbox]), textarea";
// The fields of a note on the KB screen save their text by themselves.
const SELF_SAVING_FIELDS = "[data-field], [data-title]";
// The parts of a screen that a reload closes under the user.
const OPEN_PARTS = ".k-ui-panel, .k-ui-toast > *, .k-reason, .k-tree, .placing-bar, [role=menu], [role=dialog]";

// ---- The work of the user on the screen.
const labelOf = field => field.name || field.getAttribute("aria-label") || field.placeholder;
/** The labels of the fields the user typed in: a screen that draws itself anew replaces the field but keeps its label. */
const typedLabels = new Set();
let isTouched = false;
addEventListener("input", event => { if (isInTextField(event) && event.target.matches(TEXT_FIELDS)) typedLabels.add(labelOf(event.target)); }, true);
for (const type of ["pointerdown", "keydown"]) addEventListener(type, () => { isTouched = true; }, true);

/** Whether a reload would lose a text of the user. A module with an unsaved text prevents the `beforeunload` or the
 * `kulmine-reload` event. */
export function hasUnsavedText() {
  const isTyped = field => field.value && typedLabels.has(labelOf(field)) && !field.matches(SELF_SAVING_FIELDS) && field.checkVisibility();
  if ([...document.querySelectorAll(TEXT_FIELDS)].some(isTyped)) return true;
  return ["beforeunload", "kulmine-reload"].some(type => !dispatchEvent(new Event(type, {cancelable: true})));
}

/** Whether a reload would interrupt the user. A page may keep choices that only its own script knows, so a page the user
 * touched stays as it is. */
function isUserBusy() {
  const {activeElement} = document;
  const isWriting = isInTextField({target: activeElement}) && (activeElement.value ?? activeElement.textContent) !== "";
  return isPage && isTouched || isWriting || hasUnsavedText() || !getSelection().isCollapsed
    || [...document.querySelectorAll(OPEN_PARTS)].some(element => element.checkVisibility());
}

// ---- The scrolled positions.
/** The scrolled positions of the screen, as a text for `returnTo`. */
export function placeOnScreen() {
  const topById = Object.fromEntries([...document.querySelectorAll("[id]")].filter(({scrollTop}) => scrollTop > 0).map(({id, scrollTop}) => [id, scrollTop]));
  return JSON.stringify({address: location.pathname + location.search + location.hash, top: scrollY, topById});
}

/** Scrolls back to a `place`, while the content arrives and until the user moves. */
export function returnTo(place) {
  const {address, top, topById} = JSON.parse(place);
  if (address !== location.pathname + location.search + location.hash) return;
  const stop = new AbortController();
  for (const type of ["wheel", "pointerdown", "keydown", "touchstart"]) addEventListener(type, () => stop.abort(), {signal: stop.signal, passive: true, capture: true});
  let n_of_tries = RETURN_MS / FRAME_MS;
  // A timer, because the browser draws no frame of a tab in the background, and slows its timers down.
  const timer = setInterval(scrollBack, FRAME_MS);
  stop.signal.addEventListener("abort", () => clearInterval(timer));
  function scrollBack() {
    if (!n_of_tries--) return stop.abort();
    if (Math.abs(scrollY - top) > 1) scrollTo({top, behavior: "instant"});
    for (const [id, elementTop] of Object.entries(topById)) {
      const element = document.getElementById(id);
      if (element && Math.abs(element.scrollTop - elementTop) > 1) element.scrollTo({top: elementTop, behavior: "instant"});
    }
  }
}

const placeBefore = sessionStorage.getItem(PLACE_KEY);
sessionStorage.removeItem(PLACE_KEY);
if (placeBefore) returnTo(placeBefore);

// ---- The checks.
/** The version of the web app's code. Null while the server is stopped or older than its own code on the disk. */
const versionOnServer = () => read("/api/ping").then(({web_app: version}) => version, () => null);

/** The version after the desktop app, where the screen runs in it, has started a stopped or an old server again. */
async function latestVersion() {
  const version = await versionOnServer();
  if (version || !desktopApp) return version;
  await desktopApp.postMessage("restart-server").catch(() => {});
  return versionOnServer();
}

const shownVersion = versionOnServer();
let timer = 0;
let isChecking = false;
async function check() {
  if (isChecking || document.visibilityState !== "visible") return;
  isChecking = true;
  clearTimeout(timer);
  const versionBefore = await shownVersion, version = await latestVersion();
  const isUpdated = version && version !== versionBefore;
  if (isUpdated && !isUserBusy()) {
    sessionStorage.setItem(PLACE_KEY, placeOnScreen());
    location.reload();
    return;
  }
  timer = setTimeout(check, isUpdated ? RETRY_MS : CHECK_MS);
  isChecking = false;
}
addEventListener("focus", check);
document.addEventListener("visibilitychange", check);
check();
