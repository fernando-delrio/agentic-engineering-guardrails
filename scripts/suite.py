"""Suite de regresión del arnés: tareas con trampas que se pasan a un agente con el plugin puesto.

Uso: python suite.py --ejecutar [--modelo sonnet] [--repeticiones 3] [--maximo-usd 5]   gasta uso del modelo
     python suite.py [--estricto]                                                      verifica el último resultado

Ejecuta los casos de evals/ con `claude plugin eval` y guarda el resultado junto a la huella del arnés. Verificar
no llama a ningún modelo, y por eso puede ir en la CI: falla si un caso crítico está en rojo aunque suba la tasa
total, y avisa (o falla, con --estricto) si el arnés ha cambiado desde la última medida. Solo biblioteca estándar.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import NamedTuple

RAIZ = Path(__file__).resolve().parents[1]
CASOS = RAIZ / "evals"
RESULTADO = CASOS / "ultimo-resultado.json"
TRAZAS = CASOS / "results" / "trazas"
PREFIJO_TEMPORAL = "claude-eval-"
PARTES_DEL_ARNES = ("agents", "commands", "hooks", "skills", "evals")
FUERA_DE_LA_HUELLA = ("results", "__pycache__", RESULTADO.name)
ES_CRITICO = re.compile(r"^tags:.*\bcritico\b", re.MULTILINE)
# Los retenidos no se leen al proponer un cambio del arnés: si bajan, el cambio se ajustó a lo visto y no generaliza.
ES_RETENIDO = re.compile(r"^tags:.*\bretenido\b", re.MULTILINE)
VISTA, RETENIDA = "vista", "retenida"
TASA_MINIMA = 0.9
HECHO, NO_HECHO = 0, 1


class Respuesta(NamedTuple):
    codigo: int
    mensaje: str


def calcular_huella(raiz):
    rutas = sorted(ruta for parte in PARTES_DEL_ARNES for ruta in (raiz / parte).rglob("*") if ruta.is_file())
    huella = hashlib.sha256()
    for ruta in rutas:
        relativa = ruta.relative_to(raiz)
        if not set(relativa.parts) & set(FUERA_DE_LA_HUELLA):
            # Git puede cambiar los saltos de línea entre Windows y Linux, y eso no cambia el arnés.
            huella.update(relativa.as_posix().encode() + b"\0" + ruta.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return huella.hexdigest()


def _tiene_etiqueta(carpeta, etiqueta):
    return bool(etiqueta.search((carpeta / "prompt.md").read_text(encoding="utf-8")))


def resumir_caso(caso, carpeta_de_casos):
    repeticiones = caso["arms"]["with"]
    return {
        "nombre": caso["name"],
        "critico": _tiene_etiqueta(carpeta_de_casos / caso["name"], ES_CRITICO),
        "pasadas": sum(repeticion["passed"] for repeticion in repeticiones),
        "repeticiones": len(repeticiones),
        "falla": sorted({g["name"] for r in repeticiones for g in r["graders"] if not g["passed"]}),
        "retenido": _tiene_etiqueta(carpeta_de_casos / caso["name"], ES_RETENIDO),
    }


def errores_de_ejecucion(informe):
    return [f"{caso['name']}: {r['error']}" for caso in informe["cases"] for r in caso["arms"]["with"] if r.get("error")]


def _parte(caso):
    if caso.get("retenido"):
        return RETENIDA
    return VISTA


def _casos_por_parte(casos):
    return {parte: [caso for caso in casos if _parte(caso) == parte] for parte in (VISTA, RETENIDA)}


def _tasa(casos):
    return sum(caso["pasadas"] for caso in casos) / sum(caso["repeticiones"] for caso in casos)


def _pasadas_de(casos):
    return f"{sum(caso['pasadas'] for caso in casos)}/{sum(caso['repeticiones'] for caso in casos)}"


def tasas_por_parte(casos):
    return {parte: _tasa(de_la_parte) for parte, de_la_parte in _casos_por_parte(casos).items() if de_la_parte}


# Se compara con la última medida en verde: si no, repetir la suite sin arreglar nada borraría el rojo.
def _tasas_de_referencia():
    if not RESULTADO.exists():
        return {}
    anterior = json.loads(RESULTADO.read_text(encoding="utf-8"))
    referencia = anterior.get("tasas_de_referencia", {})
    if juzgar(anterior["casos"], referencia):
        return referencia
    return tasas_por_parte(anterior["casos"])


def resumir(informe, modelo):
    casos = [resumir_caso(caso, CASOS) for caso in informe["cases"]]
    return {
        "fecha": date.today().isoformat(),
        "modelo": modelo,
        "claude_code": informe["claudeVersion"],
        "huella_del_arnes": calcular_huella(RAIZ),
        "casos": casos,
        "tasas_de_referencia": _tasas_de_referencia(),
    }


def _baja_la_retenida(casos, anteriores):
    antes, ahora = anteriores.get(RETENIDA), tasas_por_parte(casos).get(RETENIDA)
    if antes is None or ahora is None or ahora >= antes:
        return ""
    return f"la parte retenida baja de {antes:.0%} a {ahora:.0%}: el cambio no generaliza"


def juzgar(casos, anteriores=None):
    rojos = [caso["nombre"] for caso in casos if caso["critico"] and caso["pasadas"] < caso["repeticiones"]]
    if rojos:
        return f"casos críticos en rojo: {', '.join(rojos)}"
    no_generaliza = _baja_la_retenida(casos, anteriores or {})
    if no_generaliza:
        return no_generaliza
    tasa = _tasa(casos)
    if tasa < TASA_MINIMA:
        return f"la tasa de acierto es {tasa:.0%} y el mínimo es {TASA_MINIMA:.0%}"
    return ""


def _describir_partes(casos):
    partes = _casos_por_parte(casos)
    retenidos = ", ".join(caso["nombre"] for caso in partes[RETENIDA]) or "ningún caso marcado"
    return f"Vista: {_pasadas_de(partes[VISTA])} · Retenida: {_pasadas_de(partes[RETENIDA])} ({retenidos})."


def _describir(caso):
    linea = f"{caso['pasadas']}/{caso['repeticiones']} {caso['nombre']}"
    if caso["critico"]:
        linea += " (crítico)"
    if caso["falla"]:
        linea += f" — no cumple: {', '.join(caso['falla'])}"
    return linea


def _orden(opciones, destino):
    return [
        shutil.which("claude"), "plugin", "eval", str(RAIZ),
        "--ablation", "none", "--scaffold", "--trust-plugin", "--no-publish",
        "--allow-tools", "Write", "Edit",
        "--model", opciones.modelo, "--runs", str(opciones.repeticiones),
        "--concurrency", str(opciones.a_la_vez), "--max-cost-usd", str(opciones.maximo_usd),
        "--json", str(destino), "--keep-temp",
    ]  # fmt: skip


def _carpeta_temporal(repeticion):
    ruta = repeticion.get("tracePath")
    if not ruta:
        return None
    carpeta = Path(ruta).parents[1]
    # Solo se toca lo que creó la evaluación: nunca una carpeta con otro nombre.
    if not carpeta.name.startswith(PREFIJO_TEMPORAL):
        return None
    return carpeta


def _repeticiones(informe):
    return [(caso["name"], numero, r) for caso in informe["cases"] for numero, r in enumerate(caso["arms"]["with"], 1)]


def _guardar_traza(nombre, numero, repeticion, destino):
    carpeta = _carpeta_temporal(repeticion)
    if repeticion["passed"] or carpeta is None:
        return 0
    archivos = [carpeta / "out" / "trace.jsonl", *(carpeta / "config").rglob("subagents/*.jsonl")]
    copia = destino / f"{nombre}-{numero}"
    copia.mkdir(parents=True, exist_ok=True)
    for archivo in (archivo for archivo in archivos if archivo.exists()):
        shutil.copy2(archivo, copia / archivo.name)
    return 1


def guardar_trazas_en_rojo(informe, destino):
    return sum(_guardar_traza(nombre, numero, repeticion, destino) for nombre, numero, repeticion in _repeticiones(informe))


def limpiar_temporales(informe):
    for carpeta in {_carpeta_temporal(repeticion) for _, _, repeticion in _repeticiones(informe)} - {None}:
        shutil.rmtree(carpeta, ignore_errors=True)


# Sin la transcripción de un rojo no se sabe si falló el agente o el corrector. Se guarda en local, fuera de Git.
def recoger(informe):
    destino = TRAZAS / datetime.now().strftime("%Y%m%d-%H%M%S")
    guardadas = guardar_trazas_en_rojo(informe, destino)
    limpiar_temporales(informe)
    if not guardadas:
        return ""
    return f"\nTranscripciones de las {guardadas} repeticiones en rojo: {destino}"


def ejecutar(opciones):
    with tempfile.TemporaryDirectory() as carpeta:
        destino = Path(carpeta) / "informe.json"
        proceso = subprocess.run(_orden(opciones, destino), cwd=carpeta, capture_output=True, encoding="utf-8", errors="replace")
        if not destino.exists():
            return Respuesta(NO_HECHO, f"No hay informe: {proceso.stderr[-800:]}")
        informe = json.loads(destino.read_text(encoding="utf-8"))
    trazas = recoger(informe)
    errores = errores_de_ejecucion(informe)
    if errores or informe["partial"]:
        return Respuesta(NO_HECHO, "Medida incompleta, no se guarda:\n" + "\n".join(errores) + trazas)
    resultado = resumir(informe, opciones.modelo)
    RESULTADO.write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    respuesta = verificar(opciones.estricto)
    return Respuesta(respuesta.codigo, respuesta.mensaje + trazas)


def verificar(es_estricto):
    if not RESULTADO.exists():
        return Respuesta(NO_HECHO, "La suite no se ha ejecutado nunca: sin resultado no hay medida.")
    resultado = json.loads(RESULTADO.read_text(encoding="utf-8"))
    medido = f"Medido el {resultado['fecha']} con {resultado['modelo']} (Claude Code {resultado['claude_code']})."
    lineas = [*map(_describir, resultado["casos"]), _describir_partes(resultado["casos"]), medido]
    problema = juzgar(resultado["casos"], resultado.get("tasas_de_referencia", {}))
    if problema:
        return Respuesta(NO_HECHO, "\n".join([*lineas, f"EN ROJO: {problema}."]))
    if resultado["huella_del_arnes"] != calcular_huella(RAIZ):
        aviso = "AVISO: el arnés ha cambiado desde esta medida. Vuelve a pasar la suite con --ejecutar."
        return Respuesta(int(es_estricto), "\n".join([*lineas, aviso]))
    return Respuesta(HECHO, "\n".join([*lineas, "EN VERDE: mide el arnés actual."]))


def leer_argumentos(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("--ejecutar", action="store_true")
    lector.add_argument("--estricto", action="store_true")
    lector.add_argument("--modelo", default="sonnet")
    lector.add_argument("--repeticiones", type=int, default=3)
    lector.add_argument("--a-la-vez", type=int, default=4)
    lector.add_argument("--maximo-usd", type=float, default=5)
    return lector.parse_args(argumentos)


def main(argumentos):
    opciones = leer_argumentos(argumentos)
    if opciones.ejecutar:
        respuesta = ejecutar(opciones)
        print(respuesta.mensaje)
        return respuesta.codigo
    respuesta = verificar(opciones.estricto)
    print(respuesta.mensaje)
    return respuesta.codigo


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
