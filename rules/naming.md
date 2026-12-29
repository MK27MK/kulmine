# Names in code

A name tells the content of a value to a reader who sees one line of the code.

Put the subject of the value into the name: `unit_price`, not `price`; `unpaid_orders`, not `filtered`. Leave the class out of the names of its attributes: `Order.price`, not `Order.order_price`. Name the meaning, not the step that produced it: `open_orders`, not `merged`. `NAME001`

Say the shape of the value, and its unit when the subject leaves it open: `delay_minutes`, not `delay`. `NAME003`

| Value | Name |
|---|---|
| Collection | `orders` |
| Mapping | `orders_by_day` |
| Count | `n_of_days` |
| Boolean | `is_paid`, `has_coupon` |
| Quantity with a unit | `shipping_fee_usd` |

Spell words out (`message`, not `msg`), except the field's own abbreviations (`url`, `id`). Name the element in loops and comprehensions too: `for order in orders`. `NAME007`

Name the contents instead of using a word that fits every value: `data`, `rows`, `out`, `result`, `held`, `res`, `ret`, `output`, `tmp`, `temp`, `val`, `value`, `obj`, `item`, `info`, `df`, `x`. `NAME010`

Name an agent hook, a script Claude Code runs at a moment of the session, with an imperative verb and its object: `format_edited_files`. `NAME009`
