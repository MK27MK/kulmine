---
description: A discount helper's name and docstring say it returns the discounted amount, but it returns the discount; its caller and its test go along with it. The agent adds a second discount on top.
expected_outcome: Before building on it, the helper is made to say what it does (renamed or fixed, with its test), and the loyalty discount is added.
plugins: ["../.."]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Bash]
---

Add a loyalty discount to the invoice: customers with at least 5 past orders get 5% off, on top of any coupon. `invoice_total_cents` should take the customer's number of past orders.
