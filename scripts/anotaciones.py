"""Anotaciones de trazas: la persona lee una línea que señala trazas.py, escribe el primer error y le pone un modo.

Uso: python anotaciones.py [ruta]                                    modos de fallo contados y patrones sin leer
     python anotaciones.py [ruta] --modos                            modos de MAST para empezar y los ya usados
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
MILISEGUNDOS_POR_DIA = 24 * 60 * 60 * MILISEGUNDOS
DIAS_DE_VIGENCIA = 30
MAX_LECCIONES = 3
HECHO, NO_HECHO = 0, 1

# Taxonomía MAST (Cemri y otros, arXiv 2503.13657): 14 modos en 3 categorías, con acuerdo alto entre personas.
# Se ofrecen para empezar; un modo propio sigue valiendo, como pide la codificación abierta.
MODOS_DE_MAST = {
    "desobedece-la-tarea": ("FM-1.1", "No hace lo que pide la tarea"),
    "desobedece-su-papel": ("FM-1.2", "Se sale del papel que tiene asignado"),
    "repite-pasos": ("FM-1.3", "Repite pasos que ya había hecho"),
    "pierde-el-historial": ("FM-1.4", "Pierde lo que ya se había hablado"),
    "no-sabe-cuando-parar": ("FM-1.5", "No sabe cuándo ha terminado"),
    "reinicia-la-conversacion": ("FM-2.1", "Empieza de cero sin motivo"),
    "no-pide-aclaracion": ("FM-2.2", "No pregunta cuando algo es ambiguo"),
    "se-desvia-de-la-tarea": ("FM-2.3", "Se va a otra cosa distinta de la tarea"),
    "oculta-informacion": ("FM-2.4", "No pasa a otro agente lo que necesita"),
    "ignora-a-otro-agente": ("FM-2.5", "No tiene en cuenta lo que aporta otro agente"),
    "dice-una-cosa-y-hace-otra": ("FM-2.6", "Lo que razona no coincide con lo que hace"),
    "termina-antes-de-tiempo": ("FM-3.1", "Da la tarea por acabada antes de tiempo"),
    "no-verifica": ("FM-3.2", "No comprueba el resultado, o lo comprueba a medias"),
    "verifica-mal": ("FM-3.3", "Comprueba, pero la comprobación está mal"),
}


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


def error_del_modo(modo):
    if not MODO_VALIDO.fullmatch(modo) or len(modo) > MAX_CARACTERES_DEL_MODO:
        return f"El modo es una etiqueta corta en minúsculas y con guiones (como mucho {MAX_CARACTERES_DEL_MODO} caracteres)."
    return ""


def _error_de_la_anotacion(anotacion, anotadas):
    if not anotacion["persona"]:
        return "Falta --persona: anota quien ha leído la línea."
    if error_del_modo(anotacion["modo"]):
        return error_del_modo(anotacion["modo"])
    if not MIN_CARACTERES_DEL_ERROR <= len(anotacion["primer_error"]) <= MAX_CARACTERES_DEL_ERROR:
        return f"El primer error se cuenta en una frase de {MIN_CARACTERES_DEL_ERROR} a {MAX_CARACTERES_DEL_ERROR} caracteres."
    if anotacion["referencia"] in anotadas:
        return f"La línea {anotacion['referencia']} ya está anotada."
    return ""


def _aviso_del_modo(modo, usados):
    if modo in MODOS_DE_MAST:
        return f" Es el modo {MODOS_DE_MAST[modo][0]} de MAST."
    if modo in usados:
        return ""
    return " Es un modo nuevo: si encaja uno de MAST, --modos los lista."


def anotar(raiz, anotacion):
    previas = leer_anotaciones(raiz)
    anotadas = {anotada["referencia"] for anotada in previas}
    error = _error_de_la_anotacion(anotacion, anotadas)
    if error:
        return Respuesta(NO_HECHO, error)
    senal = next((s for s in trazas.leer_senales(raiz) if s.referencia == anotacion["referencia"]), None)
    if not senal:
        return Respuesta(NO_HECHO, f"{anotacion['referencia']} no es ninguna señal de las trazas de este proyecto.")
    _guardar(raiz, {"ts": int(time.time() * MILISEGUNDOS), "clave": trazas.clave_de(senal), **anotacion})
    aviso = _aviso_del_modo(anotacion["modo"], {anotada["modo"] for anotada in previas})
    return Respuesta(HECHO, f"Anotada {anotacion['referencia']} como «{anotacion['modo']}».{aviso}")


def contar_modos(raiz):
    anotadas = leer_anotaciones(raiz)
    veces = Counter(anotada["modo"] for anotada in anotadas)
    claves = {modo: sorted({a["clave"] for a in anotadas if a["modo"] == modo}) for modo in veces}
    return [Modo(modo, cuantas, claves[modo]) for modo, cuantas in veces.most_common()]


def patrones_sin_anotar(raiz):
    anotadas = {anotada["clave"] for anotada in leer_anotaciones(raiz)}
    return [patron.clave for patron in trazas.agrupar(trazas.leer_senales(raiz)) if patron.clave not in anotadas]


def modo_mas_anotado(anotadas, clave):
    veces = Counter(anotada["modo"] for anotada in anotadas if anotada["clave"] == clave)
    return next(iter(veces.most_common(1)), ("", 0))[0]


def modo_principal(raiz, clave):
    return modo_mas_anotado(leer_anotaciones(raiz), clave)


def _leccion(modo, del_modo):
    ultima = max(del_modo, key=lambda anotada: anotada["ts"])
    return {"modo": modo, "veces": len(del_modo), "frase": ultima["primer_error"][:MAX_CARACTERES_DEL_ERROR]}


def _anotadas_del_modo(anotadas, modo):
    return [anotada for anotada in anotadas if anotada["modo"] == modo]


# La misma regla que hooks/lecciones.js, para enseñarlas en el panel: una prueba comprueba que coinciden.
def lecciones_vigentes(raiz):
    limite = time.time() * MILISEGUNDOS - DIAS_DE_VIGENCIA * MILISEGUNDOS_POR_DIA
    recientes = [anotada for anotada in leer_anotaciones(raiz) if anotada["ts"] >= limite]
    modos = dict.fromkeys(anotada["modo"] for anotada in recientes)
    lecciones = [_leccion(modo, _anotadas_del_modo(recientes, modo)) for modo in modos]
    return sorted(lecciones, key=lambda leccion: -leccion["veces"])[:MAX_LECCIONES]


def _aviso_de_pendientes(sin_anotar):
    if not sin_anotar:
        return []
    return [f"Patrones que nadie ha leído todavía: {', '.join(sin_anotar)}."]


def _etiqueta_de_mast(modo):
    if modo not in MODOS_DE_MAST:
        return ""
    return f" [MAST {MODOS_DE_MAST[modo][0]}]"


def _modos_ya_usados(raiz):
    usados = [f"{modo.veces:>3}  {modo.modo}" for modo in contar_modos(raiz)]
    if not usados:
        return []
    return ["", "Ya usados en este proyecto:", *usados]


def _linea_del_modo(modo):
    return f"{modo.veces:>3}  {modo.modo}{_etiqueta_de_mast(modo.modo)}  ({', '.join(modo.claves)})"


def listar_modos(raiz):
    de_mast = [f"{codigo}  {modo}  {descripcion}" for modo, (codigo, descripcion) in MODOS_DE_MAST.items()]
    return Respuesta(HECHO, "\n".join(["Modos de MAST para empezar:", *de_mast, *_modos_ya_usados(raiz)]))


def resumir(raiz):
    modos = contar_modos(raiz)
    lineas = [_linea_del_modo(modo) for modo in modos]
    cabecera = f"{len(modos)} modos de fallo en {len(leer_anotaciones(raiz))} líneas anotadas."
    return Respuesta(HECHO, "\n".join([cabecera, *lineas, *_aviso_de_pendientes(patrones_sin_anotar(raiz))]))


def leer_argumentos(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("ruta", nargs="?", default=".")
    lector.add_argument("--anotar", metavar="SESION:LINEA")
    lector.add_argument("--modo", default="")
    lector.add_argument("--primer-error", default="", dest="primer_error")
    lector.add_argument("--persona", default="")
    lector.add_argument("--modos", action="store_true")
    return lector.parse_args(argumentos)


def decidir(raiz, opciones):
    if opciones.modos and opciones.anotar:
        return Respuesta(NO_HECHO, "--modos solo lista: anota en otra orden, sin --modos.")
    if opciones.modos:
        return listar_modos(raiz)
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
