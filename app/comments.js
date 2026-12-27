// The user's comments on a page, for the agent: each one stands on a selected passage, tinted on the page, and has a thread
// in the side panel with the agent's answers. A click on a tinted passage opens its thread.
// Comments live in the page's store as `comments` (kind: "selection", quote: the selected passage, section: the id of its
// section or "", nth: how many times the section holds the quote before it, missing in older comments, text: the comment,
// at: the ISO time it was saved, view: on a screen with several views, the address of the commented one) and `replies`
// (comment: the id it answers, role: "user" or "agent", text, at). The agent reads and answers them with
// `kulmine corrections`.
import {toolHTML} from "/actions.js";
import {addStyle, closePanel, escapeHtml, hideToast, openPanel, tellFailure, toast} from "/shared.js";
import {WORKED, boxOfPassage, describe, findPassages, firstWords, goTo, isPointIn, rangeOf} from "/passages.js";

addStyle(`
  &.k-ui-panel:focus-visible { outline-offset: -2px; }
  .k-cm-thread { flex: none; display: flex; flex-direction: column; gap: 8px; padding: 12px; background: var(--k-surface);
    border: 1px solid var(--k-line); border-radius: 12px; }
  .k-cm-about { display: flex; align-items: flex-start; gap: 4px; }
  .k-cm-about .k-tool { margin: -4px -4px 0 0; color: var(--k-muted); }
  .k-cm-quote { flex: 1; min-width: 0; min-height: 32px; padding: 4px 0; border: 0; border-radius: 4px; background: none;
    color: var(--k-muted); text-align: left; cursor: pointer; }
  .k-cm-quote span { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
    padding-left: 8px; border-left: 3px solid var(--k-line); overflow-wrap: anywhere; }
  .k-cm-message { max-width: 92%; padding: 8px 12px; border-radius: 12px; white-space: pre-wrap; overflow-wrap: anywhere; }
  .k-cm-message.k-cm-user { align-self: flex-end; background: color-mix(in srgb, var(--k-ink) 10%, var(--k-surface));
    border-top-right-radius: 4px; }
  .k-cm-message.k-cm-agent { align-self: flex-start; background: var(--k-bg); border: 1px solid var(--k-line); border-top-left-radius: 4px; }
  .k-cm-state { font-size: 12px; line-height: 16px; color: var(--k-muted); overflow-wrap: anywhere; }
  .k-cm-row { display: flex; gap: 8px; align-items: flex-end; justify-content: flex-end; }
  .k-cm-thread textarea { flex: 1; width: 100%; min-height: 40px; max-height: 40vh; padding: 9px 12px; border: 1px solid var(--k-field);
    border-radius: 8px; background: var(--k-bg); line-height: 20px; field-sizing: content; resize: none; }
  .k-cm-thread textarea:focus-visible { outline-offset: -1px; }
  .k-cm-button { flex: none; height: 40px; padding: 0 12px; border: 1px solid transparent; border-radius: 8px; background: none;
    color: var(--k-muted); cursor: pointer; }
  .k-cm-button.k-cm-primary { background: var(--k-ink); border-color: var(--k-ink); color: var(--k-bg); }
  .k-cm-button:active { transform: scale(.96); }
  /* The button that sends a reply comes with the reply. */
  .k-cm-row:not(:focus-within) textarea:placeholder-shown + .k-cm-button { display: none; }
  @media (hover: hover) and (pointer: fine) {
    .k-cm-quote:hover, .k-cm-button:hover { color: var(--k-ink); }
    .k-cm-button.k-cm-primary:hover { color: var(--k-bg); opacity: .88; } }
  @media (pointer: coarse) { .k-cm-quote, .k-cm-thread textarea { min-height: 44px; } .k-cm-button { height: 44px; }
    .k-cm-quote { padding: 8px 0; } .k-cm-about .k-tool { margin-top: 0; } .k-cm-thread textarea { font-size: 16px; } }`, `
  ::highlight(k-comment) { background-color: color-mix(in srgb, var(--k-accent) 22%, transparent); }`);

const byTime = (earlier, later) => String(earlier.at).localeCompare(String(later.at));
const documents = collection => Object.entries(collection || {}).map(([id, saved]) => ({...saved, id}));

/** Starts the comments of the page; `button` opens them, `store` is the page's store. A screen that shows one view at a time
 * gives `views`: `now()` is the address of the view on the screen, and `open(address)` shows another. A comment with a `place`,
 * the name of its file, shows it over the quote. `findButton()` gives the button that opens the panel where `button` is out of
 * reach. */
export function startComments({store, button, views = null, findButton = () => button}) {
  let comments = [];
  let replies = [];
  let isLoaded = false;
  // The passage of the comment being written, and the unsent texts: a reply's by its comment, the new comment's under "".
  let passage = null;
  const textByComment = {};
  let rangeByComment = new Map();
  // The panel and the list of threads in it, null while the panel is closed.
  let panel = null, list = null;
  // Finds the control that takes the focus when the panel closes: the page may have drawn it anew since it opened the panel.
  let findOpener = findButton;
  let isSaving = false;

  const thread = comment => [{role: "user", text: comment.text}, ...(comment.reply ? [{role: "agent", text: comment.reply}] : []),
    ...replies.filter(reply => reply.comment === comment.id)];
  const isWaiting = comment => thread(comment).at(-1).role !== "agent";

  store.onChange(collections => {
    comments = documents(collections.comments).sort(byTime);
    replies = documents(collections.replies).sort(byTime);
    isLoaded = true;
    render();
  });

  function tint() {
    if (!window.Highlight) return;
    // A section missing from the page is in another view of the screen, so this view skips its comments.
    const isInOtherView = ({view, section}) => Boolean(view && section) && !document.getElementById(section);
    const rangeAround = ({quote, section, nth}) => rangeOf(quote, section, nth);
    rangeByComment = new Map(comments.filter(comment => !isInOtherView(comment)).map(comment => [comment.id, rangeAround(comment)])
      .filter(([, range]) => range));
    const draftRange = passage && rangeAround(passage);
    CSS.highlights.set("k-comment", new Highlight(...rangeByComment.values(), ...(draftRange ? [draftRange] : [])));
  }

  function render() {
    const n_of_waiting = comments.filter(isWaiting).length;
    if (n_of_waiting) button.dataset.count = n_of_waiting;
    else delete button.dataset.count;
    button.setAttribute("aria-label", n_of_waiting ? `Comments, ${n_of_waiting} waiting for the agent` : "Comments");
    tint();
    if (!list) return;
    const keepFocus = focusKeeper();
    list.innerHTML = [...(passage ? [draftHtml()] : []), ...comments.map(threadHtml)].join("")
      || `<p class="k-ui-empty">${isLoaded ? `Select a passage, then press Comment. The agent's answers appear here.` : "Loading…"}</p>`;
    keepFocus();
  }

  const controlOf = (threadElement, action) => threadElement?.querySelector(`[data-act="${action}"]`);
  const threadOf = id => list.querySelector(`.k-cm-thread[data-comment="${id}"]`);

  /** Notes the control in use, and returns a function that focuses it in the list drawn anew: the same control, else the one of
   * the thread that took the place of a deleted thread, else the panel. */
  function focusKeeper() {
    const control = document.activeElement;
    if (!list.contains(control)) return () => {};
    const threadElement = control.closest(".k-cm-thread");
    const {comment: id} = threadElement.dataset, {act: action} = control.dataset;
    const index = [...list.children].indexOf(threadElement);
    const {selectionStart, selectionEnd} = control;
    return () => {
      const sameControl = controlOf(threadOf(id), action);
      (sameControl || controlOf(list.children[index] || list.lastElementChild, action) || panel).focus({preventScroll: Boolean(sameControl)});
      if (selectionStart !== undefined) sameControl?.setSelectionRange(selectionStart, selectionEnd);
    };
  }

  const quoteHtml = quote => `<button type="button" class="k-cm-quote" data-act="show" aria-label="Show the passage “${escapeHtml(firstWords(quote))}”"
    ><span>${escapeHtml(quote)}</span></button>`;

  const draftHtml = () => `<div class="k-cm-thread" data-comment="">
    <div class="k-cm-about">${quoteHtml(passage.quote)}</div>
    <textarea data-act="write" rows="3" aria-label="Your comment on “${escapeHtml(firstWords(passage.quote))}”"
      placeholder="What should change here, or what is unclear?">${escapeHtml(textByComment[""])}</textarea>
    <div class="k-cm-row"><button type="button" class="k-cm-button" data-act="cancel">Cancel</button>
      <button type="button" class="k-cm-button k-cm-primary" data-act="send">Send</button></div></div>`;

  function threadHtml(comment) {
    const name = `“${escapeHtml(firstWords(comment.quote))}”`;
    return `<div class="k-cm-thread" data-comment="${comment.id}" role="group" aria-label="Comment on ${name}">
      ${comment.place ? `<span class="k-cm-state">${escapeHtml(comment.place)}</span>` : ""}
      <div class="k-cm-about">${quoteHtml(comment.quote)}${toolHTML("delete", {label: `Delete the comment on “${firstWords(comment.quote)}”`})}</div>
      ${thread(comment).map(({role, text}) => `<div class="k-cm-message k-cm-${role === "agent" ? "agent" : "user"}" role="group"
        aria-label="${role === "agent" ? "The agent" : "You"}">${escapeHtml(text)}</div>`).join("")}
      ${isWaiting(comment) ? '<span class="k-cm-state">Waiting for the agent</span>' : ""}
      <div class="k-cm-row"><textarea data-act="write" rows="1" aria-label="Reply on ${name}" placeholder="Reply…">${escapeHtml(textByComment[comment.id])}</textarea>
        <button type="button" class="k-cm-button k-cm-primary" data-act="send" aria-label="Send the reply on ${name}">Send</button></div></div>`;
  }

  function open() {
    panel = openPanel({title: "Comments", opener: button, onClose() {
      panel = list = null;
      // A new comment with a text stays for the next opening.
      if (!textByComment[""]?.trim()) passage = null;
      tint();
      if ([button, document.body].includes(document.activeElement)) (findOpener() || findButton()).focus({preventScroll: true});
      findOpener = findButton;
    }});
    panel.tabIndex = -1;
    list = document.createElement("div");
    list.className = "k-ui-list";
    panel.append(list);
    list.addEventListener("input", event => { textByComment[event.target.closest(".k-cm-thread").dataset.comment] = event.target.value; });
    list.addEventListener("keydown", event => {
      if (event.key !== "Enter" || event.shiftKey || event.isComposing || !event.target.matches("textarea")) return;
      event.preventDefault();
      controlOf(event.target.closest(".k-cm-thread"), "send").click();
    });
    list.addEventListener("click", event => {
      const pressed = event.target.closest("button[data-act]");
      if (pressed) act(pressed.dataset.act, pressed.closest(".k-cm-thread").dataset.comment);
    });
    render();
    panel.focus({preventScroll: true});
  }

  async function show({view, ...comment}) {
    if (view) await views?.open(view);
    const [found] = findPassages([{kind: "selection", ...comment}]);
    if (!found || !await goTo(found)) return toast("This passage is no longer on the page");
    // In a narrow window the panel lies over the passage.
    const {left, right} = boxOfPassage(found);
    if (panel && (left + right) / 2 > panel.getBoundingClientRect().left) closePanel({isFocusReturned: true});
  }

  async function act(action, id) {
    const comment = id ? comments.find(({id: commentId}) => commentId === id) : passage;
    const text = (textByComment[id] || "").trim();
    if (action === "show") return show(comment);
    if (action === "cancel" || action === "send" && !id && !text) {
      stopWriting();
      return panel.focus();
    }
    if (isSaving || action === "send" && !text) return;
    isSaving = true;
    try {
      const at = new Date().toISOString();
      if (action === "delete") await remove(comment);
      else if (id) {
        await store.save("replies", "add", null, {comment: id, role: "user", text, at});
        delete textByComment[id];
        render();
      } else {
        await store.save("comments", "add", null, {...passage, text, at});
        stopWriting();
        focusThread(comments.at(-1));
      }
    } catch (error) {
      tellFailure(error);
    } finally {
      isSaving = false;
    }
  }

  async function remove(comment) {
    const documentsOfThread = [...replies.filter(reply => reply.comment === comment.id).map(reply => ["replies", reply]), ["comments", comment]];
    const saveThread = operation =>
      Promise.all(documentsOfThread.map(([collection, {id, ...saved}]) => store.save(collection, operation, id, saved)));
    await saveThread("delete");
    toast("Deleted the comment", () => saveThread("set").then(() => {
      if (list) focusThread(comment);
      else if (document.activeElement === document.body) findButton().focus({preventScroll: true});
    }).catch(tellFailure));
  }

  function stopWriting() {
    passage = null;
    delete textByComment[""];
    // The message that asked to finish this comment first is out of date.
    hideToast();
    render();
  }

  function focusThread(comment) {
    const quoteButton = comment && list && controlOf(threadOf(comment.id), "show");
    quoteButton?.focus({preventScroll: true});
    quoteButton?.closest(".k-cm-thread").scrollIntoView({block: "nearest"});
  }

  button.addEventListener("click", () => {
    findOpener = findButton;
    if (list) closePanel({isFocusReturned: true});
    else open();
  });

  document.addEventListener("click", event => {
    if (event.target.closest(`a, ${WORKED}, .k-ui, .k-note`) || !getSelection().isCollapsed) return;
    const clickedComment = comments.find(({id}) => rangeByComment.has(id) && isPointIn(rangeByComment.get(id), event));
    if (!clickedComment) return;
    // The page's own tools leave this click alone.
    event.preventDefault();
    if (!list) open();
    focusThread(clickedComment);
  });

  return {
    /** Tints the commented passages again, after the page drew itself anew. */
    refresh: tint,
    /** Opens the panel on a new comment for the selected passage; a comment already being written stays. When the panel closes,
     * the focus goes back to the control that `findPressed()` gives, if the comment comes from one. */
    write(selected, findPressed = findButton) {
      findOpener = findPressed;
      if (textByComment[""]?.trim()) toast("Send or cancel this comment first");
      else {
        passage = {...describe(selected), ...(views && {view: views.now()})};
        textByComment[""] = "";
      }
      if (list) render();
      else open();
      controlOf(threadOf(""), "write").focus();
    },
  };
}
