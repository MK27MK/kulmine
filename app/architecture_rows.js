// The words of the Architecture screen: the name of a piece with its file, and the HTML of a row, a layer's label and a room.
import {escapeHtml} from "/shared.js";

export const LABEL_BY_KIND = {
  hook: ["Hook", "runs by itself"], model: ["Hook with a model", "asks a model"], guide: ["Guide", "rules the agent reads"],
  skill: ["Skill", "a method to follow"], subagent: ["Subagent", "a second agent"],
  module: ["UI module", "changes the chat view"], program: ["Program", "a command or a page"],
};
const WORDS_BY_TOOL = {Edit: "edits", Write: "edits", NotebookEdit: "edits", Bash: "commands", Read: "reads", WebFetch: "web pages", Agent: "subagents",
  AskUserQuestion: "questions", "kulmine:verifier": "the verifier", "claude-code-guide": "the docs guide"};
export const toolWords = tools => [...new Set(tools.map(tool => WORDS_BY_TOOL[tool] ?? tool))].join(", ");
/** The HTML of a text with its `code`. */
export const rich = text => escapeHtml(text).replace(/`([^`]+)`/g, "<code>$1</code>");

// ---- A piece shows its plain name, then its file.
export const kindOf = piece => piece.has_model ? "model" : piece.kind;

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
  const folders = file.split("/"), last = folders.pop();
  return SHARED_NAMES.includes(last) || last === name ? `${folders.pop()}/${last}` : last;
}
export const breakable = path => escapeHtml(path).replace(/[_/]/g, "$&<wbr>");
export const nameAndFile = piece => `<span>${escapeHtml(nameWithState(piece))}</span> <code class="unbroken">${breakable(shortPath(piece))}</code>`;
export const commaSeparated = names => names.map((name, order) => `<span class="unbroken">${name}${order < names.length - 1 ? "," : ""}</span>`).join(" ");

/** The row of a piece, with a room that `drawMarks` fills beside the files the user manages. */
export const pieceMarkup = (piece, wordsMarkup) => `<button type="button" class="piece${piece.is_off ? " is-off" : ""}" data-piece="${escapeHtml(piece.id)}"
  aria-expanded="false"><span class="dot" data-kind="${kindOf(piece)}"></span>${wordsMarkup}${piece.managed.length ? '<span class="to-review"></span>' : ""}</button>`;
export const namedPiece = piece => pieceMarkup(piece, `<span class="title">${escapeHtml(nameWithState(piece))}</span><span class="path">${breakable(shortPath(piece))}</span>`);

// ---- The layers and their rooms.
export const labelMarkup = layer => `<section class="layer" id="layer-${layer.slug}" data-k-section><h2 id="name-${layer.slug}"><a class="layer-name" href="#${layer.slug}">${escapeHtml(layer.name)}</a><span class="to-review"></span></h2>
  <div class="about"><p>${escapeHtml(layer.summary)}</p><p class="parts">${commaSeparated(layer.parts.map(part => escapeHtml(`${part.name}${part.is_off ? " (off)" : ""}`)))}</p></div></section>`;

// A part with no switch of its own loses a file when another part's switch turns it off.
function stateMarkup({name, choice, pieces}) {
  const nOfOff = pieces.filter(piece => piece.is_off).length;
  const switchState = choice ?? (nOfOff ? `${nOfOff} ${nOfOff === 1 ? "file" : "files"} off` : "");
  return switchState ? `<a class="state" href="/settings" aria-label="${escapeHtml(`${name}: ${switchState}. Change it in Settings`)}">${escapeHtml(switchState)}</a>` : '<span class="state">Always on</span>';
}
/** The room of a part. The parts of the project have no switch in kulmine. */
export const roomMarkup = (part, isOfProject) => `<section class="room${part.is_off ? " is-off" : ""}">
  <header><h3>${escapeHtml(part.name)}</h3>${isOfProject ? "" : stateMarkup(part)}</header><p>${escapeHtml(part.summary)}</p>
  <ul>${part.pieces.map(piece => `<li>${namedPiece(piece)}</li>`).join("")}</ul></section>`;
