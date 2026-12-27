// The plates of the Architecture screen: a plan of rooms for each layer, the plate traced from it, and the projection that turns
// the plate from one drawing to the next.
import {$, all, index, isWide, stage, state, styled, sum} from "/architecture_state.js";
import {escapeHtml} from "/shared.js";

// ---- The rooms of a plan. Rooms of one row share its height, so their walls meet. Of the ways to keep the parts in order the lowest plan wins, then the
// one with the least empty floor.
const waysToSplit = (parts, most) => !parts.length ? [[]] : parts.slice(0, most).flatMap((_, last) =>
  waysToSplit(parts.slice(last + 1), most).map(rowsAfter => [parts.slice(0, last + 1), ...rowsAfter]));
const roomHeight = part => 96 + 44 * part.pieces.length;
const planHeight = split => sum(split.map(parts => Math.max(...parts.map(roomHeight))));
const emptiness = split => planHeight(split) - sum(split.map(parts => sum(parts.map(roomHeight)) / parts.length));
function arrange({plan, rooms, parts}, nOfColumns, width) {
  plan.style.width = `${width}px`;
  const [split] = waysToSplit(parts, nOfColumns).sort((one, other) => planHeight(one) - planHeight(other) || emptiness(one) - emptiness(other));
  split.flatMap(neighbours => neighbours.map(() => 6 / neighbours.length)).forEach((nOfTracks, order) => rooms[order].style.setProperty("--tracks", nOfTracks));
}

// ---- The tracing. Each plate is traced from its plan, so the stack shows the rooms and the files where the plan has them.
export const planWidth = () => isWide() ? stage.clientWidth - parseFloat(styled("--key-width")) - 32 : stage.clientWidth;
const nOfPlanColumns = width => width >= 700 ? 3 : width >= 480 ? 2 : 1;

export const rectangle = ({left, top, width, height}) => `M${left} ${top}h${width}v${height}h${-width}z`;
function rounded(width, height) {
  const radius = 12, bend = (across, down) => `a${radius} ${radius} 0 0 1 ${across * radius} ${down * radius}`;
  return `M${radius} 0H${width - radius}${bend(1, 1)}V${height - radius}${bend(-1, 1)}H${radius}${bend(-1, -1)}V${radius}${bend(1, -1)}z`;
}

function trace(layer) {
  const {plan, rooms, parts, plate} = layer;
  const traced = layer.traced = {width: plan.offsetWidth, height: plan.offsetHeight, rooms: rooms.map((room, order) => ({
    left: room.offsetLeft + 1, top: room.offsetTop + 1, width: room.offsetWidth, height: room.offsetHeight, name: parts[order].name, isOff: parts[order].is_off}))};
  const outline = rounded(traced.width, traced.height);
  const openings = traced.rooms.filter(room => room.isOff).map(({left, top, width, height}) =>
    rectangle({left: left + 8, top: top + 8, width: width - 16, height: height - 16})).join("");
  const body = outline + openings;
  const walls = traced.rooms.map(({left, top, width, height}) => (left > 2 ? `M${left} ${top}v${height}` : "") + (top > 2 ? `M${left} ${top}h${width}` : "")).join("");
  traced.dots = rooms.flatMap((room, order) => all(".dot", room).map(dot => ({left: traced.rooms[order].left + dot.offsetLeft + dot.offsetWidth / 2,
    top: traced.rooms[order].top + dot.offsetTop + dot.offsetHeight / 2, kind: dot.dataset.kind, id: dot.parentElement.dataset.piece,
    isOff: dot.parentElement.classList.contains("is-off")})));
  const discs = traced.dots.map(({left, top, kind, id, isOff}) => `<g class="disc" data-kind="${kind}" data-piece="${escapeHtml(id)}"><path d="M${left} ${top}h.01"/>${
    isOff ? `<path class="hollow" d="M${left} ${top}h.01"/>` : ""}</g>`).join("");
  plate.innerHTML = [1, .75, .5, .25].map(share => `<g class="depth" style="transform: translateY(calc(var(--thickness) * ${share}))"><path
    class="turning side${share === 1 ? " lowest" : ""}" d="${body}"/></g>`).join("") + `<g class="turning"><path class="face" d="${body}"/>
    <g class="inside"><path class="walls" d="${walls}"/><path class="opening" d="${openings}"/>${discs}</g><path class="outline" d="${outline}"/></g>`;
}

// Every plate has the rooms of a wide plan, which is at least as tall as the names beside it.
const WIDE_PLAN_WIDTH = 832;
export function traceAll() {
  const width = planWidth(), nOfColumns = nOfPlanColumns(width);
  for (const layer of state.layers) {
    layer.plan.style.minHeight = `${72 + 48 * state.layers.length}px`;
    arrange(layer, 3, nOfColumns === 3 ? width : WIDE_PLAN_WIDTH);
    trace(layer);
    if (!isWide()) layer.plan.style.minHeight = "";
    arrange(layer, nOfColumns, width);
    layer.plate.classList.toggle("is-rearranged", nOfColumns < Math.min(3, layer.rooms.length));
  }
}

// ---- The projection. A pose is a true one at every frame of a transition: the plate turns, the eye rises, and nothing bends.
const transformOf = ({centerX, centerY, tilt, turn, width, depth}, natural) => [`translate(${centerX}px, ${centerY}px)`, `scale(${tilt})`,
  `rotate(${turn}deg)`, `scale(${width / natural.width}, ${depth / natural.height})`, `translate(${-natural.width / 2}px, ${-natural.height / 2}px)`].join(" ");
function projected({centerX, centerY, tilt, turn, width, depth}, across, along) {
  const angle = turn * Math.PI / 180, right = across * width, down = along * depth;
  return [centerX + tilt[0] * (right * Math.cos(angle) - down * Math.sin(angle)), centerY + tilt[1] * (right * Math.sin(angle) + down * Math.cos(angle))];
}
// A plate from an angle, by its width on the screen. From the side it is a line at every turn.
const PROPORTION = 1.3;
export const FROM_THE_SIDE = .001;
export function fromAnAngle(centerX, centerY, breadth, tilt, thickness) {
  const depth = breadth * Math.SQRT2 / (1 + PROPORTION);
  return {centerX, centerY, tilt: [1, tilt], turn: -45, width: depth * PROPORTION, depth, thickness};
}
// The front corner of a plate is off its middle by this share of its breadth, and its left corner is as much under it.
export const SKEW = (PROPORTION - 1) / (PROPORTION + 1) / 2;
/** The corners as they are drawn: the plate's rounding pulls each in by a little, `inset` of its width and depth. */
export const corners = (pose, inset = .008) => [[-.5, -.5], [.5, -.5], [.5, .5], [-.5, .5]].map(([across, along]) =>
  projected(pose, across * (1 - inset), along * (1 - inset)));
export const placeOn = ({pose, traced}, left, top) => projected(pose, left / traced.width - .5, top / traced.height - .5);

export function setPose(layer, pose) {
  layer.plate.style.setProperty("--pose", transformOf(pose, layer.traced));
  layer.plate.style.setProperty("--thickness", `${pose.thickness}px`);
  layer.plan.style.setProperty("--pose", transformOf(pose, {width: layer.plan.offsetWidth, height: layer.plan.offsetHeight}));
}

/** The end of a layer's name with its marks, from the left edge of the labels. The box of a name on two lines is wider than its
 * words: a leader starts from the words of the first. */
export function endOfName({label, nameLink}) {
  const words = document.createRange(), marks = $("h2 .marks", label)?.getBoundingClientRect();
  words.selectNodeContents(nameLink);
  return Math.max(words.getClientRects()[0].right, marks?.width ? marks.right : 0) - index.getBoundingClientRect().left;
}
