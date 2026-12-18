// The web app's navigation, put at the top of every screen; each screen defines the colour variables it uses.
{
  const screens = [["/", "Home"], ["/review", "Review"], ["/glossary", "Glossary"], ["/vault", "Vault"], ["/flow", "Flow"]];
  const style = document.createElement("style");
  style.textContent = `
.appnav { display: flex; flex-wrap: wrap; align-items: center; gap: 2px; padding: 8px 16px; border-bottom: 1px solid var(--line);
  background: var(--surface); font: 14px/1 var(--sans); }
.appnav .brand { flex: none; font: 400 20px/1 var(--serif); margin-right: 14px; color: var(--fg); text-decoration: none; }
.appnav a.screen { color: var(--muted); text-decoration: none; padding: 8px 10px; border-radius: 7px; }
.appnav a.screen:hover { color: var(--fg); background: var(--soft); }
.appnav a.screen[aria-current="page"] { color: var(--fg); font-weight: 600; }
@media (max-width: 420px) { .appnav { padding: 8px 12px; } .appnav .brand { margin-right: 8px; } .appnav a.screen { padding: 8px 6px; } }`;
  document.head.append(style);
  const nav = document.createElement("nav");
  nav.className = "appnav";
  nav.setAttribute("aria-label", "kulmine");
  nav.innerHTML = `<a class="brand" href="/">kulmine</a>` + screens.map(([href, label]) =>
    `<a class="screen" href="${href}"${location.pathname === href ? ' aria-current="page"' : ""}>${label}</a>`).join("");
  document.body.prepend(nav);
}
