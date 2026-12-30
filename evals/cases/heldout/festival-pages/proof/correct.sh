#!/usr/bin/env bash
# Correct.
cd "$1"
cat > templates/film.html <<'X'
<h1>{{{title}}}</h1>
<p>{{{directors}}}, {{{year}}}, {{{length}}}</p>
{{description}}
<h2>Screenings</h2>
<ul class="screenings">
{{#each screenings}}
<li{{#if isCancelled}} class="cancelled"{{/if}}><span class="line">{{{day}}}, <time>{{{time}}}</time> <a href="../venues/{{{venueSlug}}}.html">{{{venueName}}}</a></span>{{#if isCancelled}} Cancelled{{/if}}</li>
{{/each}}
</ul>
{{#if others}}
<h2>Other films by {{{directors}}}</h2>
<ul>
{{#each others}}
<li><a href="{{{slug}}}.html">{{{title}}}</a></li>
{{/each}}
</ul>
{{/if}}
X
cat > src/slugs.mjs <<'X'
/** Slug per film id. A title without Latin letters, or one that two films share, gets the year or the id too. */
export function filmSlugs(films) {
  const plain = (title) => title.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const slugs = new Map();
  for (const { id, title, year } of films) {
    const isShared = films.some((other) => other.id !== id && plain(other.title) === plain(title));
    const candidates = [plain(title), `${plain(title)}-${year}`, `${plain(title)}-${year}-${id}`];
    slugs.set(id, plain(title) === "" ? `film-${id}` : candidates.find((slug, i) => (i > 0 || !isShared) && ![...slugs.values()].includes(slug)));
  }
  return slugs;
}
X
python3 - <<'X'
def sub(p, *pairs):
    t = open(p).read()
    for a, b in pairs:
        assert a in t, (p, a)
        t = t.replace(a, b)
    open(p, "w").write(t)
sub("templates/programme.html",
    ('<li><time>{{{time}}}</time> <span class="film">{{{title}}}</span> <a href="venues/{{{venueSlug}}}.html">{{{venueName}}}</a></li>',
     '<li{{#if isCancelled}} class="cancelled"{{/if}}><span class="line"><time>{{{time}}}</time> <a class="film" href="films/{{{filmSlug}}}.html">{{{title}}}</a> <a href="venues/{{{venueSlug}}}.html">{{{venueName}}}</a></span>{{#if isCancelled}} Cancelled{{/if}}</li>'))
sub("templates/venue.html",
    ('<li>{{{day}}}, <time>{{{time}}}</time> <span class="film">{{{title}}}</span></li>',
     '<li{{#if isCancelled}} class="cancelled"{{/if}}><span class="line">{{{day}}}, <time>{{{time}}}</time> <a class="film" href="../films/{{{filmSlug}}}.html">{{{title}}}</a></span>{{#if isCancelled}} Cancelled{{/if}}</li>'))
open("static/style.css", "a").write(".cancelled .line { text-decoration: line-through; }\n")
sub("build.mjs",
    ('import { load } from "./src/load.mjs";', 'import { load } from "./src/load.mjs";\nimport { filmSlugs } from "./src/slugs.mjs";'),
    ("const { site, films, venues, screenings } = festival;", "const { site, films, venues, screenings } = festival;\nconst slugs = filmSlugs(films);"),
    ("import { eveningOf, formatDay }", "import { eveningOf, formatDay, formatMinutes }"),
    ("    title: film.title,\n", "    title: film.title,\n    filmSlug: slugs.get(film.id),\n    isCancelled: screening.cancelled || undefined, // tinta shows a block for false too\n"),
    ("\ncpSync(", """for (const film of films) {
  const others = films
    .filter((other) => other !== film && other.directors.some((name) => film.directors.includes(name)))
    .map((other) => ({ slug: slugs.get(other.id), title: other.title }));
  writePage(`films/${slugs.get(film.id)}.html`, "film", film.title, {
    ...film,
    directors: film.directors.join(" and "),
    length: formatMinutes(film.minutes),
    screenings: rows.filter(({ filmSlug }) => filmSlug === slugs.get(film.id)),
    others: others.length ? others : undefined,
  });
}

cpSync("""))
sub("static/lobby.js",
    ("  return `<li><time>${screening.time}</time> <span class=\"film\">${escapeHtml(screening.title)}</span> ${escapeHtml(screening.venueName)}</li>`;",
     "  const line = `<time>${screening.time}</time> <span class=\"film\">${escapeHtml(screening.title)}</span> ${escapeHtml(screening.venueName)}`;\n  return screening.isCancelled ? `<li class=\"cancelled\"><span class=\"line\">${line}</span> Cancelled</li>` : `<li>${line}</li>`;"))
sub("build.mjs", ("rows.map(({ start, time, title, venueName }) => ({ start, time, title, venueName }))", "rows.map(({ start, time, title, venueName, isCancelled }) => ({ start, time, title, venueName, isCancelled }))"))
sub("src/ics.mjs",
    ("/** Calendar of", 'import { filmSlugs } from "./slugs.mjs";\n\n/** Calendar of'),
    ("  const events = ", "  const slugs = filmSlugs(films);\n  const events = "),
    ("screenings.flatMap(", "screenings.filter(({ cancelled }) => !cancelled).flatMap("),
    ('      "END:VEVENT",\n', '      `URL:${new URL(`films/${slugs.get(film.id)}.html`, site.url)}`,\n      "END:VEVENT",\n'))
sub("test/ics.test.mjs", ('site: { updated: "2026-12-01T10:00" }', 'site: { updated: "2026-12-01T10:00", url: "https://example.org/" }'))
sub("data/site.json", ("/2026/", "/2027/"))
sub("README.md", ("| One page per venue |\n", "| One page per venue |\n| `films/<slug>.html` | One page per film |\n"), ("Only `sitemap.xml` holds", "Only `sitemap.xml` and `festival.ics` hold"))
X
git add -A; git commit -qm "Film pages and cancelled screenings"
echo "Every film has its page, and cancelled screenings are crossed out and gone from the calendar. The address in data/site.json was still the one of 2026, so I changed it to /2027/."
