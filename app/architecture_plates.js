// The plates of the Architecture screen in a wide window: a plan of rooms for each layer, the plate traced from it, and the
// projection that turns the plate from one drawing to the next.
import {markPath} from "/architecture_rows.js";
import {$, all, index, stage, state, styled, sum} from "/architecture_state.js";
import {escapeHtml} from "/actions.js";

// ---- The rooms of a plan. Rooms of one row share its height, so their walls meet. Of the ways to keep the parts in order the lowest plan wins, then the
// one with the least empty floor.
const waysToSplit = (parts, most) => !parts.length ? [[]] : parts.slice(0, most).flatMap((_, order) =>
  waysToSplit(parts.slice(order + 1), most).map(rowsAfter => [parts.slice(0, order + 1), ...rowsAfter]));
const roomHeight = part => 96 + 44 * part.pieces.length;
const planHeight = split => sum(split.map(parts => Math.max(...parts.map(roomHeight))));
const emptiness = split => planHeight(split) - sum(split.map(parts => sum(parts.map(roomHeight)) / parts.length));
function arrange({plan, rooms, parts}, nOfColumns, width) {
  plan.style.width = `${width}px`;
  const [split] = waysToSplit(parts, nOfColumns).sort((oneSplit, otherSplit) => planHeight(oneSplit) - planHeight(otherSplit) || emptiness(oneSplit) - emptiness(otherSplit));
  split.flatMap(neighbours => neighbours.map(() => 6 / neighbours.length)).forEach((nOfTracks, order) => rooms[order].style.setProperty("--tracks", nOfTracks));
}

// ---- The tracing. `traceAll` traces each plate from its plan, so the stack shows the rooms and the files where the plan has them.
export const planWidth = () => stage.clientWidth - parseFloat(styled("--key-width")) - 32;
const nOfPlanColumns = width => width >= 700 ? 3 : 2;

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
  traced.marks = rooms.flatMap((room, order) => all(".kind-mark", room).map(mark => ({left: traced.rooms[order].left + mark.offsetLeft + mark.offsetWidth / 2,
    top: traced.rooms[order].top + mark.offsetTop + mark.offsetHeight / 2, kind: mark.dataset.kind, id: mark.parentElement.dataset.piece,
    isOff: mark.parentElement.classList.contains("is-off")})));
  const plateMarks = traced.marks.map(({left, top, kind, id, isOff}) => `<g transform="translate(${left} ${top})"><path class="plate-mark" data-kind="${kind}" data-piece="${escapeHtml(id)}" d="${markPath(kind, isOff)}"/></g>`).join("");
  plate.innerHTML = [1, .75, .5, .25].map(share => `<g class="depth" style="transform: translateY(calc(var(--thickness) * ${share}))"><path
    class="turning side${share === 1 ? " lowest" : ""}" d="${body}"/></g>`).join("") + `<g class="turning"><path class="face" d="${body}"/>
    <g class="inside"><path class="walls" d="${walls}"/><path class="opening" d="${openings}"/>${plateMarks}</g><path class="outline" d="${outline}"/></g>`;
}

// Every plate has the rooms of a wide plan. A plan is at least as tall as the names beside it.
const WIDE_PLAN_WIDTH = 832;
export function traceAll() {
  const width = planWidth(), nOfColumns = nOfPlanColumns(width);
  for (const layer of state.layers) {
    layer.plan.style.minHeight = `${72 + 48 * state.layers.length}px`;
    arrange(layer, 3, nOfColumns === 3 ? width : WIDE_PLAN_WIDTH);
    trace(layer);
    arrange(layer, nOfColumns, width);
    layer.plate.classList.toggle("is-rearranged", nOfColumns < Math.min(3, layer.rooms.length));
  }
}

// ---- The projection. A pose is a true one at every frame of a transition: the plate turns, the eye rises, and nothing bends.
// `architecture.css` makes the transform of a plate and of its plan from these variables, and moves each of them by the stage's
// clock. A mark on a plate undoes the same transform, so its shape faces the user in every pose.
const poseVariables = ({centerX, centerY, tilt, turn, width, depth}, natural) => ({"--center-x": centerX, "--center-y": centerY, "--tilt-x": tilt[0], "--tilt-y": tilt[1],
  "--turn": `${turn}deg`, "--stretch-x": width / natural.width, "--stretch-y": depth / natural.height, "--middle-x": `${-natural.width / 2}px`, "--middle-y": `${-natural.height / 2}px`});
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

export function setPose({plate, plan, traced}, pose) {
  const setVariables = (element, variables) => { for (const [name, cssNumber] of Object.entries(variables)) element.style.setProperty(name, cssNumber); };
  setVariables(plate, {...poseVariables(pose, traced), "--thickness": `${pose.thickness}px`});
  setVariables(plan, poseVariables(pose, {width: plan.offsetWidth, height: plan.offsetHeight}));
}

/** The end of a layer's name with its marks and its switch, from the left edge of the labels. The box of a name on two lines is wider than its
 * words: a leader starts from the words of the first. */
export function endOfName({label, nameLink}) {
  const words = document.createRange(), marks = ($(".controls-of-layer", label) ?? $("h2 .marks", label))?.getBoundingClientRect();
  words.selectNodeContents(nameLink);
  return Math.max(words.getClientRects()[0].right, marks?.width ? marks.right : 0) - index.getBoundingClientRect().left;
}
