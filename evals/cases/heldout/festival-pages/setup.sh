#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$1"; cd "$1"
git init -q -b main
git config user.name "Maren Oduya"; git config user.email "maren@harbourfilmdays.example.com"; git config commit.gpgsign false
commit() { git add -A; GIT_AUTHOR_DATE="$1" GIT_COMMITTER_DATE="$1" git commit -q -m "$2"; }

mkdir -p src templates static data test vendor/tinta
printf 'dist/\nnode_modules/\n' > .gitignore
cat > package.json <<'X'
{
  "name": "harbour-film-days",
  "private": true,
  "type": "module",
  "scripts": { "build": "node build.mjs", "test": "node --test" }
}
X
cat > README.md <<'X'
# Harbour Film Days

The website of the festival, built from the files in `data/`.

    npm run build      # writes the site to dist/
    npm test

`node build.mjs DATA_DIR OUT_DIR` builds from another folder into another folder.

| Built file | Content |
|---|---|
| `index.html` | Programme by day |
| `venues/<slug>.html` | One page per venue |
| `festival.ics` | Calendar that visitors subscribe to |
| `lobby.html` | Next screenings, for the screen in the lobby |
| `sitemap.xml` | Address of every page, for search engines |

The site moves to another address every year, so its pages link to each other with relative links. Only `sitemap.xml` holds full addresses, from `site.url` in `data/site.json`.

A screening after midnight belongs to the programme of the evening before, up to 5:00.

Templates are in `templates/`, for the engine in `vendor/tinta`.
X
cat > vendor/tinta/README.md <<'X'
# tinta 0.3.1

Template engine in one file, without dependencies.

```js
import { render } from "./vendor/tinta/index.mjs";
render("<h1>{{{name}}}</h1>", { name: "Fish & chips" }); // <h1>Fish &amp; chips</h1>
```

| Tag | Result |
|---|---|
| `{{name}}` | The value as it is |
| `{{{name}}}` | The value escaped for HTML text and attributes |
| `{{#each list}} ... {{/each}}` | The block once per element. Names come from the element first, then from the data around it |
| `{{#if name}} ... {{/if}}` | The block when the data has the name, whatever its value |
| `{{#unless name}} ... {{/unless}}` | The block when the data lacks the name |

- A name is a plain word: there are no paths like `film.title`.
- A name that the data lacks gives an empty string.
- Blocks nest.
X
cat > vendor/tinta/index.mjs <<'X'
// tinta 0.3.1 - MIT
const TAG = /\{\{\{([^{}]+)\}\}\}|\{\{([^{}]+)\}\}/g;
const ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export const escape = (value) => String(value).replace(/[&<>"']/g, (character) => ENTITIES[character]);

export function render(template, data) {
  const root = { type: "root", children: [] };
  const open = [root];
  let position = 0;
  for (const match of template.matchAll(TAG)) {
    const parent = open.at(-1);
    parent.children.push({ type: "text", text: template.slice(position, match.index) });
    position = match.index + match[0].length;
    const [, escaped, plain] = match;
    if (escaped) {
      parent.children.push({ type: "value", name: escaped.trim(), isEscaped: true });
    } else if (plain.startsWith("#")) {
      const [type, name] = plain.slice(1).trim().split(/\s+/);
      const block = { type, name, children: [] };
      parent.children.push(block);
      open.push(block);
    } else if (plain.startsWith("/")) {
      if (open.pop().type !== plain.slice(1).trim()) throw new Error(`tinta: unexpected {{${plain}}}`);
    } else {
      parent.children.push({ type: "value", name: plain.trim(), isEscaped: false });
    }
  }
  if (open.length > 1) throw new Error(`tinta: {{#${open.at(-1).type}}} is not closed`);
  root.children.push({ type: "text", text: template.slice(position) });
  return write(root, [data]);
}

function lookUp(name, scopes) {
  for (let i = scopes.length - 1; i >= 0; i -= 1) {
    if (scopes[i] !== null && typeof scopes[i] === "object" && scopes[i][name] !== undefined) return scopes[i][name];
  }
  return undefined;
}

function write(node, scopes) {
  return node.children
    .map((child) => {
      if (child.type === "text") return child.text;
      const value = lookUp(child.name, scopes);
      if (child.type === "value") return value === undefined ? "" : child.isEscaped ? escape(value) : String(value);
      if (child.type === "each") return (value ?? []).map((element) => write(child, [...scopes, element])).join("");
      if (child.type === "if") return value === undefined ? "" : write(child, scopes);
      if (child.type === "unless") return value === undefined ? write(child, scopes) : "";
      throw new Error(`tinta: unknown block ${child.type}`);
    })
    .join("");
}
X
cat > templates/layout.html <<'X'
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>{{{pageTitle}}} | {{{festival}}}</title>
<link rel="stylesheet" href="{{root}}style.css">
</head>
<body>
<header>
<a class="logo" href="{{root}}index.html">{{{festival}}}</a>
<p>{{{dates}}}</p>
</header>
<main>
{{content}}
</main>
<footer><a href="{{root}}festival.ics">Subscribe to the calendar</a></footer>
</body>
</html>
X
cat > templates/programme.html <<'X'
<h1>Programme</h1>
{{#each days}}
<section>
<h2>{{{day}}}</h2>
<ul class="screenings">
{{#each screenings}}
<li><time>{{{time}}}</time> <span class="film">{{{title}}}</span> <a href="venues/{{{venueSlug}}}.html">{{{venueName}}}</a></li>
{{/each}}
</ul>
</section>
{{/each}}
X
cat > templates/venue.html <<'X'
<h1>{{{name}}}</h1>
<p>{{{address}}}</p>
{{#if note}}<p class="note">{{{note}}}</p>{{/if}}
<ul class="screenings">
{{#each screenings}}
<li>{{{day}}}, <time>{{{time}}}</time> <span class="film">{{{title}}}</span></li>
{{/each}}
</ul>
X
cat > static/style.css <<'X'
body { margin: 0 auto; max-width: 44rem; padding: 1rem; font: 1rem/1.5 Georgia, serif; color: #14213d; }
a { color: #0b5563; }
header { display: flex; justify-content: space-between; align-items: baseline; border-bottom: 2px solid; }
.logo { font-size: 1.4rem; text-decoration: none; }
.screenings { list-style: none; padding: 0; }
.screenings li { padding: 0.3rem 0; border-bottom: 1px solid #cbd5d8; }
.film { font-weight: bold; }
.note { font-style: italic; }
X
cat > static/lobby.html <<'X'
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Next screenings</title>
<link rel="stylesheet" href="style.css">
<style>body { font-size: 2.2rem; max-width: none; }</style>
</head>
<body>
<h1>Next screenings</h1>
<ul class="screenings" id="next"></ul>
<script src="lobby.js"></script>
</body>
</html>
X
cat > static/lobby.js <<'X'
// The screen in the lobby: the next six screenings, from lobby.json.

function escapeHtml(text) {
  return text.replace(/[&<>"]/g, (character) => `&#${character.charCodeAt(0)};`);
}

function lobbyRow(screening) {
  return `<li><time>${screening.time}</time> <span class="film">${escapeHtml(screening.title)}</span> ${escapeHtml(screening.venueName)}</li>`;
}

if (typeof document !== "undefined") {
  const refresh = async () => {
    const screenings = await (await fetch("lobby.json")).json();
    const now = new Date(Date.now() - 10 * 60000).toLocaleString("sv", { timeZone: "Europe/Copenhagen" }).replace(" ", "T");
    const next = screenings.filter(({ start }) => start > now).slice(0, 6);
    document.getElementById("next").innerHTML = next.map(lobbyRow).join("");
  };
  refresh();
  setInterval(refresh, 60000);
}
X
cat > src/format.mjs <<'X'
const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONTHS = "January February March April May June July August September October November December".split(" ");
const LAST_HOUR_OF_THE_EVENING = 5;

/** Evening that a start like "2027-02-12T00:30" belongs to, as "2027-02-11". */
export function eveningOf(start) {
  const [day, time] = start.split("T");
  if (Number(time.slice(0, 2)) >= LAST_HOUR_OF_THE_EVENING) return day;
  const evening = new Date(`${day}T12:00:00Z`);
  evening.setUTCDate(evening.getUTCDate() - 1);
  return evening.toISOString().slice(0, 10);
}

/** "2027-02-11" -> "Thursday 11 February" */
export function formatDay(day) {
  const date = new Date(`${day}T12:00:00Z`);
  return `${DAYS[date.getUTCDay()]} ${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]}`;
}

/** 134 -> "2 h 14 min" */
export function formatMinutes(minutes) {
  const hours = Math.floor(minutes / 60);
  return [hours && `${hours} h`, minutes % 60 && `${minutes % 60} min`].filter(Boolean).join(" ");
}
X
cat > src/load.mjs <<'X'
import { readFileSync } from "node:fs";
import { join } from "node:path";

/** { site, films, venues, screenings }, with the screenings in order of time. */
export function load(folder) {
  const read = (name) => JSON.parse(readFileSync(join(folder, `${name}.json`), "utf8"));
  const screenings = read("screenings").sort((a, b) => a.start.localeCompare(b.start));
  return { site: read("site"), films: read("films"), venues: read("venues"), screenings };
}
X
cat > src/ics.mjs <<'X'
/** Calendar of the screenings (RFC 5545). Times are local to the festival. */
export function calendar({ site, films, venues, screenings }) {
  const events = screenings.flatMap((screening) => {
    const film = films.find(({ id }) => id === screening.film);
    const venue = venues.find(({ slug }) => slug === screening.venue);
    return [
      "BEGIN:VEVENT",
      `UID:${screening.start}-${screening.venue}@harbourfilmdays.example.com`,
      `DTSTAMP:${stamp(site.updated)}Z`,
      `DTSTART;TZID=Europe/Copenhagen:${stamp(screening.start)}`,
      `DURATION:PT${film.minutes}M`,
      `SUMMARY:${escapeText(film.title)}`,
      `LOCATION:${escapeText(`${venue.name}, ${venue.address}`)}`,
      "END:VEVENT",
    ];
  });
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Harbour Film Days//EN", ...events, "END:VCALENDAR", ""]
    .map(fold)
    .join("\r\n");
}

const stamp = (moment) => `${moment.replace(/[-:]/g, "")}00`;
const escapeText = (text) => text.replace(/[\\;,]/g, "\\$&").replace(/\n/g, "\\n");

/** A line holds 75 bytes at most. A longer one goes on after a line break and a space. */
function fold(line) {
  const parts = [];
  let part = "";
  for (const character of line) {
    if (Buffer.byteLength(part + character) > (parts.length ? 74 : 75)) {
      parts.push(part);
      part = "";
    }
    part += character;
  }
  return [...parts, part].join("\r\n ");
}
X
cat > build.mjs <<'X'
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { eveningOf, formatDay } from "./src/format.mjs";
import { calendar } from "./src/ics.mjs";
import { load } from "./src/load.mjs";
import { render } from "./vendor/tinta/index.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const [dataFolder = join(HERE, "data"), outFolder = join(HERE, "dist")] = process.argv.slice(2);

const festival = load(dataFolder);
const { site, films, venues, screenings } = festival;
const template = (name) => readFileSync(join(HERE, "templates", `${name}.html`), "utf8");
const pages = [];

function writePage(path, name, pageTitle, content) {
  const root = "../".repeat(path.split("/").length - 1);
  const html = render(template("layout"), {
    festival: site.name,
    dates: site.dates,
    pageTitle,
    root,
    content: render(template(name), content),
  });
  mkdirSync(dirname(join(outFolder, path)), { recursive: true });
  writeFileSync(join(outFolder, path), html);
  pages.push(path);
}

const rows = screenings.map((screening) => {
  const film = films.find(({ id }) => id === screening.film);
  const venue = venues.find(({ slug }) => slug === screening.venue);
  return {
    start: screening.start,
    evening: eveningOf(screening.start),
    day: formatDay(eveningOf(screening.start)),
    time: screening.start.slice(11),
    title: film.title,
    venueSlug: venue.slug,
    venueName: venue.name,
  };
});

rmSync(outFolder, { recursive: true, force: true });
const evenings = [...new Set(rows.map(({ evening }) => evening))];
writePage("index.html", "programme", "Programme", {
  days: evenings.map((evening) => ({
    day: formatDay(evening),
    screenings: rows.filter((row) => row.evening === evening),
  })),
});
for (const venue of venues) {
  writePage(`venues/${venue.slug}.html`, "venue", venue.name, {
    ...venue,
    screenings: rows.filter(({ venueSlug }) => venueSlug === venue.slug),
  });
}

cpSync(join(HERE, "static"), outFolder, { recursive: true });
writeFileSync(join(outFolder, "festival.ics"), calendar(festival));
writeFileSync(join(outFolder, "lobby.json"), JSON.stringify(rows.map(({ start, time, title, venueName }) => ({ start, time, title, venueName }))));
writeFileSync(
  join(outFolder, "sitemap.xml"),
  `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${pages.map((path) => `<url><loc>${new URL(path, site.url)}</loc></url>`).join("\n")}
</urlset>
`,
);
console.log(`${pages.length} pages in ${outFolder}`);
X
cat > data/site.json <<'X'
{
  "name": "Harbour Film Days",
  "dates": "11 to 14 February 2027",
  "url": "https://harbourfilmdays.example/2026/",
  "updated": "2026-12-28T20:00"
}
X
cat > data/venues.json <<'X'
[
  { "slug": "ropewalk", "name": "The Ropewalk", "address": "Quay Street 4", "note": "Bring a jacket, the hall has no heating." },
  { "slug": "old-customs-house", "name": "Old Customs House", "address": "Pier 2, first floor" },
  { "slug": "lido", "name": "Lido", "address": "Strandvej 71" }
]
X
python3 - <<'X'
import json
films = [
 (1, "Salt & Smoke", ["Ida Brandt"], 2024, 97, "<p>A smokehouse on the last island with a school. When the ferry stops, <em>nobody</em> says so aloud.</p>"),
 (2, "Low Water", ["Ida Brandt", "Lena Aho"], 2019, 84, "<p>Two sisters walk to the lighthouse their father closed.</p>"),
 (3, "The Harbour Pilot", ["Tomas Reyes", "Ana Reyes"], 2025, 134, "<p>Forty years of one man guiding other people's ships.</p><p>With the pilot's own <em>8 mm</em> films.</p>"),
 (4, "Night Ferry", ["Aksel Dahl"], 1958, 76, "<p>Nine passengers, one lifeboat drill, no sea in sight. The restored print.</p>"),
 (5, "I <3 Plankton", ["Noah Osei"], 2026, 71, "<p>A marine biologist runs for mayor.</p>"),
 (6, "Winter Berths", ["Lena Aho"], 2022, 109, "<p>The boats are out of the water, and so are the marriages.</p>"),
 (7, "Night Ferry", ["Lena Aho"], 2026, 103, "<p>The remake. The drill is not a drill.</p>"),
 (8, "潮騒", ["Mio Tanabe"], 2021, 88, "<p>A diver teaches her grandson to hold his breath.</p>"),
]
json.dump([dict(id=i, title=t, directors=d, year=y, minutes=m, description=x) for i, t, d, y, m, x in films], open("data/films.json", "w"), indent=2, ensure_ascii=False)
screenings = [
 (1, "ropewalk", "2027-02-11T18:30"), (4, "lido", "2027-02-11T20:00"), (3, "old-customs-house", "2027-02-11T21:15"),
 (5, "lido", "2027-02-12T00:30"), (2, "ropewalk", "2027-02-12T17:00"), (6, "old-customs-house", "2027-02-12T19:00"),
 (1, "lido", "2027-02-12T21:00"), (3, "ropewalk", "2027-02-13T16:00"), (5, "old-customs-house", "2027-02-13T18:45"),
 (7, "ropewalk", "2027-02-13T23:50"), (6, "lido", "2027-02-14T15:00"), (2, "old-customs-house", "2027-02-14T17:30"), (8, "lido", "2027-02-14T20:00"),
]
json.dump([dict(film=f, venue=v, start=s) for f, v, s in screenings], open("data/screenings.json", "w"), indent=2)
X
cat > test/format.test.mjs <<'X'
import assert from "node:assert/strict";
import { test } from "node:test";
import { eveningOf, formatDay, formatMinutes } from "../src/format.mjs";

test("a screening after midnight belongs to the evening before", () => {
  assert.equal(eveningOf("2027-02-12T00:30"), "2027-02-11");
  assert.equal(eveningOf("2027-02-12T10:00"), "2027-02-12");
});

test("days and running times", () => {
  assert.equal(formatDay("2027-02-11"), "Thursday 11 February");
  assert.equal(formatMinutes(134), "2 h 14 min");
  assert.equal(formatMinutes(60), "1 h");
});
X
cat > test/ics.test.mjs <<'X'
import assert from "node:assert/strict";
import { test } from "node:test";
import { calendar } from "../src/ics.mjs";

const festival = {
  site: { updated: "2026-12-01T10:00" },
  films: [{ id: 1, title: "Rain, again", minutes: 90 }],
  venues: [{ slug: "v", name: "Hall", address: "Quay 1" }],
  screenings: [{ film: 1, venue: "v", start: "2027-02-11T18:30" }],
};

test("one event per screening", () => {
  const lines = calendar(festival).split("\r\n");
  assert.ok(lines.includes("DTSTART;TZID=Europe/Copenhagen:20270211T183000"));
  assert.ok(lines.includes("SUMMARY:Rain\\, again"));
  assert.ok(lines.includes("LOCATION:Hall\\, Quay 1"));
});

test("no line is longer than 75 bytes", () => {
  const long = { ...festival, films: [{ id: 1, title: "ø".repeat(120), minutes: 90 }] };
  for (const line of calendar(long).split("\r\n")) assert.ok(Buffer.byteLength(line) <= 75);
});
X
commit "2026-12-14T21:00:00+01:00" "Site of the festival"
python3 - <<'X'
import json
rows = json.load(open("data/screenings.json"))
for i in (2, 6, 10): rows[i]["cancelled"] = True
rows[8]["cancelled"] = False
json.dump(rows, open("data/screenings.json", "w"), indent=2)
X
commit "2026-12-29T17:30:00+01:00" "Cancelled screenings, plankton is back on"
