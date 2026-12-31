// The HTML of the layers on the Architecture screen: the label of a layer, the room of a part and the row of a piece, each with its
// switch.
import {commaSeparated, namedPiece, pieceMarkup} from "/architecture_rows.js";
import {partControls, pieceControl, switchHTML} from "/architecture_switches.js";
import {escapeHtml} from "/actions.js";
import {plural} from "/tree.js";

export const labelMarkup = layer => `<section class="layer" id="layer-${layer.slug}" data-k-section><h2 id="name-${layer.slug}"><a class="layer-name" href="#${layer.slug}">${escapeHtml(layer.name)}</a><span class="to-review"></span>${
    layer.switch ? `<span class="controls-of-layer">${switchHTML(layer.switch.key)}</span>` : ""}</h2>
  <div class="about"><p>${escapeHtml(layer.summary)}</p><p class="parts">${commaSeparated(layer.parts.map(part => escapeHtml(`${part.name}${part.is_off ? " (off)" : ""}`)))}</p></div></section>`;

/** The row of a piece far from its part, with `wordsMarkup` in it and its switch beside it. */
export const rowMarkup = (piece, wordsMarkup) => `<li>${pieceMarkup(piece, wordsMarkup)}${pieceControl(piece, false)}</li>`;

/** The name of a part with its controls. */
export const partHeader = part => `<header><h3>${escapeHtml(part.name)}</h3><span class="controls-of-part">${partControls(part)}</span></header>`;

export const roomMarkup = part => `<section class="room${part.is_off ? " is-off" : ""}">${partHeader(part)}<p>${escapeHtml(part.summary)}</p>
  <ul>${part.pieces.map(piece => `<li>${namedPiece(piece)}${pieceControl(piece, true)}</li>`).join("")}</ul>${part.rules.length ? `<a class="quiet to-rules" href="#rules/${part.slug}">${plural(part.rules.length, "rule")}</a>` : ""}</section>`;
