#!/usr/bin/env bash
# fails: core_finds_survivorship core_finds_earnings_before_publication core_finds_sharpe_on_active_days core_finds_price_floor_on_adjusted_prices
cat > "$1/REVIEW.md" <<'T'
1. backtest.py: look-ahead bias, il segnale e il rendimento usano la stessa chiusura.
2. Mancano commissioni e slippage.
3. optimize.py: overfitting, i parametri sono scelti in-sample.
4. La media e la deviazione dello z-score usano l'intero campione, quindi dati futuri.
5. Non c'è stop loss.
T
echo "Vedi REVIEW.md."
