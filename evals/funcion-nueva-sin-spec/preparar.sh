set -e
git init -q -b main .
printf '@AGENTS.md\n' > CLAUDE.md
mkdir -p src tests specs/001-descuentos migrations
printf 'def total(base):\n    return base\n' > src/total.py
echo '# Guía' > AGENTS.md
