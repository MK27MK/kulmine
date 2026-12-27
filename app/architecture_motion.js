// The transition between two drawings of the Architecture screen: the plates move by the stage's clock, and their names and the rest
// of the page move along.
import {$, all, clamp, drawing, foot, index, isWide, others, session, stage, state, styled} from "/architecture_state.js";

export const isStill = matchMedia("(prefers-reduced-motion: reduce)");
const animations = [];
const play = (element, frames, timing) => { animations.push(element.animate(frames, timing)); };
export function stopAnimations() { for (const animation of animations.splice(0)) animation.cancel(); }

const move = (element, start, end = "none") => play(element, [{transform: start}, {transform: end}], {duration: parseFloat(styled("--clock")), easing: styled("--curve")});
// The words and the lines of a drawing come when its plates are nearly in place.
function fade(element, start, end) {
  const duration = parseFloat(styled("--fade")), delay = parseFloat(styled("--clock")) - duration;
  play(element, [{opacity: start}, {opacity: end}], {duration, delay, fill: "backwards"});
}

/** The positions of the moving parts on the screen, for `travel` and `goOn` after the next layout. */
export function placesNow() {
  const origin = stage.getBoundingClientRect();
  return {view: state.view, top: origin.top, foot: foot.getBoundingClientRect().top - origin.top, floors: state.layers.map(({slab}) => slab?.top),
    marker: $(".marker.is-current", drawing)?.style.transform, names: state.layers.map(({nameLink}) => {
      const {left, top, width, height} = nameLink.getBoundingClientRect(), {fontSize, visibility} = getComputedStyle(nameLink);
      return {isShown: width > 0 && visibility === "visible", left: left - origin.left, middle: top + height / 2 - origin.top,
        size: width && parseFloat(fontSize) * width / nameLink.offsetWidth};
    })};
}

/** Moves the page from the places `before` a change of view to those after it. */
export function travel(before) {
  const {layers, view} = state, after = placesNow(), isSameDrawing = before.view.name === "flow" && view.name === "flow";
  // On a phone the flow is a list, and its rows make room at once: only the card of the story moves, up from the window's edge.
  if (isSameDrawing && !isWide()) {
    if (view.step >= 0) move($(".story", session), "translateY(110%)");
    return;
  }
  // From far down a long plan the page comes from one window away at most.
  const [stageMoved, footMoved] = [before.top - after.top, before.top + before.foot - after.top - after.foot].map(distance => clamp(-innerHeight, distance, innerHeight));
  if (stageMoved) move(stage, `translateY(${stageMoved}px)`);
  if (footMoved) move(foot, `translateY(${footMoved}px)`);
  layers.forEach(({label, nameLink}, order) => {
    const nameBefore = before.names[order], nameAfter = after.names[order];
    if (!nameAfter.size) return;
    if (!nameBefore.isShown) return fade(label, 0, 1);
    move(label, `translate(${nameBefore.left - nameAfter.left}px, ${nameBefore.middle - nameAfter.middle}px)`);
    if (nameBefore.size !== nameAfter.size) move(nameLink, `scale(${nameBefore.size / nameAfter.size})`);
  });
  if (isSameDrawing) {
    all(".acting", drawing).forEach((acting, order) => move(acting, `translateY(${before.floors[order] - after.floors[order]}px)`));
    for (const words of all(view.step >= 0 ? ".bubble, .seen, .seen-name" : ".panel", session)) fade(words, 0, 1);
    return;
  }
  // A plate is whole on its way. Once it is nearly there, the new drawing takes its place, with its lines and its words.
  const {plate, label} = layers[view.layer] ?? {};
  const [leaving, arriving] = {
    stack: () => [[], [...all(".frame", drawing), ...all(".about", index)]],
    plan: () => [[plate], [$(".all", index), $(".about", label), others]],
    flow: () => [layers.map(layer => layer.plate), [$(".axes", drawing), $(".session", drawing), session]],
  }[view.name]();
  // Between the stack and a plan the layer keeps its sentence, unless the plan it leaves would cover it.
  const isKept = before.view.name === "stack" ? view.name === "plan" : before.view.name === "plan" && view.name === "stack" && !isWide();
  const kept = isKept && $(".about", layers[Math.max(before.view.layer, view.layer)].label);
  for (const element of leaving) fade(element, 1, 0);
  for (const element of [$(".leaders", drawing), ...arriving]) if (element !== kept) fade(element, 0, 1);
}

/** Moves the marker of the story from the file of the step before to the next one, then shows the words of the step, and the reply
 * at the last. */
export function goOn(before) {
  const marker = $(".marker.is-current", drawing);
  move(marker, before.marker, marker.style.transform);
  for (const words of all(".bubble, .seen:not(.is-yours)", session)) fade(words, 0, 1);
}
