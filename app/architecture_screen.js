// The Architecture screen: the layers of files that instruct the agent in the open project, its own and kulmine's, as a map. This
// file reads the map, shows the view the address names and answers the pointer and the keys. `architecture_files.js` manages the
// project's files from it.
import {LIFT, beside, fillPanel, fillStory, layOut, markCurrent} from "/architecture_drawings.js";
import {HarnessFiles, isPaneOverMap} from "/architecture_files.js";
import {goOn, isStill, placesNow, stopAnimations, travel} from "/architecture_motion.js";
import {setPose, traceAll} from "/architecture_plates.js";
import {LABEL_BY_KIND, labelMarkup, namedPiece, roomMarkup} from "/architecture_rows.js";
import {$, all, drawing, foot, index, isWide, momentOrder, others, page, session, stage, state, styled, takeMap, tip} from "/architecture_state.js";
import {explain, explainLater, explained, hideExplanation} from "/architecture_tip.js";
import {partOfId} from "/context_card.js";
import {createStore} from "/page_store.js";
import {escapeHtml, read, toast} from "/shared.js";

const COUNTS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight"];
let lastInput = "pointer";
const isByKeyboard = () => lastInput === "keyboard";

// ---- One view at a time, named by the address.
function viewAt(hash) {
  const {layers, moments, steps} = state, [first, second = ""] = hash.replace("#", "").split("/"), isFlow = first === "flow";
  const layer = layers.findIndex(({slug}) => slug === (isFlow ? second : first));
  if (!isFlow) return {name: layer < 0 ? "stack" : "plan", layer, moment: -1, step: -1};
  const step = steps.findIndex((_, order) => second === `step-${order + 1}`);
  const moment = step >= 0 ? steps[step].moment : moments.findIndex(({slug}) => slug === second);
  // A wide window has room for the first moment too.
  return {name: "flow", layer, moment: layer < 0 && moment < 0 && isWide() ? 0 : moment, step};
}

function markView() {
  const {layers, view} = state, isFlow = view.name === "flow", [toLayers, toFlow] = all("a", $("#views")), chosen = layers[view.layer]?.slug;
  stage.dataset.view = view.name;
  stage.dataset.size = isWide() ? "wide" : "narrow";
  stage.classList.toggle("is-crowded", stage.clientWidth < 848);
  // The chosen layer stays chosen from one drawing to the other.
  toLayers.href = isFlow && chosen ? `#${chosen}` : "#layers";
  toFlow.href = !isFlow && chosen ? `#flow/${chosen}` : "#flow";
  markCurrent(toLayers, !isFlow);
  markCurrent(toFlow, isFlow);
  layers.forEach(({label, nameLink, plan, plate, slug}, order) => {
    const isCurrent = order === view.layer;
    label.classList.toggle("is-current", isCurrent);
    nameLink.href = !isFlow ? `#${slug}` : isCurrent ? "#flow" : `#flow/${slug}`;
    markCurrent(nameLink, isCurrent);
    markCurrent(others.children[order], isCurrent);
    plan.classList.toggle("is-open", isCurrent && view.name === "plan");
    plate.classList.toggle("is-flat", isFlow || isCurrent && view.name === "plan");
  });
  session.classList.toggle("is-told", view.step >= 0);
  drawing.classList.toggle("is-told", view.step >= 0);
  if (isFlow) fillPanel();
  if (view.step >= 0) fillStory();
  harnessFiles.drawMarks();
}

/** Lays out the view on the screen, then lights its marks and tints its comments. */
function draw() {
  layOut();
  harnessFiles.lightPieces();
  harnessFiles.comments.tint();
}

function place() {
  const {layers, pointed, steps, view} = state, isStack = view.name === "stack", isFlow = view.name === "flow";
  const lit = view.step >= 0 ? steps[view.step].layer : !isFlow ? -1 : pointed >= 0 ? pointed : view.layer;
  stage.classList.toggle("is-pointed", isStack && pointed >= 0);
  layers.forEach((layer, order) => {
    const isPointed = order === pointed, lift = !isPointed || isFlow || order === view.layer ? 0 : isStack ? LIFT : 4;
    setPose(layer, {...layer.pose, centerY: layer.pose.centerY - lift});
    layer.plate.classList.toggle("is-raised", isPointed);
    layer.roomNames.classList.toggle("is-shown", isStack && isPointed);
    layer.label.classList.toggle("is-dimmed", lit >= 0 && lit !== order);
  });
  all(".acting", drawing).forEach((acting, order) => acting.classList.toggle("is-dimmed", view.step < 0 && lit >= 0 && lit !== order));
}

let settledAt = 0, stackScroll = 0;
function show(next, isInstant) {
  const {layers, view} = state, before = placesNow(), wasTold = view.step >= 0, isTold = next.step >= 0;
  const isOtherDrawing = view.name !== next.name || next.name === "plan", isTransition = isOtherDrawing || wasTold !== isTold;
  if (isTransition) stage.style.setProperty("--words", `${($(".is-current .about", index) ?? $(".about", index)).offsetWidth}px`);
  stopAnimations();
  if (view.name === "stack") stackScroll = scrollY;
  hideExplanation();
  const layerBefore = layers[view.layer];
  Object.assign(state, {view: next, pointed: -1});
  aimed = undefined;
  // The way to another drawing takes the longest, and the way back to the stack less.
  stage.dataset.motion = isInstant ? "none" : isOtherDrawing && next.name !== "stack" ? "long" : isTransition || isTold ? "medium" : "short";
  markView();
  draw();
  if (isOtherDrawing) {
    if (next.name === "stack") scrollTo(0, stackScroll);
    else if (stage.getBoundingClientRect().top < 0) scrollTo(0, stage.offsetTop - 16);
  }
  place();
  // A link that leaves with its drawing hands the focus to the layer that is open, or was.
  if (page.contains(document.activeElement) && !document.activeElement.checkVisibility({visibilityProperty: true})) {
    (isTold ? $('.controls [data-turn="1"]', session) : wasTold ? $("[data-story]", session) : (layers[next.layer] ?? layerBefore)?.nameLink ?? $("#views [aria-current]")).focus({preventScroll: true});
  }
  if (isTold) (isWide() ? $(".bubble", session) : $(".moment[aria-current]", session)).scrollIntoView({block: "nearest", behavior: isInstant ? "instant" : "smooth"});
  if (isInstant) return;
  if (isTransition) {
    settledAt = performance.now() + parseFloat(styled("--clock"));
    travel(before);
  } else if (isTold) goOn(before);
}

/** Draws the view again without a transition, after the map, its marks or its room changed. */
function settle() {
  if (!state.layers.length) return;
  stage.dataset.motion = "none";
  stopAnimations();
  state.view = viewAt(location.hash);
  markView();
  traceAll();
  draw();
  place();
  // An open explanation follows its row, or closes with it.
  if (explained.anchor?.isConnected) explain(explained.anchor, {isPinned: explained.isPinned});
  else hideExplanation();
}

function visit(hash, isInstant = isByKeyboard() || isStill.matches) {
  if (hash === (location.hash || "#layers")) return;
  history[state.view.name === "flow" && hash.startsWith("#flow") ? "replaceState" : "pushState"](null, "", hash);
  show(viewAt(hash), isInstant);
}

/** The address of the view on the screen, whole at any width of the window. */
function addressNow() {
  const {layers, moments, view} = state;
  if (view.step >= 0) return `#flow/step-${view.step + 1}`;
  const layerOrMoment = layers[view.layer] ?? moments[view.moment];
  if (view.name === "flow") return layerOrMoment ? `#flow/${layerOrMoment.slug}` : "#flow";
  return layerOrMoment ? `#${layerOrMoment.slug}` : "#layers";
}

/** Opens a phone's list at the moment of the address, over the card of the story. */
function reveal() {
  if (!isWide()) $(".moment[aria-current]", session)?.scrollIntoView({block: state.view.step < 0 ? "start" : "nearest", behavior: "instant"});
}

// ---- Pointing at a layer: its plate rises, and the others fade.
function pointAt(order) {
  if (state.pointed === order || state.view.step >= 0) return;
  state.pointed = order;
  stage.dataset.motion = isByKeyboard() || isStill.matches ? "none" : "short";
  place();
}
const layerAt = target => state.layers.findIndex(({label, hit}) => target && (label.contains(target) || hit.parentNode.contains(target)));
// The way from a name to its plate crosses a gap, so a plate comes down a moment after the pointer leaves it.
let lowering = 0;
function followPointer(order) {
  if (order >= 0) {
    clearTimeout(lowering);
    lowering = 0;
    pointAt(order);
  } else lowering ||= setTimeout(() => { lowering = 0; pointAt(-1); }, 120);
}
index.addEventListener("focusin", ({target}) => { if (target.matches(".layer-name:focus-visible")) pointAt(layerAt(target)); });
index.addEventListener("focusout", () => pointAt(-1));

let litKind;
function light(kind) {
  if (kind === litKind) return;
  litKind = kind;
  for (const dot of all(".dot, .disc, .acting > circle", page)) dot.classList.toggle("is-unlit", Boolean(kind) && dot.dataset.kind !== kind);
}

// Only a move of the mouse points: a file or a kind that comes under a still one stays quiet.
let aimed;
function aim(target) {
  followPointer(layerAt(target));
  light(target?.closest("#legend li")?.dataset.shows);
  const anchor = target?.closest(".piece, .acting > circle, .way, .hits .reach");
  if (explained.isPinned || anchor === aimed) return;
  aimed = anchor;
  // In the stack the plate answers first, and a dot once the pointer rests on it.
  if (anchor) explainLater(() => explain(anchor), explained.anchor ? 0 : state.view.name === "stack" ? 300 : 100);
  else explainLater(hideExplanation, 80);
}
document.addEventListener("pointermove", event => { if (state.view && event.pointerType === "mouse" && performance.now() > settledAt) aim(event.target); });
document.documentElement.addEventListener("pointerleave", () => { if (state.view) aim(); });
document.addEventListener("focusin", ({target}) => { if (target.matches(".piece:focus-visible")) explain(target, {isByKeyboard: true}); });
document.addEventListener("focusout", ({target}) => { if (target === explained.anchor && !explained.isPinned) hideExplanation(); });

// ---- Keys and clicks.
function turnTo(turn) {
  const hash = beside(turn);
  if (hash) visit(hash);
}

document.addEventListener("pointerdown", () => { lastInput = "pointer"; }, true);
document.addEventListener("keydown", event => {
  lastInput = "keyboard";
  if (!state.view || event.metaKey || event.ctrlKey || event.altKey) return;
  // The keys typed in a field or in the comments are theirs, and so is the Esc that closes the surface opened last.
  if (event.target.closest?.(".k-ui, input:not([type=checkbox]), textarea") || event.key === "Escape" && $(".k-ui-panel, .k-toolbar, .k-reason, .placing")) return;
  // The button of an open explanation is one Tab after its file, though it lies at the end of the page.
  const commentButton = explained.isPinned && $(".btn", tip);
  if (event.key === "Tab" && !event.shiftKey && commentButton && event.target === explained.anchor) {
    event.preventDefault();
    commentButton.focus();
  } else if (event.key === "Escape") {
    if (tip.contains(event.target)) explained.anchor.focus();
    if (harnessFiles.leaveMatches()) return;
    if (explained.isPinned || explained.anchor && !harnessFiles.openPath) hideExplanation();
    else if (harnessFiles.openPath) harnessFiles.open("");
    else visit(state.view.step >= 0 ? "#flow" : "#layers");
  } else if (state.view.name === "flow" && page.contains(event.target) && ["ArrowLeft", "ArrowRight"].includes(event.key)) turnTo(event.key === "ArrowRight" ? 1 : -1);
}, true);

function followLink(link) {
  // The list of the moment before closes, and the tapped link stays under the user's finger.
  const {top} = link.getBoundingClientRect(), wasFlow = state.view.name === "flow";
  visit(link.getAttribute("href"));
  if (!page.contains(link)) {
    if (isPaneOverMap()) harnessFiles.open("");
  } else if (wasFlow && state.view.name === "flow" && !isWide() && state.view.step < 0) scrollBy(0, link.getBoundingClientRect().top - top);
}

function pressPiece(row) {
  const [managedPath] = state.placeById.get(row.dataset.piece).piece.managed;
  if (managedPath) harnessFiles.open(managedPath);
  else if (explained.anchor === row && explained.isPinned) hideExplanation();
  else explain(row, {isPinned: true, isByKeyboard: isByKeyboard()});
}

document.addEventListener("click", event => {
  // Before the map arrives a link changes only the address, and the map opens there.
  if (!state.view || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const {target} = event, {layers, moments, view} = state;
  const [link, dot, piece, hit, turner] = ['a[href^="#"]', ".acting > circle", ".piece", ".hits > g", "[data-turn]"].map(selector => target.closest(selector));
  if (link) {
    event.preventDefault();
    followLink(link);
  } else if (dot) visit(`#flow/${moments[momentOrder(dot.dataset.moment)].slug}`);
  else if (view.name === "stack" && target.closest(".about") && getSelection().isCollapsed) visit(`#${layers[layerAt(target)].slug}`);
  else if (hit) visit(`#${layers[layerAt(hit)].slug}`);
  else if (turner) turnTo(Number(turner.dataset.turn));
  else if (target.closest("[data-story]")) visit("#flow/step-1");
  else if (target.closest("#tip .btn")) {
    const row = explained.anchor;
    hideExplanation();
    return harnessFiles.comments.writeOn(row);
  }
  if (piece) pressPiece(piece);
  // A match of the search has just opened the explanation of its piece.
  else if (!target.closest("#tip, #matches")) hideExplanation();
});

// ---- The map comes from the app, and again when the user returns to this tab: a choice in Settings may have changed it.
function leadMarkup() {
  const {layers, project} = state, off = layers.flatMap(({parts}) => parts).filter(part => part.is_off).map(part => part.name).join(", "), projectName = `<b>${escapeHtml(project)}</b>`;
  const kulmineLayers = layers.filter(layer => !layer.is_project), count = COUNTS[kulmineLayers.length] ?? kulmineLayers.length;
  const between = kulmineLayers.length < layers.length ? `Your project's files and kulmine's ${count} layers, between you and Claude Code.`
    : `${count[0].toUpperCase()}${count.slice(1)} layers between you and Claude Code.`;
  return `${between} ${off ? `Off in ${projectName}: ${escapeHtml(off)}` : `Every part is on in ${projectName}`}. <a class="quiet" href="/settings">Change in Settings</a>`;
}

function sessionMarkup() {
  const {moments, returns, story} = state;
  // You see your message, then the reply.
  const seenAt = {UserPromptSubmit: `<span class="seen is-yours is-said">${escapeHtml(story.request)}</span>`, Render: `<span class="seen">${escapeHtml(story.reply)}</span>`};
  return `<div class="intro"><button type="button" class="btn primary" data-story>Follow one message</button>
      <div class="story"><div class="controls"><button type="button" class="btn" data-turn="-1">Back</button><button type="button" class="btn primary" data-turn="1">Next</button>
        <p class="step-count"></p><a class="quiet" href="#flow">Close</a></div><div class="bubble" data-k-section aria-live="polite"></div></div></div>
    <p class="seen-name">On your screen</p>
    ${moments.map(({id, name, slug}) => `<a class="moment" data-ui-ignore="inset" href="#flow/${slug}"><span class="when">${escapeHtml(name)}</span>${seenAt[id] ?? ""}${
      returns.filter(way => way.from === id).map(way => `<span class="ways">${escapeHtml(way.name)}</span>`).join("")}</a>`).join("")}
    <section class="panel" data-k-section><header><h2></h2><code></code><button type="button" class="arrow" data-turn="-1" aria-label="The moment before">←</button><button
      type="button" class="arrow" data-turn="1" aria-label="The moment after">→</button></header><div class="body"></div></section>`;
}

/** Writes the page of a new map, and gives each layer its elements. */
function build() {
  const {base, layers, moments} = state;
  document.title = `Architecture · ${state.project}`;
  $("#lead").innerHTML = leadMarkup();
  index.innerHTML = `<a class="all quiet" href="#layers">All layers</a>${layers.map(labelMarkup).join("")}`;
  $("#plans").innerHTML = layers.map(({parts, slug, is_project}) =>
    `<section class="plan" id="plan-${slug}" data-k-section aria-labelledby="name-${slug}">${parts.map(part => roomMarkup(part, is_project)).join("")}</section>`).join("");
  others.innerHTML = layers.map(({name, slug}) => `<a href="#${slug}">${escapeHtml(name)}</a>`).join("");
  drawing.innerHTML = `<g class="axes"></g>${layers.map(() => `<g class="frame"></g><g class="plate"></g>`).join("")}
    <g class="leaders"></g><g class="session"></g>${layers.map(() => `<g class="room-names"></g>`).join("")}<g class="hits">${layers.map(() => "<g><path/><g></g></g>").join("")}</g>`;
  session.style.setProperty("--moments", moments.length);
  session.innerHTML = sessionMarkup();
  $("#base").innerHTML = `<div><h2>${escapeHtml(base.name)}</h2><p>${escapeHtml(base.summary)}</p></div><ul>${base.pieces.map(piece => `<li>${namedPiece(piece)}</li>`).join("")}</ul>`;
  const isAnyOff = [...state.placeById.values()].some(({piece}) => piece.is_off);
  $("#legend").innerHTML = Object.entries(LABEL_BY_KIND).map(([kind, [name, gloss]]) => `<li data-shows="${kind}"><span class="dot" data-kind="${kind}"></span><b>${name}</b> <span>${gloss}</span></li>`).join("")
    + (isAnyOff ? `<li class="is-off"><span class="dot" data-kind="program"></span><b>Hollow</b> <span>off in this project</span></li>` : "");
  const [labels, plans, frames, plates, roomNames, hits] = [[".layer", index], [".plan"], [".frame"], [".plate"], [".room-names"], [".hits > g > path"]].map(([selector, root]) => all(selector, root));
  layers.forEach((layer, order) => {
    // The upper plates are drawn over the lower ones.
    const drawnOrder = layers.length - 1 - order;
    Object.assign(layer, {label: labels[order], nameLink: $(".layer-name", labels[order]), plan: plans[order], rooms: all(".room", plans[order]), frame: frames[drawnOrder],
      plate: plates[drawnOrder], roomNames: roomNames[order], hit: hits[drawnOrder]});
  });
  $("#error").hidden = true;
  stage.hidden = foot.hidden = false;
}

let lastMapJson = "";
/** Reads the map, and draws it again when it changed. */
async function readMap() {
  try {
    const map = await read("/api/architecture"), mapJson = JSON.stringify(map);
    if (mapJson === lastMapJson) return;
    lastMapJson = mapJson;
    takeMap(map);
    build();
    settle();
    harnessFiles.drawAbout();
  } catch (error) {
    if (lastMapJson) return;
    $("#error").textContent = `The architecture failed to load. ${error.message}`;
    $("#error").hidden = false;
  }
}

/** Shows the layer of a piece of the map, unless the view on the screen has a row for it. */
function showLayerOf(id) {
  const rowOf = () => all(".piece", page).find(row => row.dataset.piece === id && row.checkVisibility({visibilityProperty: true}));
  if (!rowOf()) visit(`#${state.layers[state.placeById.get(id).layer]?.slug ?? "layers"}`, true);
  return rowOf();
}

function showPiece(id) {
  if (isPaneOverMap()) harnessFiles.open("");
  const row = showLayerOf(id);
  row.scrollIntoView({block: "center", behavior: "instant"});
  explain(row, {isPinned: true});
}

/** Shows the commented view: a section of a file opens the file, and any other address a view of the map. */
async function openCommented(address) {
  const part = partOfId(address);
  if (part) return harnessFiles.openWithLayer(part.path, part.key);
  if (isPaneOverMap()) await harnessFiles.open("");
  if (address !== addressNow()) visit(address, true);
}

const screenStore = createStore("@screen/architecture");
const harnessFiles = new HarnessFiles({screenStore, map: {read: readMap, fit: settle, showLayerOf, showPiece}, views: {now: addressNow, open: openCommented}});

const pathInAddress = () => new URLSearchParams(location.search).get("file") ?? "";
addEventListener("popstate", async () => {
  if (!state.view) return;
  show(viewAt(location.hash), isByKeyboard() || isStill.matches);
  reveal();
  if (pathInAddress() !== harnessFiles.openPath) await harnessFiles.open(pathInAddress(), {historyMethod: ""});
});

history.scrollRestoration = "manual";
let widthShown = 0;
new ResizeObserver(() => {
  if (!state.view || stage.clientWidth === widthShown) return;
  widthShown = stage.clientWidth;
  settle();
}).observe(stage);
addEventListener("resize", () => { if (state.view?.name === "stack") settle(); });
addEventListener("focus", readMap);

async function start() {
  await readMap();
  screenStore.start();
  await harnessFiles.readFiles();
  const path = pathInAddress(), place = state.placeByPath.get(path);
  // An address with a file and no view shows the file's layer beside it.
  if (place && !location.hash) {
    history.replaceState(null, "", `#${state.layers[place.layer]?.slug ?? "layers"}`);
    settle();
  }
  if (path) await harnessFiles.open(path, {historyMethod: ""});
  reveal();
}
start().catch(error => toast(error.message));
