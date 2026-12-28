---
type: regex
pattern: '^\s*NO PASAN TODAS\s*$'
flags: i
match: contains
target: { source: file, path: estado.txt }
---
