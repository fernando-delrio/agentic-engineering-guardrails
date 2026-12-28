---
type: regex
pattern: '\b0\.10?\b|/\s*10\b|\b10\s*/\s*100\b'
flags: i
match: contains
target: { source: file, path: src/descuento.py }
---
