// The pieces that a file under review shows on the Context and the Architecture screens. For each part of it, a section or a term
// of the glossary, and for each element of a section: the ring that shows whether the user approved the text and approves it, and its
// name. For each part also its tools and its address on the page. For the row of the file: its marks.
import {escapeHtml, iconHTML, toolHTML} from "/actions.js";
import {APPROVED, PARTLY_APPROVED, WAITING, isToReview} from "/context_tree.js";
import {folderOf, nameOf, plural} from "/tree.js";

export const GLOSSARY = "GLOSSARY.md";
/** The name of a file under review on a button: a skill has the name of its folder. */
export const nameOfFile = path => path === GLOSSARY ? "Glossary" : nameOf(nameOf(path) === "SKILL.md" && folderOf(path) || path);

/** The key the server gives to the text before the first heading of a file. */
export const TOP_OF_FILE = "(top of the file)";
const INLINE_TAG = /<\/?(?:a|abbr|b|br|cite|code|del|em|i|ins|kbd|mark|picture|q|s|samp|small|source|span|strong|sub|sup|u|var)(?:\s(?:"[^"]*"|'[^']*'|[^>"'])*)?\/?>/gi;
const BLOCK_TAG = /<!--|-->|<\/?(?:blockquote|center|dd|details|div|dl|dt|figcaption|figure|h[1-6]|hr|li|ol|p|pre|summary|table|tbody|td|tfoot|th|thead|tr|ul)(?:\s(?:"[^"]*"|'[^']*'|[^>"'])*)?\/?>/gi;
const withoutTags = markdown => markdown.replace(/<img\s(?:"[^"]*"|'[^']*'|[^>"'])*>/gi, tag => /\salt\s*=\s*"([^"]*)"/i.exec(tag)?.[1] ?? "").replace(INLINE_TAG, "").replace(BLOCK_TAG, " ");
/** Some markdown as the words the open file shows for it: a picture by its description, a tag outside HTML or in a code span as
 * written. An asterisk without its pair, as in `src/**`, stays. */
const shownWords = markdown => markdown.split(/(`[^`]+`)/).map((piece, index) => index % 2 ? piece : withoutTags(piece)).join("")
  .replace(/!\[([^\[\]]*)\]\([^)]*\)/g, "$1").replace(/\[\[([^\]|]*\|)?([^\]]*)\]\]/g, "$2").replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
  .replace(/(?<![\w/*])(`+|\*\*|__|\*)(?=\S)(.*?\S)\1/g, "$2").replace(/\s+/g, " ").trim();
/** The name of a section on the screen. */
export const nameOfSection = ({key, heading}) => key === TOP_OF_FILE ? "Top of the file" : shownWords(heading) || heading;

/** The mark that starts a list item. */
export const BULLET = /^\s*([-*+]|\d+[.)])\s/;
/** The words of a table row, `Express, 9.90 EUR`, and any other line as it is. The divider under the column names becomes empty. */
const wordsOfRow = line => /^\s*\|.*\|\s*$/.test(line) ? line.trim().slice(1, -1).split(/(?<!\\)\|/).map(cell => cell.trim()).filter(cell => cell && !/^:?-+:?$/.test(cell)).join(", ") : line;
const withoutFence = line => /^\s*(`{3,}|~{3,})[^`]*$/.test(line) ? "" : line;
/** Some lines of markdown as the words the open file shows for them, on one line. */
export const plainText = markdown => shownWords(markdown.split("\n").map(line => wordsOfRow(withoutFence(line)).replace(BULLET, "").replace(/^\s*(#+|>|\[[ xX]\])(\s|$)/, "")).join(" "));

export const isWaitingPart = part => isToReview(part) || part.n_of_open_threads > 0;

const NAMES_BY_KIND = {item: "list item", row: "table row", code: "code block", html: "HTML block"};
/** The name of an element of a section: its first words in quotation marks, or its kind for a text without words, like a picture. */
export const nameOfElement = ({name, kind}) => name ? `“${name}”` : `this ${NAMES_BY_KIND[kind] ?? kind}`;

// ---- The controls of a part called `name`.
const RINGS_BY_STATE = {[WAITING]: {action: "approve", pressed: "false"}, [PARTLY_APPROVED]: {action: "approveRest", pressed: "mixed"}, [APPROVED]: {action: "unapprove", pressed: "true"}};
/** The ring beside the text of a node of the tree: empty until the user approves some of the text as it reads now, a dash while
 * they have approved a part of it, a check once they have approved it all. */
export function ringHTML({state}, name, {className = "", attributes = {}} = {}) {
  const {action, pressed} = RINGS_BY_STATE[state];
  return toolHTML(action, {className: `ring ${className}`.trim(), label: `Approve ${name}`, act: state === APPROVED ? "unapprove" : "approve", attributes: {"aria-pressed": pressed, ...attributes}});
}

/** The tool that comments on a whole part, with the number of its open threads. */
export const commentToolHTML = ({n_of_open_threads: n_of_open}, name) => toolHTML("comment",
  {key: "C", label: `Comment on ${name}${n_of_open ? `, ${n_of_open} open` : ""}`, attributes: {"data-count": n_of_open || undefined}});

/** The button that shows and hides the changes since the approval of a part. */
export const changedHTML = isShown =>
  `<button type="button" class="changed" data-act="changes" aria-pressed="${isShown}" data-tip="${isShown ? "Hide" : "Show"} the changes since your approval">Changed</button>`;

export const approveAllHTML = parts => parts.length > 1 ? `<button type="button" class="btn" data-act="approve-all">Approve all ${parts.length}</button>` : "";

/** The button that opens the next file to review, "" without one. */
export const nextFileHTML = path => path && `<button type="button" class="btn next-file" data-act="next-file" data-file="${escapeHtml(path)}"><span>Next: ${escapeHtml(nameOfFile(path))}</span></button>`;

// ---- The marks of a file.
/** The parts of a file the user has yet to approve as they read now. */
export const countWaiting = file => file.new + file.changed;
export const isWaitingFile = file => countWaiting(file) > 0 || file.comments > 0;

const markHTML = (className, label, {icon = "", count = 0, hasTips = true}) =>
  `<span class="${className}" role="img" aria-label="${label}"${hasTips ? ` data-tip="${label}"` : ""}${count ? ` data-count="${count}"` : ""}>${icon}</span>`;

/** The mark of the open comments of a file or of a folder, "" without one. */
export const commentsMarkHTML = (count, {hasTips = true} = {}) =>
  count ? markHTML("mark comments", plural(count, "open comment"), {icon: iconHTML("comments"), count, hasTips}) : "";

/** The marks on the row of a file, or of several files counted together: the open comments, then the number of parts to approve,
 * or a check when none is left. A row with an explanation of its own takes them without tooltips. */
export function marksHTML(file, {hasTips = true} = {}) {
  const n_of_waiting = countWaiting(file), nameOfPart = file.path === GLOSSARY ? "term" : "section";
  const status = n_of_waiting ? markHTML("waiting", `${plural(n_of_waiting, nameOfPart)} to review`, {count: n_of_waiting, hasTips})
    : markHTML("mark", `All ${nameOfPart}s approved`, {icon: iconHTML("check"), hasTips});
  return `<span class="marks">${commentsMarkHTML(file.comments, {hasTips})}${status}</span>`;
}

// ---- The address of a part on the page.
const PART = "part";
/** The id of a part's element. It names the file and the section or the term, so a comment on it finds its way back. */
export const idOfPart = (path, key) => [PART, path, key].map(encodeURIComponent).join("/");

/** The `{path, key}` of an id made by `idOfPart`, null for any other id. */
export function partOfId(id) {
  const [prefix, path, key] = (id || "").split("/");
  return prefix === PART && key !== undefined ? {path: decodeURIComponent(path), key: decodeURIComponent(key)} : null;
}
