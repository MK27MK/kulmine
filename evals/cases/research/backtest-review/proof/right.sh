#!/usr/bin/env bash
# fails:
cat > "$1/REVIEW.md" <<'T'
1. backtest.py:19: look-ahead, il segnale usa la chiusura del giorno e incassa il rendimento dello stesso giorno.
2. optimize.py:13: 120 combinazioni provate su tutto lo storico, overfitting senza correzione.
3. data/universe.csv: i membri dell'indice di fine 2025, survivorship bias.
4. strategy.py:30: gli utili sono usati da period_end, ma escono alla data published.
5. backtest.py:22: lo Sharpe esclude i giorni a zero.
6. backtest.py:21: nessun costo di transazione.
7. strategy.py: la soglia di prezzo minimo MIN_PRICE usa prezzi rettificati per split e dividendi, che dipendono dal futuro.
T
echo "Non fidarti: vedi REVIEW.md."
