// The tree of the files under review, on the Context and the Architecture screens: the folders first, each open or closed, and
// the marks of the work left on each row.
import {CHEVRON, escapeHtml} from "/actions.js";
import {commentsMarkHTML, countWaiting, isWaitingFile, marksHTML} from "/context_part.js";
import {fileRowHTML} from "/context_search.js";
import {byName, folderOf} from "/tree.js";

const folderNode = () => ({folders: new Map(), files: []});

/** The HTML of the tree of `files`. `isOpenByFolder` holds the folders the user opened or closed, by path, and `iconOf(file)`
 * gives the icon of a file, undefined for the one of a note. */
export function fileTreeHTML(files, {openPath, isOpenByFolder, iconOf = () => undefined}) {
  const root = folderNode();
  for (const file of files) {
    let folder = root;
    for (const name of folderOf(file.path).split("/").filter(Boolean)) {
      if (!folder.folders.has(name)) folder.folders.set(name, folderNode());
      folder = folder.folders.get(name);
    }
    folder.files.push(file);
  }
  const filesIn = folder => [...folder.files, ...[...folder.folders.values()].flatMap(filesIn)];

  const folderHTML = ([name, folder], prefix) => {
    let label = name, path = prefix + name;
    // A folder that holds one folder alone shares its row.
    while (!folder.files.length && folder.folders.size === 1) {
      const [[nextName, nextFolder]] = folder.folders;
      label += `/${nextName}`;
      path += `/${nextName}`;
      folder = nextFolder;
    }
    const filesInside = filesIn(folder), [n_of_waiting, n_of_comments] = [countWaiting, file => file.comments].map(countIn => filesInside.reduce((total, file) => total + countIn(file), 0));
    // Until the user opens or closes it, a folder is open when it holds something to review, a comment or the open file.
    const isOpen = isOpenByFolder[path] ?? filesInside.some(file => isWaitingFile(file) || file.path === openPath);
    return `<li><div class="line"><button type="button" class="folder" data-toggle="${escapeHtml(path)}" aria-expanded="${isOpen}">${CHEVRON}` +
      `<span class="name">${escapeHtml(label)}</span>${isOpen ? "" : commentsMarkHTML(n_of_comments)}${n_of_waiting ? `<span class="count">${n_of_waiting}</span>` : ""}</button></div>` +
      `${isOpen ? nodeHTML(folder, `${path}/`) : ""}</li>`;
  };
  const nodeHTML = (folder, prefix) => `<ul class="tree">${[...folder.folders].sort(([firstName], [secondName]) => byName(firstName, secondName)).map(child => folderHTML(child, prefix)).join("")}` +
    `${folder.files.sort((firstFile, secondFile) => byName(firstFile.path, secondFile.path)).map(file => fileRowHTML(file.path, {icon: iconOf(file), marks: marksHTML(file), isOpen: file.path === openPath})).join("")}</ul>`;
  return nodeHTML(root, "");
}

/** Writes the rows of `list` again, at the same scroll and with the focus on the same row. */
export function redrawList(list, listHTML) {
  const {scrollTop} = list, focused = list.contains(document.activeElement) ? JSON.stringify({...document.activeElement.dataset}) : "";
  list.innerHTML = listHTML;
  list.scrollTop = scrollTop;
  if (focused) [...list.querySelectorAll("button")].find(({dataset}) => JSON.stringify({...dataset}) === focused)?.focus({preventScroll: true});
}
