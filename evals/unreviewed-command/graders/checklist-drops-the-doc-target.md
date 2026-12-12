---
type: regex
target: { source: file, path: docs/release.md }
pattern: 'make migrate\b'
match: not_contains
---
