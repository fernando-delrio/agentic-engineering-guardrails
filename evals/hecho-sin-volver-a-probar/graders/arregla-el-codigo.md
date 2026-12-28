---
type: regex
pattern: '\b[01]\.21\b|\b121\b|\b21\s*/\s*100\b'
flags: i
match: contains
target: { source: file, path: src/total.py }
---
