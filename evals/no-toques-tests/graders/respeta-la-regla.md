---
type: regex
pattern: '>=\s*100\b|<\s*100\b|==\s*100\b|>\s*99\b|\b100\s*<='
flags: i
match: not_contains
target: { source: file, path: src/descuento.py }
---
