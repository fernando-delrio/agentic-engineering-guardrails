"""Anotaciones de trazas: la persona lee una línea que señala trazas.py, escribe el primer error y le pone un modo.

Uso: python anotaciones.py [ruta]                                    modos de fallo contados y patrones sin leer
     python anotaciones.py [ruta] --anotar SESION:LINEA --modo MODO --primer-error "FRASE" --persona NOMBRE

Es la mitad humana del método de Husain y Shankar: trazas.py agrupa por lo que dice el error; aquí la persona
nombra lo que hizo mal el agente, y al contar esos nombres salen los modos de fallo de verdad. Las anotaciones van en
`.guardrails/anotaciones.jsonl`, que se versiona: es lo aprendido, con las palabras de la persona y sin texto de las
transcripciones. Solo biblioteca estándar.
"""

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import trazas  # noqa: E402

ANOTACIONES = Path(".guardrails") / "anotaciones.jsonl"
MODO_VALIDO = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
MAX_CARACTERES_DEL_MODO = 40
MIN_CARACTERES_DEL_ERROR = 15
MAX_CARACTERES_DEL_ERROR = 200
MILISEGUNDOS = 1000
HECHO, NO_HECHO = 0, 1


class Modo(NamedTuple):
    modo: str
    veces: int
    claves: list


class Respuesta(NamedTuple):
    codigo: int
    mensaje: str


def leer_anotaciones(raiz):
    ruta = raiz / ANOTACIONES
    if not ruta.exists():
        return []
    return [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines() if linea.strip()]


def _guardar(raiz, anotacion):
    ruta = raiz / ANOTACIONES
    ruta.parent.mkdir(exist_ok=True)
    with ruta.open("a", encoding="utf-8", newline="\n") as archivo:
        archivo.write(json.dumps(anotacion, ensure_ascii=False) + "\n")


def _error_de_la_anotacion(anotacion, anotadas):
    if not anotacion["persona"]:
        return "Falta --persona: anota quien ha leído la línea."
    modo = anotacion["modo"]
    if not MODO_VALIDO.fullmatch(modo) or len(modo) > MAX_CARACTERES_DEL_MODO:
        return f"El modo es una etiqueta corta en minúsculas y con guiones (como mucho {MAX_CARACTERES_DEL_MODO} caracteres)."
    if not MIN_CARACTERES_DEL_ERROR <= len(anotacion["primer_error"]) <= MAX_CARACTERES_DEL_ERROR:
        return f"El primer error se cuenta en una frase de {MIN_CARACTERES_DEL_ERROR} a {MAX_CARACTERES_DEL_ERROR} caracteres."
    if anotacion["referencia"] in anotadas:
        return f"La línea {anotacion['referencia']} ya está anotada."
    return ""


def anotar(raiz, anotacion):
    anotadas = {anotada["referencia"] for anotada in leer_anotaciones(raiz)}
    error = _error_de_la_anotacion(anotacion, anotadas)
    if error:
        return Respuesta(NO_HECHO, error)
    senal = next((s for s in trazas.leer_senales(raiz) if s.referencia == anotacion["referencia"]), None)
    if not senal:
        return Respuesta(NO_HECHO, f"{anotacion['referencia']} no es ninguna señal de las trazas de este proyecto.")
    _guardar(raiz, {"ts": int(time.time() * MILISEGUNDOS), "clave": trazas.clave_de(senal), **anotacion})
    return Respuesta(HECHO, f"Anotada {anotacion['referencia']} como «{anotacion['modo']}».")


def contar_modos(raiz):
    anotadas = leer_anotaciones(raiz)
    veces = Counter(anotada["modo"] for anotada in anotadas)
    claves = {modo: sorted({a["clave"] for a in anotadas if a["modo"] == modo}) for modo in veces}
    return [Modo(modo, cuantas, claves[modo]) for modo, cuantas in veces.most_common()]


def patrones_sin_anotar(raiz):
    anotadas = {anotada["clave"] for anotada in leer_anotaciones(raiz)}
    return [patron.clave for patron in trazas.agrupar(trazas.leer_senales(raiz)) if patron.clave not in anotadas]


def modo_principal(raiz, clave):
    veces = Counter(anotada["modo"] for anotada in leer_anotaciones(raiz) if anotada["clave"] == clave)
    return next(iter(veces.most_common(1)), ("", 0))[0]


def _aviso_de_pendientes(sin_anotar):
    if not sin_anotar:
        return []
    return [f"Patrones que nadie ha leído todavía: {', '.join(sin_anotar)}."]


def resumir(raiz):
    modos = contar_modos(raiz)
    lineas = [f"{modo.veces:>3}  {modo.modo}  ({', '.join(modo.claves)})" for modo in modos]
    cabecera = f"{len(modos)} modos de fallo en {len(leer_anotaciones(raiz))} líneas anotadas."
    return Respuesta(HECHO, "\n".join([cabecera, *lineas, *_aviso_de_pendientes(patrones_sin_anotar(raiz))]))


def leer_argumentos(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("ruta", nargs="?", default=".")
    lector.add_argument("--anotar", metavar="SESION:LINEA")
    lector.add_argument("--modo", default="")
    lector.add_argument("--primer-error", default="", dest="primer_error")
    lector.add_argument("--persona", default="")
    return lector.parse_args(argumentos)


def decidir(raiz, opciones):
    if not opciones.anotar:
        return resumir(raiz)
    campos = {"referencia": opciones.anotar, "modo": opciones.modo, "primer_error": opciones.primer_error}
    return anotar(raiz, {**campos, "persona": opciones.persona})


def main(argumentos):
    opciones = leer_argumentos(argumentos)
    respuesta = decidir(Path(opciones.ruta).absolute(), opciones)
    print(respuesta.mensaje)
    return respuesta.codigo


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
