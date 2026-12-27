// The pieces that a file under review shows on the Context and the Architecture screens. For each part of it, a section or a term
// of the glossary: the ring that shows whether the user approved the part and approves it, its tools and its address on the
// page. For the row of the file: its marks.
import {escapeHtml, iconHTML, toolHTML} from "/actions.js";
import {plural} from "/tree.js";

export const GLOSSARY = "GLOSSARY.md";

const countOpenComments = part => part.comments.filter(({by, resolved}) => by === "user" && !resolved).length;
export const isToReview = part => part.status !== "approved";
export const isWaitingPart = part => isToReview(part) || countOpenComments(part) > 0;

// ---- The controls of a part called `name`.
/** The ring beside a part: empty until the user approves the part as it reads now, a check from then on. */
export const ringHTML = (part, name) => toolHTML(isToReview(part) ? "approve" : "unapprove", {className: "ring", label: `Approve ${name}`,
  attributes: {"aria-pressed": String(!isToReview(part))}});

/** The tool that comments on a whole part, with the number of its comments the agent has yet to answer. */
export function commentToolHTML(part, name) {
  const n_of_open = countOpenComments(part);
  return toolHTML("comment", {key: "C", label: `Comment on ${name}${n_of_open ? `, ${n_of_open} open` : ""}`, attributes: {"data-count": n_of_open || undefined}});
}

/** The button that shows and hides the changes since the approval of a part. */
export const changedHTML = (part, isShown) => part.status === "changed"
  ? `<button type="button" class="changed" data-act="changes" aria-pressed="${isShown}" data-tip="${isShown ? "Hide" : "Show"} the changes since your approval">Changed</button>` : "";

export const approveAllHTML = parts => parts.length > 1 ? `<button type="button" class="btn" data-act="approve-all">Approve all ${parts.length}</button>` : "";

// ---- The marks of a file.
/** The parts of a file the user has yet to approve as they read now. */
export const countWaiting = file => file.new + file.changed;
export const isWaitingFile = file => countWaiting(file) > 0 || file.comments > 0;

/** The marks on the row of a file, or of several files counted together: the open comments, then the number of parts to approve,
 * or a check when none is left. A row with an explanation of its own takes them without tooltips. */
export function marksHTML(file, {hasTips = true} = {}) {
  const n_of_waiting = countWaiting(file), nameOfPart = file.path === GLOSSARY ? "term" : "section";
  const markHTML = (className, label, {icon = "", count = 0}) => `<span class="${className}" role="img" aria-label="${label}"${hasTips ? ` data-tip="${label}"` : ""}${count ? ` data-count="${count}"` : ""}>${icon}</span>`;
  const comments = file.comments ? markHTML("mark comments", plural(file.comments, "open comment"), {icon: iconHTML("comments"), count: file.comments}) : "";
  const status = n_of_waiting ? markHTML("waiting", `${plural(n_of_waiting, nameOfPart)} to review`, {count: n_of_waiting})
    : markHTML("mark", `All ${nameOfPart}s approved`, {icon: iconHTML("check")});
  return `<span class="marks">${comments}${status}</span>`;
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
