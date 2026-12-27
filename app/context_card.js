// The pieces that a file under review shows on the Context and the Architecture screens: the marks on its row, and on its cards,
// for a section or for a term of the glossary, the status, the decision, the comment button and the comparison with the text the
// user approved.
import {escapeHtml} from "/shared.js";
import {ICON, plural} from "/tree.js";

export const GLOSSARY = "GLOSSARY.md";
const LABEL_BY_STATUS = {new: "New", changed: "Changed"};
/** The most pairs of parts a comparison takes: past it the two texts show whole, one after the other. */
const N_OF_COMPARED_PAIRS = 4_000_000;

const countOpenComments = part => part.comments.filter(({by, resolved}) => by === "user" && !resolved).length;
export const isToReview = part => part.status !== "approved";
export const isWaitingPart = part => isToReview(part) || countOpenComments(part) > 0;

export const iconButton = (action, icon, label, attributes = "") =>
  `<button type="button" class="ibtn" data-act="${action}" aria-label="${escapeHtml(label)}" data-tip="${escapeHtml(label)}"${attributes}>${icon}</button>`;

export const statusHTML = part => isToReview(part) ? `<span class="tag status">${LABEL_BY_STATUS[part.status]}</span>`
  : `<span class="mark" data-tip="You approved it as it reads now">${ICON.check}</span>`;
export const decisionHTML = part => isToReview(part) ? iconButton("approve", ICON.check, "Approve") : iconButton("unapprove", ICON.revert, "Back to review");
export const approveAllHTML = parts => parts.length > 1 ? `<button type="button" class="btn primary" data-act="approve-all">${ICON.check}Approve all ${parts.length}</button>` : "";

/** The button that comments on a whole part, with the number of its comments the agent has yet to answer. */
export function commentButtonHTML(part) {
  const n_of_open = countOpenComments(part);
  return iconButton("comment", ICON.comment, n_of_open ? `Comment for the agent · ${n_of_open} open` : "Comment for the agent", n_of_open ? ` data-count="${n_of_open}"` : "");
}

// ---- The marks of a file.
/** The parts of a file the user has yet to approve as they read now. */
export const countWaiting = file => file.new + file.changed;
export const isWaitingFile = file => countWaiting(file) > 0 || file.comments > 0;

/** The marks on the row of a file, or of several files counted together: the open comments, then the number of parts to approve,
 * or a check when none is left. A row with an explanation of its own takes them without tooltips. */
export function marksHTML(file, {hasTips = true} = {}) {
  const n_of_waiting = countWaiting(file), nameOfPart = file.path === GLOSSARY ? "term" : "section";
  const markHTML = (className, label, {icon = "", count = 0}) => `<span class="${className}" role="img" aria-label="${label}"${hasTips ? ` data-tip="${label}"` : ""}${count ? ` data-count="${count}"` : ""}>${icon}</span>`;
  const comments = file.comments ? markHTML("mark comments", plural(file.comments, "open comment"), {icon: ICON.comment, count: file.comments}) : "";
  const status = n_of_waiting ? markHTML("waiting", `${plural(n_of_waiting, nameOfPart)} to review`, {count: n_of_waiting})
    : markHTML("mark", `You approved every ${nameOfPart}`, {icon: ICON.check});
  return `<span class="marks">${comments}${status}</span>`;
}

// ---- The address of a part on the page.
const PART = "part";
/** The id of a card. It names the file and the section or the term, so a comment on it finds its way back. */
export const idOfPart = (path, key) => [PART, path, key].map(encodeURIComponent).join("/");

/** The `{path, key}` of an id made by `idOfPart`, null for any other id. */
export function partOfId(id) {
  const [prefix, path, key] = (id || "").split("/");
  return prefix === PART && key !== undefined ? {path: decodeURIComponent(path), key: decodeURIComponent(key)} : null;
}

// ---- The change since the approval.
/** The parts of two texts in reading order, each as `{tag, part}`: "del" for a part the approved text alone has, "ins" for one
 * the current text alone has, "" for one of both. The parts of both are the longest common subsequence. */
export function changesBetween(approvedParts, currentParts) {
  if (approvedParts.length * currentParts.length > N_OF_COMPARED_PAIRS) {
    return [...approvedParts.map(part => ({tag: "del", part})), ...currentParts.map(part => ({tag: "ins", part}))];
  }
  // The length of the longest common subsequence from each pair of indexes on.
  const commonFrom = Array.from({length: approvedParts.length + 1}, () => new Uint32Array(currentParts.length + 1));
  for (let approvedAt = approvedParts.length - 1; approvedAt >= 0; approvedAt--) {
    for (let currentAt = currentParts.length - 1; currentAt >= 0; currentAt--) {
      commonFrom[approvedAt][currentAt] = approvedParts[approvedAt] === currentParts[currentAt] ? commonFrom[approvedAt + 1][currentAt + 1] + 1
        : Math.max(commonFrom[approvedAt + 1][currentAt], commonFrom[approvedAt][currentAt + 1]);
    }
  }
  const changes = [];
  let approvedAt = 0, currentAt = 0;
  while (approvedAt < approvedParts.length || currentAt < currentParts.length) {
    const isApprovedLeft = approvedAt < approvedParts.length, isCurrentLeft = currentAt < currentParts.length;
    if (isApprovedLeft && isCurrentLeft && approvedParts[approvedAt] === currentParts[currentAt]) {
      changes.push({tag: "", part: approvedParts[approvedAt++]});
      currentAt++;
    } else if (isApprovedLeft && (!isCurrentLeft || commonFrom[approvedAt + 1][currentAt] >= commonFrom[approvedAt][currentAt + 1])) {
      changes.push({tag: "del", part: approvedParts[approvedAt++]});
    } else changes.push({tag: "ins", part: currentParts[currentAt++]});
  }
  return changes;
}

export const changeHTML = content => `<details class="diff" open><summary class="label">Since you approved it</summary>${content}</details>`;
