// The state of the Architecture screen, shared by its modules: the elements of the page, the map as the web app gives it, and the
// view on the screen.

export const $ = (selector, root = document) => root.querySelector(selector);
export const all = (selector, root = document) => [...root.querySelectorAll(selector)];
export const sum = numbers => numbers.reduce((total, number) => total + number, 0);
export const clamp = (least, number, most) => Math.max(least, Math.min(number, most));
const slug = text => text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

export const page = $("#map"), stage = $("#stage"), drawing = $("#drawing"), index = $("#index"), plans = $("#plans"), session = $("#session"),
  rulesBox = $("#rules"), foot = $("#foot"), tip = $("#tip"), pane = $("#pane"), waitingList = $("#waiting-files");
/** A time or a length of the style sheet, by the name of its variable. */
export const styled = name => getComputedStyle(stage).getPropertyValue(name).trim();

/** A layer holds its parts, a part its pieces, and a piece one file or a few that work together. A `place` is where a piece
 * stands: `{piece, part, layer}`, with the order of its layer, or the piece alone when it lies under every layer. */
export const state = {
  project: "", base: null, story: null, returns: [], layers: [], moments: [], steps: [],
  placeById: new Map(),
  /** The place of each file the user manages from the map, by its path in the open project. */
  placeByPath: new Map(),
  /** The place of each rule of the hooks, `{rule, part, layer}`, by its id. */
  ruleById: new Map(),
  /** The drawing on the screen, with the order of the chosen layer, moment and step, -1 for none: "stack", "plan" or "flow", and
   * "list", the layers with their files by name, in place of "stack" and "plan" in a narrow window. "rules" is the list of the
   * rules, whose `place` is the rule, the part or the layer in the address. */
  view: null,
  /** The order of the layer under the pointer. */
  pointedLayer: -1,
};

export const isWide = () => stage.clientWidth >= 736;
/** Whether the user manages the rules file at this path from the map: a project may have a file of its own at the path of one of
 * kulmine's. */
export const isManagedRule = path => state.placeByPath.get(path)?.piece.isOwn === false;
export const momentOrder = id => state.moments.findIndex(moment => moment.id === id);

/** Takes the map from an answer of the web app. */
export function takeMap({project, base, story, returns, moments, layers}) {
  Object.assign(state, {project, base, story, returns, pointedLayer: -1,moments: moments.map(moment => ({...moment, slug: slug(moment.name)})),
    layers: layers.map(layer => ({...layer, slug: slug(layer.name), parts: layer.parts.map(part => ({...part, slug: slug(part.name)}))}))});
  for (const places of [state.placeById, state.placeByPath, state.ruleById]) places.clear();
  const place = (piece, spot, isOwn = false) => {
    // A file of the project may have the path of one of kulmine's.
    Object.assign(piece, {id: isOwn ? `project:${piece.file}` : piece.file, isOwn});
    state.placeById.set(piece.id, {piece, ...spot});
    for (const path of piece.managed) state.placeByPath.set(path, {piece, ...spot});
  };
  for (const piece of base.pieces) place(piece, {});
  state.layers.forEach((layer, order) => {
    for (const part of layer.parts) {
      for (const piece of part.pieces) place(piece, {part, layer: order}, layer.is_project);
      for (const rule of part.rules) state.ruleById.set(rule.id, {rule, part, layer: order});
    }
    const pieces = layer.parts.flatMap(part => part.pieces);
    layer.actingByMoment = state.moments.map(({id}) => pieces.flatMap(piece => piece.moments.filter(({moment}) => moment === id).map(acting => ({piece, acting}))));
  });
  // The story leaves out the steps of a part or of a file that the project turned off.
  state.steps = story.steps.map(step => ({...step, ...state.placeById.get(step.file), moment: momentOrder(step.moment)}))
    .filter(({piece, part}) => piece && !piece.is_off && !part.is_off);
}
