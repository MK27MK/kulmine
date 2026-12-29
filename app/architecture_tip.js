// The explanation of a piece of the map, or of a way back between two moments: it shows on hover and on focus, and a click keeps it
// open.
import {isStill} from "/architecture_motion.js";
import {KINDS, breakable, commaSeparated, kindOf, markHTML, plainName, toolWords} from "/architecture_rows.js";
import {$, clamp, isManagedRule, momentOrder, pane, state, tip} from "/architecture_state.js";
import {escapeHtml, rich, toolHTML} from "/actions.js";
import {shortPath} from "/tree.js";

/** The explained element, and whether a click keeps its explanation open. */
export const explained = {anchor: null, isPinned: false};
let waiting = 0;
/** The rows with an explanation: a piece of the map, and a rule. */
const EXPLAINED_ROW = ".piece, .rule";

/** The words that end the sentence "It acts when…" for each moment of a piece, with its tools, the one with the id `litMoment` in
 * bold. */
export const momentWords = (piece, litMoment = "") => piece.moments.map(({moment, tools}) => {
  const words = escapeHtml(`${state.moments[momentOrder(moment)].when}${tools.length ? ` (${toolWords(tools)})` : ""}`);
  return moment === litMoment ? `<b>${words}</b>` : words;
});

/** The check of a rule, its hooks with the moments they act in, and its place in the rules file. Its text is on its row. */
function ruleExplanation(id) {
  const {kind, is_off, path, heading, checks, told_by} = state.ruleById.get(id).rule, hookChecks = checks.length ? checks : [{file: told_by}];
  const codeChecks = checks.filter(check => !check.has_model), modelChecks = checks.filter(check => check.has_model);
  const isInForce = check => is_off || !check.is_off;
  const checkers = [codeChecks.some(isInForce) && "by code", modelChecks.some(isInForce) && "by a model"].filter(Boolean).join(" and ");
  const hookLink = ({file, is_off: isCheckOff}) => {
    const {piece, layer} = state.placeById.get(file);
    return `<a class="quiet" href="#${state.layers[layer].slug}" data-found="${escapeHtml(file)}">${escapeHtml(plainName(piece))}</a>${isCheckOff && !is_off ? " (off)" : ""}`;
  };
  const hookRow = (name, namedChecks) => namedChecks.length ? `<dt>${name}</dt><dd>${commaSeparated(namedChecks.map(hookLink))}</dd>` : "";
  const toolsByMoment = {};
  for (const {moment, tools} of hookChecks.flatMap(({file}) => state.placeById.get(file).piece.moments)) toolsByMoment[moment] = [...toolsByMoment[moment] ?? [], ...tools];
  const momentNames = momentWords({moments: Object.entries(toolsByMoment).map(([moment, tools]) => ({moment, tools}))}), fileName = `<code>${breakable(path)}</code>`;
  return `<div class="tip-head"><strong>${id}</strong>${toolHTML("comment", {label: `Comment on ${id}`})}</div><p class="kind">${markHTML(kind, is_off)}<span>${checkers ? `Checked ${checkers}` : "Read by the agent, without a check"}${is_off ? ", off in this project" : ""}</span></p>
    <dl>${hookRow("Code", codeChecks)}${hookRow("Model", modelChecks)}${hookRow("Hook", checks.length ? [] : hookChecks)}
    ${momentNames.length ? `<dt>When</dt><dd>${commaSeparated(momentNames)}</dd>` : ""}<dt>File</dt><dd>${isManagedRule(path) ? `<a class="quiet" href="?file=${encodeURIComponent(path)}#rules/${id}" data-rule-file="${id}">${fileName}</a>` : fileName}, “${escapeHtml(heading)}”</dd></dl>`;
}

function explanation({dataset}) {
  if (dataset.rule) return ruleExplanation(dataset.rule);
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
  if (anchor.matches(EXPLAINED_ROW)) { anchor.setAttribute("aria-expanded", "true"); anchor.setAttribute("aria-describedby", "tip"); }
  placeTip(anchor);
  if (isFirst && !isByKeyboard && !isStill.matches) tip.animate([{opacity: 0}, {opacity: 1}], {duration: 120});
}

// Beside a row where a side has room, and under it on a phone. Under a mark, over the name of a way back: the floors and the ends of the way stay in sight.
function placeTip(anchor) {
  const {left, right, top, bottom} = ($("text", anchor) ?? anchor).getBoundingClientRect(), {offsetWidth: width, offsetHeight: height} = tip;
  // The open file covers the right of the window, and the dock its bottom.
  const pageWidth = Math.min(document.documentElement.clientWidth, pane.hidden ? Infinity : pane.getBoundingClientRect().left || Infinity);
  const pageHeight = innerHeight - parseFloat(getComputedStyle(document.body).paddingBottom);
  const isPiece = anchor.matches(EXPLAINED_ROW), gapPx = isPiece ? 4 : 16;
  const side = anchor.matches(".room .piece, .panel .piece") && [right + 16, left - 16 - width].find(start => start >= 8 && start + width <= pageWidth - 8);
  const isAbove = top - gapPx - height > 8 && (anchor.matches(".way") || bottom + gapPx + height > pageHeight);
  tip.style.left = `${scrollX + (side || clamp(16, isPiece ? left : (left + right) / 2 - 20, pageWidth - width - 16))}px`;
  tip.style.top = `${scrollY + (side ? clamp(8, top - 12, Math.max(8, pageHeight - height)) : isAbove ? top - gapPx - height : bottom + gapPx)}px`;
}

export function hideExplanation() {
  clearTimeout(waiting);
  const {anchor} = explained;
  if (!anchor) return;
  if (anchor.matches(EXPLAINED_ROW)) { anchor.setAttribute("aria-expanded", "false"); anchor.removeAttribute("aria-describedby"); }
  Object.assign(explained, {anchor: null, isPinned: false});
  tip.hidden = true;
}

/** Shows or hides an explanation after a delay, unless another call comes first. */
export function explainLater(action, delay_ms) {
  clearTimeout(waiting);
  waiting = setTimeout(action, delay_ms);
}
