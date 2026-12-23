"""Lo que aprende el arnés, para el panel: cada patrón de las trazas con su estado, de «sin leer» a «aprendido».

Junta trazas.py (qué se repite), anotaciones.py (qué leyó la persona y qué lecciones entran en la sesión siguiente) y
mejorar.py (si una mejora por trazas se está midiendo o ya se conservó). Como trazas.py, no saca nada del contenido de
las transcripciones. Solo biblioteca estándar.
"""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anotaciones  # noqa: E402
import mejorar  # noqa: E402
import trazas  # noqa: E402

SIN_LEER, ANOTADO, LECCION, EN_MEDIDA, APRENDIDO = "sin_leer", "anotado", "leccion", "en_medida", "aprendido"
MAX_PATRONES_MOSTRADOS = 12


def _decisiones_por_clave(raiz):
    decisiones = mejorar.ultimas_decisiones(mejorar.leer_registro(raiz)).values()
    return {decision["clave"]: decision["accion"] for decision in decisiones if decision["origen"] == mejorar.TRAZA}


def _modo_por_clave(anotadas):
    claves = dict.fromkeys(anotada["clave"] for anotada in anotadas)
    return {clave: anotaciones.modo_mas_anotado(anotadas, clave) for clave in claves}


# De más a menos avanzado: gana el primero que se cumple.
ESTADOS = (
    (APRENDIDO, lambda contexto, clave: contexto["decisiones"].get(clave) == mejorar.CONSERVADA),
    (EN_MEDIDA, lambda contexto, clave: contexto["decisiones"].get(clave) == mejorar.EMPEZADA),
    (LECCION, lambda contexto, clave: contexto["modos"].get(clave) in contexto["lecciones"]),
    (ANOTADO, lambda contexto, clave: clave in contexto["modos"]),
)


def estado_de(contexto, clave):
    return next((estado for estado, se_cumple in ESTADOS if se_cumple(contexto, clave)), SIN_LEER)


def _fila(patron, contexto):
    del_patron = {"clave": patron.clave, "destino": patron.destino, "veces": patron.veces, "sesiones": patron.sesiones}
    return {**del_patron, "modo": contexto["modos"].get(patron.clave, ""), "estado": estado_de(contexto, patron.clave)}


def _resumir(senales, patrones, contexto):
    estados = Counter(estado_de(contexto, patron.clave) for patron in patrones)
    return {
        "senales": len(senales),
        "sesiones": len({senal.sesion for senal in senales}),
        "patrones": len(patrones),
        "leidos": len(patrones) - estados[SIN_LEER],
        "lecciones": len(contexto["lecciones"]),
        "aprendidos": estados[APRENDIDO],
    }


def calcular(raiz):
    senales = trazas.leer_senales(raiz)
    patrones = trazas.agrupar(senales)
    lecciones = anotaciones.lecciones_vigentes(raiz)
    contexto = {
        "decisiones": _decisiones_por_clave(raiz),
        "modos": _modo_por_clave(anotaciones.leer_anotaciones(raiz)),
        "lecciones": {leccion["modo"] for leccion in lecciones},
    }
    return {
        "resumen": _resumir(senales, patrones, contexto),
        "patrones": [_fila(patron, contexto) for patron in patrones[:MAX_PATRONES_MOSTRADOS]],
        "lecciones": lecciones,
    }
