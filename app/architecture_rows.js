// The words and the marks of the Architecture screen: the shape of each kind of file, the name of a piece with its file, and the
// HTML of a row, a layer's label and a room.
import {escapeHtml} from "/actions.js";

// ---- The kinds of files. Each has a colour (`architecture.css`) and a shape, so that a mark is told without its colour.
const circle = radius => scale => `M${-radius * scale} 0a${radius * scale} ${radius * scale} 0 1 0 ${2 * radius * scale} 0a${radius * scale} ${radius * scale} 0 1 0 ${-2 * radius * scale} 0z`;
const polygon = (...corners) => scale => `M${corners.map(([across, down]) => `${across * scale} ${down * scale}`).join("L")}z`;
const star = polygon(...Array.from({length: 10}, (_, order) => {
  const angle = order * Math.PI / 5, radius = order % 2 ? 2.6 : 6;
  return [radius * Math.sin(angle), -radius * Math.cos(angle)];
}));
/** Each kind with its name, its effect in a few words, and its shape around the point 0 0, about 10 px wide. */
export const KINDS = {
  hook: {name: "Hook", effect: "runs by itself", shape: circle(4.5)},
  model: {name: "Hook with a model", effect: "asks a model", shape: polygon([0, -5.75], [5.75, 0], [0, 5.75], [-5.75, 0])},
  guide: {name: "Guide", effect: "rules the agent reads", shape: polygon([-4, -4], [4, -4], [4, 4], [-4, 4])},
  skill: {name: "Skill", effect: "a method to follow", shape: polygon([0, -5], [5.25, 4], [-5.25, 4])},
  subagent: {name: "Subagent", effect: "a separate agent", shape: polygon([0, 5], [5.25, -4], [-5.25, -4])},
  module: {name: "Mod", effect: "changes Claude Code's interface", shape: star},
  program: {name: "Program", effect: "a command or a screen", shape: polygon([-5.5, -2.5], [5.5, -2.5], [5.5, 2.5], [-5.5, 2.5])},
};
export const kindOf = piece => piece.has_model ? "model" : piece.kind;
/** The outline of a mark for the `d` of a path, with a hole in it for a file that is off. */
export const markPath = (kind, isOff) => KINDS[kind].shape(1) + (isOff ? KINDS[kind].shape(.5) : "");
/** The mark before a name. */
export const markHTML = (kind, isOff = false) => `<span class="kind-mark" data-kind="${kind}"><svg viewBox="-6 -6 12 12" aria-hidden="true"><path d="${markPath(kind, isOff)}"/></svg></span>`;

const WORDS_BY_TOOL = {Edit: "edits", Write: "edits", NotebookEdit: "edits", Bash: "commands", Read: "reads", WebFetch: "web pages", Agent: "subagents",
  AskUserQuestion: "questions", "kulmine:verifier": "the verifier", "claude-code-guide": "the docs guide"};
export const toolWords = tools => [...new Set(tools.map(tool => WORDS_BY_TOOL[tool] ?? tool))].join(", ");
/** The HTML of a text with its `code`. */
export const rich = text => escapeHtml(text).replace(/`([^`]+)`/g, "<code>$1</code>");

// ---- The plain name of a piece and its file.
export function plainName({name, kind, isOwn}) {
  // The user gave the names of the project's own files.
  if (isOwn || name.startsWith("/") || !["skill", "subagent"].includes(kind)) return name;
  // English keeps the hyphen after "self".
  const words = name.replace(/^kulmine:/, "").replace(/(?<!self)-/g, " ");
  return words[0].toUpperCase() + words.slice(1);
}
const nameWithState = piece => `${plainName(piece)}${piece.is_off ? ", off" : ""}`;

// The files of several folders have these names, so each shows its folder.
const SHARED_NAMES = ["SKILL.md", "rules.md"];
export function shortPath({file, name, isOwn}) {
  if (isOwn) return file;
  const folders = file.split("/"), fileName = folders.pop();
  return SHARED_NAMES.includes(fileName) || fileName === name ? `${folders.pop()}/${fileName}` : fileName;
}
export const breakable = path => escapeHtml(path).replace(/[_/]/g, "$&<wbr>");
export const nameAndFile = piece => `<span>${escapeHtml(nameWithState(piece))}</span> <code class="unbroken">${breakable(shortPath(piece))}</code>`;
export const commaSeparated = names => names.map((name, order) => `<span class="unbroken">${name}${order < names.length - 1 ? "," : ""}</span>`).join(" ");

/** The row of a piece, with a room that `drawMarks` fills beside the files the user manages. */
export const pieceMarkup = (piece, wordsMarkup) => `<button type="button" class="piece${piece.is_off ? " is-off" : ""}" data-piece="${escapeHtml(piece.id)}"
  aria-expanded="false">${markHTML(kindOf(piece), piece.is_off)}${wordsMarkup}${piece.managed.length ? '<span class="to-review"></span>' : ""}</button>`;
export const namedPiece = piece => pieceMarkup(piece, `<span class="title">${escapeHtml(nameWithState(piece))}</span><span class="path">${breakable(shortPath(piece))}</span>`);

// ---- The layers and their rooms.
export const labelMarkup = layer => `<section class="layer" id="layer-${layer.slug}" data-k-section><h2 id="name-${layer.slug}"><a class="layer-name" href="#${layer.slug}">${escapeHtml(layer.name)}</a><span class="to-review"></span></h2>
  <div class="about"><p>${escapeHtml(layer.summary)}</p><p class="parts">${commaSeparated(layer.parts.map(part => escapeHtml(`${part.name}${part.is_off ? " (off)" : ""}`)))}</p></div></section>`;

// A part with no switch of its own loses a file when another part's switch turns it off.
function stateMarkup({name, choice, pieces}) {
  const nOfOff = pieces.filter(piece => piece.is_off).length;
  const switchState = choice ?? (nOfOff ? `${nOfOff} ${nOfOff === 1 ? "file" : "files"} off` : "");
  return switchState ? `<a class="state" href="/settings" aria-label="${escapeHtml(`${name}: ${switchState}. Change in Settings`)}">${escapeHtml(switchState)}</a>` : '<span class="state">Always on</span>';
}
/** The room of a part. The parts of the project have no switch in kulmine. */
export const roomMarkup = (part, isOfProject) => `<section class="room${part.is_off ? " is-off" : ""}">
  <header><h3>${escapeHtml(part.name)}</h3>${isOfProject ? "" : stateMarkup(part)}</header><p>${escapeHtml(part.summary)}</p>
  <ul>${part.pieces.map(piece => `<li>${namedPiece(piece)}</li>`).join("")}</ul></section>`;
