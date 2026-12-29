// A passage of a note, by the words of its markdown. The page of a note shows only a part of them: the editor draws the lines in view
// and hides the marks, so a comment on a note finds its passage in the source. `passages.js` finds the passages of a page.
import {QUOTE_LENGTH, closestTo} from "/passages.js";

const escapeForPattern = text => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Every place `{from, to}` of a quote in the markdown, whatever the spaces and the line breaks between its words. */
export function placesOf(source, quote) {
  const words = quote.split(/\s+/).filter(Boolean), places = [];
  if (!words.length) return places;
  const pattern = new RegExp(words.map(escapeForPattern).join("\\s+"), "g");
  for (let match = pattern.exec(source); match; match = pattern.exec(source)) {
    places.push({from: match.index, to: match.index + match[0].length});
    pattern.lastIndex = match.index + 1;
  }
  return places;
}

/** The words that find the text from `from` to `to` again: `quote`, and `nth`, the number of times the note holds the quote before it.
 * Null for a blank text. */
export function wordsAt(source, from, to) {
  const selectedText = source.slice(from, to), quote = selectedText.trim().slice(0, QUOTE_LENGTH).trimEnd();
  if (!quote) return null;
  const start = from + selectedText.length - selectedText.trimStart().length;
  return {quote, nth: placesOf(source, quote).filter(place => place.from < start).length};
}

/** The place of a comment's passage in the markdown, null once the note has other words there. Where an edit removed some of the equal
 * quotes, the last one left is the closest. */
export function placeOf(source, {quote, nth = 0}) {
  const places = placesOf(source, quote);
  return places[nth] ?? places.at(-1) ?? null;
}

/** The line, or else the paragraph, that holds most words of a passage edited since the comment; null without one. */
export function closestPlace(source, quote) {
  const piecesOf = pattern => [...source.matchAll(pattern)].map(({0: text, index}) => ({quote: text, section: "", from: index, to: index + text.length}));
  const [closest] = closestTo({kind: "selection", quote, section: ""}, [...piecesOf(/[^\n]*\S[^\n]*/g), ...piecesOf(/\S(?:[^\n]|\n(?!\s*\n))*/g)]);
  return closest ? {from: closest.from, to: closest.to} : null;
}
