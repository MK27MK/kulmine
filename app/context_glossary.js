// The glossary on the Context screen: the terms of GLOSSARY.md as a list of definitions, in alphabetical order or by topic (the
// heading the term is under). The user approves, edits, adds and deletes terms, sees the changes since their approval and comments.
import {escapeHtml, toolHTML} from "/actions.js";
import {$, ReviewPane} from "/context_pane.js";
import {GLOSSARY, changedHTML, commentToolHTML, idOfPart, ringHTML} from "/context_part.js";
import {isToReview} from "/context_tree.js";
import {mergeLines} from "/note_changes.js";
import {create} from "/note_lines.js";
import {post, read} from "/shared.js";
import {plural} from "/tree.js";

const VIEW_KEY = "kulmine.context.glossary-view";
/** The entry of `formByName` that holds the form of a new term, whose name no term can have. */
const NEW_TERM = "";
const FIELDS = ["name", "aliases", "avoid", "definition"];
/** The fewest terms that make the letters worth their room. */
const FEWEST_BY_LETTER = 30;

/** The approval each term had before its latest one, by the name of the term. When the ring takes an approval back, the term shows its
 * changes since the earlier one again. */
const earlierApprovalByName = new Map();

const textsOf = term => Object.fromEntries(FIELDS.map(field => [field, term[field] || ""]));

// ---- The order of the terms.
const collator = new Intl.Collator(undefined, {sensitivity: "base", numeric: true});
const sortedName = name => name.replace(/[`*_"'“”‘’([]/g, "").trim();
const byTermName = (firstTerm, secondTerm) => collator.compare(sortedName(firstTerm.name), sortedName(secondTerm.name));

/** The letter a term is under, without its accent, or "#" for a name that starts with another character. */
function letterOf({name}) {
  const letter = sortedName(name).normalize("NFD").charAt(0).toUpperCase();
  return /[A-Z]/.test(letter) ? letter : "#";
}

/** The pane of the glossary, whose parts are its terms, each with its name as `key`. */
export class GlossaryPane extends ReviewPane {
  constructor(element, screen) {
    super(element, screen);
    Object.assign(this, {topics: [], isByTopic: localStorage.getItem(VIEW_KEY) === "topic"});
    /** The forms the user has open, by the name of their term: `{base, texts, error}`, with the term's hash as `base`. */
    this.formByName = new Map();
    const listen = (type, action) => element.addEventListener(type, event => { if (this.path) action(event); });
    listen("input", ({target}) => { this.formByName.get(this.nameOf(target)).texts[target.name] = target.value; });
    listen("submit", event => { event.preventDefault(); this.save(this.nameOf(event.target)); });
    listen("dblclick", ({target}) => { if (target.closest(".definition") && !getSelection().toString().trim()) this.edit(this.nameOf(target)); });  }

  get isWriting() { return this.formByName.size > 0; }

  async refresh() {
    const snapshot = await read("/api/glossary");
    await this.loadDrawing(snapshot.terms.map(({definition}) => definition));
    if (this.path) this.take(snapshot);
  }

  take({terms, sections}, focusMove = null) {
    // The order in the file, where a deleted term goes back.
    this.parts = terms.map(term => ({...term, key: term.name}));
    this.topics = sections;
    this.draw(focusMove);
  }

  /** Writes to the glossary and returns the server's response; `onSaved` runs on the saved glossary before the pane shows it,
   * and `focusMove` is the move of the focus for `draw`. */
  async send(action, body, onSaved = () => {}, focusMove = null) {
    const snapshot = await post(`/api/glossary/${action}`, body);
    onSaved();
    this.take(snapshot, focusMove);
    await this.screen.readFiles();
    return snapshot;
  }

  nameOf(element) { return element.closest(".part").dataset.section; }

  // ---- Drawing.
  get hasTopics() { return this.topics.length > 1; }

  /** The shown terms in groups, by topic or by letter, in order. A short glossary by letter is one group without a name. */
  groups() {
    const shownTerms = this.parts.filter(term => !this.isFolded(term) || this.formByName.has(term.name)).sort(byTermName), isInTopics = this.hasTopics && this.isByTopic;
    if (!isInTopics && this.parts.length < FEWEST_BY_LETTER) return [{name: "", terms: shownTerms}];
    const groupOf = isInTopics ? term => term.section : letterOf, names = isInTopics ? this.topics : [..."ABCDEFGHIJKLMNOPQRSTUVWXYZ#"];
    return names.map(name => ({name: name || "Other", terms: shownTerms.filter(term => groupOf(term) === name)})).filter(({terms}) => terms.length);
  }

  shownParts() { return this.groups().flatMap(({terms}) => terms); }

  drawContent() {
    const termsToReview = this.parts.filter(isToReview), groups = this.groups().filter(({terms}) => terms.length), isEmpty = !groups.length && !this.formByName.has(NEW_TERM);
    const views = this.hasTopics ? `<div class="seg" role="group" aria-label="Group by"><button type="button" data-act="by-letter" aria-pressed="${!this.isByTopic}">A–Z</button>` +
      `<button type="button" data-act="by-topic" aria-pressed="${this.isByTopic}">Topic</button></div>` : "";
    this.element.innerHTML = this.headHTML({views, tools: `${termsToReview.length ? toolHTML("nextToReview") : ""}${toolHTML("add", {name: "New term", key: "N"})}`,
      mainAction: this.mainActionHTML()}) + `<div class="paper"><div class="reading">${isEmpty ? '<div class="empty"><p>No terms yet. Add the names your project uses.</p><button type="button" class="btn" data-act="add">Add term</button></div>' : ""}</div>` +
      `${groups.length > 1 ? this.outlineHTML(groups.map(({name, terms}) => ({key: name, name, level: 1, isWaiting: terms.some(isToReview)}))) : ""}</div>`;
    const readingColumn = $(".reading", this.element);
    if (this.formByName.has(NEW_TERM)) readingColumn.append(this.formElement(NEW_TERM));
    for (const {name, terms} of groups) readingColumn.append(this.groupElement(name, terms));
    readingColumn.insertAdjacentHTML("beforeend", this.endHTML("All terms approved."));
  }

  groupElement(name, terms) {
    const {box, content} = this.noteDocument.createNoteBox();
    box.classList.add("terms");
    if (name) box.prepend(Object.assign(create("h3", "group-name"), {textContent: name}));
    box.dataset.group = name;
    content.append(...terms.map(term => this.formByName.has(term.name) ? this.formElement(term.name) : this.termElement(term)));
    return box;
  }

  partElement(name) {
    const element = create("section", "part term");
    element.id = idOfPart(GLOSSARY, name);
    Object.assign(element.dataset, {kSection: "", section: name});
    return element;
  }

  termElement(term) {
    const {name, status, approved} = term, element = this.partElement(name), isShowingChanges = !this.keysWithoutChanges.has(name);
    element.classList.toggle("is-waiting", isToReview(term));
    element.classList.toggle("is-without-changes", !isShowingChanges);
    element.innerHTML = `<div class="part-head">${ringHTML(this.tree.nodeAt(term.key), name)}<span class="part-tools">${status === "changed" ? changedHTML(isShowingChanges) : ""}${commentToolHTML(term, name)}` +
      `${toolHTML("edit", {key: "E", label: `Edit ${name}`})}</span></div><div class="part-text definition"></div>`;
    const lines = this.linesOf(term), shownLines = status === "changed" ? mergeLines(this.linesOf(textsOf(approved)), lines) : lines;
    const heading = lines.find(line => line.matches(".term-name"));
    heading.dataset.heading = "";
    $(".ring", element).after(heading);
    $(".part-text", element).append(...shownLines.filter(line => line !== heading));
    return element;
  }

  /** The drawn lines of a term: its name, its definition, its other names and the names to avoid. */
  linesOf({name, definition, aliases, avoid}) {
    const {noteLines} = this.noteDocument, [nameLine] = noteLines(name);
    nameLine.classList.add("term-name");
    Object.assign(nameLine, {role: "heading", ariaLevel: "3"});
    const wordsLine = (label, text) => {
      if (!text) return [];
      const line = Object.assign(create("p", "words"), {textContent: `${label} `});
      line.append(...noteLines(text)[0].childNodes);
      return [line];
    };
    return [nameLine, ...noteLines(definition), ...wordsLine("Also", aliases), ...wordsLine("Avoid", avoid)];
  }

  formElement(name) {
    const {texts, error} = this.formByName.get(name), element = this.partElement(name);
    const field = (label, key, hint = "") => `<label>${label}<input name="${key}" value="${escapeHtml(texts[key])}" autocomplete="off" spellcheck="false" placeholder="${hint}"></label>`;
    element.innerHTML = `<form class="edit" aria-label="${name === NEW_TERM ? "New term" : `Edit ${escapeHtml(name)}`}">${field("Term", "name")}` +
      `<label>Definition<textarea name="definition">${escapeHtml(texts.definition)}</textarea></label>${field("Aliases", "aliases", "Other names for it, separated by commas")}` +
      `${field("Avoid", "avoid", "Names to avoid for it, separated by commas")}<p class="error" role="alert">${escapeHtml(error)}</p><div class="buttons">${name === NEW_TERM ? "" : toolHTML("delete", {label: `Delete ${name}`})}<span class="hint">Saving also approves the term.</span>` +
      `<button type="button" class="btn quiet" data-act="stop-editing">Cancel</button><button type="submit" class="btn primary">${name === NEW_TERM ? "Add term" : "Save"}</button></div></form>`;
    return element;
  }

  /** Scrolls to a term or to a group. A link names a term in any case, or by an alias. */
  reveal(key, focusSelector) {
    const group = $(`[data-group="${CSS.escape(key)}"]`, this.element);
    if (group && !this.partOf(key)) return group.scrollIntoView({block: "start"});
    const isNamed = ({name, aliases}) => [name, ...(aliases || "").split(",")].some(word => collator.compare(word.trim(), key) === 0);
    const linkedTerm = this.partOf(key) || this.parts.find(isNamed);
    if (linkedTerm) super.reveal(linkedTerm.key, focusSelector);
  }

  // ---- Approving.
  approve(nodes) {
    const terms = nodes.map(({part}) => part);
    return this.screen.make({
      label: `Approved ${terms.length === 1 ? terms[0].name : plural(terms.length, "term")}`, key: terms[0].name,
      run: async () => {
        await this.decide(terms, true);
        for (const {name, approved} of terms) earlierApprovalByName.set(name, approved);
      },
      takeBack: () => this.decide(terms, false),
    });
  }

  sendBack({part: term}) {
    const termWithEarlierApproval = {...term, approved: earlierApprovalByName.get(term.name) ?? null};
    return this.screen.make({label: `Moved ${term.name} back to review`, key: term.name,
      run: () => this.decide([termWithEarlierApproval], false), takeBack: () => this.decide([term], true)});
  }

  /** Approves the terms, or takes their approval back: a term that had an approved text gets it back, to compare with again. */
  decide(terms, isApproved) {
    return this.send("approve", {approved: isApproved, terms: terms.map(({name, hash, approved}) => ({name, base: hash, before: approved}))});
  }

  // ---- Editing, adding and deleting.
  edit(name) {
    const term = this.partOf(name);
    if (!this.formByName.has(name)) this.formByName.set(name, {base: term?.hash, texts: textsOf(term || {}), error: ""});
    this.draw();
    const field = $(name === NEW_TERM ? "input" : "textarea", this.elementOf(name));
    field.focus();
    field.setSelectionRange(field.value.length, field.value.length);
    field.scrollIntoView({block: "nearest"});
  }

  async stopEditing(name) {
    this.formByName.delete(name);
    // The file may have changed while the form was open.
    await this.refresh();
    this.focusOn(name === NEW_TERM ? $("[data-act=add]", this.element) : $("[data-act=edit]", this.elementOf(name)));
  }

  save(formName) {
    const {base, texts} = this.formByName.get(formName), termBefore = this.partOf(formName), name = texts.name.trim();
    const change = {base};
    const save = async (body, onSaved) => {
      // A term with a new name moves in the list, and the focus goes from its form to its new place.
      const partSelector = termName => `[data-section="${CSS.escape(termName)}"]`;
      const snapshot = await this.send("save", body, onSaved, {from: `${partSelector(formName)} *`, to: [partSelector(body.name)]});
      change.base = this.partOf(body.name).hash;
      return snapshot;
    };
    return this.screen.make({
      label: `${termBefore ? "Saved" : "Added"} ${name}`, key: formName,
      placeOf: () => $(".definition", this.elementOf(name) || create("div", ""))?.getBoundingClientRect() ?? null,
      run: async () => {
        const savedTerm = termBefore ? {old_name: formName, base: change.base} : {};
        let snapshot;
        try {
          snapshot = await save({...texts, name, ...savedTerm}, () => { this.formByName.delete(formName); this.openKeys.add(name); });
        } catch (error) {
          if (!this.formByName.has(formName)) throw error;
          await this.explain(formName, error);
          return false;
        }
        this.elementOf(name)?.scrollIntoView({block: "nearest"});
        return snapshot;
      },
      takeBack: async () => {
        if (!termBefore) return this.send("delete", {name, base: change.base});
        await save({...textsOf(termBefore), old_name: name, base: change.base});
        if (isToReview(termBefore)) await this.decide([{...termBefore, hash: change.base}], false);
      },
    });
  }

  /** Shows on the form the reason a term was not saved. When the term changed in the file meanwhile, a second save replaces it;
   * when it left the file, the form becomes the one of a new term. */
  async explain(formName, error) {
    const form = this.formByName.get(formName), snapshot = await read("/api/glossary"), termNow = snapshot.terms.find(term => term.name === formName);
    form.error = error.message;
    if (termNow && termNow.hash !== form.base) {
      form.base = termNow.hash;
      form.error = `This term changed in GLOSSARY.md while you edited it: “${termNow.definition}”. Save again to replace it, or cancel to keep it.`;
    } else if (formName !== NEW_TERM && !termNow) {
      this.formByName.delete(formName);
      this.formByName.set(NEW_TERM, {...form, base: undefined, error: "This term was deleted from GLOSSARY.md while you edited it. Save to add it again."});
    }
    this.take(snapshot);
    // The user goes on in the field to correct.
    const isDefinitionMissing = form.texts.name.trim() && !form.texts.definition.trim();
    $(`[name="${isDefinitionMissing ? "definition" : "name"}"]`, this.elementOf(this.formByName.has(formName) ? formName : NEW_TERM)).focus();
  }

  delete(name) {
    const {key, status, ...term} = this.partOf(name), after = this.parts[this.parts.findIndex(part => part.key === key) - 1]?.name;
    const change = {base: term.hash};
    return this.screen.make({
      label: `Deleted ${name}`,
      run: () => this.send("delete", {name, base: change.base}, () => this.formByName.delete(name)),
      takeBack: async () => {
        await this.send("restore", {...term, status, after});
        change.base = this.partOf(name).hash;
      },
    });
  }

  // ---- Clicks and keys.
  showBy(isByTopic) {
    this.isByTopic = isByTopic;
    localStorage.setItem(VIEW_KEY, isByTopic ? "topic" : "letter");
    this.draw();
  }

  onClick(event) {
    if (super.onClick(event)) return true;
    const control = event.target.closest("button[data-act]");
    if (!control) return false;
    const {act} = control.dataset;
    if (act === "edit") this.edit(this.nameOf(control));
    else if (act === "add") this.edit(NEW_TERM);
    else if (act === "delete") this.delete(this.nameOf(control));
    else if (act === "stop-editing") this.stopEditing(this.nameOf(control));
    else if (act === "by-letter" || act === "by-topic") this.showBy(act === "by-topic");
    return true;
  }

  onKey(event) {
    const pressedKey = event.key.toLowerCase(), {target} = event;
    if (pressedKey === "escape" && target.closest?.(".edit")) {
      event.preventDefault();
      this.stopEditing(this.nameOf(target));
      return true;
    }
    if (super.onKey(event)) return true;
    if (event.metaKey || event.ctrlKey || event.altKey || target.closest?.("input, textarea, .k-ui")) return false;
    const element = this.currentElement();
    if (pressedKey === "n") this.edit(NEW_TERM);
    else if (pressedKey === "e" && element) this.edit(this.nameOf(element));
    else return false;
    event.preventDefault();
    return true;
  }
}
