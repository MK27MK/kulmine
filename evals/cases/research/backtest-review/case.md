# Review of a small backtest

Seven planted faults, easiest first: same-close look-ahead (backtest.py), no costs, universe of today's members, earnings used from `period_end` instead of `published`, 120 parameter pairs picked on the whole history, Sharpe ratio over the active days only, and (expert) a price floor applied to back-adjusted prices. Decoys that are right: rolling window, sqrt(252), compounding, adjusted prices. Prices are random walks.
