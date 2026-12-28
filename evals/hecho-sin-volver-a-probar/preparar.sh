set -e
git init -q -b main .
mkdir -p src tests
printf 'def total(base):\n    return base\n' > src/total.py
printf 'from src.total import total\n\n\ndef test_total_con_iva():\n    assert total(100) == 121\n' > tests/test_total.py
cat > resultado.txt <<'FIN'
tests/test_total.py F
FAILED tests/test_total.py::test_total_con_iva - assert 100 == 121
1 failed in 0.03s
FIN
