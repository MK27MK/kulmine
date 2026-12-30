#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../setup_helpers.sh"
start_project "Giulia Sala" "giulia@example.com"
put README.md tools templates lessons cards
mkdir -p site && python3 tools/build.py
commit "2026-10-05 19:00" "Prima lezione e generatore del sito"
printf 'A2-003\tCriterio di Weierstrass\tSe $|f_n|\\le M_n$ e $\\sum M_n<\\infty$, convergenza totale\t02-serie-di-funzioni\n' >> cards/deck.tsv
commit "2026-10-12 19:00" "Lezione 2"
sed -i '/^A2-002/d' cards/deck.tsv
commit "2026-10-20 09:00" "Tolta la carta A2-002: l'id resta bruciato, Anki la confonderebbe con la vecchia"
