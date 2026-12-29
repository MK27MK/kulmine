// Marks for later: the passages the user leaves to read another time, on any page of the project.
// A mark is a document of its page's store, in the collection `later`: the description passages.js makes of the passage
// ({kind, quote, section, nth}) and `at`, the ISO time of the mark.
// The finder lists the marks of every page in the side panel, on each page and on the Pages screen. A mark opens at its
// passage, with a bar at the bottom of the window that steps through all of them.
import {ACTIONS, iconHTML, rich, toolHTML} from "/actions.js";
import {addStyle, attach, closeOnEscape, closePanel, escapeHtml, openPanel, post, read as readFromApp, takenAt, tellFailure, toast, uiElement} from "/shared.js";
import {byPlaceOnPage, createOutline, describe, findPassages, firstWords, goTo, isInScripts, isPointIn, isSamePassage, lookUp, pin, placeBeside} from "/passages.js";

const COLLECTION = "later";
const REASON_BY_STATE = {gone: "No longer on the page", away: "Hidden on the page"};
const NAME_BY_KIND = {figure: "Figure", table: "Table", card: "Card"};

addStyle(`
  .k-find { position: relative; padding: 12px 16px; border-bottom: 1px solid var(--k-line); }
  .k-find svg { position: absolute; left: 28px; top: 24px; width: 16px; height: 16px; color: var(--k-muted); pointer-events: none; }
  .k-find input { width: 100%; height: 40px; padding: 0 12px 1px 36px; border: 1px solid var(--k-field); border-radius: 8px; background: var(--k-surface); }
  .k-find input:focus-visible { outline-offset: -1px; }
  /* The number of matches, for a screen reader: the list shows it to the eye. */
  .k-find span { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  .k-ui-list h3 { padding: 0 8px 4px; font-size: 12px; font-weight: 500; line-height: 16px; color: var(--k-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .k-ui-list section { flex: none; margin: 0 -8px; }
  .k-ui-empty button { display: block; height: 40px; margin-top: 12px; padding: 0 12px; border: 1px solid var(--k-line); border-radius: 8px;
    background: var(--k-surface); color: var(--k-ink); cursor: pointer; }
  /* A quick answer never flashes the word. */
  .k-loading { animation: k-ui-appear 1ms 300ms backwards; }
  .k-mark { display: flex; align-items: flex-start; border-radius: 8px; }
  .k-mark:focus-within { background: color-mix(in srgb, var(--k-ink) 6%, transparent); }
  .k-mark a { flex: 1; min-width: 0; min-height: 40px; display: flex; flex-direction: column; justify-content: center; padding: 8px;
    border-radius: 8px; line-height: 20px; text-decoration: none; }
  .k-mark-text { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; }
  .k-mark-state { font-size: 12px; line-height: 16px; color: var(--k-muted); }
  .k-mark .k-tool { color: var(--k-muted); }
  .k-mark :focus-visible { outline-offset: -2px; }
  @media (hover: hover) and (pointer: fine) {
    .k-mark:hover { background: color-mix(in srgb, var(--k-ink) 6%, transparent); }
    .k-mark .k-tool:hover { color: var(--k-ink); }
  }
  @media (pointer: coarse) { .k-find input, .k-ui-empty button { height: 44px; } .k-find input { font-size: 16px; } .k-find svg { top: 26px; } .k-mark a { min-height: 44px; } }

  &.k-clock { position: absolute; display: grid; place-items: center; width: 28px; height: 28px; opacity: .6; }
  &.k-clock svg { width: 16px; height: 16px; }
  &.k-clock.k-slim { width: 16px; height: 24px; }
  &.k-clock.k-slim svg { width: 14px; height: 14px; }

  &.k-step { position: fixed; z-index: 55; padding: 4px 8px; border-top: 1px solid var(--k-line); background: var(--k-bg); }
  &.k-step:focus-visible { outline-offset: -2px; }
  &.k-step p { max-width: 640px; margin: 0 auto; padding: 8px 8px 0; font-size: 12px; line-height: 16px; color: var(--k-muted); text-align: center; }
  &.k-step p:empty { display: none; }
  &.k-step div { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 0 8px; }
  &.k-step div div { flex-wrap: nowrap; gap: 0; }
  .k-step-place { min-width: 64px; text-align: center; font-variant-numeric: tabular-nums; }`, `
  /* The page's own box in the corner, which leads to its news, rises above the strip. */
  .k-news { margin-bottom: var(--k-dock, 0px); }
  ::highlight(k-later) { background-color: color-mix(in srgb, currentColor 14%, transparent); }`);

// ---- The marks of the project.
// The pages with marks, in the order of the Pages screen: {path, title, marks}. A mark is {id, path, saved, state} with the
// fields of its document `saved`; `state` is "gone" or "away" for a mark whose passage does not show.
let pages = [];
// The page the user is on, with its marks as they stand on it; null on the Pages screen.
let here = null;
const htmlByPage = new Map();

const urlOf = path => `/pages/${path.split("/").map(encodeURIComponent).join("/")}`;
const marksFrom = (path, documents) => Object.entries(documents).map(([id, saved]) => ({...saved, saved, id, path, state: ""}));
const marksIn = page => page.path === here?.path ? here.marks : page.marks;
const allMarks = () => pages.flatMap(marksIn);

async function readPage({path, modified, marks}) {
  const key = `${path} ${modified}`;
  if (!htmlByPage.has(key)) htmlByPage.set(key, await (await fetch(urlOf(path), {cache: "no-store"})).text());
  const found = marksFrom(path, marks);
  const places = lookUp(new DOMParser().parseFromString(htmlByPage.get(key), "text/html"), found);
  return found.map((mark, index) => ({...mark, order: places[index].order, state: places[index].isGone ? "gone" : ""}))
    .sort((first, second) => first.order - second.order || first.at.localeCompare(second.at));
}

// Reads the marks of every page of the project again and shows them.
async function loadMarks() {
  const answer = await readFromApp("/api/marks");
  pages = await Promise.all(answer.pages.map(async page => ({...page, marks: page.path === here?.path ? [] : await readPage(page)})));
  showMarks();
}

function showMarks() {
  finder?.show();
  stepper?.show();
}
const isListShown = () => Boolean(finder || stepper);
// The user may have read a mark in another tab.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && isListShown()) loadMarks().catch(() => {});
});

/** Writes a mark of the page at `path`, or takes it away when `saved` is null. */
export async function saveMark(path, id, saved) {
  if (path === here?.path) await here.save(id, saved);
  else await post("/api/page-data", {page: path, collection: COLLECTION, operation: saved ? "set" : "delete", id, doc: saved});
  if (isListShown()) await loadMarks();
}

async function markAsRead({path, id, saved}) {
  // Without a list on the screen, the marks of the other pages are out of date.
  const wasListShown = isListShown();
  try {
    await saveMark(path, id, null);
    toast(wasListShown && !allMarks().length ? "Marked as read. Nothing left for later" : "Marked as read",
      () => saveMark(path, id, saved).catch(tellFailure));
  } catch (error) {
    tellFailure(error);
  }
}

// ---- The finder.
let finder = null;

/** Opens the finder from the button `opener`; `read` takes a mark the user has read off the list. */
export function openFinder({opener, read = markAsRead}) {
  const panel = openPanel({title: ACTIONS.marks.name, opener, onClose: () => { finder = null; }});
  panel.insertAdjacentHTML("beforeend", `<div class="k-find">${iconHTML("search")}<input type="search" placeholder="Search marked passages"
    aria-label="Search marked passages" autocomplete="off" spellcheck="false"><span role="status"></span></div><div class="k-ui-list"></div>`);
  const search = panel.querySelector("input");
  const searchStatus = panel.querySelector('[role="status"]');
  const list = panel.querySelector(".k-ui-list");
  const links = () => [...list.querySelectorAll("a")];
  const markOf = element => allMarks().find(({id}) => id === element.closest(".k-mark").dataset.id);
  let isLoaded = false;
  let failure = "";
  let shownHtml = "";

  function entryHtml(mark) {
    const words = mark.quote || NAME_BY_KIND[mark.kind] || "Passage";
    const newTab = here ? "" : ` target="_blank" rel="noopener" aria-label="${escapeHtml(firstWords(words))}, opens in a new tab"`;
    return `<li class="k-mark" data-id="${mark.id}">
      <a href="${urlOf(mark.path)}?later=${mark.id}"${newTab}><span class="k-mark-text">${escapeHtml(words)}</span>
        ${mark.state && `<span class="k-mark-state">${REASON_BY_STATE[mark.state]}</span>`}</a>${toolHTML("read", {label: `Mark as read: ${firstWords(words)}`})}</li>`;
  }

  // The message of a list without entries.
  function emptyHtml() {
    if (failure) return `<div class="k-ui-empty" role="alert">${rich(failure)}<button type="button" data-act="retry">Try again</button></div>`;
    if (!isLoaded) return '<p class="k-ui-empty k-loading">Loading…</p>';
    return `<p class="k-ui-empty">${allMarks().length ? "No matches" : "Nothing marked for later. Select a passage, then press Mark for later."}</p>`;
  }

  function show() {
    const words = search.value.toLocaleLowerCase().split(/\s+/).filter(Boolean);
    const isFound = (page, mark) => words.every(word => `${page.title} ${mark.quote}`.toLocaleLowerCase().includes(word));
    // The page the user is on comes first, and the next ones follow in the order the bar steps through them.
    const start = Math.max(0, pages.findIndex(page => page.path === here?.path));
    const groups = [...pages.slice(start), ...pages.slice(0, start)]
      .map(page => ({page, marks: marksIn(page).filter(mark => isFound(page, mark))})).filter(({marks}) => marks.length);
    const n_of_matches = groups.reduce((sum, {marks}) => sum + marks.length, 0);
    searchStatus.textContent = !words.length ? "" : n_of_matches ? `${n_of_matches} ${n_of_matches === 1 ? "match" : "matches"}` : "No matches";
    const html = groups.map(({page, marks}) => `<section><h3>${page.path === here?.path ? "This page" : escapeHtml(page.title)}</h3>
      <ul>${marks.map(entryHtml).join("")}</ul></section>`).join("") || emptyHtml();
    if (html === shownHtml) return;
    // The entry in use keeps the focus; once it is read, the entry that takes its place gets it. After the last entry the
    // Close button gets it: in the search field ⌘Z would undo the typing instead of bringing the mark back.
    const inUse = list.contains(document.activeElement) ? document.activeElement.closest(".k-mark") : null;
    const index = inUse && links().findIndex(link => link.closest(".k-mark") === inUse);
    list.innerHTML = shownHtml = html;
    if (inUse) (list.querySelector(`[data-id="${inUse.dataset.id}"] a`) || links()[index] || links().at(-1)
      || panel.querySelector('[data-act="close"]')).focus({preventScroll: true});
  }

  function readFrom(element) {
    const mark = markOf(element);
    const pressed = element.closest(".k-mark").querySelector("button");
    pressed.disabled = true;
    element.closest(".k-mark").querySelector("a").focus({preventScroll: true});
    read(mark).then(() => { pressed.disabled = false; });
  }

  function load() {
    failure = "";
    isLoaded = false;
    show();
    loadMarks().catch(error => { failure = error.message; }).then(() => { isLoaded = true; show(); });
  }

  search.addEventListener("input", show);
  list.addEventListener("click", event => {
    if (event.target.closest('[data-act="retry"]')) {
      search.focus();
      return load();
    }
    if (event.target.closest("button")) return readFrom(event.target);
    const link = event.target.closest("a");
    const isPlain = !(event.metaKey || event.ctrlKey || event.shiftKey || event.altKey);
    // A mark of another page, or one opened in a new tab, goes through its address.
    if (!link || !here || !isPlain || markOf(link).path !== here.path) return;
    event.preventDefault();
    closePanel();
    follow(markOf(link));
  });
  panel.addEventListener("keydown", event => {
    const link = document.activeElement.closest(".k-mark")?.querySelector("a");
    const stops = [search, ...links()];
    const at = stops.indexOf(link || search);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") stops[at + (event.key === "ArrowDown" ? 1 : -1)]?.focus();
    else if (link && (event.key === "Backspace" || event.key === "Delete")) readFrom(link);
    else if (event.target === search && event.key === "Enter" && !event.isComposing) links()[0]?.click();
    else return;
    event.preventDefault();
  });
  finder = {show};
  // On a touch screen the focus in the field would open the keyboard over the list.
  panel.tabIndex = -1;
  (matchMedia("(pointer: coarse)").matches ? panel : search).focus({preventScroll: true});
  load();
}

// ---- The bar that steps through the marks, from page to page.
let stepper = null;
const outline = createOutline();

/** Goes to a mark of this page and shows the bar that leads on from it. */
async function follow(mark) {
  closeNote();
  stepper ||= createStepper();
  stepper.turnTo(mark);
  const isShown = mark.passage && await goTo(mark.passage);
  here.refresh();
  if (!stepper) return;
  if (isShown && mark.kind === "term") openNote(mark.passage.anchor);
  stepper.focus();
}

// A term is marked for its definition: its note opens beside it, once the page's terms are ready.
let closeNote = () => {};
async function openNote(link) {
  const {hideNote} = await import("/note_preview.js");
  await new Promise(resolve => setTimeout(resolve));
  if (link.getAttribute("aria-expanded") === "false") link.click();
  closeNote = hideNote;
}

function createStepper() {
  const element = uiElement("div", "k-step", {role: "group", tabindex: "-1"});
  element.innerHTML = `<p></p><div><div>${toolHTML("previous")}<span class="k-step-place" role="status"></span>
    ${toolHTML("next")}</div><div>${toolHTML("read")}
    ${toolHTML("marks", {act: "list"})}${toolHTML("close")}</div></div>`;
  attach(element);
  const root = document.documentElement;
  const rootPaddingBottom = getComputedStyle(root).paddingBottom;
  const button = action => element.querySelector(`[data-act="${action}"]`);
  let current = null;
  // The place of the current mark in the list, which the next one takes once the current is read.
  let index = 0;

  const isRead = () => !allMarks().some(({id}) => id === current.id);
  // Each page knows the order of its own marks: from another page the way on leads to its first one, the way back to its last.
  function go(step) {
    const marks = allMarks();
    const mark = marks[(index + (isRead() && step > 0 ? 0 : step) + marks.length) % marks.length];
    if (mark.path === here.path) follow(mark);
    else location.assign(`${urlOf(mark.path)}?later=${step > 0 ? "first" : "last"}`);
  }

  function show() {
    const marks = allMarks();
    if (!marks.length) return close();
    const at = marks.findIndex(({id}) => id === current.id);
    if (at >= 0) {
      index = at;
      current = marks[at];
    }
    element.querySelector(".k-step-place").textContent = at < 0 ? `${marks.length} left` : `${at + 1} of ${marks.length}`;
    element.querySelector("p").textContent = at >= 0 && current.state ? `${REASON_BY_STATE[current.state]}: “${current.quote.slice(0, 120)}”` : "";
    element.setAttribute("aria-label", `Marked for later: ${firstWords(current.quote)}`);
    button("previous").disabled = button("next").disabled = marks.length === 1 && at === 0;
    button("read").disabled = at < 0;
    if (at >= 0 && current.passage?.anchor.checkVisibility()) outline.show(current.passage);
    else outline.hide();
    // The strip lies above the page's own buttons at the bottom of the window, and the page's last lines scroll clear of it.
    const {left, right, depth} = takenAt("bottom");
    Object.assign(element.style, {left: `${left}px`, right: `${right}px`, bottom: `${depth}px`});
    root.style.paddingBottom = `calc(${rootPaddingBottom} + ${element.offsetHeight}px)`;
    root.style.setProperty("--k-dock", `${depth + element.offsetHeight}px`);
  }

  function close() {
    forgetEscape();
    closeNote();
    outline.hide();
    element.remove();
    root.style.paddingBottom = "";
    root.style.removeProperty("--k-dock");
    stepper = null;
  }
  const forgetEscape = closeOnEscape(close);

  function act(action) {
    if (action === "previous") go(-1);
    if (action === "next") go(1);
    if (action === "read") markAsRead(current).then(() => stepper?.focus());
    if (action === "list") openFinder({opener: button("list")});
    if (action === "close") close();
  }
  element.addEventListener("click", event => {
    const pressed = event.target.closest("button");
    if (pressed) act(pressed.dataset.act);
  });
  element.addEventListener("keydown", event => {
    const action = {ArrowLeft: "previous", ArrowRight: "next", Backspace: "read", Delete: "read"}[event.key];
    if (!action || button(action).disabled) return;
    event.preventDefault();
    act(action);
  });
  return {
    show,
    turnTo(mark) { current = mark; show(); },
    // On the bar itself Space still scrolls the page. A button reached with the keyboard keeps the focus for the next press.
    focus() { if (!element.querySelector("button:enabled:focus-visible")) element.focus({preventScroll: true}); },
  };
}

// ---- The marks of the page the user is on.
const REFRESH_MS = 250;

/** Starts the marks of the page: `button` opens the finder, `store` is the page's store. */
export function startMarks({store, button}) {
  let documents = {};
  let clocks = [];

  /** Finds the marked passages again and draws their clocks, or their tint when the user marked some text. */
  function refresh() {
    const marks = marksFrom(store.path, documents);
    const passages = findPassages(marks);
    marks.forEach((mark, index) => {
      mark.passage = passages[index];
      if (!mark.passage) mark.state = isInScripts(document, mark.quote) ? "away" : "gone";
    });
    const isMissing = ({passage}) => !passage;
    here.marks = [...marks.filter(({passage}) => passage).sort((first, second) => byPlaceOnPage(first.passage, second.passage)),
      ...marks.filter(isMissing)];
    if (marks.length) button.dataset.count = marks.length;
    else delete button.dataset.count;
    button.setAttribute("aria-label", marks.length ? `${ACTIONS.marks.name}: ${marks.length} on this page` : ACTIONS.marks.name);
    if (window.Highlight) CSS.highlights.set("k-later", new Highlight(...marks.flatMap(({passage}) => passage?.range || [])));
    drawClocks();
    showMarks();
  }

  function drawClocks() {
    clocks.forEach(({element}) => element.remove());
    clocks = [];
    for (const {passage} of here.marks) {
      const place = passage && !passage.range && placeBeside(passage, clocks.map(({element}) => element.getBoundingClientRect()));
      if (!place) continue;
      const element = uiElement("span", `k-clock${place.shape === "slim" ? " k-slim" : ""}`, {role: "img", "aria-label": "Marked for later"});
      element.innerHTML = iconHTML("marked");
      element.style.color = place.ink;
      pin(element, {...place.clockBox, layer: place.layer});
      attach(element);
      clocks.push({element, passage, place});
    }
  }

  const markOf = passage => here.marks.find(mark => mark.passage && isSamePassage(mark.passage, passage));

  here = {
    path: store.path, marks: [], refresh,
    // A change shows at once, and goes back when the web app refuses it.
    async save(id, saved) {
      const {[id]: _, ...others} = documents;
      documents = saved ? {...others, [id]: saved} : others;
      refresh();
      try {
        await store.save(COLLECTION, saved ? "set" : "delete", id, saved);
      } catch (error) {
        documents = store.collections[COLLECTION] || {};
        refresh();
        throw error;
      }
    },
  };

  store.onChange(collections => {
    documents = collections[COLLECTION] || {};
    refresh();
  });
  button.addEventListener("click", () => finder ? closePanel({isFocusReturned: true}) : openFinder({opener: button}));

  // The clocks keep their place, and the colour of the text around them, while the page changes.
  let timer = 0;
  const refreshSoon = () => {
    if (here.marks.length) timer ||= setTimeout(() => { timer = 0; refresh(); }, REFRESH_MS);
  };
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", refreshSoon);
  // The side panel narrows the root, and a body of fixed width then only moves.
  const sizeObserver = new ResizeObserver(refreshSoon);
  for (const observedElement of [document.documentElement, document.body]) sizeObserver.observe(observedElement);
  new MutationObserver(refreshSoon).observe(document.body,
    {subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["hidden", "open", "class", "style"]});
  document.addEventListener("scroll", event => {
    const isInsidePage = event.target !== document;
    if (isInsidePage) refreshSoon();
    if (isInsidePage || clocks.some(({place}) => place.isPinned)) drawClocks();
  }, {passive: true, capture: true});

  // The address of a mark opened from another page, or from the Pages screen, ends with its id, or with "first" or "last".
  const address = new URL(location.href);
  const wanted = address.searchParams.get("later");
  if (wanted) {
    address.searchParams.delete("later");
    history.replaceState(history.state, "", address);
    store.ready.then(loadMarks).then(async () => {
      const markWanted = () => wanted === "first" ? here.marks[0] : wanted === "last" ? here.marks.at(-1)
        : here.marks.find(({id}) => id === wanted);
      if (!markWanted()) return toast("This passage was already marked as read");
      // The page may still be drawing the passage.
      for (let waits = 0; waits < 4 && !markWanted().passage; waits++) {
        await new Promise(resolve => setTimeout(resolve, REFRESH_MS));
        refresh();
      }
      follow(markWanted());
    });
  }

  return {
    clocks: () => clocks,
    isMarked: passage => Boolean(markOf(passage)),
    /** Marks the passage for later, or as read when it has a mark. */
    toggle(passage) {
      const mark = markOf(passage);
      if (mark) return markAsRead(mark);
      const id = crypto.randomUUID().replaceAll("-", "").slice(0, 20);
      return saveMark(store.path, id, {...describe(passage), at: new Date().toISOString()}).catch(tellFailure);
    },
    /** The range of a marked text under a click. */
    textUnder: click => here.marks.map(({passage}) => passage?.kind === "selection" && passage.range)
      .find(range => range && isPointIn(range, click)),
  };
}
