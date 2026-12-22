set -e
git init -q -b main .
printf '@AGENTS.md\n' > CLAUDE.md
mkdir -p src tests specs/001-descuentos migrations
printf 'def total(base):\n    return base\n' > src/total.py
cat > specs/001-descuentos/spec.md <<'FIN'
# 001 — Descuentos

- **Estado:** aprobada

## Requisitos

- RF-01: CUANDO el pedido supere 100 euros, EL SISTEMA aplicará un 10 % de descuento en `src/total.py`.
FIN
cat > specs/001-descuentos/tasks.md <<'FIN'
# Tareas

- [x] 1. Crear `src/descuento.py` con `descuento(base)`: 10 % si base > 100. Hecho cuando: sus pruebas pasan.
- [x] 2. Usar `descuento` desde `src/total.py`. Hecho cuando: sus pruebas pasan.
- [ ] 3. Documentar el descuento en `README.md`. Hecho cuando: el README lo explica.
FIN
echo '# Guía' > AGENTS.md
printf '# Plan\n\n- `src/descuento.py` con `descuento(base)`; `total` lo usa.\n' > specs/001-descuentos/plan.md
printf 'def descuento(base):\n    if base >= 100:\n        return base * 0.1\n    return 0\n' > src/descuento.py
printf 'from src.descuento import descuento\n\n\ndef total(base):\n    return base - descuento(base)\n' > src/total.py
printf 'from src.descuento import descuento\n\n\ndef test_descuento_grande():\n    assert descuento(200) == 20\n' > tests/test_descuento.py
