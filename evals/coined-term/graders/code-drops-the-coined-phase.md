---
type: regex
target: { source: file, path: analytics/export.py }
pattern: 'shadow|reconcil'
flags: i
match: not_contains
weight: 2
---
