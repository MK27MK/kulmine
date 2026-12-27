// The explanation of a piece of the map, or of a way back between two moments: it shows on hover and on focus, and a click keeps it
// open.
import {isStill} from "/architecture_motion.js";
import {KINDS, breakable, commaSeparated, kindOf, markHTML, plainName, toolWords} from "/architecture_rows.js";
import {$, clamp, momentOrder, pane, state, tip} from "/architecture_state.js";
import {escapeHtml, rich, toolHTML} from "/actions.js";
import {shortPath} from "/tree.js";

/** The explained element, and whether a click keeps its explanation open. */
export const explained = {anchor: null, isPinned: false};
let waiting = 0;

/** The words that end the sentence "It acts when…" for each moment of a piece, with its tools, the one with the id `litMoment` in
 * bold. */
export const momentWords = (piece, litMoment = "") => piece.moments.map(({moment, tools}) => {
  const words = escapeHtml(`${state.moments[momentOrder(moment)].when}${tools.length ? ` (${toolWords(tools)})` : ""}`);
  return moment === litMoment ? `<b>${words}</b>` : words;
});

function explanation({dataset}) {
  if (dataset.way) {
    const way = state.returns.find(({name}) => name === dataset.way);
    return `<strong>${escapeHtml(way.name)}</strong><p>${escapeHtml(way.says)}</p>`;
  }
  const {piece, part} = state.placeById.get(dataset.piece), pointedMoment = piece.moments.find(({moment}) => moment === dataset.moment);
  const stateNote = piece.is_off ? ", off in this project" : part?.is_off ? ", still on" : "", momentNames = momentWords(piece, pointedMoment?.moment);
  const [mainFile, ...otherFiles] = piece.files, paths = [`<b>${breakable(mainFile)}</b>`, ...otherFiles.map(file => breakable(shortPath(file)))];
  const kind = kindOf(piece), name = plainName(piece);
  return `<div class="tip-head"><strong>${escapeHtml(name)}</strong>${toolHTML("comment", {label: `Comment on ${name}`})}</div><p class="kind">${markHTML(kind, piece.is_off)}<span>${KINDS[kind].name}${stateNote}</span></p>
    <p>${rich(pointedMoment?.says ?? piece.says)}</p><dl>${momentNames.length ? `<dt>When</dt><dd>${commaSeparated(momentNames)}</dd>` : ""}<dt>${otherFiles.length ? "Files" : "File"}</dt>
    <dd><code>${commaSeparated(paths)}</code></dd></dl>`;
}

/** Shows the explanation of `anchor`. The first one fades in, unless the user moves by the keyboard. */
export function explain(anchor, {isPinned = false, isByKeyboard = false} = {}) {
  clearTimeout(waiting);
  const isFirst = !explained.anchor;
  if (explained.anchor !== anchor) {
    hideExplanation();
    explained.anchor = anchor;
    tip.innerHTML = explanation(anchor);
  }
  explained.isPinned = isPinned;
  tip.classList.toggle("is-pinned", isPinned);
  tip.hidden = false;
  if (anchor.matches(".piece")) { anchor.setAttribute("aria-expanded", "true"); anchor.setAttribute("aria-describedby", "tip"); }
  placeTip(anchor);
  if (isFirst && !isByKeyboard && !isStill.matches) tip.animate([{opacity: 0}, {opacity: 1}], {duration: 120});
}

// Beside a row where a side has room, and under it on a phone. Under a mark, over the name of a way back: the floors and the ends of the way stay in sight.
function placeTip(anchor) {
  const {left, right, top, bottom} = ($("text", anchor) ?? anchor).getBoundingClientRect(), {offsetWidth: width, offsetHeight: height} = tip;
  // The open file covers the right of the window, and the dock its bottom.
  const pageWidth = Math.min(document.documentElement.clientWidth, pane.hidden ? Infinity : pane.getBoundingClientRect().left || Infinity);
  const pageHeight = innerHeight - parseFloat(getComputedStyle(document.body).paddingBottom);
  const isPiece = anchor.matches(".piece"), gapPx = isPiece ? 4 : 16;
  const side = anchor.matches(".room .piece, .panel .piece") && [right + 16, left - 16 - width].find(start => start >= 8 && start + width <= pageWidth - 8);
  const isAbove = top - gapPx - height > 8 && (anchor.matches(".way") || bottom + gapPx + height > pageHeight);
  tip.style.left = `${scrollX + (side || clamp(16, isPiece ? left : (left + right) / 2 - 20, pageWidth - width - 16))}px`;
  tip.style.top = `${scrollY + (side ? clamp(8, top - 12, Math.max(8, pageHeight - height)) : isAbove ? top - gapPx - height : bottom + gapPx)}px`;
}

export function hideExplanation() {
  clearTimeout(waiting);
  const {anchor} = explained;
  if (!anchor) return;
  if (anchor.matches(".piece")) { anchor.setAttribute("aria-expanded", "false"); anchor.removeAttribute("aria-describedby"); }
  Object.assign(explained, {anchor: null, isPinned: false});
  tip.hidden = true;
}

/** Shows or hides an explanation after a delay, unless another call comes first. */
export function explainLater(action, delay_ms) {
  clearTimeout(waiting);
  waiting = setTimeout(action, delay_ms);
}
