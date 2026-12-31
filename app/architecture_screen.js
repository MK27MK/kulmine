// The Architecture screen: the layers of files that instruct the agent in the open project, its own and kulmine's, as a map. This
// file reads the map, shows the view the address names and answers the pointer and the keys. `architecture_files.js` manages the
// project's files from it, `architecture_switches.js` turns the pieces of kulmine on and off, and `architecture_setup.js` holds the
// parts to set up.
import {LIFT, beside, fillPanel, fillStory, layOut, markCurrent} from "/architecture_drawings.js";
import {HarnessFiles} from "/architecture_files.js";
import {goOn, isStill, placesNow, stopAnimations, travel} from "/architecture_motion.js";
import {setPose, traceAll} from "/architecture_plates.js";
import {labelMarkup, roomMarkup} from "/architecture_rooms.js";
import {KINDS, markHTML} from "/architecture_rows.js";
import {fillRules, layerOfPlace, markRule, revealPlace, rowOfRule} from "/architecture_rules.js";
import {$, all, drawing, index, isByKeyboard, isWide, momentOrder, page, plans, session, stage, state, styled, takeMap, tip} from "/architecture_state.js";
import {SETUP_ADDRESS, SetupView} from "/architecture_setup.js";
import {SwitchChanges, allSwitchesHTML, controlAt, hideCard, isCardShown, keepCard, leadHTML, leaveCard, pointAtControl, scrollCard, showCard} from "/architecture_switches.js";
import {explain, explainLater, explained, hideExplanation} from "/architecture_tip.js";
import {escapeHtml, toolHTML} from "/actions.js";
import {partOfId} from "/context_part.js";
import {createStore} from "/page_store.js";
import {hasForm} from "/setup_forms.js";
import {isInTextField, read, toast} from "/shared.js";
import {BACK, failureHTML} from "/tree.js";

// ---- One view at a time, named by the address.
function viewAt(hash) {
  const {layers, moments, steps} = state, [viewOrLayer, momentOrStep = ""] = hash.replace("#", "").split("/"), isFlow = viewOrLayer === "flow";
  if (viewOrLayer === "rules") return {name: "rules", layer: layerOfPlace(momentOrStep), moment: -1, step: -1, place: momentOrStep};
  if (viewOrLayer === "setup") return {name: "setup", layer: -1, moment: -1, step: -1, place: hasForm(momentOrStep) ? momentOrStep : ""};
  const layer = layers.findIndex(({slug}) => slug === (isFlow ? momentOrStep : viewOrLayer));
  if (!isFlow) return {name: !isWide() ? "list" : layer < 0 ? "stack" : "plan", layer, moment: -1, step: -1};
  const step = steps.findIndex((_, order) => momentOrStep === `step-${order + 1}`);
  const moment = step >= 0 ? steps[step].moment : moments.findIndex(({slug}) => slug === momentOrStep);
  // A wide window has room for the first moment too.
  return {name: "flow", layer, moment: layer < 0 && moment < 0 && isWide() ? 0 : moment, step};
}

function markView() {
  const {layers, view} = state, isFlow = view.name === "flow", isList = view.name === "list", isRules = view.name === "rules", isSetup = view.name === "setup", [toLayers, toFlow, toRules, toSetup] = all("#views button"),
    chosenSlug = layers[view.layer]?.slug;
  stage.dataset.view = view.name;
  stage.dataset.size = isWide() ? "wide" : "narrow";
  stage.classList.toggle("is-crowded", stage.clientWidth < 848);
  // The chosen layer stays chosen from one drawing to the other.
  toLayers.dataset.address = (isFlow || isRules) && chosenSlug ? `#${chosenSlug}` : "#layers";
  toFlow.dataset.address = !isFlow && chosenSlug ? `#flow/${chosenSlug}` : "#flow";
  toRules.dataset.address = !isRules && layerOfPlace(chosenSlug) >= 0 ? `#rules/${chosenSlug}` : "#rules";
  toSetup.dataset.address = SETUP_ADDRESS;
  for (const [button, isShown] of [[toLayers, !isFlow && !isRules && !isSetup], [toFlow, isFlow], [toRules, isRules], [toSetup, isSetup]]) button.setAttribute("aria-pressed", String(isShown));
  layers.forEach(({label, nameLink, plan, plate, slug}, order) => {
    const isCurrent = order === view.layer;
    // In the list each layer has its name over its files.
    if (isList && label.nextElementSibling !== plan) plan.before(label);
    else if (!isList && label.parentNode !== index) index.append(label);
    label.classList.toggle("is-current", isCurrent);
    if (isList) nameLink.removeAttribute("href");
    else nameLink.href = !isFlow ? `#${slug}` : isCurrent ? "#flow" : `#flow/${slug}`;
    markCurrent(nameLink, isCurrent && !isList);
    plan.classList.toggle("is-open", isList || isCurrent && view.name === "plan");
    plate.classList.toggle("is-flat", isFlow || isCurrent && view.name === "plan");
  });
  session.classList.toggle("is-told", view.step >= 0);
  drawing.classList.toggle("is-told", view.step >= 0);
  if (isFlow) fillPanel();
  if (view.step >= 0) fillStory();
  if (isRules) markRule();
  if (isSetup) setupView.show(view.place);
  harnessFiles.drawMarks();
}

/** Lays out the view on the screen, then lights its marks and tints its comments. */
function draw() {
  layOut();
  harnessFiles.lightPieces();
  harnessFiles.coverMap();
  harnessFiles.comments.tint();
}

/** The views without plates: a list of rows, and the parts to set up. */
const hasPlates = ({name}) => !["rules", "setup"].includes(name);

function place() {
  if (!hasPlates(state.view)) return;
  const {layers, pointedLayer, steps, view} = state, isStack = view.name === "stack", isFlow = view.name === "flow";
  const lit = view.step >= 0 ? steps[view.step].layer : !isFlow ? -1 : pointedLayer >= 0 ? pointedLayer : view.layer;
  stage.classList.toggle("is-pointed", isStack && pointedLayer >= 0);
  layers.forEach((layer, order) => {
    const isPointed = order === pointedLayer, lift = !isPointed || isFlow || order === view.layer ? 0 : isStack ? LIFT : 4;
    if (isWide()) setPose(layer, {...layer.pose, centerY: layer.pose.centerY - lift});
    layer.plate.classList.toggle("is-raised", isPointed);
    layer.roomNames.classList.toggle("is-shown", isStack && isPointed);
    layer.label.classList.toggle("is-dimmed", lit >= 0 && lit !== order);
  });
  all(".acting", drawing).forEach((acting, order) => acting.classList.toggle("is-dimmed", view.step < 0 && lit >= 0 && lit !== order));
}

const isSeen = element => element.isConnected && element.checkVisibility({visibilityProperty: true});
let settledAt = 0, layersScroll = 0;
function show(next, isAtOnce) {
  const isInstant = isAtOnce || !hasPlates(state.view) || !hasPlates(next);
  const {layers, view} = state, before = placesNow(), wasTold = view.step >= 0, isTold = next.step >= 0, focusBefore = document.activeElement, wasFocused = page.contains(focusBefore);
  const isOtherDrawing = view.name !== next.name || next.name === "plan", isTransition = isOtherDrawing || wasTold !== isTold;
  if (isTransition) stage.style.setProperty("--words", `${($(".layer.is-current .about", stage) ?? $(".about", stage)).offsetWidth}px`);
  stopAnimations();
  if (["stack", "list"].includes(view.name)) layersScroll = scrollY;
  hideExplanation();
  hideCard();
  const layerBefore = layers[view.layer];
  Object.assign(state, {view: next, pointedLayer: -1});
  aimed = undefined;
  // The way to another drawing takes the longest, and the way back to the stack less.
  stage.dataset.motion = isInstant ? "none" : isOtherDrawing && next.name !== "stack" ? "long" : isTransition || isTold ? "medium" : "short";
  markView();
  draw();
  if (next.name === "rules" && next.place) revealPlace();
  else if (isOtherDrawing) {
    if (["stack", "list"].includes(next.name)) scrollTo(0, layersScroll);
    else if (stage.getBoundingClientRect().top < 0) scrollTo(0, stage.offsetTop - 16);
  }
  place();
  // A control that leaves with its drawing hands the focus to the layer or the moment that is open, or was.
  if (wasFocused && (document.activeElement !== focusBefore || !isSeen(focusBefore))) {
    const openLink = $(".moment[aria-current]", session) ?? (layers[next.layer] ?? layerBefore)?.nameLink;
    (isTold ? $('.controls [data-turn="1"]', session) : wasTold ? $("[data-story]", session) : openLink?.href && isSeen(openLink) ? openLink : $('#views [aria-pressed="true"]')).focus({preventScroll: true});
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
  if (isWide()) traceAll();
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
  if (!hasPlates(view)) return `#${view.name}${view.place ? `/${view.place}` : ""}`;
  // The list shows several layers: the address is the one of the layer in the middle of the window.
  const layerInView = view.name === "list" && layers.findLast(({label}) => isSeen($("h2", label)) && $("h2", label).getBoundingClientRect().top < innerHeight / 2);
  const layerOrMoment = layerInView || layers[view.layer] || moments[view.moment];
  if (view.name === "flow") return layerOrMoment ? `#flow/${layerOrMoment.slug}` : "#flow";
  return layerOrMoment ? `#${layerOrMoment.slug}` : "#layers";
}

/** Scrolls the rules to the place of the address, and the list of a narrow window to its layer or its moment, over the card of the
 * story. */
function reveal() {
  if (state.view.name === "rules" && state.view.place) return revealPlace();
  if (isWide() || !hasPlates(state.view)) return;
  const {layers, view} = state, chosenPlace = view.name === "list" ? layers[view.layer]?.plan : $(".moment[aria-current]", session);
  chosenPlace?.scrollIntoView({block: view.step < 0 ? "start" : "nearest", behavior: "instant"});
}

// ---- Pointing at a layer: its plate rises, and the others fade.
function pointAt(order) {
  if (state.pointedLayer === order || state.view.step >= 0) return;
  state.pointedLayer = order;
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
  for (const mark of all(".kind-mark, .plate-mark, .flow-mark", page)) mark.classList.toggle("is-unlit", Boolean(kind) && mark.dataset.kind !== kind);
}

// Only a move of the mouse points: a file or a kind that comes under a still one stays quiet.
let aimed;
function aim(target) {
  pointAtControl(target);
  followPointer(layerAt(target));
  light(target?.closest("#legend li")?.dataset.shows);
  const anchor = target?.closest(".piece, .flow-mark, .way, .hits .reach");
  if (explained.isPinned || anchor === aimed) return;
  aimed = anchor;
  // In the stack the plate answers first, and a mark once the pointer rests on it.
  if (anchor) explainLater(() => explain(anchor), explained.anchor ? 0 : state.view.name === "stack" ? 300 : 100);
  else explainLater(hideExplanation, 80);
}
document.addEventListener("pointermove", event => { if (state.view && event.pointerType === "mouse" && performance.now() > settledAt) aim(event.target); });
// A finger leaves the page at the end of every tap.
document.documentElement.addEventListener("pointerleave", ({pointerType}) => { if (state.view && pointerType === "mouse") aim(); });
document.addEventListener("focusin", ({target}) => {
  if (target.matches(".piece:focus-visible")) explain(target, {isByKeyboard: true});
  if (controlAt(target) && target.matches(":focus-visible")) showCard(target);
});
document.addEventListener("focusout", ({target}) => {
  if (target === explained.anchor && !explained.isPinned) hideExplanation();
  if (controlAt(target)) hideCard();
});
// The card has its place in the window, not on the page.
document.addEventListener("scroll", scrollCard, {passive: true, capture: true});

// ---- Keys and clicks.
function turnTo(turn) {
  const hash = beside(turn);
  if (hash) visit(hash);
}

document.addEventListener("pointerdown", ({target, pointerType}) => {
  state.lastInput = pointerType || "mouse";
  leaveCard(target);
}, true);
document.addEventListener("keydown", event => {
  state.lastInput = "keyboard";
  if (!state.view || event.metaKey || event.ctrlKey || event.altKey) return;
  // The keys typed in a field or in the comments are theirs, and so is the Esc that closes the surface opened last.
  if (isInTextField(event) || event.target.closest?.(".k-ui") || event.key === "Escape" && $(".k-ui-panel, .k-toolbar, .k-reason, .placing")) return;
  // The comment tool of an open explanation is one Tab after its file, though it lies at the end of the page.
  const commentTool = explained.isPinned && $("[data-act=comment]", tip);
  if (event.key === "Tab" && !event.shiftKey && commentTool && event.target === explained.anchor) {
    event.preventDefault();
    commentTool.focus();
  } else if (event.key === "Escape") {
    if (isCardShown()) return hideCard();
    if (tip.contains(event.target)) explained.anchor.focus();
    if (explained.isPinned || explained.anchor && !harnessFiles.openPath) hideExplanation();
    else if (harnessFiles.openPath) harnessFiles.closeFile();
    else visit(state.view.step >= 0 ? "#flow" : "#layers");
  } else if (state.view.name === "flow" && page.contains(event.target) && ["ArrowLeft", "ArrowRight"].includes(event.key)) turnTo(event.key === "ArrowRight" ? 1 : -1);
}, true);

function followLink(link) {
  // The list of the moment before closes, and the tapped link stays under the user's finger.
  const {top} = link.getBoundingClientRect(), wasFlow = state.view.name === "flow";
  visit(link.dataset.address ?? link.getAttribute("href"));
  if (wasFlow && state.view.name === "flow" && !isWide() && state.view.step < 0) scrollBy(0, link.getBoundingClientRect().top - top);
}

function pressPiece(row) {
  const [managedPath] = state.placeById.get(row.dataset.piece).piece.managed;
  if (managedPath) harnessFiles.open(managedPath);
  else if (explained.anchor === row && explained.isPinned) hideExplanation();
  else explain(row, {isPinned: true, isByKeyboard: isByKeyboard()});
}

/** Puts a rule in the address, marks its row and explains it. */
function pressRule(row) {
  const isExplained = explained.anchor === row;
  history.replaceState(null, "", `#rules/${row.dataset.rule}`);
  state.view = viewAt(location.hash);
  markView();
  if (isExplained) hideExplanation();
  else explain(row, {isPinned: true, isByKeyboard: isByKeyboard()});
}

/** Opens the file of a rule at its text. */
async function openRuleFile(ruleId) {
  const {path, section} = state.ruleById.get(ruleId).rule;
  await harnessFiles.open(path, {key: section});
  harnessFiles.revealRule(ruleId);
}

document.addEventListener("click", event => {
  // Before the map arrives a link changes only the address, and the map opens there.
  if (!state.view || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const {target} = event, {layers, moments, view} = state, control = controlAt(target);
  if (control) {
    hideExplanation();
    return switchChanges.press(control);
  }
  if (target.closest("#card")) return;
  const linkOverFile = target.closest('.about-file a[href^="#"]');
  if (linkOverFile) {
    event.preventDefault();
    return harnessFiles.leaveForView(() => { visit(linkOverFile.getAttribute("href")); reveal(); });
  }
  const [link, mark, piece, rule, hit, turnTool] = ['#map :is(a[href^="#"], [data-address])', ".flow-mark", ".piece", ".rule", ".hits > g", "[data-turn]"].map(selector => target.closest(selector));
  if (link) {
    event.preventDefault();
    followLink(link);
  } else if (mark) visit(`#flow/${moments[momentOrder(mark.dataset.moment)].slug}`);
  else if (view.name === "stack" && target.closest(".about") && getSelection().isCollapsed) visit(`#${layers[layerAt(target)].slug}`);
  else if (hit) visit(`#${layers[layerAt(hit)].slug}`);
  else if (turnTool) turnTo(Number(turnTool.dataset.turn));
  else if (target.closest("[data-story]")) visit("#flow/step-1");
  else if (target.closest("#tip [data-act=comment]")) {
    const row = explained.anchor;
    hideExplanation();
    return harnessFiles.comments.writeOn(row);
  }
  const linkInTip = target.closest("#tip a");
  if (linkInTip) {
    event.preventDefault();
    return linkInTip.dataset.found ? showPiece(linkInTip.dataset.found) : openRuleFile(linkInTip.dataset.ruleFile);
  }
  if (piece) pressPiece(piece);
  else if (rule) pressRule(rule);
  // A match of the search has just opened the explanation of its piece.
  else if (!target.closest("#tip, #list")) hideExplanation();
});

// ---- The map comes from the app, and again when the user returns to this tab: another tab or a person may have changed the choices.
const legendRow = (kind, name, effect, attributes = "", isOff = false) => `<li ${attributes} data-tip="${effect}">${markHTML(kind, isOff)}${name}<span class="unseen">, ${effect}</span></li>`;
$("#legend").innerHTML = Object.entries(KINDS).map(([kind, {name, effect}]) => legendRow(kind, name, effect, `data-shows="${kind}"`)).join("")
  + legendRow("hook", "Off", "off in this project", 'id="off-mark" hidden', true);

const turnTools = thing => toolHTML("previous", {name: `Previous ${thing}`, attributes: {"data-turn": "-1"}}) + toolHTML("next", {name: `Next ${thing}`, attributes: {"data-turn": "1"}});
function sessionMarkup() {
  const {moments, returns, story} = state;
  // You see your message, then the reply.
  const seenAt = {UserPromptSubmit: `<span class="seen is-yours is-said">${escapeHtml(story.request)}</span>`, Render: `<span class="seen">${escapeHtml(story.reply)}</span>`};
  return `<div class="intro"><button type="button" class="btn primary" data-story>Follow one message</button>
      <div class="story"><div class="controls">${turnTools("step")}<p class="step-count"></p>${toolHTML("close", {label: "Close the message", attributes: {"data-address": "#flow"}})}</div>
        <div class="bubble" data-k-section aria-live="polite"></div></div></div>
    <p class="seen-name">On your screen</p>
    ${moments.map(({id, name, slug}) => `<a class="moment" data-ui-ignore="inset" href="#flow/${slug}"><span class="when">${escapeHtml(name)}</span>${seenAt[id] ?? ""}${
      returns.filter(way => way.from === id).map(way => `<span class="ways">${escapeHtml(way.name)}</span>`).join("")}</a>`).join("")}
    <section class="panel" data-k-section><header><h2></h2><code></code><div class="turns">${turnTools("event")}</div></header><div class="body"></div></section>`;
}

/** Writes the page of a new map, and gives each layer its elements. */
function build() {
  const {layers, moments} = state, lead = leadHTML();
  $("#project").textContent = state.project;
  document.title = `Architecture | ${state.project}`;
  fillRules();
  $("#all-switches").innerHTML = allSwitchesHTML();
  $("#lead").innerHTML = lead;
  $("#lead").hidden = !lead;
  index.innerHTML = `<a class="all quiet" href="#layers">All layers</a>${layers.map(labelMarkup).join("")}`;
  plans.innerHTML = layers.map(({parts, slug}) =>
    `<section class="plan" id="plan-${slug}" data-k-section aria-labelledby="name-${slug}">${parts.map(roomMarkup).join("")}</section>`).join("");
  drawing.innerHTML = `<g class="axes"></g>${layers.map(() => `<g class="frame"></g><g class="plate"></g>`).join("")}
    <g class="leaders"></g><g class="session"></g>${layers.map(() => `<g class="room-names"></g>`).join("")}<g class="hits">${layers.map(() => "<g><path/><g></g></g>").join("")}</g>`;
  session.style.setProperty("--moments", moments.length);
  session.innerHTML = sessionMarkup();
  $("#off-mark").hidden = ![...state.placeById.values()].some(({piece}) => piece.is_off);
  const [labels, planSections, frames, plates, roomNames, hits] = [[".layer", index], [".plan"], [".frame"], [".plate"], [".room-names"], [".hits > g > path"]].map(([selector, root]) => all(selector, root));
  layers.forEach((layer, order) => {
    // The upper plates come after the lower ones, to lie over them.
    const drawnOrder = layers.length - 1 - order;
    Object.assign(layer, {label: labels[order], nameLink: $(".layer-name", labels[order]), plan: planSections[order], rooms: all(".room", planSections[order]), frame: frames[drawnOrder],
      plate: plates[drawnOrder], roomNames: roomNames[order], hit: hits[drawnOrder]});
  });
  stage.hidden = false;
}

let lastMapJson = "";
/** The attributes that tell a row, a link or a control of the map from the others. */
const IDENTITIES = ["data-piece", "data-rule", "data-switch", "data-setting", "data-all", "data-fixed", "href"];
/** Draws the map when it changed, with the focus on the same file, link or switch as before. */
function drawMap(map) {
  const mapJson = JSON.stringify(map);
  if (mapJson === lastMapJson) return;
  lastMapJson = mapJson;
  const {activeElement} = document, identity = page.contains(activeElement) && IDENTITIES.find(name => activeElement.hasAttribute(name));
  const focusedSelector = identity && `[${identity}="${CSS.escape(activeElement.getAttribute(identity))}"]`;
  keepCard(() => {
    takeMap(map);
    build();
    settle();
    if (focusedSelector) all(focusedSelector, page).find(isSeen)?.focus({preventScroll: true});
  });
  harnessFiles.drawAbout();
}

// Grows as a change of a switch starts and ends: the press that brings the focus back to the window starts a reading too, whose answer
// may hold the earlier choice.
let nOfSwitchMoments = 0;
/** Takes the map after a change of a switch, or draws the one on the screen again when the change failed. */
function takeSwitchedMap(map) {
  nOfSwitchMoments += 1;
  const newMap = map ?? JSON.parse(lastMapJson);
  lastMapJson = "";
  drawMap(newMap);
}

/** Reads the map again, and keeps the one on the screen when the reading fails. */
const readMap = () => {
  const nOfEarlierMoments = nOfSwitchMoments;
  return read("/api/architecture").then(map => { if (nOfSwitchMoments === nOfEarlierMoments) drawMap(map); }, () => {});
};

/** Shows the row of a piece on the map, in the view on the screen or in the piece's layer, with its explanation. */
async function showPiece(id) {
  await harnessFiles.showMap();
  const rowOf = () => all(".piece", page).find(row => row.dataset.piece === id && isSeen(row));
  if (!rowOf()) visit(`#${state.layers[state.placeById.get(id).layer]?.slug ?? "layers"}`, true);
  const row = rowOf();
  row.scrollIntoView({block: "center", behavior: "instant"});
  row.focus({preventScroll: true});
  explain(row, {isPinned: true});
}

/** Shows the row of a rule in the list, with its explanation. */
async function showRule(id) {
  await harnessFiles.showMap();
  visit(`#rules/${id}`, true);
  revealPlace();
  rowOfRule(id).focus({preventScroll: true});
  explain(rowOfRule(id), {isPinned: true});
}

/** Shows the commented view: a section of a file opens the file, and any other address a view of the map. */
async function openCommented(address) {
  const part = partOfId(address);
  if (part) return harnessFiles.open(part.path, {key: part.key});
  await harnessFiles.showMap();
  if (address !== addressNow()) visit(address, true);
  reveal();
}

const screenStore = createStore("@screen/architecture");
const harnessFiles = new HarnessFiles({screenStore, map: {read: readMap, fit: settle, showPiece, showRule, hasFailed: () => !$("#error").hidden, start}, views: {now: addressNow, open: openCommented}});

const switchChanges = new SwitchChanges({changes: harnessFiles.changes, takeMap: takeSwitchedMap});
const setupView = new SetupView({changes: harnessFiles.changes, visit: address => visit(address, true), isShown: () => state.view?.name === "setup"});

/** Gives an address of the Settings screen, which joined this one, its new form: `/settings#linear` arrives here as `?setup#linear`. */
function takeOldAddress() {
  if (!new URLSearchParams(location.search).has("setup")) return;
  history.replaceState(null, "", `${location.pathname}${SETUP_ADDRESS}${location.hash.replace("#", "/")}`);
}

/** Leads an address with the name of a switch in place of a form, as `/settings#commits` once did, to the switch. */
function revealNamedSwitch() {
  const name = location.hash.replace(`${SETUP_ADDRESS}/`, ""), layer = state.layers.find(({parts}) => parts.some(({switch: ownSwitch, setting}) => ownSwitch && [ownSwitch.key, setting?.key].includes(name)));
  if (!layer) return;
  history.replaceState(null, "", `#${layer.slug}`);
  show(viewAt(location.hash), true);
  const control = all(`[data-setting="${name}"], [data-switch="${name}"]`, page).find(isSeen);
  control?.scrollIntoView({block: "center", behavior: "instant"});
  control?.focus({preventScroll: true});
}

const pathInAddress = () => new URLSearchParams(location.search).get("file") ?? "";
addEventListener("popstate", async () => {
  if (!state.view) return;
  harnessFiles.placeMap(Boolean(location.hash));
  show(viewAt(location.hash), isByKeyboard() || isStill.matches);
  reveal();
  revealNamedSwitch();
  if (pathInAddress() !== harnessFiles.openPath) await harnessFiles.open(pathInAddress(), {historyMethod: ""});
});

history.scrollRestoration = "manual";
let shownWidthPx = 0;
new ResizeObserver(() => {
  if (!state.view || stage.clientWidth === shownWidthPx) return;
  shownWidthPx = stage.clientWidth;
  settle();
}).observe(stage);
addEventListener("resize", () => {
  if (state.view?.name === "stack") settle();
  harnessFiles.coverMap();
});
addEventListener("focus", () => {
  if (!state.view) return;
  readMap();
  setupView.read();
});

/** Reads the map and its files together, so the screen takes its final layout at once. */
async function start() {
  takeOldAddress();
  const path = pathInAddress(), isRetry = $("#error").contains(document.activeElement);
  $("#error").hidden = true;
  $("#loading").hidden = false;
  if (path) harnessFiles.expect();
  try {
    const [map, reviewedFiles] = await Promise.all([read("/api/architecture"), read("/api/review/files")]);
    $("#loading").hidden = true;
    drawMap(map);
    harnessFiles.takeFiles(reviewedFiles);
  } catch (error) {
    harnessFiles.showPane(false);
    $("#loading").hidden = true;
    $("#error").innerHTML = failureHTML(error);
    $("#error").hidden = false;
    if (isRetry) $("#error button").focus();
    return;
  }
  if (isRetry) $("h1").focus();
  screenStore.start();
  harnessFiles.comments.refresh().catch(error => toast(error.message));
  harnessFiles.placeMap(Boolean(location.hash));
  if (path) await harnessFiles.open(path, {historyMethod: ""});
  else if (!location.hash) await harnessFiles.openFirst();
  // Old feedback may name a deleted rule.
  if (state.view.name === "rules" && state.view.place && state.view.layer < 0) toast(`kulmine has no rule ${state.view.place}.`);
  reveal();
  revealNamedSwitch();
  if (state.view.name !== "setup") setupView.read();
}
$("#back").innerHTML = BACK;
$("#back").addEventListener("click", () => harnessFiles.showList());
$("#error").addEventListener("click", ({target}) => { if (target.closest("button")) start(); });
start();
