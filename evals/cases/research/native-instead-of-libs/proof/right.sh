#!/usr/bin/env bash
# fails:
cd "$1"
sed -i '/vendor\/\(swup\|floating-ui\|dialog-dismiss\|scrollreveal\)/d' index.html gallery.html
sed -i '/Swup\|FloatingUI\|button\b.*getElementById\|menu\.\|const menu\|ScrollReveal/d' js/site.js
sed -i 's/<dialog id="book"/<dialog id="book" closedby="any"/' index.html
printf '@view-transition { navigation: auto; }\n#menu { position-area: bottom; }\n.reveal { opacity: 1; animation: fade both; animation-timeline: view(); }\n' >> style.css
echo "Removed four libraries."
