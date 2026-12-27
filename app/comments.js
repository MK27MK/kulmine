// The user's comments on a page, for the agent: each one stands on a selected passage, tinted on the page, and has a thread
// in the side panel with the agent's answers.
// Comments live in the page's store as `comments` (kind: "selection", quote: the selected passage, section: the id of its
// section or "", nth: how many times the section holds the quote before it, missing in older comments, text: the comment,
// at: the ISO time it was saved, view: on a screen with several views, the address of the commented one) and `replies`
// (comment: the id it answers, role: "user" or "agent", text, at). The agent reads and answers them with
// `kulmine corrections`.
import {addStyle, closePanel, escapeHtml, hideToast, openPanel, tellFailure, toast} from "/shared.js";
import {describe, findPassages, goTo, rangeOf} from "/passages.js";

addStyle(`
  .k-cm-thread { display: flex; flex-direction: column; gap: 8px; padding: 12px; background: var(--k-surface); border: 1px solid var(--k-line);
    border-radius: 12px; }
  .k-cm-thread.k-cm-answered { border-color: color-mix(in srgb, light-dark(#157f3b, #4cc27a) 50%, var(--k-line)); }
  .k-cm-quote { padding: 0 0 0 8px; border: 0; border-left: 3px solid var(--k-line); background: none; color: var(--k-muted);
    text-align: left; cursor: pointer; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
  .k-cm-message { max-width: 92%; padding: 8px 12px; border-radius: 12px; white-space: pre-wrap; overflow-wrap: anywhere; }
  .k-cm-message.k-cm-user { align-self: flex-end; background: color-mix(in srgb, var(--k-ink) 10%, var(--k-surface));
    border-top-right-radius: 4px; }
  .k-cm-message.k-cm-agent { align-self: flex-start; background: var(--k-bg); border: 1px solid var(--k-line); border-top-left-radius: 4px; }
  .k-cm-state { font-size: 12px; color: var(--k-muted); }
  .k-cm-row { display: flex; gap: 8px; align-items: flex-end; justify-content: flex-end; }
  .k-cm-thread textarea { width: 100%; min-height: 40px; padding: 8px 12px; border: 1px solid var(--k-line); border-radius: 8px;
    background: var(--k-bg); resize: vertical; }
  .k-cm-button { flex: none; height: 40px; padding: 0 16px; border: 1px solid var(--k-line); border-radius: 8px;
    background: var(--k-surface); font-weight: 600; cursor: pointer; }
  .k-cm-button.k-cm-primary { background: var(--k-ink); border-color: var(--k-ink); color: var(--k-bg); }
  .k-cm-button:disabled { opacity: .5; cursor: default; }`, `
  ::highlight(k-comment) { background-color: color-mix(in srgb, var(--accent, #2f4fd8) 22%, transparent); }`);

const byTime = (earlier, later) => String(earlier.at).localeCompare(String(later.at));
const documents = collection => Object.entries(collection || {}).map(([id, saved]) => ({...saved, id}));

/** Starts the comments of the page; `button` opens them, `store` is the page's store. A screen that shows one view at a time
 * gives `views`: `now()` is the address of the view on the screen, and `open(address)` shows another. A comment with a `place`,
 * the name of its file, shows it over the quote. `howToComment` starts the hint of the empty panel. */
export function startComments({store, button, views = null, howToComment = "Select a passage of the page and press Comment"}) {
  let comments = [];
  let replies = [];
  // The passage of the comment being written, and the texts typed and not sent yet: a reply's by its comment, the new
  // comment's under "".
  let passage = null;
  const textByComment = {};
  let list = null;

  const thread = comment => [{role: "user", text: comment.text}, ...(comment.reply ? [{role: "agent", text: comment.reply}] : []),
    ...replies.filter(reply => reply.comment === comment.id)];
  const isWaiting = comment => thread(comment).at(-1).role !== "agent";

  store.onChange(collections => {
    comments = documents(collections.comments).sort(byTime);
    replies = documents(collections.replies).sort(byTime);
    render();
  });

  function tint() {
    if (!window.Highlight) return;
    // A section missing from the page is in another view of the screen, so this view skips its comments.
    const isInOtherView = ({view, section}) => Boolean(view && section) && !document.getElementById(section);
    const ranges = [...comments, ...(passage ? [passage] : [])].filter(comment => !isInOtherView(comment)).map(({quote, section, nth}) => rangeOf(quote, section, nth)).filter(Boolean);
    CSS.highlights.set("k-comment", new Highlight(...ranges));
  }

  function render() {
    const n_of_waiting = comments.filter(isWaiting).length;
    const countElement = button.querySelector(".k-count");
    if (countElement) countElement.textContent = n_of_waiting || "";
    else if (n_of_waiting) button.dataset.count = n_of_waiting;
    else delete button.dataset.count;
    button.setAttribute("aria-label", n_of_waiting ? `Comments, ${n_of_waiting} waiting for the agent` : "Comments");
    tint();
    if (!list) return;
    const field = list.contains(document.activeElement) && document.activeElement.matches("textarea") ? document.activeElement : null;
    const {selectionStart, selectionEnd} = field || {};
    list.innerHTML = [...(passage ? [draftHtml()] : []), ...comments.map(threadHtml)].join("")
      || `<p class="k-ui-empty">${escapeHtml(howToComment)}: the agent answers here and fixes the cause.</p>`;
    const sameField = field && list.querySelector(`textarea[data-comment="${field.dataset.comment}"]`);
    sameField?.focus();
    sameField?.setSelectionRange(selectionStart, selectionEnd);
  }

  const draftHtml = () => `<div class="k-cm-thread" data-comment="">
    <button type="button" class="k-cm-quote" data-act="show">${escapeHtml(passage.quote)}</button>
    <textarea data-comment="" rows="3" aria-label="Your comment" placeholder="What should change here, or what is unclear?">${escapeHtml(textByComment[""])}</textarea>
    <div class="k-cm-row"><button type="button" class="k-cm-button" data-act="cancel">Cancel</button>
      <button type="button" class="k-cm-button k-cm-primary" data-act="send">Save</button></div></div>`;

  const threadHtml = comment => `<div class="k-cm-thread${isWaiting(comment) ? "" : " k-cm-answered"}" data-comment="${comment.id}">
    ${comment.place ? `<span class="k-cm-state">${escapeHtml(comment.place)}</span>` : ""}
    <button type="button" class="k-cm-quote" data-act="show">${escapeHtml(comment.quote)}</button>
    ${thread(comment).map(({role, text}) => `<div class="k-cm-message k-cm-${role === "agent" ? "agent" : "user"}">${escapeHtml(text)}</div>`).join("")}
    <span class="k-cm-state">${isWaiting(comment) ? "Waiting for the agent" : "The agent answered"}</span>
    <div class="k-cm-row"><textarea data-comment="${comment.id}" rows="1" aria-label="Reply" placeholder="Reply…">${escapeHtml(textByComment[comment.id])}</textarea>
      <button type="button" class="k-cm-button k-cm-primary" data-act="send">Send</button></div>
    <div class="k-cm-row"><button type="button" class="k-cm-button" data-act="delete">Delete</button></div></div>`;

  function open() {
    const panel = openPanel({title: "Comments", opener: button, onClose: () => { list = null; }});
    list = document.createElement("div");
    list.className = "k-ui-list";
    panel.append(list);
    list.addEventListener("input", event => { textByComment[event.target.dataset.comment] = event.target.value; });
    list.addEventListener("keydown", event => {
      if (event.key !== "Enter" || event.shiftKey || event.isComposing || !event.target.matches("textarea")) return;
      event.preventDefault();
      event.target.closest(".k-cm-thread").querySelector('[data-act="send"]').click();
    });
    list.addEventListener("click", event => {
      const pressed = event.target.closest("button[data-act]");
      if (pressed) act(pressed, pressed.closest(".k-cm-thread").dataset.comment);
    });
    render();
  }

  async function act(pressed, id) {
    const comment = id ? comments.find(({id: other}) => other === id) : passage;
    const text = (textByComment[id] || "").trim();
    const action = pressed.dataset.act;
    if (action === "show") {
      if (comment.view) await views?.open(comment.view);
      const [found] = findPassages([{kind: "selection", ...comment}]);
      if (!found || !await goTo(found)) toast("The page doesn't show this passage any more");
      return;
    }
    if (action === "cancel" || action === "send" && !id && !text) return stopWriting();
    if (action === "send" && !text) return;
    pressed.disabled = true;
    try {
      const at = new Date().toISOString();
      if (action === "delete") {
        const documentsOfThread = [...replies.filter(reply => reply.comment === id).map(reply => ["replies", reply]), ["comments", comment]];
        const saveThread = operation =>
          Promise.all(documentsOfThread.map(([collection, {id, ...saved}]) => store.save(collection, operation, id, saved)));
        await saveThread("delete");
        toast("Comment deleted", () => saveThread("set").catch(tellFailure));
      } else if (id) {
        await store.save("replies", "add", null, {comment: id, role: "user", text, at});
        delete textByComment[id];
      } else {
        await store.save("comments", "add", null, {...passage, text, at});
        return stopWriting();
      }
      render();
    } catch (error) {
      pressed.disabled = false;
      tellFailure(error);
    }
  }

  function stopWriting() {
    passage = null;
    delete textByComment[""];
    // The message that asked to finish this comment first is out of date.
    hideToast();
    render();
  }

  button.addEventListener("click", () => list ? closePanel({isFocusReturned: true}) : open());

  return {
    /** Tints the commented passages again, after the page drew itself anew. */
    refresh: tint,
    /** Opens the panel on a new comment for the selected passage; a comment already being written stays. */
    write(selected) {
      if (textByComment[""]?.trim()) toast("Save or cancel this comment first");
      else {
        passage = {...describe(selected), ...(views && {view: views.now()})};
        textByComment[""] = "";
      }
      if (list) render();
      else open();
      list.querySelector('textarea[data-comment=""]').focus();
    },
  };
}
