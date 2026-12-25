// The pieces that the cards of the Context screen share, for a section of a file and for a term of the glossary: the status, the
// decision, the comments and the comparison with the text the user approved.
import {escapeHtml} from "/shared.js";
import {ICON, plural} from "/tree.js";

const LABEL_BY_STATUS = {new: "New", changed: "Changed"};
const DRAFTS_KEY = "kulmine.context.drafts";
/** The most pairs of parts a comparison takes: past it the two texts show whole, one after the other. */
const N_OF_COMPARED_PAIRS = 4_000_000;

export const isToReview = part => part.status !== "approved";
export const hasOpenComment = part => part.comments.some(comment => !comment.resolved);
export const isWaitingPart = part => isToReview(part) || hasOpenComment(part);

export const iconButton = (action, icon, label, attributes = "") =>
  `<button type="button" class="ibtn" data-act="${action}" aria-label="${escapeHtml(label)}" data-tip="${escapeHtml(label)}"${attributes}>${icon}</button>`;

export const statusHTML = part => isToReview(part) ? `<span class="tag status">${LABEL_BY_STATUS[part.status]}</span>`
  : `<span class="mark" data-tip="You approved it as it reads now">${ICON.check}</span>`;
export const decisionHTML = part => isToReview(part) ? iconButton("approve", ICON.check, "Approve") : iconButton("unapprove", ICON.revert, "Back to review");
export const COMMENT_BUTTON = iconButton("say", ICON.comment, "Comment for the agent");
export const approveAllHTML = parts => parts.length > 1 ? `<button type="button" class="btn primary" data-act="approve-all">${ICON.check}Approve all ${parts.length}</button>` : "";

// ---- Comments.
function commentHTML({id, by, at, text, resolved}) {
  const commentTime = new Date(at).toLocaleString(undefined, {dateStyle: "medium", timeStyle: "short"});
  const resolveButton = resolved ? iconButton("resolve", ICON.revert, "Reopen the comment", ` data-comment="${escapeHtml(id)}"`)
    : iconButton("resolve", ICON.check, by === "agent" ? "Mark the answer as read" : "Resolve the comment", ` data-comment="${escapeHtml(id)}"`);
  return `<div class="comment${resolved ? " is-resolved" : ""}"><header><b>${by === "agent" ? "Agent" : "You"}</b>` +
    `<time datetime="${escapeHtml(at)}">${escapeHtml(commentTime)}</time>${resolveButton}</header><div class="said">${escapeHtml(text)}</div></div>`;
}

/** The comments on a part and the form of the user's draft comment. A resolved comment folds away, unless the agent's answer
 * to it is still open: the answer keeps its question. */
export function threadHTML(comments, draft) {
  const hasOpenAnswer = index => comments[index].by === "user" && comments.slice(index + 1).find(({by}) => by === "agent")?.resolved === false;
  const isShown = (comment, index) => !comment.resolved || hasOpenAnswer(index);
  const shownComments = comments.filter(isShown), foldedComments = comments.filter((comment, index) => !isShown(comment, index));
  const folded = foldedComments.length ? `<details class="folded"><summary class="label">${plural(foldedComments.length, "resolved comment")}</summary>` +
    `<div class="thread">${foldedComments.map(commentHTML).join("")}</div></details>` : "";
  const thread = comments.length ? `<div class="thread">${folded}${shownComments.map(commentHTML).join("")}</div>` : "";
  const form = draft === undefined ? "" : `<form class="say"><textarea aria-label="Comment for the agent" placeholder="What is wrong or missing here? The agent reads it in the next session.">${escapeHtml(draft)}</textarea>` +
    '<div class="buttons"><button type="button" class="btn quiet" data-act="cancel">Cancel</button><button type="submit" class="btn primary">Comment</button></div></form>';
  return thread + form;
}

/** The comments the user has begun, by the part they are about: they outlive a redraw of the pane and a reload of the page. */
export class Drafts {
  constructor() {
    try { this.textByPart = JSON.parse(sessionStorage.getItem(DRAFTS_KEY)) || {}; } catch { this.textByPart = {}; }
  }

  static partOf = (path, key) => `${path}\n${key}`;

  textFor(path, key) { return this.textByPart[Drafts.partOf(path, key)]; }

  keep(path, key, text) {
    this.textByPart[Drafts.partOf(path, key)] = text;
    this.save();
  }

  forget(path, key) {
    delete this.textByPart[Drafts.partOf(path, key)];
    this.save();
  }

  save() { sessionStorage.setItem(DRAFTS_KEY, JSON.stringify(this.textByPart)); }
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
