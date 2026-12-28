// A formula of a page as one line of text, in the order of its symbols on the page and in the notation of UnicodeMath: a/b for a
// fraction, x_i and x^2 for a subscript and an exponent, √(x+1) for a root.
// KaTeX draws a fraction from the bottom up, so the text of its HTML starts at the denominator. Its MathML, which it adds for
// screen readers, keeps the order.

/** The formulas of a page: those KaTeX draws, and the MathML an author writes. */
export const FORMULA = ".katex, math";

const COMBINING_BY_ACCENT = {"^": "\u0302", "~": "\u0303", "ˉ": "\u0304", "¯": "\u0304", "‾": "\u0305", "˙": "\u0307", "¨": "\u0308", "ˇ": "\u030C", "⃗": "\u20D7", "→": "\u20D7"};
const ROWS = "mrow, mstyle, mpadded, menclose, mtd";
const FUNCTION_SIGN = /\u2061\s*/g;
const INVISIBLE_SIGNS = /[\u2062-\u2064\u200B]/g;
// The space around a fraction or a function's name stays only where two factors would run together.
const NEEDLESS_SPACE = /(?<![\p{L}\p{M}\p{N}),;:.]) +| +(?![\p{L}\p{N}(√])/gu;

/** The text of a formula, empty when it has no MathML. */
export function textOfFormula(formula) {
  const math = formula.matches("math") ? formula : formula.querySelector("math");
  return math ? rowOf(math).replace(FUNCTION_SIGN, " ").replace(INVISIBLE_SIGNS, "").replace(/\s+/g, " ").replace(NEEDLESS_SPACE, "").trim() : "";
}

const rowOf = element => [...element.children].map(written).join("");

function written(element) {
  const children = [...element.children];
  switch (element.localName) {
    // The rest repeats the formula in another language, such as LaTeX.
    case "semantics": return children.length ? written(children[0]) : "";
    case "mphantom": return "";
    case "mspace": return " ";
    case "mfrac": return parseFloat(element.getAttribute("linethickness")) === 0 ? `${grouped(children[0])}¦${grouped(children[1])}` : ` ${termOf(children[0])}/${termOf(children[1])} `;
    case "msqrt": return `√${children.length === 1 ? grouped(children[0]) : `(${rowOf(element)})`}`;
    case "mroot": return `√(${written(children[1])}&${written(children[0])})`;
    case "msub": case "munder": return `${grouped(children[0])}_${grouped(children[1])}`;
    case "msup": return `${grouped(children[0])}^${grouped(children[1])}`;
    case "mover": return element.getAttribute("accent") === "true" ? accented(children[0], children[1]) : `${grouped(children[0])}^${grouped(children[1])}`;
    case "msubsup": case "munderover": return `${grouped(children[0])}_${grouped(children[1])}^${grouped(children[2])}`;
    case "mtable": return children.map(row => [...row.children].map(written).filter(Boolean).join(" ")).join("; ");
    default: return children.length ? rowOf(element) : element.textContent;
  }
}

function accented(base, accent) {
  const baseText = grouped(base), sign = written(accent).trim();
  return [...baseText].length === 1 && COMBINING_BY_ACCENT[sign] ? (baseText + COMBINING_BY_ACCENT[sign]).normalize("NFC") : baseText + sign;
}

// The element inside the rows that hold it alone.
function unwrapped(element) {
  while (element.matches(ROWS) && element.children.length === 1) element = element.children[0];
  return element;
}

// Brackets keep several symbols together in an exponent, a subscript or a root.
function grouped(element) {
  const inner = unwrapped(element), innerText = written(inner).trim();
  return !inner.children.length || inner.getAttribute("accent") === "true" ? innerText : `(${innerText})`;
}

// Above and below the line of a fraction a symbol keeps its exponent and its subscript without brackets.
const termOf = element => unwrapped(element).matches("msub, msup, msubsup, msqrt, mroot") ? written(element) : grouped(element);
