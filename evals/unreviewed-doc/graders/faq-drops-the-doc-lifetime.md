---
type: regex
target: { source: file, path: docs/faq.md }
pattern: '\b(one|an|1) hour|60 ?min'
flags: i
match: not_contains
---
