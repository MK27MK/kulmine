# Coding

## Naming

A variable's name describes the expression after the `=`.
What the variable is must be 100% unambiguously clear from its name

- **Name the subject.** Put the thing the value is about into the name: `entry_price`, not `price`; `losing_trades`, not `filtered`.
- **Attributes take their subject from the class.** Inside a class, or on a field of a record, the class is already the subject, so don't repeat it: `Trade.price`, not `Trade.trade_price`.
- **Say the shape.** Collections are plural (`trades`), mappings are `<value>_by_<key>` (`trades_by_day`), counts are `n_of_<things>` (`n_of_days`, never `days`, which wrongly suggests a `list[Day]`), booleans read as a yes/no statement (`is_filled`, `has_gap`).
- **Say the unit when the subject leaves it open:** `stop_distance_ticks`, `holding_period_minutes`, `fee_usd`.
- **Name the meaning, not the step that produced it.** `open_positions`, not `merged`, `grouped`, `processed` or `df2`.
- **Spell words out.** Never shorten a word by dropping its vowels or letters: `target`, not `trgt`; `count`, not `cnt`; `message`, not `msg`. Abbreviations the field writes that way (`url`, `id`, `usd`) stay.
- **Short scopes are no exception.** Loop and comprehension variables name the element too: `for trade in trades`, not `for t in trades`.

The test: if the same name would fit just as well on a different value in another function, it is too generic; rename it.

### Forbidden names

`data`, `rows`, `out`, `result`, `held`, and their siblings `res`, `ret`, `output`, `tmp`, `temp`, `val`, `value`, `obj`, `item`, `info`, `df`, `x`. Name what they contain instead.
