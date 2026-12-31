// The state of the Architecture screen, shared by its modules: the elements of the page, the map as the web app gives it, and the
// view on the screen.

export const $ = (selector, root = document) => root.querySelector(selector);
export const all = (selector, root = document) => [...root.querySelectorAll(selector)];
export const sum = numbers => numbers.reduce((total, number) => total + number, 0);
export const clamp = (least, number, most) => Math.max(least, Math.min(number, most));
const slug = text => text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

export const page = $("#map"), stage = $("#stage"), drawing = $("#drawing"), index = $("#index"), plans = $("#plans"), session = $("#session"),
  rulesBox = $("#rules"), tip = $("#tip"), pane = $("#pane"), list = $("#list");
/** A time or a length of the style sheet, by the name of its variable. */
export const styled = name => getComputedStyle(stage).getPropertyValue(name).trim();

/** A layer holds its parts, a part its pieces, and a piece one file or a few that work together. A part is off with all its pieces. A `place` is where a piece
 * stands: `{piece, part, layer}`, with the order of its layer. */
export const state = {
  project: "", story: null, returns: [], layers: [], moments: [], steps: [],
  /** The switch of all of kulmine, the times from which a change of a switch counts, the soonest first, and the reason why the
   * project's choices can't be read, "" when they can. */
  switch: null, effects: [], problem: "",
  /** The files of the pieces that stay off once the user presses "Enable all": the ones they had disabled before everything. */
  staysOff: [],
  placeById: new Map(),
  /** The place of each file the user manages from the map, by its path in the open project. */
  placeByPath: new Map(),
  /** The place of each rule of the hooks, `{rule, part, layer}`, by its id. */
  ruleById: new Map(),
  /** The drawing on the screen, with the order of the chosen layer, moment and step, -1 for none: "stack", "plan" or "flow", and
   * "list", the layers with their files by name, in place of "stack" and "plan" in a narrow window. "rules" is the list of the
   * rules, whose `place` is the rule, the part or the layer in the address, and "setup" the parts to set up, with the open form as
   * `place`. */
  view: null,
  /** The order of the layer under the pointer. */
  pointedLayer: -1,
  /** What the user last used: "keyboard", or the kind of the pointer, "mouse", "touch" or "pen". */
  lastInput: "mouse",
};
export const isByKeyboard = () => state.lastInput === "keyboard";
export const isByTouch = () => ["touch", "pen"].includes(state.lastInput);

export const isWide = () => stage.clientWidth >= 736;
/** The part of the window left to the map, for the cards over it: between the tree, or the projects in a narrow window, and the open
 * file or the comments, over the dock of a narrow window. */
export function freeArea() {
  const {paddingRight} = getComputedStyle(document.body), marginPx = 8, treeBox = $("#side").getBoundingClientRect(), isNarrow = document.body.classList.contains("narrow");
  const paneStart = pane.hidden ? Infinity : pane.getBoundingClientRect().left || Infinity;
  return {left: (isNarrow ? document.body.getBoundingClientRect().left : treeBox.right) + marginPx, top: marginPx, right: Math.min(document.documentElement.clientWidth - parseFloat(paddingRight), paneStart) - marginPx,
    bottom: innerHeight - (isNarrow ? parseFloat(getComputedStyle($(".dock") ?? document.body).height) || 0 : 0) - marginPx};
}
/** Whether the user manages the rules file at this path from the map: a project may have a file of its own at the path of one of
 * kulmine's. */
export const isManagedRule = path => state.placeByPath.get(path)?.piece.isOwn === false;
export const momentOrder = id => state.moments.findIndex(moment => moment.id === id);

/** Takes the map from an answer of the web app. */
export function takeMap({project, story, returns, moments, layers, switch: wholeSwitch, stays_off: staysOff, effects, problem}) {
  Object.assign(state, {project, story, returns, switch: wholeSwitch, staysOff, effects, problem, pointedLayer: -1, moments: moments.map(moment => ({...moment, slug: slug(moment.name)})),
    layers: layers.map(layer => ({...layer, slug: slug(layer.name), parts: layer.parts.map(part => ({...part, slug: slug(part.name)}))}))});
  for (const places of [state.placeById, state.placeByPath, state.ruleById]) places.clear();
  const place = (piece, spot, isOwn = false) => {
    // A file of the project may have the path of one of kulmine's.
    Object.assign(piece, {id: isOwn ? `project:${piece.file}` : piece.file, isOwn});
    state.placeById.set(piece.id, {piece, ...spot});
    for (const path of piece.managed) state.placeByPath.set(path, {piece, ...spot});
  };
  state.layers.forEach((layer, order) => {
    for (const part of layer.parts) {
      const switchedPieces = part.pieces.filter(piece => piece.switch);
      part.is_off = switchedPieces.length > 0 && switchedPieces.every(piece => piece.is_off);
      for (const piece of part.pieces) place(piece, {part, layer: order}, layer.is_project);
      for (const rule of part.rules) state.ruleById.set(rule.id, {rule, part, layer: order});
    }
    const pieces = layer.parts.flatMap(part => part.pieces);
    layer.actingByMoment = state.moments.map(({id}) => pieces.flatMap(piece => piece.moments.filter(({moment}) => moment === id).map(acting => ({piece, acting}))));
  });
  // The story leaves out the steps of a file the project disabled.
  state.steps = story.steps.map(step => ({...step, ...state.placeById.get(step.file), moment: momentOrder(step.moment)}))
    .filter(({piece}) => piece && !piece.is_off);
}
