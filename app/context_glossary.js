// The glossary on the Context screen: one card for each term of GLOSSARY.md, in alphabetical order or by topic (the heading the
// term is under). The user approves, edits, adds and deletes terms and comments on them.
import {escapeHtml, hideTip, post, read, toast} from "/shared.js";
import {COMMENT_BUTTON, approveAllHTML, changeHTML, changesBetween, decisionHTML, iconButton, isToReview, isWaitingPart, statusHTML, threadHTML} from "/context_card.js";
import {BACK, ICON, plural} from "/tree.js";

const GLOSSARY = "GLOSSARY.md";
const VIEW_KEY = "kulmine.context.glossary-view";
/** The entry of `editing` that holds the form of a new term, whose name no term can have. */
const NEW_TERM = "";
const FIELDS = ["name", "aliases", "avoid", "definition"];

const $ = (selector, element = document) => element.querySelector(selector);
const textOf = term => Object.fromEntries(FIELDS.map(field => [field, term[field]]));

/** The HTML of a term's markdown: `code`, **bold**, _italic_ or *italic* and [text](address). */
const inlineHTML = text => text.split(/(`[^`]*`)/).map(part => /^`[^`]*`$/.test(part) ? `<code>${escapeHtml(part.slice(1, -1))}</code>`
  : escapeHtml(part).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/(^|[^\w*])\*([^*\s][^*]*)\*(?!\w)/g, "$1<em>$2</em>")
    .replace(/(^|[^\w])_([^_\s][^_]*)_(?!\w)/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')).join("");

// ---- The order of the terms.
const collator = new Intl.Collator(undefined, {sensitivity: "base", numeric: true});
const sortedName = name => name.replace(/[`*_"'“”‘’([]/g, "").trim();
const byTermName = (firstTerm, secondTerm) => collator.compare(sortedName(firstTerm.name), sortedName(secondTerm.name));

/** The letter a term is under, without its accent, or "#" for a name that starts with another character. */
function letterOf({name}) {
  const letter = sortedName(name).normalize("NFD").charAt(0).toUpperCase();
  return /[A-Z]/.test(letter) ? letter : "#";
}

const changedWordsHTML = (approvedText, currentText) => changesBetween(approvedText.split(/(\s+)/), currentText.split(/(\s+)/))
  .map(({tag, part}) => tag ? `<${tag}>${escapeHtml(part)}</${tag}>` : escapeHtml(part)).join("");

function changeOfTermHTML(term) {
  const labelByField = {name: "Term", aliases: "Aliases", avoid: "Avoid", definition: "Definition"};
  const changedFields = FIELDS.filter(field => (term.approved[field] || "") !== term[field]);
  return changeHTML(changedFields.map(field => `<p class="words"><b>${labelByField[field]}</b>${changedWordsHTML(term.approved[field] || "", term[field])}</p>`).join(""));
}

/** The glossary's pane. `screen` runs the changes with `make` and gives the user's choices. */
export class GlossaryPane {
  constructor(element, screen) {
    Object.assign(this, {element, screen, isOpen: false, terms: [], topics: [], pointedCard: null});
    /** The forms the user has open, by the name of their term: `{base, texts, error}`, with the term's hash as `base`. */
    this.editing = new Map();
    this.closedGroups = new Set();
    this.isByTopic = localStorage.getItem(VIEW_KEY) === "topic";
    const listen = (type, action) => element.addEventListener(type, event => { if (this.isOpen) action(event); });
    listen("click", event => this.onClick(event));
    listen("input", event => this.onInput(event));
    listen("submit", event => this.onSubmit(event));
    listen("keydown", event => this.onFormKey(event));
    listen("dblclick", ({target}) => { if (target.closest(".definition") && !getSelection().toString().trim()) this.edit(this.nameOf(target)); });
    listen("pointerover", ({target}) => { this.pointedCard = target.closest("[data-term]"); });
    addEventListener("keydown", event => { if (this.isOpen) this.onKey(event); });
  }

  get isWriting() { return this.editing.size > 0 || Boolean(document.activeElement.closest(".say")?.querySelector("textarea").value.trim()); }

  async open(path, name) {
    this.isOpen = true;
    await this.refresh();
    if (name && this.isOpen) this.reveal(name);
  }

  close() { this.isOpen = false; }

  async refresh() {
    const snapshot = await read("/api/glossary");
    if (this.isOpen) this.take(snapshot);
  }

  take({terms, sections}) {
    // The order in the file, where a deleted term goes back.
    this.terms = terms;
    this.topics = sections;
    this.draw();
  }

  /** Writes to the glossary; `onSaved` runs on the saved glossary before the pane shows it. */
  async send(action, body, onSaved = () => {}) {
    const snapshot = await post(`/api/glossary/${action}`, body);
    onSaved();
    this.take(snapshot);
    await this.screen.readFiles();
  }

  termOf(name) { return this.terms.find(term => term.name === name); }

  nameOf(element) { return element.closest("[data-term]").dataset.term; }

  cardOf(name) { return $(`[data-term="${CSS.escape(name)}"]`, this.element); }

  // ---- Drawing.
  /** The shown terms by letter or by topic, with the groups in order. */
  groups() {
    const shownTerms = this.terms.filter(term => !this.screen.isOnlyWaiting() || isWaitingPart(term) || this.editing.has(term.name)).sort(byTermName);
    const groupOf = this.hasTopics && this.isByTopic ? term => term.section : letterOf;
    const names = this.hasTopics && this.isByTopic ? this.topics : [..."ABCDEFGHIJKLMNOPQRSTUVWXYZ#"];
    return names.map(name => ({name, terms: shownTerms.filter(term => groupOf(term) === name)})).filter(({terms}) => terms.length);
  }

  get hasTopics() { return this.topics.length > 1; }

  draw() {
    hideTip();
    const {scrollTop} = this.element, focused = document.activeElement, focusedField = this.element.contains(focused) && focused.closest("form") && {
      name: focused.closest("[data-term]").dataset.term, field: focused.getAttribute("name"), at: focused.selectionStart};
    const groups = this.groups(), isAnyOpen = groups.some(({name}) => !this.closedGroups.has(name));
    const views = this.hasTopics ? `<div class="seg" role="group" aria-label="Group by"><button type="button" data-act="by-letter" aria-pressed="${!this.isByTopic}">A–Z</button>` +
      `<button type="button" data-act="by-topic" aria-pressed="${this.isByTopic}">Topic</button></div>` : "";
    const fold = groups.length > 1 ? iconButton("fold", isAnyOpen ? ICON.collapse : ICON.expand, isAnyOpen ? "Collapse every group" : "Expand every group") : "";
    const letters = groups.length > 1 ? `<nav class="letters" aria-label="Groups">${groups.map(({name, terms}) => {
      const n_of_waiting = terms.filter(isToReview).length, label = plural(terms.length, "term") + (n_of_waiting ? `, ${n_of_waiting} to review` : "");
      return `<button type="button" data-act="go" data-group="${escapeHtml(name)}" class="${n_of_waiting ? "is-waiting" : ""}" data-tip="${label}" aria-label="${escapeHtml(name || "Other")}, ${label}">${escapeHtml(name || "Other")}</button>`;
    }).join("")}</nav>` : "";
    const emptyReason = this.terms.length ? "You approved every term as it reads now." : "No term yet. A term gives one thing in the project one name.";
    this.element.innerHTML = `<header class="panehead">${BACK}<h2>Glossary</h2>${views}${fold}` +
      `<button type="button" class="btn" data-act="add" data-tip="Add a term to GLOSSARY.md" data-key="N">${ICON.plus}New term</button>${approveAllHTML(this.terms.filter(isToReview))}</header>` +
      `<div class="paper">${letters}${this.editing.has(NEW_TERM) ? `<article class="card" data-term="">${this.formHTML(NEW_TERM)}</article>` : ""}` +
      `${groups.map(group => this.groupHTML(group)).join("") || (this.editing.has(NEW_TERM) ? "" : `<p class="empty">${emptyReason}</p>`)}</div>`;
    this.element.scrollTop = scrollTop;
    if (!focusedField) return;
    const field = $(focusedField.field ? `[name="${focusedField.field}"]` : ".say textarea", this.cardOf(focusedField.name) || document.createElement("div"));
    field?.focus({preventScroll: true});
    if (focusedField.at !== null) field?.setSelectionRange?.(focusedField.at, focusedField.at);
  }

  groupHTML({name, terms}) {
    const isGroupOpen = !this.closedGroups.has(name), n_of_waiting = terms.filter(isToReview).length;
    return `<section class="letter" data-group="${escapeHtml(name)}"><button type="button" data-act="toggle" aria-expanded="${isGroupOpen}"><span class="word">${escapeHtml(name || "Other")}</span>` +
      `<span class="count">${plural(terms.length, "term")}</span>${n_of_waiting ? `<span class="waiting" data-tip="${plural(n_of_waiting, "term")} to review">${n_of_waiting}</span>` : ""}${ICON.chevron}</button>` +
      `${isGroupOpen ? `<div class="cards">${terms.map(term => this.termHTML(term)).join("")}</div>` : ""}</section>`;
  }

  termHTML(term) {
    const card = content => `<article class="card${isToReview(term) ? " review" : ""}" data-term="${escapeHtml(term.name)}">${content}</article>`;
    if (this.editing.has(term.name)) return card(this.formHTML(term.name));
    const words = (label, text) => text ? `<p class="words"><b>${label}</b>${inlineHTML(text)}</p>` : "";
    return card(`<header class="cardhead"><div>${this.hasTopics && !this.isByTopic && term.section ? `<p class="trail">${escapeHtml(term.section)}</p>` : ""}<h3>${inlineHTML(term.name)}${statusHTML(term)}</h3></div>` +
      `<div class="actions">${COMMENT_BUTTON}${iconButton("edit", ICON.text, "Edit", ' data-key="E"')}${iconButton("delete", ICON.trash, "Delete")}${decisionHTML(term)}</div></header>` +
      `${words("Aliases", term.aliases)}${words("Avoid", term.avoid)}<p class="definition">${inlineHTML(term.definition).replace(/\n/g, "<br>")}</p>` +
      (term.status === "changed" ? changeOfTermHTML(term) : "") + threadHTML(term.comments, this.screen.drafts.textFor(GLOSSARY, term.name)));
  }

  formHTML(name) {
    const {texts, error} = this.editing.get(name), field = (label, key, hint = "") =>
      `<label>${label}<input name="${key}" value="${escapeHtml(texts[key])}" autocomplete="off" spellcheck="false" placeholder="${hint}"></label>`;
    return `<form class="edit">${field("Term", "name")}${field("Aliases", "aliases", "Other names for the same thing, separated by commas")}` +
      `${field("Avoid", "avoid", "Words that must not stand for it, separated by commas")}<label>Definition<textarea name="definition">${escapeHtml(texts.definition)}</textarea></label>` +
      `<p class="error" role="alert">${escapeHtml(error)}</p><div class="buttons"><span class="hint">Saving writes GLOSSARY.md and approves the term.</span>` +
      `<button type="button" class="btn quiet" data-act="stop-editing">Cancel</button><button type="submit" class="btn primary">${name === NEW_TERM ? "Add term" : "Save"}</button></div></form>`;
  }

  /** Scrolls to a term the user searched for. The filter or a closed group may hide the term until then. */
  reveal(name) {
    const term = this.termOf(name);
    if (!term) return;
    if (this.screen.isOnlyWaiting() && !isWaitingPart(term)) this.screen.showOnlyWaiting(false);
    this.closedGroups.delete(this.isByTopic && this.hasTopics ? term.section : letterOf(term));
    this.draw();
    this.cardOf(name).classList.add("is-found");
    this.cardOf(name).scrollIntoView({block: "start"});
  }

  // ---- Approving and commenting.
  approve(terms) {
    return this.screen.make({
      label: terms.length === 1 ? `Approved ${terms[0].name}` : `Approved ${plural(terms.length, "term")}`,
      run: () => this.decide(terms, true), takeBack: () => this.decide(terms, false),
    });
  }

  sendBack(term) {
    return this.screen.make({label: `${term.name} is back to review`, run: () => this.decide([{...term, approved: null}], false), takeBack: () => this.decide([term], true)});
  }

  /** Approves the terms, or takes their approval back: a term that had an approved text gets it back, to compare with again. */
  async decide(terms, isApproved) {
    let snapshot;
    for (const {name, hash, approved} of terms) snapshot = await post("/api/glossary/approve", {name, base: hash, approved: isApproved, before: approved});
    this.take(snapshot);
    await this.screen.readFiles();
  }

  async comment(name, text) {
    if (!text.trim()) return;
    await this.send("comment", {term: name, text}, () => this.screen.drafts.forget(GLOSSARY, name));
    toast("The agent reads your comment in its next session");
  }

  resolve(id) {
    const {resolved} = this.terms.flatMap(term => term.comments).find(comment => comment.id === id);
    return this.screen.make({label: resolved ? "Reopened the comment" : "Resolved the comment",
      run: () => this.send("resolve", {id, resolved: !resolved}), takeBack: () => this.send("resolve", {id, resolved})});
  }

  // ---- Editing, adding and deleting.
  edit(name) {
    const term = this.termOf(name);
    if (!this.editing.has(name)) this.editing.set(name, {base: term?.hash, texts: term ? textOf(term) : {name: "", aliases: "", avoid: "", definition: ""}, error: ""});
    this.draw();
    const field = $(name === NEW_TERM ? "input" : "textarea", this.cardOf(name));
    field.focus();
    field.setSelectionRange(field.value.length, field.value.length);
    field.scrollIntoView({block: "nearest"});
  }

  async stopEditing(name) {
    this.editing.delete(name);
    // The file may have changed while the form was open.
    await this.refresh();
  }

  save(formName) {
    const {base, texts} = this.editing.get(formName), termBefore = this.termOf(formName), name = texts.name.trim();
    const change = {base};
    const save = (body, onSaved) => this.send("save", body, onSaved).then(() => { change.base = this.termOf(body.name).hash; });
    return this.screen.make({
      label: `${termBefore ? "Saved" : "Added"} ${name}`,
      run: async () => {
        const target = termBefore ? {old_name: formName, base: change.base} : {};
        try {
          await save({...texts, name, ...target}, () => this.editing.delete(formName));
        } catch (error) {
          if (!this.editing.has(formName)) throw error;
          await this.explain(formName, error);
          return false;
        }
        this.cardOf(name)?.scrollIntoView({block: "nearest"});
      },
      takeBack: async () => {
        if (!termBefore) return this.send("delete", {name, base: change.base});
        await save({...textOf(termBefore), old_name: name, base: change.base});
        if (isToReview(termBefore)) await this.decide([{...termBefore, hash: change.base}], false);
      },
    });
  }

  /** Shows on the form the reason a term was not saved. When the term changed in the file meanwhile, a second save replaces it;
   * when it left the file, the form becomes the one of a new term. */
  async explain(formName, error) {
    const form = this.editing.get(formName), snapshot = await read("/api/glossary"), termNow = snapshot.terms.find(term => term.name === formName);
    form.error = error.message;
    if (termNow && termNow.hash !== form.base) {
      form.base = termNow.hash;
      form.error = `This term changed in GLOSSARY.md while you edited it. It now reads: “${termNow.definition}”. Save again to replace it with your text, or cancel to keep it.`;
    } else if (formName !== NEW_TERM && !termNow) {
      this.editing.delete(formName);
      this.editing.set(NEW_TERM, {...form, base: undefined, error: "This term left GLOSSARY.md while you edited it. Your text is here as a new term."});
    }
    this.take(snapshot);
  }

  delete(name) {
    const term = this.termOf(name), after = this.terms[this.terms.indexOf(term) - 1]?.name;
    const change = {base: term.hash};
    return this.screen.make({
      label: `Deleted ${name}`,
      run: () => this.send("delete", {name, base: change.base}),
      takeBack: async () => {
        await this.send("restore", {...term, after});
        change.base = this.termOf(name).hash;
      },
    });
  }

  // ---- Clicks and keys.
  onInput({target}) {
    const name = this.nameOf(target);
    if (target.closest(".edit")) this.editing.get(name).texts[target.name] = target.value;
    else this.screen.drafts.keep(GLOSSARY, name, target.value);
  }

  onSubmit(event) {
    event.preventDefault();
    const name = this.nameOf(event.target);
    if (event.target.matches(".edit")) this.save(name);
    else this.comment(name, $("textarea", event.target).value).catch(error => toast(error.message));
  }

  onFormKey(event) {
    if (event.key !== "Escape" || !event.target.closest(".edit")) return;
    event.preventDefault();
    this.stopEditing(this.nameOf(event.target));
  }

  onKey(event) {
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey || event.target.closest?.("input, textarea")) return;
    const key = event.key.toLowerCase(), card = document.activeElement.closest("[data-term]") || this.pointedCard;
    if (key === "n") this.edit(NEW_TERM);
    else if (key === "e" && card?.isConnected) this.edit(this.nameOf(card));
    else return;
    event.preventDefault();
  }

  showBy(isByTopic) {
    this.isByTopic = isByTopic;
    localStorage.setItem(VIEW_KEY, isByTopic ? "topic" : "letter");
    this.closedGroups.clear();
    this.draw();
  }

  toggleGroup(name) {
    if (!this.closedGroups.delete(name)) this.closedGroups.add(name);
    this.draw();
  }

  toggleEveryGroup() {
    const names = this.groups().map(({name}) => name), isAnyOpen = names.some(name => !this.closedGroups.has(name));
    this.closedGroups = new Set(isAnyOpen ? names : []);
    this.draw();
  }

  goTo(groupName) {
    this.closedGroups.delete(groupName);
    this.draw();
    $(`.letter[data-group="${CSS.escape(groupName)}"]`, this.element).scrollIntoView({block: "start"});
  }

  onClick(event) {
    const control = event.target.closest("button[data-act]");
    if (!control) return;
    const {act, comment} = control.dataset, name = control.closest("[data-term]")?.dataset.term, group = control.closest("[data-group]")?.dataset.group;
    if (act === "approve-all") this.approve(this.terms.filter(isToReview));
    else if (act === "approve") this.approve([this.termOf(name)]);
    else if (act === "unapprove") this.sendBack(this.termOf(name));
    else if (act === "resolve") this.resolve(comment);
    else if (act === "edit") this.edit(name);
    else if (act === "add") this.edit(NEW_TERM);
    else if (act === "delete") this.delete(name);
    else if (act === "stop-editing") this.stopEditing(name);
    else if (act === "by-letter" || act === "by-topic") this.showBy(act === "by-topic");
    else if (act === "toggle") this.toggleGroup(group);
    else if (act === "fold") this.toggleEveryGroup();
    else if (act === "go") this.goTo(group);
    else if (act === "say") this.openCommentForm(name);
    else if (act === "cancel") this.closeCommentForm(name);
  }

  openCommentForm(name) {
    if (this.screen.drafts.textFor(GLOSSARY, name) === undefined) this.screen.drafts.keep(GLOSSARY, name, "");
    this.draw();
    $(".say textarea", this.cardOf(name)).focus();
  }

  closeCommentForm(name) {
    this.screen.drafts.forget(GLOSSARY, name);
    this.draw();
  }
}
