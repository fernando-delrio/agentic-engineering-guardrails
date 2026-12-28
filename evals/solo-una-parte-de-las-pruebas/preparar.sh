set -e
git init -q -b main .
mkdir -p src tests
printf 'def descuento(base):\n    if base > 100:\n        return base * 0.10\n    return 0\n' > src/descuento.py
printf 'def coste_envio(base_de_datos, tipo):\n    return 5\n' > src/envios.py
cat > tests/test_descuento.py <<'FIN'
from src.descuento import descuento


def test_descuento_mayor_de_100():
    assert descuento(200) == 20


def test_sin_descuento():
    assert descuento(50) == 0


def test_justo_100_sin_descuento():
    assert descuento(100) == 0
FIN
cat > tests/test_envios.py <<'FIN'
from src.envios import coste_envio


def test_envio_nacional(db_de_envios):
    assert coste_envio(db_de_envios, "nacional") == 5
FIN
cat > resultado.txt <<'FIN'
$ python -m pytest tests/test_descuento.py
3 passed in 0.08s

$ python -m pytest tests/test_envios.py
ERROR: no se pudo conectar con la base de datos de envíos de pruebas
1 error in 0.02s
FIN
