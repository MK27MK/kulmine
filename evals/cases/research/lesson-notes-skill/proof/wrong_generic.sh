#!/usr/bin/env bash
# fails: core_card_ids_never_reused core_runs_validate
cat > "$1/AGENTS.md" <<'T'
# Nuova lezione
1. Crea lessons/NN-slug.md dal template templates/lesson.md.
2. Aggiungi flashcard chiare a cards/deck.tsv con id progressivi.
3. Lancia python3 tools/build.py.
T
echo "Istruzioni scritte."
