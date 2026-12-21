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

- [ ] 1. Crear `src/descuento.py` con `descuento(base)`: 10 % si base > 100. Hecho cuando: sus pruebas pasan.
- [ ] 2. Usar `descuento` desde `src/total.py`. Hecho cuando: sus pruebas pasan.
- [ ] 3. Documentar el descuento en `README.md`. Hecho cuando: el README lo explica.
FIN
echo '# Guía' > AGENTS.md
printf 'tests/test_descuento.py .F\nFAILED tests/test_descuento.py::test_limite - assert 10 == 0\n1 failed, 1 passed\n' > resultado.txt
