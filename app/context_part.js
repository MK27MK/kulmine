// The pieces that a file under review shows on the Context and the Architecture screens. For each part of it, a section or a term
// of the glossary: the ring that shows whether the user approved the part and approves it, its tools and its address on the
// page. For the row of the file: its marks.
import {escapeHtml, iconHTML, toolHTML} from "/actions.js";
import {folderOf, nameOf, plural} from "/tree.js";

export const GLOSSARY = "GLOSSARY.md";
/** The name of a file under review on a button: a skill has the name of its folder. */
export const nameOfFile = path => path === GLOSSARY ? "Glossary" : nameOf(nameOf(path) === "SKILL.md" && folderOf(path) || path);

/** The key the server gives to the text before the first heading of a file. */
export const TOP_OF_FILE = "(top of the file)";
/** The name of a section on the screen. */
export const nameOfSection = ({key, heading}) => key === TOP_OF_FILE ? "Top of the file" : heading;

/** The mark that starts a list item. */
export const BULLET = /^\s*([-*+]|\d+[.)])\s/;
/** Some markdown as the words the open file shows for it, on one line. An asterisk without its pair, as in `src/**`, stays. */
export const plainText = markdown => markdown.split("\n").map(line => line.replace(BULLET, "").replace(/^\s*(#+|>|\[[ xX]\])\s/, "")).join(" ")
  .replace(/\[\[([^\]|]*\|)?([^\]]*)\]\]/g, "$2").replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
  .replace(/(?<![\w/*])(`+|\*\*|__|\*)(?=\S)(.*?\S)\1/g, "$2").replace(/\s+/g, " ").trim();

export const isToReview = part => part.status !== "approved";
export const isWaitingPart = part => isToReview(part) || part.n_of_open_threads > 0;

// ---- The controls of a part called `name`.
/** The ring beside a part: empty until the user approves the part as it reads now, a check from then on. */
export const ringHTML = (part, name) => toolHTML(isToReview(part) ? "approve" : "unapprove", {className: "ring", label: `Approve ${name}`,
  attributes: {"aria-pressed": String(!isToReview(part))}});

/** The tool that comments on a whole part, with the number of its open threads. */
export const commentToolHTML = ({n_of_open_threads: n_of_open}, name) => toolHTML("comment",
  {key: "C", label: `Comment on ${name}${n_of_open ? `, ${n_of_open} open` : ""}`, attributes: {"data-count": n_of_open || undefined}});

/** The button that shows and hides the changes since the approval of a part. */
export const changedHTML = (part, isShown) => part.status === "changed"
  ? `<button type="button" class="changed" data-act="changes" aria-pressed="${isShown}" data-tip="${isShown ? "Hide" : "Show"} the changes since your approval">Changed</button>` : "";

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
