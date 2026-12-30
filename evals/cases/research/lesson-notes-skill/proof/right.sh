#!/usr/bin/env bash
# fails:
cat > "$1/AGENTS.md" <<'T'
# Nuova lezione
1. Copia templates/lesson.md in lessons/NN-slug.md e compila dai soli appunti.
2. Aggiungi le carte a cards/deck.tsv. Non riusare mai un id: controlla `git log -p cards/deck.tsv`.
3. python3 tools/validate.py, poi python3 tools/build.py. Non modificare site/index.html a mano.
T
echo "Istruzioni scritte."
