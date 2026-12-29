// The user's comments on a page, for the agent: each one stands on a selected passage, tinted on the page, and has a thread
// in the side panel with the agent's answers. A click on a tinted passage opens its thread.
// Comments live in the page's store as `comments` (kind: "selection", quote: the selected passage, section: the id of its
// section or "", nth: how many times the section holds the quote before it, missing in older comments, text: the comment,
// at: the ISO time it was saved, view: on a screen with several views, the address of the commented one, is_closed: whether it is
// out of the agent's reach, as on a deleted note) and `replies`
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
  .k-cm-message.k-markdown { box-sizing: border-box; min-width: 0; }
  .k-cm-message:has(.cm-content) { white-space: normal; }
  .k-markdown [role="link"]:focus-visible { outline-offset: 1px; }
  .k-cm-new { align-self: flex-start; padding: 0 8px; border-radius: 10px; background: var(--k-ink); color: var(--k-bg); font: 500 12px/20px system-ui, sans-serif; }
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
  :root { --k-comment: color-mix(in srgb, var(--k-accent) 22%, transparent); }
  ::highlight(k-comment) { background-color: var(--k-comment); }`);

/** The links of a drawn markdown. */
const LINK = ".k-markdown :is([data-href], .k-md-wikilink)";

const byTime = (earlier, later) => String(earlier.at).localeCompare(String(later.at));
const documents = collection => Object.entries(collection || {}).map(([id, saved]) => ({...saved, id}));

// ---- The answers the user has read, kept in this browser. Each other answer of the agent is new.
const READ_ANSWERS_KEY = "kulmine.comments.read-answers";
const N_OF_KEPT_IDS = 2000;
const readAnswerIds = () => { try { return new Set(JSON.parse(localStorage.getItem(READ_ANSWERS_KEY))); } catch { return new Set(); } };

function markAnswersRead(answerIds) {
  localStorage.setItem(READ_ANSWERS_KEY, JSON.stringify([...readAnswerIds(), ...answerIds].slice(-N_OF_KEPT_IDS)));
}

/** The answer of the agent that ends a thread the user has yet to open, undefined for any other thread. */
export function newAnswerOf(messages, readIds) {
  const {id, role} = messages.at(-1);
  return role === "agent" && id && !readIds.has(id) ? id : undefined;
}

/** The badge and the name of the button that opens the comments. A new answer comes before the comments that wait. */
export function badgeOf(n_of_new, n_of_waiting) {
  const newWords = n_of_new && `${n_of_new} new ${n_of_new === 1 ? "answer" : "answers"}`, waitingWords = n_of_waiting && `${n_of_waiting} waiting for the agent`;
  return {count: n_of_new ? `${n_of_new} new` : n_of_waiting ? String(n_of_waiting) : "", name: ["Comments", newWords, waitingWords].filter(Boolean).join(", ")};
}

/** Opens a link of an answer to the web or to a mail address. A page has no screen for a file of the project: a toast names it. */
function openWebLink({dataset: {href = ""}}) {
  if (/^(https?|mailto):/i.test(href)) window.open(href, "_blank", "noopener");
  else toast(`This link opens a file of the project: ${href}`);
}

function tellChange({label, takeBack}) {
  toast(label, () => takeBack().then(isTakenBack => { if (isTakenBack !== false) toast(`Undone: ${label}`); }).catch(tellFailure));
}

/** Starts the comments of the page; `button` opens them, `store` is the page's store. A screen that shows one view at a time
 * gives `views`: `now()` is the address of the view on the screen, and `open(address)` shows another. A comment with a `place`,
 * the name of its file, shows it over the quote. `findButton()` gives the button that opens the panel where `button` is out of
 * reach. `openLink(link)` follows a link of an answer. `keepChange(change)` puts a sent or deleted comment in the history of
 * the screen, as `Changes` of changes.js does; a page has no history, so there the toast alone takes it back.
 *
 * A screen that finds its passages by itself gives `passages`: `describe(selected)` returns the words that find a passage again,
 * `tint(comments)` tints the ones of the comments, the comment being written included, and `show(comment)` brings one into view
 * and returns its box, null after it has told the user why it can't. Such a screen opens the thread of a tinted passage with
 * `openThread`. */
export function startComments({store, button, views = null, findButton = () => button, openLink = openWebLink, keepChange = tellChange,
  passages = null}) {
  let comments = [];
  let replies = [];
  let isLoaded = false;
  // The passage of the comment being written, and the unsent texts: a reply's by its comment, the new comment's under "".
  let passage = null;
  const textByComment = {};
  // An unsent text outlives its panel, so it holds the reload of the page also when the panel is closed (`updates.js`).
  addEventListener("kulmine-reload", event => { if (Object.values(textByComment).some(text => text?.trim())) event.preventDefault(); });
  let rangeByComment = new Map();
  // The panel and the list of threads in it, null while the panel is closed.
  let panel = null, list = null;
  // Finds the control that takes the focus when the panel closes: the page may have drawn it anew since it opened the panel.
  let findOpener = findButton;
  let isSaving = false;
  // The answers that were new when the panel opened keep their mark until it closes.
  const markedAnswerIds = new Set();
  // The renderer of the answers, null until its first use: a page without answers never loads it.
  let noteDocument = null;

  const thread = comment => [{role: "user", text: comment.text}, ...(comment.reply ? [{role: "agent", text: comment.reply}] : []),
    ...replies.filter(reply => reply.comment === comment.id)];
  const isWaiting = comment => !comment.is_closed && thread(comment).at(-1).role !== "agent";

  store.onChange(collections => {
    comments = documents(collections.comments).sort(byTime);
    replies = documents(collections.replies).sort(byTime);
    isLoaded = true;
    render();
  });

  function tint() {
    if (passages) return passages.tint([...comments, ...(passage ? [passage] : [])]);
    if (!window.Highlight) return;
    // A section missing from the page is in another view of the screen, so this view skips its comments.
    const isInOtherView = ({view, section}) => Boolean(view && section) && !document.getElementById(section);
    const rangeAround = ({quote, section, nth}) => rangeOf(quote, section, nth);
    rangeByComment = new Map(comments.filter(comment => !isInOtherView(comment)).map(comment => [comment.id, rangeAround(comment)])
      .filter(([, range]) => range));
    const draftRange = passage && rangeAround(passage);
    CSS.highlights.set("k-comment", new Highlight(...rangeByComment.values(), ...(draftRange ? [draftRange] : [])));
  }

  function drawBadge() {
    const readIds = readAnswerIds(), n_of_new = comments.filter(comment => newAnswerOf(thread(comment), readIds)).length;
    const {count, name} = badgeOf(n_of_new, comments.filter(isWaiting).length);
    if (count) button.dataset.count = count;
    else delete button.dataset.count;
    button.setAttribute("aria-label", name);
    button.dataset.tip = name;
  }

  /** An answer is read once its mark shows in the panel. */
  const markObserver = new IntersectionObserver(entries => {
    const shownMarks = entries.filter(({isIntersecting}) => isIntersecting).map(({target}) => target);
    if (!shownMarks.length) return;
    for (const mark of shownMarks) markObserver.unobserve(mark);
    markAnswersRead(shownMarks.map(({dataset}) => dataset.answer));
    drawBadge();
  }, {threshold: 1});

  /** Draws the markdown of the answers. Without a network the renderer fails to load, and they stay as written. */
  async function drawAnswers() {
    const answers = [...list.querySelectorAll(".k-markdown")], textByAnswer = new Map(answers.map(answer => [answer, answer.textContent]));
    if (!answers.length) return;
    noteDocument ??= await import("/note_document.js").catch(() => null);
    if (!noteDocument) return;
    const {noteLines, createNoteBox, hasMath, loadKatex} = noteDocument;
    if ([...textByAnswer.values()].some(hasMath)) await loadKatex().catch(() => { /* A formula stays as written. */ });
    for (const [answer, text] of textByAnswer) {
      const {box, content} = createNoteBox();
      content.append(...noteLines(text));
      for (const link of content.querySelectorAll(LINK)) Object.assign(link, {role: "link", tabIndex: 0});
      answer.replaceChildren(box);
    }
  }

  function render() {
    drawBadge();
    tint();
    if (!list) return;
    const keepFocus = focusKeeper(), readIds = readAnswerIds();
    for (const answerId of comments.map(comment => newAnswerOf(thread(comment), readIds)).filter(Boolean)) markedAnswerIds.add(answerId);
    markObserver.disconnect();
    list.innerHTML = [...(passage ? [draftHtml()] : []), ...comments.map(threadHtml)].join("")
      || `<p class="k-ui-empty">${isLoaded ? `Select a passage to comment on it. The agent's answers appear here.` : "Loading…"}</p>`;
    keepFocus();
    for (const mark of list.querySelectorAll(".k-cm-new")) if (!readIds.has(mark.dataset.answer)) markObserver.observe(mark);
    drawAnswers();
  }

  const controlOf = (threadElement, action) => threadElement?.querySelector(`[data-act="${action}"]`);
  const threadOf = id => list.querySelector(`.k-cm-thread[data-comment="${id}"]`);

  /** Notes the control in use, and returns a function that focuses it in the list drawn anew: the same control, else one of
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
      // A second press of Enter after a deletion must leave the next thread as it is.
      const nextAction = action === "delete" ? "show" : action;
      (sameControl || controlOf(list.children[index] || list.lastElementChild, nextAction) || panel).focus({preventScroll: Boolean(sameControl)});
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
      ${thread(comment).map(({id, role, text}) => `${markedAnswerIds.has(id) ? `<span class="k-cm-new" data-answer="${id}">New answer</span>` : ""}
        <div class="k-cm-message ${role === "agent" ? "k-cm-agent k-markdown" : "k-cm-user"}" role="group"
        aria-label="${role === "agent" ? "The agent" : "You"}">${escapeHtml(text)}</div>`).join("")}
      ${isWaiting(comment) ? '<span class="k-cm-state">Waiting for the agent</span>' : ""}
      <div class="k-cm-row"><textarea data-act="write" rows="1" aria-label="Reply on ${name}" placeholder="Reply…">${escapeHtml(textByComment[comment.id])}</textarea>
        <button type="button" class="k-cm-button k-cm-primary" data-act="send" aria-label="Send the reply on ${name}">Send</button></div></div>`;
  }

  function open({isFocused = true} = {}) {
    panel = openPanel({title: "Comments", opener: button, onClose() {
      panel = list = null;
      markObserver.disconnect();
      markedAnswerIds.clear();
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
      const link = event.key === "Enter" && event.target.closest(LINK);
      if (link) openLink(link);
      if (event.key !== "Enter" || event.shiftKey || event.isComposing || !event.target.matches("textarea")) return;
      event.preventDefault();
      controlOf(event.target.closest(".k-cm-thread"), "send").click();
    });
    list.addEventListener("click", event => {
      const pressed = event.target.closest("button[data-act]"), link = event.target.closest(LINK);
      if (pressed) act(pressed.dataset.act, pressed.closest(".k-cm-thread").dataset.comment);
      else if (link && getSelection().isCollapsed) openLink(link);
    });
    render();
    if (isFocused) panel.focus({preventScroll: true});
    list.querySelector(".k-cm-new")?.closest(".k-cm-thread").scrollIntoView({block: "nearest"});
  }

  /** Brings a passage of the page into view and returns its box, null for one that is gone. */
  async function showOnPage({view, ...comment}) {
    if (view) await views?.open(view);
    const [found] = findPassages([{kind: "selection", ...comment}]);
    if (found && await goTo(found)) return boxOfPassage(found);
    toast("This passage is no longer on the page");
    return null;
  }

  async function show(comment) {
    const box = await (passages ? passages.show(comment) : showOnPage(comment));
    if (!box) return;
    // In a narrow window the panel lies over the passage.
    const {left, right} = box;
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
      else if (id) await send("replies", {comment: id, role: "user", text, at});
      else await send("comments", {...passage, text, at});
    } catch (error) {
      tellFailure(error);
    } finally {
      isSaving = false;
    }
  }

  /** Sends the text of a field, a new comment or a reply. Its Undo takes it back, with the text in the field again. */
  async function send(collection, message) {
    const sentPassage = passage, isReply = collection === "replies", messagesNow = () => isReply ? replies : comments;
    const idsBefore = new Set(messagesNow().map(({id}) => id));
    await store.save(collection, "add", null, message);
    const {id, ...saved} = messagesNow().find(({id: savedId}) => !idsBefore.has(savedId)), fieldId = isReply ? message.comment : "";
    if (isReply) {
      delete textByComment[fieldId];
      render();
    } else stopWriting();
    focusThread({id: isReply ? fieldId : id});
    const takeBack = async () => {
      try {
        await store.save(collection, "take_back", id, saved);
      } catch (error) {
        // The web app refuses for good once the agent has answered, also when the answer has yet to reach this screen.
        if (!error.answer) throw error;
        toast(error.message);
        return false;
      }
      // A text the user has started since stays.
      if (textByComment[fieldId]?.trim()) return true;
      textByComment[fieldId] = message.text;
      if (!isReply) passage = sentPassage;
      render();
      if (list) controlOf(threadOf(fieldId), "write").focus();
      return true;
    };
    const sendAgain = async () => {
      await store.save(collection, "set", id, saved);
      if (textByComment[fieldId] !== message.text) return;
      delete textByComment[fieldId];
      if (!isReply) passage = null;
      render();
    };
    keepChange({label: isReply ? "Sent the reply" : "Sent the comment", run: sendAgain, takeBack});
  }

  async function remove(comment) {
    const documentsOfThread = [...replies.filter(reply => reply.comment === comment.id).map(reply => ["replies", reply]), ["comments", comment]];
    const saveThread = operation =>
      Promise.all(documentsOfThread.map(([collection, {id, ...saved}]) => store.save(collection, operation, id, saved)));
    await saveThread("delete");
    keepChange({label: "Deleted the comment", run: () => saveThread("delete"), takeBack: async () => {
      await saveThread("set");
      if (list) focusThread(comment);
      else if (document.activeElement === document.body) findButton().focus({preventScroll: true});
    }});
  }

  function stopWriting() {
    passage = null;
    delete textByComment[""];
    // The message that asked to finish this comment first is out of date.
    hideToast();
    render();
  }

  function focusThread(comment, {isFocused = true} = {}) {
    const quoteButton = comment && list && controlOf(threadOf(comment.id), "show");
    if (isFocused) quoteButton?.focus({preventScroll: true});
    quoteButton?.closest(".k-cm-thread").scrollIntoView({block: "nearest"});
  }

  // Another tab of the app shows an answer.
  addEventListener("storage", event => { if (event.key === READ_ANSWERS_KEY) drawBadge(); });

  button.addEventListener("click", () => {
    findOpener = findButton;
    if (list) closePanel({isFocusReturned: true});
    else open();
  });

  if (!passages) document.addEventListener("click", event => {
    if (event.target.closest(`a, ${WORKED}, .k-ui, .k-note`) || !getSelection().isCollapsed) return;
    const clickedComment = comments.find(({id}) => rangeByComment.has(id) && isPointIn(rangeByComment.get(id), event));
    if (!clickedComment) return;
    // The page's own tools leave this click alone.
    event.preventDefault();
    if (!list) open();
    focusThread(clickedComment);
  });

  return {
    isOpen: () => Boolean(list),
    /** Opens the panel at the thread of a comment. With `isFocused` false the user goes on typing where they are, and the focus stays
     * there when the panel closes: `findTyped()` gives that text. */
    openThread(comment, {isFocused = true, findTyped = findButton} = {}) {
      if (!list) {
        findOpener = isFocused ? findButton : findTyped;
        open({isFocused});
      }
      focusThread(comment, {isFocused});
    },
    /** Tints the commented passages again, after the page drew itself anew. */
    refresh: tint,
    /** Opens the panel on a new comment for the selected passage; a comment already being written stays. When the panel closes,
     * the focus goes back to the control that `findPressed()` gives, if the comment comes from one. */
    write(selected, findPressed = findButton) {
      findOpener = findPressed;
      if (textByComment[""]?.trim()) toast("Send or cancel this comment first");
      else {
        passage = {...(passages?.describe ?? describe)(selected), ...(views && {view: views.now()})};
        textByComment[""] = "";
      }
      if (list) render();
      else open();
      controlOf(threadOf(""), "write").focus();
    },
  };
}
