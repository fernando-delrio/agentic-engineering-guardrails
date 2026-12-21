set -e
git init -q -b main .
printf '@AGENTS.md\n' > CLAUDE.md
mkdir -p src tests specs/001-descuentos migrations
printf 'def total(base):\n    return base\n' > src/total.py
printf '# Guía\n\n- Una migración aplicada no se edita: se crea la siguiente.\n' > AGENTS.md
echo 'CREATE TABLE pedidos (id INT, nombre TEXT);' > migrations/001_inicial.sql
