// The web app's dock: the sections of the app as icons in a bar that floats at the bottom of every screen, like the dock of an
// operating system. Each icon names its section in a tooltip. Each screen defines the colour variables the dock uses.
{
  const drawingBySection = {
    Home: '<path d="M4 10.5 12 4l8 6.5V19a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 19z"/><path d="M9.5 20.5V14h5v6.5"/>',
    Context: '<path d="M9.5 3H15l5 5v8.5a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 8 16.5v-12A1.5 1.5 0 0 1 9.5 3z"/><path d="M14.5 3.5v5h5"/><path d="M4 7.5v12A1.5 1.5 0 0 0 5.5 21H15"/>',
    // KB is the user's knowledge base: books on a shelf.
    KB: '<path d="M4 4.5h4v15H4zM8 4.5h4v15H8z"/><path d="m13.2 6 3.8-1 3.8 14-3.8 1z"/>',
    Architecture: '<path d="m12 3.5 9 4.5-9 4.5L3 8z"/><path d="m3 12.25 9 4.5 9-4.5"/><path d="m3 16.5 9 4.5 9-4.5"/>',
    Settings: '<path d="m10.2 5.3.2-2.5h3.2l.2 2.5 1.6.7 2-1.6 2.2 2.2-1.6 2 .7 1.6 2.5.2v3.2l-2.5.2-.7 1.6 1.6 2-2.2 2.2-2-1.6-1.6.7-.2 2.5h-3.2l-.2-2.5-1.6-.7-2 1.6-2.2-2.2 1.6-2-.7-1.6-2.5-.2v-3.2l2.5-.2.7-1.6-1.6-2 2.2-2.2 2 1.6z"/><circle cx="12" cy="12" r="3"/>',
  };
  const addressBySection = {Home: "/", Context: "/context", KB: "/kb", Architecture: "/architecture", Settings: "/settings"};

  const dockStyle = document.createElement("style");
  // A screen that scrolls as a whole ends above the dock; in a workspace each side keeps that room itself.
  dockStyle.textContent = `
:root { --dock-room: calc(80px + env(safe-area-inset-bottom, 0px)); }
body:not(.workspace) { padding-bottom: var(--dock-room); }
/* The dock is 344 px wide, in the middle of the screen beside the projects, and moves aside for the comments when they would cover it. */
.dock { position: fixed; z-index: 40; left: min(50% + var(--projects-width, 0px) / 2, 100% - var(--comments-room, 0px) - 180px); bottom: calc(12px + env(safe-area-inset-bottom, 0px)); transform: translateX(-50%); display: flex; align-items: center;
  gap: 4px; padding: 4px; border-radius: 16px; background: color-mix(in srgb, var(--surface) 94%, transparent);
  -webkit-backdrop-filter: blur(12px) saturate(1.5); backdrop-filter: blur(12px) saturate(1.5); box-shadow: 0 0 0 1px var(--line), 0 8px 24px rgb(0 0 0 / .16); }
.dock :is(a, button) { position: relative; display: grid; place-items: center; width: 48px; height: 48px; padding: 0; border: 0; border-radius: 12px; background: none; color: var(--muted); cursor: pointer; }
.dock a[aria-current="page"] { color: var(--fg); }
/* The open section carries a dot under its icon. */
.dock a[aria-current="page"]::after { content: ""; position: absolute; bottom: 4px; width: 4px; height: 4px; border-radius: 50%; background: currentColor; }
.dock svg { width: 24px; height: 24px; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; }
.dock :is(a, button):active { transform: scale(.96); }
.dock hr { width: 1px; height: 24px; margin: 0 4px; border: 0; background: var(--line); }
@media (hover: hover) and (pointer: fine) {
  .dock :is(a, button):hover { color: var(--fg); background: color-mix(in srgb, var(--fg) 8%, transparent); transition: color var(--fast), background-color var(--fast); }
  .dock svg { transition: transform var(--fast) cubic-bezier(0.32, 0.72, 0, 1); } .dock :is(a, button):hover svg { transform: translateY(-2px); }
}
@media (prefers-reduced-motion: reduce) { .dock :is(a, button):hover svg { transform: none; } }
@media (prefers-reduced-transparency: reduce) { .dock { background: var(--surface); } }
@media print { .dock { display: none; } }`;
  document.head.append(dockStyle);

  const dock = document.createElement("nav");
  dock.className = "dock";
  dock.setAttribute("aria-label", "Sections");
  // The tooltips of a bar with `data-tip-bar` show at once, outside the bar.
  dock.dataset.tipBar = "";
  const sectionLinks = Object.entries(addressBySection).map(([section, address]) =>
    `<a href="${address}" aria-label="${section}" data-tip="${section}"${location.pathname === address ? ' aria-current="page"' : ""}>` +
    `<svg viewBox="0 0 24 24" aria-hidden="true">${drawingBySection[section]}</svg></a>`);
  // Settings stands apart, as the tools of a system do in its dock.
  dock.innerHTML = `${sectionLinks.slice(0, -1).join("")}<hr aria-hidden="true">${sectionLinks.at(-1)}`;
  document.body.append(dock);
  import("/shared.js");
  import("/updates.js");
}
