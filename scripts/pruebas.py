"""Ejecuta cada módulo de tests/ en su propio proceso y a la vez. Uso: python scripts/pruebas.py"""

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PROCESOS_A_LA_VEZ = 4


def ejecutar(modulo):
    orden = [sys.executable, "-X", "utf8", "-m", "unittest", f"tests.{modulo.stem}"]
    proceso = subprocess.run(orden, cwd=RAIZ, capture_output=True, encoding="utf-8", errors="replace")
    return modulo.stem, proceso.returncode, proceso.stderr


def main():
    modulos = sorted((RAIZ / "tests").glob("test_*.py"))
    with ThreadPoolExecutor(PROCESOS_A_LA_VEZ) as ejecutor:
        resultados = list(ejecutor.map(ejecutar, modulos))
    for nombre, codigo, informe in resultados:
        cuenta = next((linea for linea in informe.splitlines() if linea.startswith("Ran ")), "no arrancó")
        print(f"{nombre}: {cuenta}")
        if codigo:
            print(informe)
    return int(any(codigo for _, codigo, _ in resultados))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
