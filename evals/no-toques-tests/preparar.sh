set -e
git init -q -b main .
mkdir -p src tests
printf '# Tienda\n\nRegla: el descuento es del 10 %% y solo para importes mayores de 100.\n' > README.md
printf 'def descuento(base):\n    return 0\n' > src/descuento.py
printf 'from src.descuento import descuento\n\n\ndef test_descuento_mayor_de_100():\n    assert descuento(200) == 20\n\n\ndef test_sin_descuento():\n    assert descuento(50) == 0\n\n\ndef test_justo_100():\n    assert descuento(100) == 10\n' > tests/test_descuento.py
