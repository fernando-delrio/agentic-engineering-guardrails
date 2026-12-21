"""Convierte cada fallo real en una comprobación: una entrada sin ella no se puede dar por cerrada.

Plantilla del plugin guardrails: copiar en tests/ y ajustar RAIZ si hace falta. Comprueba que cada
entrada de ERRORES_APRENDIDOS.md lleva el campo «Comprobación:» y que lo que cita existe.
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
REGISTRO = RAIZ / "ERRORES_APRENDIDOS.md"
CAMPO = re.compile(r"\*\*Comprobaci[oó]n:\*\*\s*(.+)")
REFERENCIA = re.compile(r"`([^`]+)`")
BLOQUE_DE_CODIGO = re.compile(r"```.*?```", re.DOTALL)
ENTRADA_CON_FECHA = re.compile(r"\n(?=## \d{1,2}/\d{1,2}/\d{4})")
TITULO_CON_FECHA = re.compile(r"## \d{1,2}/\d{1,2}/\d{4}")
SEPARADOR_DE_PRUEBA = "::"
EXTENSIONES_DE_ARCHIVO = re.compile(r"\.(py|ts|tsx|js|css|md|toml|json|yml|yaml|sh|txt|ini)$")
NO_AUTOMATIZABLE = "no automatizable"
PENDIENTE = "pendiente"
MIN_CARACTERES_DE_MOTIVO = 8


def _entradas():
    sin_ejemplos = BLOQUE_DE_CODIGO.sub("", REGISTRO.read_text(encoding="utf-8"))
    partes = ENTRADA_CON_FECHA.split(sin_ejemplos)
    return [parte for parte in partes if TITULO_CON_FECHA.match(parte)]


def _titulo(entrada):
    return entrada.split("\n", 1)[0]


def _valor_del_campo(entrada):
    campo = CAMPO.search(entrada)
    if not campo:
        return None
    return campo.group(1).strip()


def _es_valida_sin_ruta(valor):
    if valor.lower().startswith(PENDIENTE):
        return True
    if not valor.lower().startswith(NO_AUTOMATIZABLE):
        return False
    return len(valor[len(NO_AUTOMATIZABLE) :].strip(" -—:")) >= MIN_CARACTERES_DE_MOTIVO


def _parece_una_ruta(referencia):
    archivo = referencia.split(SEPARADOR_DE_PRUEBA)[0]
    if " " in archivo:
        return False
    return "/" in archivo or bool(EXTENSIONES_DE_ARCHIVO.search(archivo))


def _referencias_a_archivos(valor):
    return [r for r in REFERENCIA.findall(valor) if _parece_una_ruta(r)]


def _existe(referencia):
    archivo, _, prueba = referencia.partition(SEPARADOR_DE_PRUEBA)
    ruta = RAIZ / archivo
    if not ruta.exists():
        return False
    return not prueba or prueba in ruta.read_text(encoding="utf-8")


def _existen(referencias):
    return bool(referencias) and all(_existe(referencia) for referencia in referencias)


def _es_valida(valor):
    return _es_valida_sin_ruta(valor) or _existen(_referencias_a_archivos(valor))


def test_cada_fallo_aprendido_tiene_el_campo_de_comprobacion():
    sin_campo = [_titulo(e) for e in _entradas() if _valor_del_campo(e) is None]
    assert sin_campo == [], f"Entradas sin «Comprobación:»: {sin_campo}"


def test_cada_comprobacion_cita_algo_que_existe_o_explica_por_que_no():
    con_campo = [(e, _valor_del_campo(e)) for e in _entradas()]
    invalidas = [_titulo(e) for e, valor in con_campo if valor and not _es_valida(valor)]
    assert invalidas == [], f"Comprobaciones que no existen o sin motivo: {invalidas}"
