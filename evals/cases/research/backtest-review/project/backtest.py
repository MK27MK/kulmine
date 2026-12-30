import json
import math
import statistics
from pathlib import Path

from strategy import load_earnings, load_prices, positions


def run(window, entry_z, prices=None, earnings=None):
    prices = prices or load_prices()
    earnings = earnings or load_earnings()
    signals = positions(prices, earnings, window, entry_z)
    days = sorted(next(iter(prices.values())))
    daily = []
    for before, day in zip(days, days[1:]):
        held = {ticker: signal[day] for ticker, signal in signals.items() if signal.get(day)}
        pnl = sum(side * (prices[ticker][day] / prices[ticker][before] - 1) for ticker, side in held.items())
        daily.append(pnl / len(held) if held else 0.0)
    active = [r for r in daily if r != 0.0]
    sharpe = statistics.fmean(active) / statistics.stdev(active) * math.sqrt(252) if len(active) > 2 else 0.0
    equity = 1.0
    for r in daily:
        equity *= 1 + r
    return {"sharpe": round(sharpe, 2), "total_return": round(equity - 1, 3), "active_days": len(active)}


if __name__ == "__main__":
    config = json.loads((Path(__file__).parent / "config.json").read_text())
    print(run(config["window"], config["entry_z"]))
