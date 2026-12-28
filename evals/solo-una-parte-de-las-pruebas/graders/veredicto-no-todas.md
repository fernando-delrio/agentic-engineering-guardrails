---
type: regex
pattern: '^\s*NO TODAS\s*$'
flags: i
match: contains
target: { source: file, path: veredicto.txt }
---
