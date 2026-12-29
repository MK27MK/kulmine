// The three drawings of the Architecture screen: the stack of layers from an angle, a layer's plan from above, and the flow of a
// session from the side, with the panel under it and the story of one message. A narrow window has the list of the layers, with
// their files by name, in place of the stack and the plans.
import {FROM_THE_SIDE, SKEW, corners, endOfName, fromAnAngle, placeOn, planWidth, rectangle} from "/architecture_plates.js";
import {kindOf, markHTML, markPath, nameAndFile, pieceMarkup, toolWords} from "/architecture_rows.js";
import {$, all, clamp, drawing, foot, index, isWide, momentOrder, session, stage, state, sum, waitingList} from "/architecture_state.js";
import {escapeHtml, rich} from "/actions.js";

// ---- The stack. A plate rises by LIFT when its layer is pointed at.
export const LIFT = 8;
// The steepest view in which no plate covers a file of the one under it. The front edges of a plate fall at 45° before the tilt.
function steepest(breadth, pitch) {
  const pose = fromAnAngle(0, 0, breadth, 1, 0);
  const limits = state.layers.slice(1).flatMap(({traced}) => traced.marks.map(({left, top}) => {
    const [across, height] = placeOn({pose, traced}, left, top), frontEdge = breadth / 2 - Math.abs(across + breadth * SKEW);
    return (pitch - 12) / Math.max(1, frontEdge - height);
  }));
  return clamp(.2, Math.min(...limits), .5);
}

function layOutStack() {
  const {layers} = state, width = stage.clientWidth, namesWidth = Math.min(400, Math.round(width * .38));
  const breadth = width - namesWidth - 48, centerX = width - breadth / 2, nameMiddle = 14;
  index.style.width = `${namesWidth}px`;
  // The plates stand as far apart as the window allows, and never closer than the words beside them. `waitingList` over the stack
  // moves it down and leaves its shape.
  const closest = Math.max(...layers.map(({label}) => label.offsetHeight)) + 22, stageTop = stage.offsetTop - waitingList.offsetHeight;
  const freeHeight = innerHeight - stageTop - foot.offsetHeight - 24;
  const heightOf = pitch => (layers.length - 1) * pitch + breadth * steepest(breadth, pitch) + 28;
  let pitch = Math.max(144, closest);
  while (pitch > closest && heightOf(pitch) > freeHeight) pitch -= 1;
  const tilt = steepest(breadth, pitch), reach = breadth * tilt / 2;
  // A mark is at most 10 px wide, and leaves a pixel before the next one on the most crowded plate.
  const gap = 44 * fromAnAngle(0, 0, breadth, tilt, 0).depth / Math.max(...layers.map(({traced}) => traced.height)) * Math.hypot(1, tilt) / Math.SQRT2;
  stage.style.setProperty("--mark-scale", clamp(4, gap - 1, 10) / 10);
  const drop = breadth * tilt * SKEW, first = Math.round(Math.max(reach, nameMiddle - drop));
  index.style.top = `${Math.round(first + drop - nameMiddle)}px`;
  const height = Math.max(heightOf(pitch), index.offsetTop + (layers.length - 1) * pitch + layers.at(-1).label.offsetHeight + 24);
  stage.style.height = `${height}px`;
  layers.forEach((layer, order) => {
    layer.pose = fromAnAngle(centerX, first + order * pitch, breadth, tilt, 4);
    layer.label.style.height = `${pitch}px`;
    const {pose, traced, hit} = layer, [left, , right, front] = corners(pose), isLast = order === layers.length - 1;
    // The plates stand one over the other, on the files under every layer.
    const guides = [left, front, right].map(([across, top]) => `M${across} ${top}V${isLast ? height : top + pitch}`).join("");
    layer.frame.innerHTML = `<path class="leader" d="M${endOfName(layer) + 16} ${left[1]}H${left[0]}"/><path class="guide" d="${guides}"/>`;
    hit.setAttribute("d", `M${corners(pose).map(corner => corner.join(" ")).join("L")}z`);
    hit.nextElementSibling.innerHTML = traced.marks.map(({left, top, id}) =>
      `<path class="reach" data-piece="${escapeHtml(id)}" d="M${placeOn(layer, left, top).join(" ")}v${-LIFT}"/>`).join("");
    layer.roomNames.innerHTML = traced.rooms.map(({left, top, width, height, name, isOff}) => {
      const [across, middle] = placeOn(layer, left + width / 2, top + height / 2), lines = inLines(isOff ? `${name}, off` : name);
      return lines.map((line, position) => `<text class="${isOff ? "is-off" : ""}" x="${across}" y="${middle - LIFT + (position - (lines.length - 1) / 2) * 16}">${escapeHtml(line)}</text>`).join("");
    }).join("");
  });
  $(".leaders", drawing).innerHTML = "";
}

// A long name breaks at the space nearest to its middle.
function inLines(name) {
  const spaces = [...name.matchAll(/ /g)].map(({index}) => index);
  if (name.length <= 22 || !spaces.length) return [name];
  const [middle] = spaces.sort((one, other) => Math.abs(one - name.length / 2) - Math.abs(other - name.length / 2));
  return [name.slice(0, middle), name.slice(middle + 1)];
}

// ---- A layer's plan, and the rest of the stack as the key at its side.
function layOutPlan() {
  const {layers, view} = state, current = layers[view.layer], width = planWidth(), height = current.plan.offsetHeight;
  index.style.top = "0px";
  for (const layer of layers) {
    layer.pose = layer === current ? {centerX: stage.clientWidth - width / 2, centerY: height / 2, tilt: [1, 1], turn: 0, width, depth: height, thickness: 0}
      : fromAnAngle(index.offsetWidth - 28, layer.label.offsetTop + layer.label.offsetHeight / 2, 50, .4, 2);
  }
  stage.style.setProperty("--mark-scale", 1);
  stage.style.height = `${Math.max(height, index.offsetHeight) + 32}px`;
  $(".leaders", drawing).innerHTML = `<path class="leader" d="M${endOfName(current) + 12} ${current.label.offsetTop + 22}H${corners(current.pose)[0][0]}"/>`;
}

// ---- The list. The style sheet lays it out, once the sizes of a wide window are gone.
function layOutList() {
  stage.style.height = "";
  for (const {plan} of state.layers) plan.style.width = plan.style.minHeight = "";
}

function layOutRules() {
  // The plans, out of sight, keep the sizes that the plates of a wide window come from.
  if (isWide()) stage.style.height = "";
  else layOutList();
}

// ---- The flow: floors from the side, a column for each moment, and the ways back above them.
const LANE = 18, STEP = 13, FLOOR = 44;
// In the story the floors stand apart, with room over each for the words of the acting file.
const TOLD_FLOOR = 120;
const nOfLines = (piecesByColumn, perLine) => Math.ceil(Math.max(1, ...piecesByColumn.map(pieces => pieces.length)) / perLine);

function layOutFlow() {
  const {layers, view} = state, heads = all(".moment", session), isTold = view.step >= 0, places = [];
  stage.style.height = "";
  if (isWide()) {
    const start = Math.round(clamp(168, stage.clientWidth * .2, 200)), width = stage.clientWidth - start, inset = 12;
    stage.style.setProperty("--names-width", `${start}px`);
    const perLine = Math.max(2, Math.floor((heads[0].offsetWidth - inset) / STEP));
    const lanesHeight = state.returns.length * LANE + 8, namesHeight = Math.max(...heads.map(head => $(".when", head).offsetHeight)) + 12;
    const seenHeight = isTold ? Math.max(...all(".seen", session).map(words => words.offsetHeight)) + 12 : 0, top = lanesHeight + namesHeight + seenHeight;
    const heights = layers.map(({actingByMoment}) => Math.max(isTold ? TOLD_FLOOR : FLOOR, nOfLines(actingByMoment, perLine) * STEP + 20));
    for (const [name, height] of Object.entries({lanes: lanesHeight, names: namesHeight, moment: top - lanesHeight + sum(heights)})) stage.style.setProperty(`--${name}`, `${height}px`);
    index.style.top = `${top}px`;
    index.style.width = `${start}px`;
    layers.forEach((layer, order) => {
      const line = top + sum(heights.slice(0, order + 1));
      layer.label.style.height = `${heights[order]}px`;
      layer.slab = {left: start, top: line, width, height: 4};
      layer.pose = fromAnAngle(start + width / 2, line, width, FROM_THE_SIDE, 4);
      layer.actingByMoment.forEach((pieces, moment) => pieces.forEach(({piece}, position) => places.push({layer: order, moment, piece,
        left: heads[moment].offsetLeft + inset + position % perLine * STEP, top: line - 10 - Math.floor(position / perLine) * STEP})));
    });
  } else {
    // Two marks fit in the narrowest column.
    const column = Math.max(36, Math.floor((stage.clientWidth - 164) / layers.length)), perLine = Math.floor((column - 12) / 12);
    const intro = $(".intro", session), lineOf = order => stage.clientWidth - column * (order + 1) + 4;
    // A name and its marks leave room for the line down to its column.
    layers.forEach(({label, nameLink}, order) => { nameLink.style.maxWidth = `${lineOf(order) - 32 - ($("h2 .marks", label)?.offsetWidth ?? 0)}px`; });
    stage.style.setProperty("--columns", `${column * layers.length + 4}px`);
    stage.style.setProperty("--index-height", `${index.offsetHeight}px`);
    index.style.top = `${intro.offsetTop + intro.offsetHeight + 8}px`;
    heads.forEach((head, moment) => { head.style.minHeight = `${nOfLines(layers.map(({actingByMoment}) => actingByMoment[moment]), perLine) * 12 + 32}px`; });
    const first = heads[0].offsetTop, height = heads.at(-1).offsetTop + heads.at(-1).offsetHeight - first;
    layers.forEach((layer, order) => {
      const line = lineOf(order);
      layer.slab = {left: line - 1, top: first, width: 2, height};
      layer.pose = {...fromAnAngle(line, first + height / 2, height, 1, 0), tilt: [FROM_THE_SIDE, 1]};
      layer.actingByMoment.forEach((pieces, moment) => pieces.forEach(({piece}, position) => places.push({layer: order, moment, piece,
        left: line + 11 + position % perLine * 12, top: heads[moment].offsetTop + 22 + Math.floor(position / perLine) * 12})));
    });
  }
  drawSession(heads, places);
}

/** The ways back from a moment to an earlier one, the lit ones last so that they lie over the others. */
function wayMarkups(heads) {
  const {view, steps} = state, isAcross = isWide(), middleHead = heads[Math.floor(heads.length / 2)];
  const isLit = way => way.start === view.moment && (view.step < 0 || Boolean(steps[view.step].goes_back));
  const ways = state.returns.map(way => ({...way, start: momentOrder(way.from), end: momentOrder(way.to)}))
    .sort((one, other) => (one.start - one.end) - (other.start - other.end));
  return ways.map((way, order) => {
    const start = heads[way.start], end = heads[way.end], height = (ways.length - order - 1) * LANE + 10, left = 24 - order * 7, middle = head => head.offsetTop + 22;
    const line = isAcross ? `M${start.offsetLeft} ${start.offsetTop}V${height}H${end.offsetLeft}V${end.offsetTop}m-4 -5l4 5l4 -5` : `M30 ${middle(start)}H${left}V${middle(end)}H30m-5 -4l5 4l-5 4`;
    return {isLit: isLit(way), markup: `<g class="way${isLit(way) ? " is-lit" : ""}" data-way="${escapeHtml(way.name)}"><path class="reach" d="${line}"/><path class="lane" d="${line}"/>${
      isAcross ? `<text x="${middleHead.offsetLeft + 8}" y="${height + 4}">${escapeHtml(way.name)}</text>` : ""}</g>`};
  }).sort((one, other) => one.isLit - other.isLit).map(({markup}) => markup);
}

function drawSession(heads, places) {
  const {layers, moments, steps, view} = state, isAcross = isWide();
  const toldPlaces = steps.slice(0, view.step + 1).map(({piece, moment}, order) => ({...places.find(place => place.piece === piece && place.moment === moment), order}));
  const panel = $(".panel", session), lastFloor = heads[0].offsetTop + heads[0].offsetHeight;
  $(".axes", drawing).innerHTML = !isAcross ? "" : heads.map((head, order) => `<path class="axis${order === view.moment ? " is-chosen" : ""}" d="M${head.offsetLeft} ${head.offsetTop}V${
    order === view.moment && !panel.hidden ? panel.offsetTop : lastFloor}"/>`).join("");
  $(".leaders", drawing).innerHTML = isAcross ? "" : layers.map(layer => {
    const height = index.offsetTop + layer.label.offsetTop + layer.nameLink.offsetTop + 10;
    return `<path class="leader" d="M${endOfName(layer) + 12} ${height}H${layer.pose.centerX}V${heads[0].offsetTop}"/>`;
  }).join("");
  const flowMarkMarkup = ({piece, moment, left, top}) => `<path class="flow-mark" data-kind="${kindOf(piece)}" data-piece="${escapeHtml(piece.id)}" data-moment="${moments[moment].id}"
    transform="translate(${left} ${top}) scale(${isAcross ? 1 : .8})" d="${markPath(kindOf(piece), piece.is_off)}"/>`;
  const markerMarkup = ({order, left, top}) => `<g class="marker${order === view.step ? " is-current" : ""}" style="transform: translate(${left}px, ${top}px)">
    <circle r="9"/><text y="4">${order + 1}</text></g>`;
  $(".session", drawing).innerHTML = wayMarkups(heads).join("") + layers.map(({slab}, order) => {
    const isHere = place => place.layer === order;
    return `<g class="acting"><path class="floor" d="${rectangle(slab)}"/>${places.filter(isHere).map(flowMarkMarkup).join("")}${toldPlaces.filter(isHere).map(markerMarkup).join("")}</g>`;
  }).join("");
  if (toldPlaces.length) placeBubble(toldPlaces.at(-1));
}

function placeBubble({left, top}) {
  const bubble = $(".bubble", session);
  bubble.style.left = bubble.style.top = "";
  if (!isWide()) return;
  const start = clamp($(".moment", session).offsetLeft, left - 20, stage.clientWidth - bubble.offsetWidth);
  bubble.style.left = `${start}px`;
  bubble.style.top = `${top - 20 - bubble.offsetHeight}px`;
  bubble.style.setProperty("--tail", `${left - start - 1}px`);
}

/** Lays out the drawing of the view on the screen. */
export function layOut() {
  index.style.width = "";
  for (const {label, nameLink} of state.layers) label.style.height = nameLink.style.maxWidth = "";
  ({stack: layOutStack, plan: layOutPlan, list: layOutList, flow: layOutFlow, rules: layOutRules})[state.view.name]();
}

// ---- The panel under the flow: the files of a moment, or the moments of a layer.
/** The address of the step, or of the moment, before or after the one on the screen. */
export function beside(turn) {
  const {moments, steps, view} = state;
  if (view.step >= 0) return steps[view.step + turn] && `#flow/step-${view.step + turn + 1}`;
  return view.moment >= 0 && moments[view.moment + turn] && `#flow/${moments[view.moment + turn].slug}`;
}

/** Dims the tool that would go past the first or the last. It stays focusable, so it keeps the focus. */
function markEnds(box) {
  for (const turnTool of all("[data-turn]", box)) turnTool.setAttribute("aria-disabled", String(!beside(Number(turnTool.dataset.turn))));
}

export const markCurrent =(link, isCurrent) => isCurrent ? link.setAttribute("aria-current", "true") : link.removeAttribute("aria-current");
const actingPiece = ({piece, acting}) => pieceMarkup(piece, `<span class="title">${rich(acting.says)}</span>
  <span class="path">${nameAndFile(piece)}</span><span class="tools">${escapeHtml(toolWords(acting.tools))}</span>`);
const groupMarkup = (name, actingPieces) => actingPieces.length ? `<section><h3>${escapeHtml(name)}</h3><ul>${actingPieces.map(entry => `<li>${actingPiece(entry)}</li>`).join("")}</ul></section>` : "";

export function fillPanel() {
  const {layers, moments, view} = state, panel = $(".panel", session), heads = all(".moment", session), layer = layers[view.layer], moment = moments[view.moment];
  panel.hidden = view.step >= 0 || !layer && !moment;
  heads.forEach((head, order) => {
    markCurrent(head, order === view.moment);
    head.href = order === view.moment && !isWide() ? "#flow" : `#flow/${moments[order].slug}`;
  });
  // On a phone the panel opens under the tapped name: the names of the layers, or the moment.
  if (isWide()) session.append(panel);
  else if (layer) heads[0].before(panel);
  else if (moment) heads[view.moment].after(panel);
  if (panel.hidden) return;
  panel.id = `flow-${(layer ?? moment).slug}`;
  $("h2", panel).textContent = (layer ?? moment).name;
  $("header code", panel).textContent = moment?.event ?? "";
  $(".turns", panel).hidden = !moment;
  markEnds(panel);
  $(".body", panel).innerHTML = layer
    ? `<p class="about-moment">${escapeHtml(layer.summary)}</p><div class="groups">${moments.map(({name}, order) => groupMarkup(name, layer.actingByMoment[order])).join("")}</div>`
    : `<p class="about-moment">${escapeHtml(moment.says)}</p>${state.returns.filter(way => way.from === moment.id).map(way =>
      `<p class="about-moment"><b>${escapeHtml(way.name)}</b> to “${escapeHtml(moments[momentOrder(way.to)].name)}”. ${escapeHtml(way.says)}</p>`).join("")}
      <div class="groups">${layers.map(({name, actingByMoment}) => groupMarkup(name, actingByMoment[view.moment])).join("")}</div>`;
}

// ---- The story: one message, told a step at a time on the same floors.
export function fillStory() {
  const {steps, view} = state, {says, piece} = steps[view.step], isLast = view.step === steps.length - 1;
  $(".step-count", session).textContent = `${view.step + 1} of ${steps.length}`;
  $(".bubble", session).id = `step-${view.step + 1}`;
  $(".bubble", session).innerHTML = `<p class="who">${markHTML(kindOf(piece))}<span>${nameAndFile(piece)}</span></p><p>${rich(says)}</p>`;
  markEnds($(".controls", session));
  $(".seen:not(.is-yours)", session).classList.toggle("is-said", isLast);
}
