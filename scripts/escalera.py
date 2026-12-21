"""Muestra en qué escalón está cada regla de AGENTS.md: prosa, documentada o mecánica. Solo biblioteca estándar.

Uso: python escalera.py [ruta_del_repositorio] [--json]
Una regla que solo vive en texto depende de que alguien la lea; una con prueba, linter, hook o CI se cumple sola.
Es informativo: siempre sale con el código 0. Los escalones salen de lo que la regla cita, no de leer el código.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple

PROSA, DOCUMENTADA, MECANICA = "prosa", "documentada", "mecánica"
SUBIR, RECORTAR = "subir", "recortar"
MIN_CARACTERES_DE_REGLA = 20
LARGO_RECORTABLE = 110
CARACTERES_DEL_EXTRACTO = 90
BLOQUE_DE_CODIGO = re.compile(r"```.*?```", re.DOTALL)
REFERENCIA = re.compile(r"`([^`\s]+)`")
PARECE_UNA_RUTA = re.compile(r"/|\.(py|ts|tsx|js|css|md|toml|json|yml|yaml|sh|txt|ini)$")
RUTA_MECANICA = re.compile(
    r"(^|/)(tests?/|test_)|\.(test|spec)\.|\.githooks|\.github/|eslint|ruff|pyproject|(^|/)hooks/|settings|\.guardrails"
)
TEXTO_MECANICO = re.compile(r"hacen? cumplir|la vigila|lo vigila|se comprueba|se ejecuta sola", re.IGNORECASE)
PALABRA_ABSOLUTA = re.compile(r"\b(nunca|siempre|no|sin|solo|máximo|ningún|ninguna)\b", re.IGNORECASE)


class Regla(NamedTuple):
    texto: str
    escalon: str
    accion: str


def _sin_ejemplos(texto):
    return BLOQUE_DE_CODIGO.sub("", texto)


def _vinetas(texto):
    lineas = _sin_ejemplos(texto).splitlines()
    reglas = [linea[2:].strip() for linea in lineas if linea.startswith(("- ", "* "))]
    return [regla for regla in reglas if len(regla) >= MIN_CARACTERES_DE_REGLA]


def _rutas_citadas(regla):
    return [referencia for referencia in REFERENCIA.findall(regla) if PARECE_UNA_RUTA.search(referencia)]


def _es_mecanica(regla, rutas):
    if TEXTO_MECANICO.search(regla):
        return True
    return any(RUTA_MECANICA.search(ruta.lower()) for ruta in rutas)


def clasificar_escalon(regla):
    rutas = _rutas_citadas(regla)
    if _es_mecanica(regla, rutas):
        return MECANICA
    if rutas:
        return DOCUMENTADA
    return PROSA


def proponer_accion(regla, escalon):
    if escalon == MECANICA and len(regla) > LARGO_RECORTABLE:
        return RECORTAR
    if escalon == PROSA and PALABRA_ABSOLUTA.search(regla):
        return SUBIR
    return ""


def describir_regla(texto):
    escalon = clasificar_escalon(texto)
    return Regla(texto, escalon, proponer_accion(texto, escalon))


def leer_reglas(raiz):
    documento = raiz / "AGENTS.md"
    if not documento.exists():
        return []
    return [describir_regla(texto) for texto in _vinetas(documento.read_text(encoding="utf-8"))]


def contar_escalones(reglas):
    return {escalon: sum(regla.escalon == escalon for regla in reglas) for escalon in (MECANICA, DOCUMENTADA, PROSA)}


def _extracto(texto):
    if len(texto) <= CARACTERES_DEL_EXTRACTO:
        return texto
    return texto[:CARACTERES_DEL_EXTRACTO].rstrip() + "…"


def _imprimir_grupo(titulo, reglas):
    if not reglas:
        return
    print(f"\n{titulo} ({len(reglas)}):")
    for regla in reglas:
        print(f"  - {_extracto(regla.texto)}")


def imprimir_escalera(reglas):
    if not reglas:
        print("Sin AGENTS.md o sin reglas en viñetas: no hay escalera que medir.")
        return
    cuentas = contar_escalones(reglas)
    print(f"{len(reglas)} reglas: {cuentas[MECANICA]} mecánicas, {cuentas[DOCUMENTADA]} documentadas, {cuentas[PROSA]} solo prosa.")
    _imprimir_grupo("Candidatas a subir: solo prosa y con palabra absoluta, se pueden comprobar con una prueba, linter o hook", [r for r in reglas if r.accion == SUBIR])
    _imprimir_grupo("Candidatas a recortar: ya hay comprobación mecánica y el texto es largo", [r for r in reglas if r.accion == RECORTAR])
    print("\nHeurística: el escalón sale de lo que la regla cita, no de leer el código. Revisa cada candidata antes de cambiarla.")


def leer_argumentos(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("ruta", nargs="?", default=".")
    lector.add_argument("--json", action="store_true", dest="como_json")
    return lector.parse_args(argumentos)


def main(argumentos):
    opciones = leer_argumentos(argumentos)
    reglas = leer_reglas(Path(opciones.ruta).resolve())
    if opciones.como_json:
        print(json.dumps([regla._asdict() for regla in reglas], ensure_ascii=False, indent=2))
        return 0
    imprimir_escalera(reglas)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
