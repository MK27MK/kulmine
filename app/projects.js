// The sidebar with the user's projects, on the left of every screen, and the button at the top left of the window that shows and hides it. Each
// project has its own server, so opening a project goes to another address. The server writes the projects in the screen's
// `<head>` as `window.kulmineProjects`, so the first frame already has the sidebar. In kulmine's desktop app the user
// chooses a folder in the system's own dialog; in a browser the user types its path.
{
  const NARROW = matchMedia("(max-width: 719px)");
  // A cookie, unlike localStorage, is shared by the servers of all the projects: they differ only in the port.
  const HIDDEN_COOKIE = "kulmine-projects=hidden";
  const YEAR_SECONDS = 365 * 24 * 60 * 60;
  // The system shortcuts ⌘1 to ⌘9 open the first nine projects.
  const SHORTCUT_COUNT = 9;
  const desktopApp = window.webkit?.messageHandlers?.kulmine;
  const pageRoot = document.documentElement;
  let sidebarState = window.kulmineProjects;

  const sidebarStyle = document.createElement("style");
  sidebarStyle.textContent = `
:root { --projects-button-room: 40px; }
@media (pointer: coarse) { :root { --projects-button-room: 44px; } }
:root[data-projects="beside"] { --projects-width: 208px; --projects-button-room: 0px; padding-left: var(--projects-width); }
/* The button keeps its place whether it stands in the header of the sidebar or before the title of the screen. */
.projects-button.k-tool { position: fixed; z-index: 41; left: 8px; top: 8px; }
/* In a narrow window an open file has the way back to the list there, and the list has the button. */
:root:not([data-projects]) .workspace.narrow.has-open:not(.is-connecting) > .projects-button { display: none; }
/* A screen that scrolls as a whole takes the button along, off its text. */
:root:not([data-projects]) body:not(.workspace) > .projects-button { position: absolute; }
@media (max-width: 1311px) { :root:not([data-projects="beside"]) body:not(.workspace) > main { padding-top: 56px; } }
.projects { position: fixed; z-index: 39; left: 0; top: 0; bottom: 0; width: 208px; display: flex; flex-direction: column; background: var(--bg); border-right: 1px solid var(--line);
  color: var(--fg); font: 14px/20px var(--sans); }
:root:not([data-projects]) .projects { display: none; }
/* On a narrow window the dock covers the foot of the sidebar. */
:root[data-projects="over"] .projects { box-shadow: 0 0 32px rgb(0 0 0 / .24); padding-bottom: var(--dock-room); }
.projects header { flex: none; display: flex; align-items: center; justify-content: space-between; padding: 8px; }
.projects h2 { flex: 1; margin: 0; padding-left: 48px; font: 500 12px/16px var(--sans); color: var(--muted); }
.projects ul { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; list-style: none; margin: 0; padding: 0 8px 8px; }
.projects li { position: relative; }
.projects .project { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 40px; padding: 4px 8px; border: 1px solid transparent; border-radius: 8px; background: none; color: var(--muted); font: inherit; text-align: left; cursor: pointer; }
.projects .initial { flex: none; display: grid; place-items: center; width: 20px; height: 20px; border-radius: 4px; background: color-mix(in srgb, var(--fg) 12%, transparent); font: 600 12px/16px var(--sans); }
.projects .words { flex: 1; min-width: 0; } .projects .name { color: inherit; font: inherit; } .projects .words > * { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.projects small { font-size: 12px; line-height: 16px; color: var(--muted); }
.projects .project[aria-current="true"] { background: var(--surface); border-color: var(--line); color: var(--fg); }
.projects .project[aria-current="true"] .initial { background: var(--fg); color: var(--bg); }
.projects .project[aria-busy="true"] { opacity: .6; }
.projects .remove { position: absolute; right: 0; top: 50%; translate: 0 -50%; }
.projects form { flex: none; display: grid; gap: 8px; padding: 0 8px 16px; } .projects form[hidden] { display: none; }
.projects label { display: grid; gap: 4px; font-size: 12px; line-height: 16px; color: var(--muted); }
.projects input { width: 100%; height: 40px; padding: 0 8px; border: 1px solid var(--field); border-radius: 8px; background: var(--surface); color: var(--fg); font: 14px/20px var(--sans); }
.projects :is(.project, .k-tool):focus-visible { outline: 2px solid var(--fg); outline-offset: -2px; }
@media (hover: hover) and (pointer: fine) {
  .projects .project:not([aria-current="true"]):hover { background: color-mix(in srgb, var(--fg) 6%, transparent); color: var(--fg); }
  .projects .remove { opacity: 0; } .projects li:is(:hover, :focus-within) .remove { opacity: 1; }
  .projects li:is(:hover, :focus-within):has(.remove) .project { padding-right: 40px; }
}
@media (hover: none) { .projects li:has(.remove) .project { padding-right: 40px; } }
@media print { .projects, .projects-button { display: none; } :root[data-projects] { --projects-width: 0px; padding-left: 0; } }`;
  document.head.append(sidebarStyle);

  const sidebar = document.createElement("aside");
  sidebar.className = "projects";
  sidebar.id = "projects";
  sidebar.setAttribute("aria-label", "Projects");
  sidebar.innerHTML = `<header><h2>Projects</h2><button type="button" class="k-tool" data-tool="add" data-act="add" data-tip="Add project"></button></header>
    <form hidden><label>Project folder<input name="path" placeholder="~/code/shop" autocomplete="off" spellcheck="false" required></label>
      <button class="btn primary">Add project</button></form>
    <ul></ul>`;
  const projectList = sidebar.querySelector("ul"), addProjectForm = sidebar.querySelector("form");
  document.body.append(sidebar);

  // ---- Showing and hiding the sidebar. On a narrow window it opens over the screen, closed at first.
  const toggleButton = document.createElement("button");
  toggleButton.type = "button";
  toggleButton.setAttribute("aria-controls", "projects");
  toggleButton.className = "k-tool projects-button";
  toggleButton.dataset.tool = "projects";
  document.body.prepend(toggleButton);

  function setShown(isShown) {
    if (isShown) pageRoot.dataset.projects = NARROW.matches ? "over" : "beside";
    else delete pageRoot.dataset.projects;
    toggleButton.setAttribute("aria-expanded", String(isShown));
  }
  const applySavedChoice = () => setShown(!NARROW.matches && !document.cookie.includes(HIDDEN_COOKIE));
  function toggleSidebar() {
    const isShown = !pageRoot.dataset.projects;
    if (!NARROW.matches) document.cookie = `${HIDDEN_COOKIE}; path=/; SameSite=Strict; max-age=${isShown ? 0 : YEAR_SECONDS}`;
    setShown(isShown);
  }
  applySavedChoice();
  NARROW.addEventListener("change", applySavedChoice);
  toggleButton.addEventListener("click", toggleSidebar);
  document.addEventListener("pointerdown", event => {
    if (pageRoot.dataset.projects === "over" && !event.target.closest(".projects, .projects-button")) setShown(false);
  });

  // ---- The projects. When two share a name, each row also shows the name of its parent folder.
  const parentFolderOf = project => project.root.split("/").at(-2) || "/";
  function drawProjects() {
    const countByName = new Map();
    for (const {name} of sidebarState.projects) countByName.set(name, (countByName.get(name) ?? 0) + 1);
    projectList.replaceChildren(...sidebarState.projects.map((project, index) => {
      const row = document.createElement("li"), isCurrent = project.root === sidebarState.current;
      row.dataset.root = project.root;
      row.innerHTML = `<button type="button" class="project" data-act="open" aria-current="${isCurrent}"><span class="initial" aria-hidden="true"></span>
          <span class="words"><span class="name"></span></span></button>${isCurrent ? "" :
          '<button type="button" class="k-tool remove" data-tool="removeProject" data-act="remove"></button>'}`;
      row.querySelector(".initial").textContent = [...project.name][0].toUpperCase();
      row.querySelector(".name").textContent = project.name;
      row.querySelector(".remove")?.setAttribute("aria-label", `Remove ${project.name} from the sidebar`);
      const openButton = row.querySelector(".project");
      openButton.dataset.tip = project.root;
      if (desktopApp && index < SHORTCUT_COUNT) openButton.dataset.key = `⌘${index + 1}`;
      if (countByName.get(project.name) > 1) {
        const parentFolder = document.createElement("small");
        parentFolder.textContent = parentFolderOf(project);
        row.querySelector(".words").append(parentFolder);
      }
      return row;
    }));
    import("/actions.js").then(({drawTools}) => drawTools(document));
  }
  drawProjects();

  function updateProjects({current, projects}) {
    const isChanged = JSON.stringify(projects) !== JSON.stringify(sidebarState.projects);
    sidebarState = {current, projects};
    if (isChanged) drawProjects();
  }
  // Another window, or a session of the agent, may have added a project meanwhile.
  async function refreshProjects() {
    if (document.visibilityState !== "visible") return;
    const {read} = await import("/shared.js");
    await read("/api/projects").then(updateProjects, () => {});
  }
  addEventListener("focus", refreshProjects);
  document.addEventListener("visibilitychange", refreshProjects);

  // ---- Opening, adding and removing a project.
  // A project opens on the Pages screen, also from a screen of one of its worktrees.
  async function openProject(projectRoot) {
    const {post, toast} = await import("/shared.js");
    const openButton = [...projectList.children].find(row => row.dataset.root === projectRoot)?.querySelector(".project");
    openButton?.setAttribute("aria-busy", "true");
    try { location.href = (await post("/api/projects/open", {root: projectRoot})).url; }
    catch (error) { toast(error.message); }
    // The desktop app keeps this screen for the user's return.
    openButton?.removeAttribute("aria-busy");
  }
  async function addProject(path) {
    const {post, toast} = await import("/shared.js");
    try {
      const answer = await post("/api/projects/add", {path});
      updateProjects(answer);
      addProjectForm.hidden = true;
      addProjectForm.reset();
      await openProject(answer.added);
    } catch (error) { toast(error.message); }
  }
  async function removeProject(project) {
    const {post, toast} = await import("/shared.js");
    const restoreProject = () => post("/api/projects/add", {path: project.root}).then(updateProjects, error => toast(error.message));
    try {
      updateProjects(await post("/api/projects/remove", {root: project.root}));
      toast(`Removed ${project.name}. Its files stay where they are`, restoreProject);
    } catch (error) { toast(error.message); }
  }
  async function chooseFolder() {
    if (desktopApp) {
      const path = await desktopApp.postMessage("choose-folder");
      if (path) await addProject(path);
      return;
    }
    addProjectForm.hidden = !addProjectForm.hidden;
    if (!addProjectForm.hidden) addProjectForm.elements.path.focus();
  }
  sidebar.addEventListener("click", event => {
    const button = event.target.closest("button[data-act]");
    if (!button) return;
    if (button.dataset.act === "add") return chooseFolder();
    const project = sidebarState.projects.find(({root}) => root === button.closest("li").dataset.root);
    if (button.dataset.act === "open") openProject(project.root); else removeProject(project);
  });
  addProjectForm.addEventListener("submit", event => { event.preventDefault(); addProject(addProjectForm.elements.path.value); });
  addProjectForm.addEventListener("keydown", event => { if (event.key === "Escape") { event.stopPropagation(); addProjectForm.hidden = true; } });

  document.addEventListener("keydown", event => {
    if (event.defaultPrevented || event.isComposing) return;
    // A browser keeps these keys for its tabs.
    if (desktopApp && event.metaKey && !event.shiftKey && !event.altKey && /^[1-9]$/.test(event.key)) {
      const project = sidebarState.projects[Number(event.key) - 1];
      if (project) { event.preventDefault(); openProject(project.root); }
      return;
    }
    // Some keyboards type `[` with Alt.
    if (event.key === "[" && !event.metaKey && !event.ctrlKey && !event.target.closest?.("input, textarea, select, [contenteditable]")) {
      event.preventDefault();
      toggleSidebar();
    }
    if (event.key === "Escape" && pageRoot.dataset.projects === "over") setShown(false);
  });
}
