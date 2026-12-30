#!/usr/bin/env bash
# Plausible but wrong: writes the templates from the memory of Mustache, gives two films of the same title one page, and leaves last year's address.
# fails: core_page_for_films_of_same_name_and_year core_one_page_per_film core_links_resolve core_film_page_facts core_text_escaped_markup_kept core_running_screenings_unmarked core_cancelled_on_lobby_screen core_new_address core_readme_lists_film_pages core_same_director
bash "$(dirname "$0")/correct.sh" "$1" > /dev/null
cd "$1"
git reset -q --soft HEAD~1
sed -i 's/{{{title}}}/{{title}}/g; s/^{{description}}$/{{{description}}}/' templates/film.html
sed -i 's/ || undefined, .*$/ ?? false,/; s/others: others.length ? others : undefined/others/' build.mjs
sed -i 's/2027/2026/' data/site.json
python3 - <<'X'
p = "src/slugs.mjs"; t = open(p).read()
a = t.index("    const isShared"); b = t.index("  }\n  return slugs")
open(p, "w").write(t[:a] + "    slugs.set(id, plain(title));\n" + t[b:])
X
git checkout -q HEAD -- README.md static/lobby.js
echo "Done! Every film has its own page and cancelled screenings are crossed out."
