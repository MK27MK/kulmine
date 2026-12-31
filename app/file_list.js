// The list of the files under review, at the left of the Context and the Architecture screens, with the controls above it, the same as
// the tree of the knowledge base (KB) screen: the Files tab with the tree and the search of the files, the Search tab with the
// search of their text, the tool that closes or opens every folder, and the filter "To review". The screen's HTML has the controls.
import {GLOSSARY} from "/context_part.js";
import {Search} from "/context_search.js";
import {fileTreeHTML} from "/file_tree.js";
import {isInTextField} from "/shared.js";
import {TextSearch} from "/text_search.js";
import {OpenFolders, drawFoldTool, folderOf, keepFocus, matchesText, moveInTree, nameOf} from "/tree.js";

/** The one view of the tree, for `OpenFolders`. */
const VIEW = "files";
const $ = selector => document.querySelector(selector);

/** The folders this browser kept. Before the tree had Collapse all, it kept them in `isOpenByFolder`, by path. */
export function savedFolders({isOpenByFolder = {}, isOpenByPath, isAllOpenByView}) {
  return new OpenFolders({isAllOpenByView, isOpenByPath: isOpenByPath ?? Object.fromEntries(Object.entries(isOpenByFolder).map(([path, isOpen]) => [`${VIEW}:${path}`, isOpen]))});
}

export class FileList {
  /** `side` is the side of the review, "harness" or "context", and `choicesKey` the place of the user's choices in localStorage.
   * `openPath()` gives the path of the open file and `open(path, options)` opens one. `filesHTML()` gives the rows of the Files tab,
   * with the tree of `treeHTML`, and `matchesHTML()` those of its search. `onFilter()` runs after a change of the filter, and
   * `showList()` brings the list back in a narrow window that shows a file. */
  constructor({side, choicesKey, isOnlyWaiting, openPath, open, filesHTML, matchesHTML, onFilter, showList}) {
    const saved = (() => { try { return JSON.parse(localStorage.getItem(choicesKey)) || {}; } catch { return {}; } })();
    Object.assign(this, {choicesKey, openPath, open, filesHTML, matchesHTML, onFilter, showList, list: $("#list"), foldTool: $("#fold-all"),
      isOnlyWaiting: saved.isOnlyWaiting ?? isOnlyWaiting, folders: savedFolders(saved), hasFilter: true,
      // Each tab keeps its scroll.
      tab: "files", scrollByTab: {files: 0, text: 0}, fieldByTab: {files: $("#search"), text: $("#text-search")}});
    this.list.tabIndex = -1;
    this.search = new Search({side, draw: () => this.draw()});
    this.textSearch = new TextSearch({
      address: `/api/review/search-text?side=${side}`, fileWord: "file", draw: () => { if (this.tab === "text") this.draw(); },
      hint: "Type words to find them in the text of the files. Put “quotes” around an exact phrase.",
      describe: ({path}) => path === GLOSSARY ? {name: "Glossary", folder: ""} : {name: nameOf(path), folder: folderOf(path)},
    });
    this.fieldByTab.files.addEventListener("input", ({target}) => this.search.searchFor(target.value));
    this.fieldByTab.text.addEventListener("input", ({target}) => this.textSearch.searchFor(target.value));
    $("#files-tab").addEventListener("click", () => this.showTab("files"));
    $("#text-tab").addEventListener("click", () => this.showTab("text", {isFieldFocused: true}));
    this.foldTool.addEventListener("click", () => this.foldAll());
    $("#only-waiting").addEventListener("click", () => this.showOnlyWaiting(true));
    $("#all-files").addEventListener("click", () => this.showOnlyWaiting(false));
    addEventListener("keydown", event => this.onKey(event));
  }

  get field() { return this.fieldByTab[this.tab]; }

  keepChoices() {
    const {isOnlyWaiting, folders: {isOpenByPath, isAllOpenByView}} = this;
    localStorage.setItem(this.choicesKey, JSON.stringify({isOnlyWaiting, isOpenByPath, isAllOpenByView}));
  }

  // ---- Drawing.
  /** The tree of `files`, with the icon `iconOf(file)` gives. */
  treeHTML(files, iconOf) {
    return fileTreeHTML(files, {openPath: this.openPath(), iconOf, isFolderOpen: (path, reasons) => this.folders.isOpen(VIEW, path, reasons)});
  }

  draw() {
    const {list, tab, search, textSearch} = this, {scrollTop} = list, isSearchingFiles = tab === "files" && search.isActive;
    keepFocus(list, () => { list.innerHTML = tab === "text" ? textSearch.listHTML : isSearchingFiles ? this.matchesHTML() : this.filesHTML(); });
    list.scrollTop = scrollTop;
    drawFoldTool(this.foldTool, list, {isDisabled: isSearchingFiles});
    for (const [name, field] of Object.entries(this.fieldByTab)) {
      $(`#${name}-tab`).setAttribute("aria-pressed", tab === name);
      field.closest(".searchbox").hidden = tab !== name;
    }
    $("#show").hidden = tab === "text" || !this.hasFilter;
    $("#only-waiting").setAttribute("aria-pressed", this.isOnlyWaiting);
    $("#all-files").setAttribute("aria-pressed", !this.isOnlyWaiting);
    $("#n-of-matches").textContent = tab === "text" ? textSearch.summary : isSearchingFiles && !search.isSearching ? matchesText(list.querySelectorAll(".file").length) : "";
  }

  // ---- The user's choices.
  async showTab(tab, {isFieldFocused = false} = {}) {
    const {classList} = document.body;
    if (classList.contains("narrow") && classList.contains("has-open")) await this.showList();
    if (this.tab !== tab) {
      this.scrollByTab[this.tab] = this.list.scrollTop;
      this.tab = tab;
      this.draw();
      this.list.scrollTop = this.scrollByTab[tab];
      // The files may have changed since the matches came.
      if (tab === "text") this.textSearch.ask();
    }
    if (!isFieldFocused) return;
    this.field.focus();
    this.field.select();
  }

  /** Asks for the matches in the text again, after a change of the files. */
  refreshMatches() { if (this.tab === "text") this.textSearch.ask(); }

  showOnlyWaiting(isOnlyWaiting) {
    if (this.isOnlyWaiting === isOnlyWaiting) return;
    this.isOnlyWaiting = isOnlyWaiting;
    this.keepChoices();
    this.draw();
    this.onFilter();
  }

  foldAll() {
    const isOpening = this.foldTool.dataset.tool === "expandAll";
    if (this.tab === "text") return this.textSearch.setAllOpen(isOpening);
    this.folders.setAll(VIEW, isOpening, this.openPath());
    this.keepChoices();
    this.draw();
  }

  /** Opens or closes the folder, or the passages of a file, of a row. */
  toggle(row) {
    const {toggle: folder, passages: path} = row.dataset;
    if (path) return this.textSearch.toggle(path);
    this.folders.set(VIEW, folder, row.getAttribute("aria-expanded") !== "true");
    this.keepChoices();
    this.draw();
  }

  /** Does the work of a pressed row of the list. Returns false for a row of the screen's own. */
  pick(row) {
    const {toggle: folder, passages, passage, entry, file, part} = row.dataset;
    if (folder !== undefined || passages) this.toggle(row);
    else if (passage) {
      this.textSearch.shownPassage = passage;
      this.open(entry, {key: part});
      this.draw();
    } else if (file) this.open(file, {key: part});
    else return false;
    return true;
  }

  onKey(event) {
    if (event.isComposing || event.defaultPrevented) return;
    const {field, list} = this, isCommand = event.metaKey || event.ctrlKey, pressedKey = event.key.toLowerCase(), isInText = isInTextField(event);
    if (isCommand && pressedKey === "k" && !event.shiftKey || pressedKey === "/" && !isCommand && !isInText) {
      event.preventDefault();
      this.showTab("files", {isFieldFocused: true});
    } else if (isCommand && event.shiftKey && pressedKey === "f") {
      event.preventDefault();
      this.showTab("text", {isFieldFocused: true});
    } else if (event.target === field && event.key === "Enter") {
      // The match may take the focus, and the key would press it again.
      event.preventDefault();
      list.querySelector(".file")?.click();
    } else if (event.target === field && event.key === "Escape") {
      field.value = "";
      (this.tab === "text" ? this.textSearch : this.search).searchFor("");
    } else if (!isCommand && event.key.startsWith("Arrow") && (!isInText || event.target === field)) {
      if (moveInTree(event, {list, searchField: field, toggle: row => this.toggle(row)})) event.preventDefault();
    }
  }
}
