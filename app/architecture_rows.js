// The words and the marks of the Architecture screen: the shape of each kind of file, the name of a piece with its file, and the
// HTML of a row, a layer's label and a room.
import {escapeHtml} from "/actions.js";
import {plural, shortPath} from "/tree.js";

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
  guide: {name: "Guide", effect: "rules the agent reads", shape: polygon([-4, -4], [4, -4], [4, 4], [-4, 4])},
  skill: {name: "Skill", effect: "a method to follow", shape: polygon([0, -5], [5.25, 4], [-5.25, 4])},
  subagent: {name: "Subagent", effect: "a separate agent", shape: polygon([0, 5], [5.25, -4], [-5.25, -4])},
  module: {name: "Mod", effect: "changes Claude Code's interface", shape: star},
};
/** The outline of a mark for the `d` of a path, with a hole in it for a file that is off. */
export const markPath = (kind, isOff) => KINDS[kind].shape(1) + (isOff ? KINDS[kind].shape(.5) : "");
/** The mark before a name. */
export const markHTML = (kind, isOff = false) => `<span class="kind-mark" data-kind="${kind}"><svg viewBox="-6 -6 12 12" aria-hidden="true"><path d="${markPath(kind, isOff)}"/></svg></span>`;

const WORDS_BY_TOOL = {Edit: "edits", Write: "edits", NotebookEdit: "edits", Bash: "commands", Read: "reads", WebFetch: "web pages", Agent: "subagents", Task: "subagents",
  Skill: "skills", AskUserQuestion: "questions"};
export const toolWords = tools => [...new Set(tools.map(tool => WORDS_BY_TOOL[tool] ?? tool))].join(", ");

// ---- The plain name of a piece and its file.
export function plainName({name, kind, isOwn}) {
  // The user gave the names of the project's own files.
  if (isOwn || name.startsWith("/") || !["skill", "subagent"].includes(kind)) return name;
  // English keeps the hyphen after "self".
  const words = name.replace(/^kulmine:/, "").replace(/(?<!self)-/g, " ");
  return words[0].toUpperCase() + words.slice(1);
}
const nameWithState = piece => `${plainName(piece)}${piece.is_off ? ", off" : ""}`;

export const breakable = path => escapeHtml(path).replace(/[_/]/g, "$&<wbr>");
const pathOf = ({file, name, isOwn}) => isOwn ? file : shortPath(file, name);
export const nameAndFile = piece => `<span>${escapeHtml(nameWithState(piece))}</span> <code class="unbroken">${breakable(pathOf(piece))}</code>`;
export const commaSeparated = names => names.map((name, order) => `<span class="unbroken">${name}${order < names.length - 1 ? "," : ""}</span>`).join(" ");

/** The row of a piece, with a room that `drawMarks` fills beside the files the user manages. */
export const pieceMarkup = (piece, wordsMarkup) => `<button type="button" class="piece${piece.is_off ? " is-off" : ""}" data-piece="${escapeHtml(piece.id)}"
  aria-expanded="false">${markHTML(piece.kind, piece.is_off)}${wordsMarkup}${piece.managed.length ? '<span class="to-review"></span>' : ""}</button>`;
export const namedPiece = piece => pieceMarkup(piece, `<span class="title">${escapeHtml(plainName(piece))}${piece.is_off ? '<span class="unseen">, off</span>' : ""}</span><span class="path">${breakable(pathOf(piece))}</span>`);
