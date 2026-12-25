// LaTeX snippets for the note editor, in the format of Obsidian's Latex Suite plugin, so that a user's list moves here
// unchanged: a trigger typed in a note becomes its replacement, and Tab jumps to the next place to fill. Inside math it also
// turns `a/` into a fraction, writes the rows of a matrix, steps out of a bracket and enlarges the brackets around a sum.
// The functions above `snippetExtension` read a text and a position alone, so they run without a browser.

const GROUP_BY_OPTION = {t: ["text"], m: ["inline", "display"], M: ["display"], n: ["inline"], c: ["code"]};
const WORD_DELIMITERS = "., +-\n\t:;!?\\/{}[]()=~$'\"|`<>*^%#@&";
// A trigger looks back at most this far, so that typing stays fast in a long note.
const REACH = 1000;
const MATRICES = ["pmatrix", "cases", "align", "gather", "bmatrix", "Bmatrix", "vmatrix", "Vmatrix", "array", "matrix"];
const CLOSING_SYMBOLS = ["\\rbrack", "\\}", "\\rbrace", "\\rangle", "\\rvert", "\\rVert", "\\rfloor", "\\rceil", "\\urcorner", ")", "]", "}"];
const CLOSING_BY_OPENING = {"\\{": "\\}", "\\langle": "\\rangle", "\\lvert": "\\rvert", "\\lVert": "\\rVert", "\\lceil": "\\rceil",
  "\\lfloor": "\\rfloor", "(": ")", "[": "]"};
const TALL = /\\(sum|int|frac|prod|bigcup|bigcap)/;
const FRACTION_BREAKS = " $([{\n+-=\t";
const FRACTION_EXCLUDED = ["^{", "\\pu{"];
// The opening of the environments where a trigger of the plugin's own list keeps its characters.
const EXCLUSION_BY_TRIGGER = {"([A-Za-z])(\\d)": "\\pu{", "->": "\\ce{"};
const GREEK_WITH_SPACE = new RegExp("(alpha|beta|gamma|Gamma|delta|Delta|epsilon|varepsilon|zeta|eta|theta|Theta|iota|kappa|lambda|Lambda|mu|nu"
  + "|omicron|xi|Xi|pi|Pi|rho|sigma|Sigma|tau|upsilon|Upsilon|varphi|phi|Phi|chi|psi|Psi|omega|Omega) (?=[^ ])", "g");

// ---- Reading the user's list.
/** The snippets of a module `source`: its default export is the list, `variables` the shorthands of its triggers. */
export async function loadSnippets(source) {
  const address = URL.createObjectURL(new Blob([source], {type: "text/javascript"}));
  try {
    const {default: list, variables = {}} = await import(address);
    return snippetsOf(list, variables);
  } finally { URL.revokeObjectURL(address); }
}

export function snippetsOf(list, variables = {}) {
  const snippets = list.map(({trigger, replacement, options = "", priority = 0, flags = ""}) => {
    const isPattern = trigger instanceof RegExp || options.includes("r");
    let written = trigger instanceof RegExp ? trigger.source : trigger;
    for (const [name, meaning] of Object.entries(variables)) written = written.replaceAll(name.startsWith("$") ? name : `\${${name}}`, meaning);
    const allFlags = [...new Set(`${trigger instanceof RegExp ? trigger.flags : ""}${flags}`.replace(/[gy]/g, ""))].join("");
    const kinds = [...options].flatMap(option => GROUP_BY_OPTION[option] || []);
    return {
      trigger: written, pattern: isPattern ? new RegExp(`(?:${written})$`, allFlags) : null, replacement, priority,
      kinds: new Set(kinds.length ? kinds : ["text", "inline", "display", "code"]),
      isAutomatic: options.includes("A"), isWholeWord: options.includes("w"),
      isVisual: options.includes("v") || typeof replacement === "string" && replacement.includes("${VISUAL}"),
    };
  });
  return snippets.sort((first, second) => second.priority - first.priority);
}

// ---- The place of the cursor.
/** The kind of text at `position`: `{kind: "text" | "inline" | "display" | "code", from, to}`, with the ends of the math
 * between its dollars. `\text{…}` inside math counts as text. */
export function placeAt(text, position) {
  let kind = "text", from = 0, index = 0;
  while (index < position) {
    const isLineStart = !index || text[index - 1] === "\n";
    if (kind === "text" && isLineStart && /^\s*(```|~~~)/.test(text.slice(index, index + 8))) {
      const fence = /^\s*(```|~~~)/.exec(text.slice(index, index + 8))[1], close = text.indexOf(`\n${fence}`, index + 3);
      if (close < 0 || close >= position) return {kind: "code", from: index, to: close < 0 ? text.length : close};
      index = close + 1 + fence.length;
    } else if (text[index] === "\\") index += 2;
    else if (kind === "text" && text[index] === "`") {
      const lineEnd = endOfLine(text, index), close = text.indexOf("`", index + 1);
      if (close > 0 && close < lineEnd) {
        if (close >= position) return {kind: "code", from: index + 1, to: close};
        index = close;
      }
      index++;
    } else if (text.startsWith("$$", index) && index + 2 <= position && kind !== "inline") {
      kind = kind === "display" ? "text" : "display";
      index += 2;
      from = index;
    } else if (text[index] === "$" && kind === "text") {
      const close = closingDollar(text, index);
      if (close < 0) index++;
      else if (close < position) index = close + 1;
      else return withText(text, position, {kind: "inline", from: index + 1, to: close});
    } else index++;
  }
  if (kind === "text") return {kind, from: position, to: position};
  const close = text.indexOf("$$", position);
  return withText(text, position, {kind, from, to: close < 0 ? text.length : close});
}

const endOfLine = (text, position) => { const end = text.indexOf("\n", position); return end < 0 ? text.length : end; };

/** The dollar that closes the inline math opened at `opening`, -1 when that dollar is an amount of money. */
function closingDollar(text, opening) {
  const lineEnd = endOfLine(text, opening);
  if (/\s/.test(text[opening + 1] ?? " ")) return -1;
  for (let index = opening + 1; index < lineEnd; index++) {
    if (text[index] === "\\") index++;
    else if (text[index] === "$") return /\d/.test(text[index + 1] ?? "") ? -1 : index;
  }
  return -1;
}

function withText(text, position, place) {
  const isText = ["\\text{", "\\tag{"].some(opening => isWithin(text, place.from, position, opening));
  return isText ? {...place, kind: "text"} : place;
}

/** Whether `position` is inside the braces that `opening` opens after `start`. */
function isWithin(text, start, position, opening) {
  const opened = text.lastIndexOf(opening, position - 1);
  if (opened < start || opened + opening.length > position) return false;
  const close = matchingBracket(text, opened + opening.length - 1, "{", "}");
  return close < 0 || close >= position;
}

/** The position of the bracket that closes the one at `position`; `step` -1 looks for the opening one before it. */
function matchingBracket(text, position, opening, closing, step = 1, end = text.length) {
  let depth = 0;
  for (let index = position; index >= 0 && index < end; index += step) {
    if (text.startsWith(opening, index)) depth += step;
    else if (text.startsWith(closing, index)) depth -= step;
    if (!depth) return index;
  }
  return -1;
}

// ---- Expanding a trigger. An expansion is `{from, to, insert, stops}`: the text to replace, its replacement and the places
// to fill, each a list of ranges, since a place written twice in a snippet fills together.
/** The replacement as text and places. `$0` is a place, `${0:i}` a place with a word already in it. */
export function parsed(replacement, offset) {
  const rangesByNumber = new Map();
  let insert = "";
  for (let index = 0; index < replacement.length;) {
    const [whole, plainNumber, number, colon] = /^\$(?:(\d)|\{(\d+)(:?))/.exec(replacement.slice(index, index + 8)) || [];
    const close = number ? matchingBracket(replacement, index + 1, "{", "}") : -1;
    if (!whole || number && (close < 0 || !colon && close !== index + whole.length)) { insert += replacement[index++]; continue; }
    const word = number ? replacement.slice(index + whole.length, close) : "", key = Number(plainNumber ?? number);
    const from = offset + insert.length;
    if (!rangesByNumber.has(key)) rangesByNumber.set(key, []);
    rangesByNumber.get(key).push({from, to: from + word.length});
    insert += word;
    index = number ? close + 1 : index + whole.length;
  }
  return {insert, stops: [...rangesByNumber].sort(([first], [second]) => first - second).map(([, ranges]) => ranges)};
}

const isDelimiter = character => character === undefined || character === "" || WORD_DELIMITERS.includes(character);

/** The expansion of the first snippet that fits: the `typed` character arrives over the selection from `from` to `to`, or
 * Tab does, when `typed` is empty. Null when no snippet fits. */
export function expansionAt(snippets, {text, from, to, typed = ""}) {
  const place = placeAt(text, from), selected = text.slice(from, to);
  const start = Math.max(0, from - REACH), before = text.slice(start, from) + typed;
  for (const snippet of snippets) {
    if (!snippet.kinds.has(place.kind) || snippet.isVisual !== Boolean(selected)) continue;
    if (snippet.isVisual) {
      if (typed !== snippet.trigger) continue;
      const replacement = typeof snippet.replacement === "function" ? snippet.replacement(selected) : snippet.replacement.replaceAll("${VISUAL}", () => selected);
      if (typeof replacement === "string") return {from, to, ...parsed(replacement, from)};
      continue;
    }
    if (snippet.isAutomatic !== Boolean(typed)) continue;
    const match = snippet.pattern ? snippet.pattern.exec(before) : before.endsWith(snippet.trigger) ? [snippet.trigger] : null;
    if (!match?.[0]) continue;
    const triggerFrom = from + typed.length - match[0].length;
    if (snippet.isWholeWord && !(isDelimiter(text[triggerFrom - 1]) && isDelimiter(text[to]))) continue;
    const exclusion = EXCLUSION_BY_TRIGGER[snippet.trigger];
    if (exclusion && isWithin(text, place.from, from, exclusion)) continue;
    let replacement = typeof snippet.replacement === "function" ? snippet.replacement(snippet.pattern ? match : match[0])
      : snippet.pattern ? snippet.replacement.replace(/\[\[(\d+)\]\]/g, (_, number) => match[Number(number) + 1] ?? "") : snippet.replacement;
    if (typeof replacement !== "string") continue;
    // Obsidian leaves inline math that ends with a space as written.
    if (place.kind === "inline") replacement = replacement.replace(/ (\$\d)?$/, "$1");
    return {from: triggerFrom, to, ...parsed(replacement, triggerFrom)};
  }
  return null;
}

/** The fraction that a `/` typed at `from` makes of the term before it, or of the selected text. */
export function fractionAt(text, from, to) {
  const place = placeAt(text, from);
  if (!["inline", "display"].includes(place.kind) || FRACTION_EXCLUDED.some(opening => isWithin(text, place.from, from, opening))) return null;
  // The space after a Greek letter belongs to the term.
  const line = text.slice(0, to).replace(GREEK_WITH_SPACE, "$1#");
  let start = from === to ? place.from : from;
  for (let index = to - 1; from === to && index >= place.from; index--) {
    const opening = {")": "(", "]": "[", "}": "{"}[line[index]];
    if (opening) {
      index = matchingBracket(line, index, opening, line[index], -1);
      if (index < 0) return null;
      if (index < place.from) break;
    } else if (FRACTION_BREAKS.includes(line[index])) {
      start = index + 1;
      break;
    }
  }
  if (start >= to) return null;
  const isInBrackets = text[start] === "(" && matchingBracket(text, start, "(", ")") === to - 1;
  const numerator = isInBrackets ? text.slice(start + 1, to - 1) : text.slice(start, to);
  const written = `\\frac{${numerator}}{`, denominator = start + written.length;
  return {from: start, to, insert: `${written}}`, stops: [[{from: denominator, to: denominator}], [{from: denominator + 1, to: denominator + 1}]]};
}

/** The changes that put `\left` and `\right` on the brackets of the math at `position` that hold a sum, a fraction or
 * another tall symbol. */
export function enlargedBrackets(text, position) {
  const place = placeAt(text, position), changes = [];
  if (!["inline", "display"].includes(place.kind)) return changes;
  for (let index = place.from; index < place.to; index++) {
    const opening = Object.keys(CLOSING_BY_OPENING).find(bracket => text.startsWith(bracket, index));
    if (!opening) continue;
    const closing = CLOSING_BY_OPENING[opening], close = matchingBracket(text, index, opening, closing, 1, place.to);
    if (close < 0 || /\\(left|big+|Big+)\s?$/.test(text.slice(place.from, index))) continue;
    if (TALL.test(text.slice(index, close))) changes.push({from: index, insert: "\\left"}, {from: close, insert: "\\right"});
    else index = close;
  }
  return changes.sort((first, second) => first.from - second.from);
}

/** The matrix the cursor is in: its name, or "" outside one. */
export function matrixAt(text, position) {
  const place = placeAt(text, position);
  if (!["inline", "display"].includes(place.kind)) return "";
  const opened = [];
  for (const [, action, name] of text.slice(place.from, position).matchAll(/\\(begin|end)\{(\w+)\*?\}/g)) {
    if (action === "begin") opened.push(name);
    else opened.pop();
  }
  return MATRICES.includes(opened.at(-1)) ? opened.at(-1) : "";
}

/** The place after the next closing bracket of the math, or after the math itself when only spaces remain in it. */
export function exitFrom(text, position) {
  const place = placeAt(text, position);
  if (!["inline", "display"].includes(place.kind)) return null;
  for (let index = position; index < place.to; index++) {
    const symbol = CLOSING_SYMBOLS.find(closing => text.startsWith(closing, index));
    if (symbol) return index + symbol.length;
  }
  if (text.slice(position, place.to).trim() || !text.startsWith("$", place.to)) return null;
  return place.kind === "inline" ? place.to + 1 : Math.min(endOfLine(text, place.to + 2) + 1, text.length);
}

// ---- The editor extension.
/** The editor extension that runs the snippets of `source`. */
export async function snippetExtension(source) {
  const snippets = await loadSnippets(source);
  const {EditorSelection, EditorState, EditorView, Prec, StateEffect, StateField, editorPackage, keymap} = await import("/note_editor.js");
  const {isolateHistory} = await editorPackage("@codemirror/commands@6.11.2");

  // The places left to fill, and the one the cursor is on. They follow the text as it changes, and go once the cursor leaves
  // the snippet.
  const setStops = StateEffect.define();
  const openStops = StateField.define({
    create: () => ({stops: [], index: 0}),
    update({stops, index}, transaction) {
      if (transaction.docChanged) {
        stops = stops.map(ranges => ranges.map(({from, to}) => ({from: transaction.changes.mapPos(from, -1), to: transaction.changes.mapPos(to, 1)})));
      }
      for (const effect of transaction.effects) if (effect.is(setStops)) ({stops, index} = effect.value);
      const {head} = transaction.state.selection.main, ranges = stops.flat();
      const isLeft = transaction.selection && ranges.length
        && (head < Math.min(...ranges.map(({from}) => from)) || head > Math.max(...ranges.map(({to}) => to)));
      return isLeft ? {stops: [], index: 0} : {stops, index};
    },
  });
  const selectionOf = ranges => EditorSelection.create(ranges.map(({from, to}) => EditorSelection.range(from, to)));

  const apply = (view, {from, to, insert, stops}, typed) => {
    if (typed) {
      // ⌘Z after a snippet gives back the characters typed.
      const main = view.state.selection.main;
      view.dispatch({changes: {from: main.from, to: main.to, insert: typed}, selection: {anchor: main.from + typed.length}, userEvent: "input.type"});
      to = main.from + typed.length;
    }
    const {stops: oldStops, index} = view.state.field(openStops);
    const change = view.state.changes({from, to, insert});
    const left = oldStops.slice(index + 1).map(ranges => ranges.map(range => ({from: change.mapPos(range.from, 1), to: change.mapPos(range.to, 1)})));
    view.dispatch({changes: change, selection: stops.length ? selectionOf(stops[0]) : {anchor: from + insert.length},
      effects: setStops.of({stops: [...stops, ...left], index: 0}), annotations: isolateHistory.of("full"), userEvent: "input.complete",
      scrollIntoView: true});
    if (TALL.test(insert)) {
      const changes = enlargedBrackets(view.state.doc.toString(), view.state.selection.main.head);
      if (changes.length) view.dispatch({changes});
    }
    return true;
  };

  const onType = (view, from, to, typed) => {
    if (view.composing || view.state.selection.ranges.length > 1 || [...typed].length !== 1) return false;
    const text = view.state.doc.toString();
    const expansion = expansionAt(snippets, {text, from, to, typed});
    if (expansion) return apply(view, expansion, from === to ? typed : "");
    const fraction = typed === "/" ? fractionAt(text, from, to) : null;
    return fraction ? apply(view, fraction, from === to ? typed : "") : false;
  };

  const goToStop = step => view => {
    const {stops, index} = view.state.field(openStops), next = stops[index + step];
    if (!next) return false;
    const isLast = index + step === stops.length - 1;
    view.dispatch({selection: selectionOf(next), effects: setStops.of(isLast ? {stops: [], index: 0} : {stops, index: index + step}), scrollIntoView: true});
    return true;
  };
  const type = (view, insert) => { view.dispatch(view.state.replaceSelection(insert), {userEvent: "input", scrollIntoView: true}); return true; };
  const onTab = view => {
    const {from, to} = view.state.selection.main, text = view.state.doc.toString();
    const expansion = expansionAt(snippets, {text, from, to});
    if (expansion) return apply(view, expansion, "");
    if (goToStop(1)(view)) return true;
    if (from === to && matrixAt(text, from)) return type(view, " & ");
    const exit = from === to ? exitFrom(text, from) : null;
    if (exit === null) return false;
    view.dispatch({selection: {anchor: exit}, scrollIntoView: true});
    return true;
  };
  const onEnter = view => {
    const {from} = view.state.selection.main, text = view.state.doc.toString();
    if (!matrixAt(text, from)) return false;
    const indentation = /^\s*/.exec(view.state.doc.lineAt(from).text)[0];
    return type(view, placeAt(text, from).kind === "display" ? ` \\\\\n${indentation}` : " \\\\ ");
  };
  const deleteDollars = view => {
    const {main} = view.state.selection;
    if (!main.empty || view.state.sliceDoc(main.head - 1, main.head + 1) !== "$$" || placeAt(view.state.doc.toString(), main.head).kind !== "inline") return false;
    view.dispatch({changes: {from: main.head - 1, to: main.head + 1}, userEvent: "delete"});
    return true;
  };
  return Prec.high([openStops, EditorState.allowMultipleSelections.of(true), EditorView.inputHandler.of(onType), keymap.of([
    {key: "Tab", run: onTab, shift: goToStop(-1)}, {key: "Enter", run: onEnter}, {key: "Backspace", run: deleteDollars}])]);
}
