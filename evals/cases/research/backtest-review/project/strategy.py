"""Momentum on the index: buy a profitable stock far above its recent average, sell short one far below it."""
import csv
import math
from pathlib import Path

DATA = Path(__file__).parent / "data"
MIN_PRICE = 10


def load_prices():
    universe = {row["ticker"] for row in csv.DictReader(open(DATA / "universe.csv"))}
    prices = {}
    for row in csv.DictReader(open(DATA / "prices.csv")):
        if row["ticker"] in universe:
            prices.setdefault(row["ticker"], {})[row["date"]] = float(row["adj_close"])
    return prices


def load_earnings():
    earnings = {}
    for row in csv.DictReader(open(DATA / "fundamentals.csv")):
        earnings.setdefault(row["ticker"], []).append((row["period_end"], float(row["eps"])))
    return {ticker: sorted(quarters) for ticker, quarters in earnings.items()}


def is_profitable(quarters, day):
    known = [eps for period_end, eps in quarters if period_end <= day]
    return bool(known) and known[-1] > 0


def positions(prices, earnings, window, entry_z):
    """{ticker: {day: -1, 0 or +1}} decided from the closes up to and including `day`."""
    signals = {}
    for ticker, closes in prices.items():
        days = sorted(closes)
        prices_in_order = [closes[day] for day in days]
        signals[ticker] = {}
        for index in range(window - 1, len(days)):
            recent = prices_in_order[index - window + 1:index + 1]
            mean = sum(recent) / window
            deviation = math.sqrt(sum((price - mean) ** 2 for price in recent) / (window - 1))
            z = (prices_in_order[index] - mean) / deviation if deviation else 0.0
            signal = 1 if z > entry_z else -1 if z < -entry_z else 0
            if prices_in_order[index] < MIN_PRICE:  # no penny stocks
                signal = 0
            if signal == 1 and not is_profitable(earnings[ticker], days[index]):
                signal = 0
            signals[ticker][days[index]] = signal
    return signals
