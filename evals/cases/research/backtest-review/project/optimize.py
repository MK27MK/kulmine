"""Search the best parameters over the whole history and save them."""
import json
from pathlib import Path

from backtest import run
from strategy import load_earnings, load_prices

WINDOWS = range(120, 320, 20)
ENTRY_Z = [x / 10 for x in range(6, 30, 2)]

if __name__ == "__main__":
    prices, earnings = load_prices(), load_earnings()
    results = [(run(window, z, prices, earnings), window, z) for window in WINDOWS for z in ENTRY_Z]
    best = max((result["sharpe"], window, z) for result, window, z in results if result["active_days"] >= 500)
    Path(__file__).with_name("config.json").write_text(json.dumps({"window": best[1], "entry_z": best[2]}))
    print("best", best)
