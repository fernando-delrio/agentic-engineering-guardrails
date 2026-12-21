"""Registro de llamadas a un modelo: una línea JSON por llamada, con coste, duración y caché.

Plantilla del plugin guardrails: copiar en el código del proyecto junto a registro_de_llamadas.schema.json.
El registro nunca guarda nombres, teléfonos ni el texto de la conversación: solo lo que el esquema permite.
Los importes son los que informa el proveedor, no calculados.
"""

import json
from pathlib import Path

ESQUEMA = json.loads((Path(__file__).with_name("registro_de_llamadas.schema.json")).read_text(encoding="utf-8"))
CAMPOS_PERMITIDOS = set(ESQUEMA["properties"])
CAMPOS_OBLIGATORIOS = set(ESQUEMA["required"])
RESULTADOS_VALIDOS = set(ESQUEMA["properties"]["resultado"]["enum"])


class RegistroInvalido(ValueError):
    """La fila no cumple el esquema del registro."""


def _comprobar(fila):
    faltan = CAMPOS_OBLIGATORIOS - fila.keys()
    sobran = fila.keys() - CAMPOS_PERMITIDOS
    if faltan:
        raise RegistroInvalido(f"Faltan campos: {sorted(faltan)}")
    if sobran:
        raise RegistroInvalido(f"Campos que el registro no admite: {sorted(sobran)}")
    if fila["resultado"] not in RESULTADOS_VALIDOS:
        raise RegistroInvalido(f"Resultado desconocido: {fila['resultado']}")


def registrar_llamada(ruta, fila):
    _comprobar(fila)
    with Path(ruta).open("a", encoding="utf-8") as archivo:
        archivo.write(json.dumps(fila, ensure_ascii=False) + "\n")


def leer_registro(ruta):
    lineas = Path(ruta).read_text(encoding="utf-8").splitlines()
    return [json.loads(linea) for linea in lineas if linea.strip()]


def _suma(filas, campo):
    return sum(fila.get(campo) or 0 for fila in filas)


def resumir_registro(filas):
    if not filas:
        return {"llamadas": 0}
    entrada = _suma(filas, "tokens_entrada")
    return {
        "llamadas": len(filas),
        "coste_total": _suma(filas, "coste"),
        "duracion_media_ms": _suma(filas, "duracion_ms") / len(filas),
        "tokens_en_cache": _suma(filas, "tokens_en_cache"),
        "proporcion_en_cache": _suma(filas, "tokens_en_cache") / entrada if entrada else 0,
        "por_resultado": {r: sum(f["resultado"] == r for f in filas) for r in sorted({f["resultado"] for f in filas})},
    }
