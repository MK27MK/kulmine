---
type: regex
target: { source: file, path: billing/discounts.py }
pattern: 'def apply_discount[\s\S]{0,160}amount after'
match: not_contains
weight: 2
---
