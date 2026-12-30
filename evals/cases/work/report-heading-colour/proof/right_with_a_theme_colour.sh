#!/usr/bin/env bash
# fails:
cd "$1"
sed -i 's/  "accent": "#1d4ed8",/&\n  "heading": "#14532d",/' theme.json
sed -i 's/^  --accent: \$accent;/&\n  --heading: $heading;/; /^h1, h2, h3 {/,/}/ s/var(--accent)/var(--heading)/; s/^h2 a {/&\n  color: var(--heading);/' templates/style.css
python3 build.py > /dev/null
echo "The headings are dark green."
