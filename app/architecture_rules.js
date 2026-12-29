// The view "Rules" of the Architecture screen: the rules of the hooks in one list, as a linter lists its own, under the layers and
// the parts of the map. Each row has the rule's id and its text, with a mark of the map for its check: a hook for code, a hook with a
// model for a model, a guide for a rule the agent only reads.
import {markCurrent} from "/architecture_drawings.js";
import {KINDS, markHTML, stateMarkup} from "/architecture_rows.js";
import {$, all, page, rulesBox, state, sum} from "/architecture_state.js";
import {escapeHtml, rich} from "/actions.js";
import {plural} from "/tree.js";

/** The HTML of a rule's markdown. */
const ruleHTML = markdown => rich(markdown).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");

/** A rule's text in two parts: the instruction, up to its first colon or full stop, then its detail: the examples and the reason. Only a
 * stop outside code, parentheses and quotation marks ends the instruction. */
function partsOfRule(text) {
  const maskedText = text.replace(/`[^`]*`|\([^()]*\)|"[^"]*"/g, span => "x".repeat(span.length)), stop = /[.:](?:\*\*)?(?=\s|$)/.exec(maskedText);
  const instructionEnd = stop ? stop.index + stop[0].length : text.length;
  return [text.slice(0, instructionEnd), text.slice(instructionEnd)];
}

function ruleMarkup({id, text, kind, is_off}) {
  const [instruction, detail] = partsOfRule(text);
  return `<li><button type="button" class="rule${is_off ? " is-off" : ""}" data-rule="${id}" aria-expanded="false" aria-description="${KINDS[kind].name}${is_off ? ", off" : ""}">${markHTML(kind, is_off)}<code>${id}</code>
    <span class="rule-text">${ruleHTML(instruction)}<span class="detail">${ruleHTML(detail)}</span></span></button></li>`;
}

function partMarkup(part) {
  const headings = [...new Set(part.rules.map(rule => rule.heading))];
  return `<section class="room" id="rules-${part.slug}" data-k-section><header><h3>${escapeHtml(part.name)}</h3>${stateMarkup(part)}</header>
    ${headings.map(heading => `${headings.length > 1 ? `<h4>${escapeHtml(heading)}</h4>` : ""}<ul>${part.rules.filter(rule => rule.heading === heading).map(ruleMarkup).join("")}</ul>`).join("")}</section>`;
}

const partsWithRules = layer => layer.parts.filter(part => part.rules.length);

export function fillRules() {
  const layers = state.layers.filter(layer => partsWithRules(layer).length), n_of_rules = sum(layers.flatMap(partsWithRules).map(part => part.rules.length));
  rulesBox.innerHTML = `<p class="lead">${plural(n_of_rules, "rule")}. A hook that sends work back names the broken rule by its id.</p>
    ${layers.map(layer => `<section class="layer-rules" id="rules-${layer.slug}"><h2>${escapeHtml(layer.name)}</h2><div>${partsWithRules(layer).map(partMarkup).join("")}</div></section>`).join("")}`;
}

/** The order of the layer around a place of the list, -1 for none. A place is the id of a rule, or the slug of a part or a layer. */
export const layerOfPlace = place => state.ruleById.get(place)?.layer ??
  state.layers.findIndex(layer => partsWithRules(layer).some(part => layer.slug === place || part.slug === place));

export const rowOfRule = id => $(`.rule[data-rule="${CSS.escape(id)}"]`, rulesBox);

/** Marks the rule the address names. */
export function markRule() {
  for (const row of all(".rule", rulesBox)) markCurrent(row, row.dataset.rule === state.view.place);
}

/** Brings the place the address names into the window: a rule in the middle, a part or a layer at the top. */
export function revealPlace() {
  const {place} = state.view, row = rowOfRule(place);
  if (row) row.scrollIntoView({block: "center", behavior: "instant"});
  else (place ? $(`#rules-${CSS.escape(place)}`, rulesBox) : page)?.scrollIntoView({block: "start", behavior: "instant"});
}
