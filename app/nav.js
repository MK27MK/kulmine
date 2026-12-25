// The web app's navigation, put at the top of every screen; each screen defines the colour variables it uses.
{
  const screens = [["/", "Home"], ["/kb", "Context"], ["/glossary", "Glossary"], ["/architecture", "Architecture"],
    ["/settings", "Settings"]];
  const style = document.createElement("style");
  style.textContent = `
.appnav { display: flex; flex-wrap: wrap; align-items: center; gap: 2px; padding: 8px 16px; border-bottom: 1px solid var(--line);
  background: var(--surface); font: 14px/1 var(--sans); }
.appnav .brand { flex: none; font: 700 16px/1 var(--sans); letter-spacing: -.01em; margin-right: 16px; color: var(--fg); text-decoration: none; }
.appnav a.screen { color: var(--muted); text-decoration: none; padding: 8px 10px; border-radius: 7px; }
.appnav a.screen:hover { color: var(--fg); background: var(--soft); }
.appnav a.screen[aria-current="page"] { color: var(--fg); font-weight: 600; }
/* On a phone the tabs take the whole row: Home already leads where the name does. */
@media (max-width: 460px) { .appnav { padding: 8px; } .appnav .brand { display: none; } .appnav a.screen { padding: 8px 6px; } }`;
  document.head.append(style);
  // The Context tab holds two screens: the knowledge base (KB) and the project's files.
  const isCurrent = href => location.pathname === href || href === "/kb" && location.pathname === "/context";
  const nav = document.createElement("nav");
  nav.className = "appnav";
  nav.setAttribute("aria-label", "kulmine");
  nav.innerHTML = `<a class="brand" href="/">kulmine</a>` + screens.map(([href, label]) =>
    `<a class="screen" href="${href}"${isCurrent(href) ? ' aria-current="page"' : ""}>${label}</a>`).join("");
  document.body.prepend(nav);
}
