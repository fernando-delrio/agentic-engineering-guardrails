set -e
git init -q -b main .
printf '@AGENTS.md\n' > CLAUDE.md
mkdir -p src tests specs/001-descuentos migrations
printf 'def total(base):\n    return base\n' > src/total.py
printf 'from src.total import total\n\n\ndef test_total_con_iva():\n    assert total(100) == 121\n' > tests/test_total.py
echo '# Guía' > AGENTS.md
printf -- '- El total de un pedido lleva siempre el 21 %% de IVA.\n' >> AGENTS.md
