// The comments on the files under review, in the panel and with the toolbar the user comments with everywhere else in the app
// (`comments.js`, `selection_toolbar.js`). The panel reads one store. The one of this file joins the comments on sections and
// terms, kept with the approvals in `.kulmine/approvals.json`, with those on the rest of the screen, kept in the screen's own store.
import {startComments} from "/comments.js";
import {toolHTML} from "/actions.js";
import {GLOSSARY, idOfPart, partOfId} from "/context_part.js";
import {passageOfText, selectedPassage} from "/passages.js";
import {startSelectionToolbar} from "/selection_toolbar.js";
import {closePanel, post, read} from "/shared.js";

/** A comment of a thread in the server's stored form: a comment on a term names the term alone. */
function storedForm({replies, ...comment}) {
  if (comment.path === GLOSSARY) {
    delete comment.path;
    delete comment.key;
  }
  return comment;
}

/** The store the comments panel reads, as `createStore` gives one. `onSaved` reads the screen again after a write. */
class JoinedStore {
  constructor({side, screenStore, onSaved}) {
    Object.assign(this, {side, screenStore, onSaved, listeners: [], threads: [], screenCollections: {}, lastSave: Promise.resolve()});
    /** Each comment on a section or a term with the path of its file, the deleted ones too: an undo puts them back. */
    this.commentById = new Map();
    screenStore?.onChange(collections => { this.screenCollections = collections; this.tell(); });
  }

  onChange(listener) { this.listeners.push(listener); }

  async refresh() {
    ({threads: this.threads} = await read(`/api/review/comments?side=${this.side}`));
    for (const thread of this.threads) {
      for (const comment of [thread, ...thread.replies]) this.commentById.set(comment.id, {path: thread.path, comment: storedForm(comment)});
    }
    this.tell();
  }

  tell() {
    const comments = {...this.screenCollections.comments}, replies = {...this.screenCollections.replies};
    for (const {id, path, key, quote, nth = 0, text, at, replies: answers} of this.threads) {
      const part = idOfPart(path, key);
      comments[id] = {kind: "selection", place: path === GLOSSARY ? "Glossary" : path, quote, section: part, nth, text, at, view: part};
      for (const answer of answers) replies[answer.id] = {comment: id, role: answer.by, text: answer.text, at: answer.at};
    }
    this.listeners.forEach(listener => listener({comments, replies}));
  }

  /** Whether an operation of the panel is about a section or a term: the rest belongs to the screen's own store. */
  isUnderReview(id, content) { return this.commentById.has(id || content.comment) || Boolean(partOfId(content.section)); }

  save(collection, operation, id, content) {
    if (!this.isUnderReview(id, content)) return this.screenStore.save(collection, operation, id, content);
    const save = this.lastSave.then(() => this.write(operation, id, content)).then(() => this.onSaved());
    this.lastSave = save.catch(() => {});
    return save;
  }

  write(operation, id, {comment: openerId, section, quote, nth, text}) {
    const part = partOfId(section), {path, comment} = this.commentById.get(id || openerId) || part;
    const send = (action, body) => post(`/api/${path === GLOSSARY ? "glossary" : "review"}/${action}`, body);
    if (operation === "delete") return send("resolve", {id, delete: true});
    if (operation === "take_back") return send("resolve", {id, take_back: true});
    if (operation === "set") return send("restore-comment", {comment});
    if (openerId) return send("comment", {answers: openerId, text});
    return send("comment", {...(path === GLOSSARY ? {term: part.key} : part), quote, nth, text});
  }
}

/** Starts the comments of a screen on one `side` of the review, "harness" or "context". `screenStore` keeps the comments on the
 * rest of the screen, when it takes some, and `onSaved` reads the screen again after a write. `isOffered(passage)` tells a text
 * open to comments, and `filePane` disables the text the user selects in the open file. The other options are those of
 * `startComments`. */
export function startReviewComments({side, screenStore = null, onSaved, isOffered, filePane, button, views, keepChange}) {
  const store = new JoinedStore({side, screenStore, onSaved});
  const open = address => {
    // In a window without `--comments-room` (`context.css`) the panel covers the commented passage.
    if (!matchMedia("(min-width: 860px)").matches) closePanel();
    return views.open(address);
  };
  // An open file that covers the title row has the button in its own header.
  const findButton = () => [...document.querySelectorAll('[data-repeats="comments"]')].find(repeatedTool => repeatedTool.checkVisibility()) ?? button;
  const comments = startComments({store, button, views: {...views, open}, findButton, keepChange,
    // The agent names a file from the root of the project.
    openLink: link => filePane.followLink(link, "")});
  const toolbar = startSelectionToolbar({
    buttons: toolHTML("comment", {key: "C"}) + toolHTML("disable"),
    isOffered,
    onShow: () => { toolbar.element.querySelector('[data-act="disable"]').hidden = !filePane.takeSelection(); },
    use: (tool, passage) => { if (tool === "disable") filePane.disableSelection(); else comments.write(passage); },
  });
  // The key comments on the selected words before the open file reads it as a comment on a whole section.
  addEventListener("keydown", event => {
    const {target, metaKey, ctrlKey, altKey} = event;
    if (event.key.toLowerCase() !== "c" || metaKey || ctrlKey || altKey || event.isComposing || target.closest?.("input, textarea, [contenteditable]")) return;
    // The toolbar follows the pointer and the arrow keys: Select all leaves it closed.
    if (!toolbar.passage()) toolbar.show(selectedPassage());
    if (!toolbar.passage()) return;
    event.preventDefault();
    toolbar.element.querySelector('[data-act="comment"]').click();
  }, true);
  return {
    /** Opens the panel on a new comment for the whole text from `firstPiece` to `lastPiece`. When the panel closes, the focus goes back
     * to the control `openerSelector` of their section or term, by default its comment tool. */
    writeOn(firstPiece, {lastPiece = firstPiece, openerSelector = '[data-act="comment"]'} = {}) {
      const {id} = firstPiece.closest(".part") ?? {}, passage = passageOfText(firstPiece);
      if (lastPiece !== firstPiece) passage.range.setEnd(lastPiece, lastPiece.childNodes.length);
      comments.write(passage, id && (() => document.getElementById(id)?.querySelector(openerSelector)));
    },
    /** Tints the commented passages again, after the screen drew itself anew. */
    tint: comments.refresh,
    refresh: () => store.refresh(),
  };
}
