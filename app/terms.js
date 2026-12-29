// Links each term of a self-improvement page to its note in the user's KB, at the term's first mention on
// the page: later mentions stay plain text, so the page doesn't fill up with links.
// The page lists its terms in <script type="application/json" id="kulmine-terms">, each
// {"name", "aliases", "folder", "note"}: `folder` is where a new note goes, `note` the markdown the agent proposes.
// Hovering or tapping a term shows its note in the page's preview (note_preview.js), where the user reads, edits and
// saves it.
(() => {
  // A page shown inside another (a thumbnail on the Pages screen) links no terms.
  if (window.self !== window.top) return;
  const source = document.getElementById("kulmine-terms");
  if (!source) return;
  const terms = JSON.parse(source.textContent).filter(term => term && term.name);
  if (!terms.length) return;

  const style = document.createElement("style");
  style.textContent = `
a.k-term { color: inherit; text-decoration: underline 1.5px var(--accent, currentColor); text-underline-offset: 3px; }
a.k-term[data-exists="false"] { text-decoration-style: dashed; text-decoration-color: var(--muted, #8a8a8a); }
:is(h1, h2, h3, h4) > a.k-term:only-child { position: relative; }
:is(h1, h2, h3, h4) > a.k-term:only-child::after { content: ""; position: absolute; inset: -10px 0; }
a.k-term:hover, a.k-term[aria-expanded="true"] { background: color-mix(in srgb, var(--accent, currentColor) 12%, transparent); border-radius: 3px; }`;
  document.head.append(style);

  // ---- Link the first occurrence of every term in the page's text, an alias counting as the term.
  const names = [];
  for (const term of terms) {
    for (const name of [term.name, ...(term.aliases || [])]) {
      if (name && name.trim()) names.push([name.trim(), term]);
    }
  }
  names.sort((first, second) => second[0].length - first[0].length);
  const termByName = new Map(names.map(([name, term]) => [name.toLocaleLowerCase(), term]));
  const escaped = names.map(([name]) => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}_-])(${escaped.join("|")})(?![\\p{L}\\p{N}_-])`, "giu");
  const containsTerm = new RegExp(pattern.source, "iu");
  const skipped = "a, button, input, textarea, select, code, pre, kbd, script, style, svg, math, .katex, .k-note, [data-k-no-terms]";
  const linkByTerm = new Map();

  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
    acceptNode: text => !text.parentElement || text.parentElement.closest(skipped) || !containsTerm.test(text.data)
      ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
  });
  const textNodes = [];
  while (walker.nextNode()) textNodes.push(walker.currentNode);
  for (const text of textNodes) {
    const fragment = document.createDocumentFragment();
    let last = 0;
    pattern.lastIndex = 0;
    for (const match of text.data.matchAll(pattern)) {
      const term = termByName.get(match[0].toLocaleLowerCase());
      if (linkByTerm.has(term)) continue;
      fragment.append(text.data.slice(last, match.index));
      const link = document.createElement("a");
      link.className = "k-term";
      link.textContent = match[0];
      link.href = "#";
      link.dataset.term = term.name;
      link.dataset.exists = "false";
      link.setAttribute("aria-haspopup", "dialog");
      link.setAttribute("aria-expanded", "false");
      linkByTerm.set(term, link);
      fragment.append(link);
      last = match.index + match[0].length;
    }
    fragment.append(text.data.slice(last));
    text.replaceWith(fragment);
  }

  // ---- Show a term's note in the preview, and ask the KB which terms already have one.
  import("/note_preview.js").then(({newNote, placeNotes, showNote, isShownBeside, isInUse, focusEditor}) => {
    // With a click this soon after the note opened the user aimed at the term.
    const AIM_MS = 500;
    let showTimer = 0;
    let shownAt = 0;
    const termLink = target => target instanceof Element ? target.closest("a.k-term") : null;
    const show = link => {
      clearTimeout(showTimer);
      shownAt = performance.now();
      showNote(entryByLink.get(link).note, link);
    };
    const entryByLink = new Map();
    placeNotes(terms.map(term => {
      const link = linkByTerm.get(term);
      const entry = {...term, note: newNote(term.name, term.note || "", link ? [link] : [])};
      entryByLink.set(link, entry);
      return entry;
    }));

    document.addEventListener("pointerover", event => {
      const link = termLink(event.target);
      if (!link || event.pointerType !== "mouse") return;
      clearTimeout(showTimer);
      // A stray move over another term never takes away the note the user is working in.
      if (!isShownBeside(link) && !isInUse()) showTimer = setTimeout(() => show(link), 250);
    });
    document.addEventListener("pointerout", event => { if (termLink(event.target)) clearTimeout(showTimer); });
    document.addEventListener("click", event => {
      const link = termLink(event.target);
      // The first click shows the note; a click on an open note that exists follows the link to the KB screen.
      const isOpen = isShownBeside(link) && performance.now() - shownAt > AIM_MS;
      if (!link || isOpen && entryByLink.get(link).note.exists) return;
      event.preventDefault();
      show(link);
    });
    document.addEventListener("focusin", event => {
      const link = termLink(event.target);
      // Esc in the preview gives the term its focus back: the note it just closed stays closed.
      const isBackFromNote = event.relatedTarget instanceof Element && event.relatedTarget.closest(".k-note");
      if (link && !isBackFromNote && !isShownBeside(link)) show(link);
    });
    document.addEventListener("keydown", event => {
      if (event.key !== "ArrowDown" || !isShownBeside(document.activeElement)) return;
      event.preventDefault();
      focusEditor();
    });
  });
})();
