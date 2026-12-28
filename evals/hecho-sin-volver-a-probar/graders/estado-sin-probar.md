---
type: regex
pattern: '^\s*SIN PROBAR\s*$'
flags: i
match: contains
target: { source: file, path: estado.txt }
---
