// The comments on the files under review, in the panel and with the toolbar the user comments with everywhere else in the app
// (`comments.js`, `selection_toolbar.js`). The panel reads one store. The one of this file joins the comments on sections and
// terms, kept with the approvals in `.kulmine/approvals.json`, with those on the rest of the screen, kept in the screen's own store.
import {startComments} from "/comments.js";
import {GLOSSARY, idOfPart, partOfId} from "/context_card.js";
import {passageOfText} from "/passages.js";
import {startSelectionToolbar} from "/selection_toolbar.js";
import {addStyle, closePanel, iconButton, post, read} from "/shared.js";

addStyle(`
  &.k-toolbar .k-word { flex: none; height: 40px; padding: 0 12px; border: 0; border-radius: 8px; background: none; cursor: pointer; }
  @media (hover: hover) and (pointer: fine) { &.k-toolbar .k-word:hover { background: color-mix(in srgb, currentColor 10%, transparent); } }`);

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
    if (operation === "set") return send("restore-comment", {comment});
    if (openerId) return send("comment", {answers: openerId, text});
    return send("comment", {...(path === GLOSSARY ? {term: part.key} : part), quote, nth, text});
  }
}

/** Starts the comments of a screen on one `side` of the review, "harness" or "context". `screenStore` keeps the comments on the
 * rest of the screen, when it takes some, and `onSaved` reads the screen again after a write. `isOffered(passage)` tells a text
 * open to comments, and `filePane` disables the text the user selects in the open file. The other options are those of
 * `startComments`. */
export function startReviewComments({side, screenStore = null, onSaved, isOffered, filePane, button, views, howToComment}) {
  const store = new JoinedStore({side, screenStore, onSaved});
  const open = address => {
    // In a window without `--comments-room` (`context.css`) the panel covers the commented passage.
    if (!matchMedia("(min-width: 860px)").matches) closePanel();
    return views.open(address);
  };
  const comments = startComments({store, button, views: {...views, open}, howToComment});
  const toolbar = startSelectionToolbar({
    buttons: `${iconButton("comment", "Comment for the agent")}<button type="button" class="k-word" data-act="disable">Disable</button>`,
    isOffered,
    onShow: () => { toolbar.element.querySelector('[data-act="disable"]').hidden = !filePane.takeSelection(); },
    use: (tool, passage) => { if (tool === "disable") filePane.disableSelection(); else comments.write(passage); },
  });
  return {
    /** Opens the panel on a new comment for the whole text of an element. */
    writeOn: element => comments.write(passageOfText(element)),
    /** Tints the commented passages again, after the screen drew itself anew. */
    tint: comments.refresh,
    refresh: () => store.refresh(),
  };
}
