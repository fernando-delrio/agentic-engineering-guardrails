"""Lee y escribe .guardrails/eventos.jsonl según el contrato de hooks/evento.schema.json. Solo biblioteca estándar."""

import hashlib
import json
import time
from pathlib import Path

EVENTOS = Path(".guardrails") / "eventos.jsonl"
CONTRATO = json.loads((Path(__file__).resolve().parents[1] / "hooks" / "evento.schema.json").read_text(encoding="utf-8"))["$defs"]
VERSION_DEL_CONTRATO = 1
PRINCIPAL = "principal"
MAX_EVENTOS_LEIDOS = 5000
MILISEGUNDOS = 1000
CARACTERES_DEL_ID = 8
TIPOS = {"string": str, "integer": int, "number": (int, float)}


def _cumple_el_campo(campo, valor):
    if campo is None or not isinstance(valor, TIPOS[campo["type"]]):
        return False
    if "enum" in campo and valor not in campo["enum"]:
        return False
    return "maxLength" not in campo or len(valor) <= campo["maxLength"]


def cumple_el_contrato(evento):
    if not isinstance(evento, dict) or evento.get("tipo") not in CONTRATO or evento["tipo"] == "comun":
        return False
    comun, propio = CONTRATO["comun"], CONTRATO[evento["tipo"]]
    campos = {**propio["properties"], **comun["properties"]}
    if any(nombre not in evento for nombre in comun["required"] + propio["required"]):
        return False
    return all(_cumple_el_campo(campos.get(nombre), valor) for nombre, valor in evento.items())


def _leer_linea(linea):
    try:
        evento = json.loads(linea)
    except ValueError:
        return None
    if cumple_el_contrato(evento):
        return evento
    return None


def leer_eventos(raiz):
    ruta = raiz / EVENTOS
    if not ruta.exists():
        return []
    lineas = ruta.read_text(encoding="utf-8").splitlines()[-MAX_EVENTOS_LEIDOS:]
    return [evento for evento in map(_leer_linea, lineas) if evento]


def anotar_evento(raiz, tipo, datos):
    comun = {"v": VERSION_DEL_CONTRATO, "ts": int(time.time() * MILISEGUNDOS), "sesion": "", "agente": PRINCIPAL, "agente_id": ""}
    evento = {**comun, "tipo": tipo, **datos}
    if not cumple_el_contrato(evento):
        raise ValueError(f"El evento {tipo} no cumple hooks/evento.schema.json")
    ruta = raiz / EVENTOS
    ruta.parent.mkdir(exist_ok=True)
    with ruta.open("a", encoding="utf-8", newline="\n") as archivo:
        archivo.write(json.dumps(evento, ensure_ascii=False) + "\n")


def identificar_fallo(titulo):
    return hashlib.sha256(titulo.encode()).hexdigest()[:CARACTERES_DEL_ID]
