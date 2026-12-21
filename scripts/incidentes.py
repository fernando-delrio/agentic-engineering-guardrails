"""Incidentes del arnés: un error real de un agente se guarda como caso reproducible y se convierte en prueba.

Uso: python incidentes.py [ruta]                                   ejecuta todos; sale con 1 si un aceptado está en rojo
     python incidentes.py [ruta] --proponer borrador.json          lo guarda solo si reproduce el fallo (en rojo)
     python incidentes.py [ruta] --aceptar ID --persona NOMBRE     entra en la suite solo si ya está en verde

Prueban el arnés (hooks, reglas, agentes), no el producto: para un fallo del producto está ERRORES_APRENDIDOS.md.
Viven en `.guardrails/incidentes/ID.json`. Solo biblioteca estándar.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import NamedTuple

RAIZ_DEL_PLUGIN = Path(__file__).resolve().parents[1]
CARPETA = Path(".guardrails") / "incidentes"
PROPUESTO, ACEPTADO = "propuesto", "aceptado"
CAMPOS_DEL_BORRADOR = {"id", "que_paso", "por_que_fallo_el_arnes", "comprobacion"}
ID_VALIDO = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
PREFIJO_DEL_PLUGIN = "plugin:"
BLOQUEA, DEJA_PASAR = "bloquea", "deja_pasar"
CODIGO_DE_BLOQUEO = 2
SEGUNDOS_POR_HOOK = 30
HECHO, NO_HECHO = 0, 1


class Respuesta(NamedTuple):
    codigo: int
    mensaje: str


def _resolver(raiz, ruta):
    if ruta.startswith(PREFIJO_DEL_PLUGIN):
        return RAIZ_DEL_PLUGIN / ruta.removeprefix(PREFIJO_DEL_PLUGIN)
    return raiz / ruta


def _decision_del_hook(proceso):
    if proceso.returncode == CODIGO_DE_BLOQUEO:
        return BLOQUEA
    if proceso.returncode:
        return f"error: {proceso.stderr.strip()[-200:]}"
    salida = json.loads(proceso.stdout or "{}")
    if salida.get("hookSpecificOutput", {}).get("permissionDecision") == "deny":
        return BLOQUEA
    return DEJA_PASAR


def _comprobar_hook(raiz, comprobacion):
    # En una carpeta aparte: el hook apunta eventos y aprobaciones, y probarlo no debe ensuciar los del proyecto.
    with tempfile.TemporaryDirectory() as carpeta:
        configuracion = Path(carpeta) / ".guardrails" / "config.json"
        configuracion.parent.mkdir()
        configuracion.write_text(json.dumps(comprobacion.get("configuracion", {})), encoding="utf-8")
        entrada = {"session_id": "incidente", "cwd": carpeta, **comprobacion["entrada"]}
        proceso = subprocess.run(
            ["node", str(_resolver(raiz, comprobacion["hook"]))],
            input=json.dumps(entrada),
            env={**os.environ, "CLAUDE_PROJECT_DIR": carpeta},
            capture_output=True,
            encoding="utf-8",
            timeout=SEGUNDOS_POR_HOOK,
        )
    decision = _decision_del_hook(proceso)
    if decision == comprobacion["esperado"]:
        return ""
    return f"se esperaba «{comprobacion['esperado']}» y el hook dice «{decision}»"


def _comprobar_texto(raiz, comprobacion):
    ruta = _resolver(raiz, comprobacion["archivo"])
    if not ruta.exists():
        return f"no existe {comprobacion['archivo']}"
    texto = ruta.read_text(encoding="utf-8")
    faltan = [frase for frase in comprobacion.get("debe_contener", []) if frase not in texto]
    sobran = [frase for frase in comprobacion.get("no_debe_contener", []) if frase in texto]
    return "; ".join([f"falta «{frase}»" for frase in faltan] + [f"sobra «{frase}»" for frase in sobran])


COMPROBADORES = {"hook": _comprobar_hook, "texto": _comprobar_texto}


def sellar(comprobacion):
    return hashlib.sha256(json.dumps(comprobacion, sort_keys=True).encode()).hexdigest()


def que_falla(raiz, incidente):
    if incidente.get("estado") == ACEPTADO and incidente["sello"] != sellar(incidente["comprobacion"]):
        return "la comprobación ha cambiado después de aceptarse"
    return COMPROBADORES[incidente["comprobacion"]["tipo"]](raiz, incidente["comprobacion"])


def leer_incidentes(raiz):
    return [json.loads(ruta.read_text(encoding="utf-8")) for ruta in sorted((raiz / CARPETA).glob("*.json"))]


def _guardar(raiz, incidente):
    ruta = raiz / CARPETA / f"{incidente['id']}.json"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(incidente, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def _error_del_borrador(raiz, borrador):
    if set(borrador) != CAMPOS_DEL_BORRADOR:
        return f"El borrador tiene que llevar estos campos y ninguno más: {', '.join(sorted(CAMPOS_DEL_BORRADOR))}."
    if not ID_VALIDO.fullmatch(borrador["id"]):
        return "El id va en minúsculas y con guiones."
    if (raiz / CARPETA / f"{borrador['id']}.json").exists():
        return f"Ya existe un incidente {borrador['id']}."
    if borrador["comprobacion"].get("tipo") not in COMPROBADORES:
        return f"El tipo de comprobación tiene que ser uno de: {', '.join(COMPROBADORES)}."
    return ""


def proponer(raiz, borrador):
    error = _error_del_borrador(raiz, borrador)
    if error:
        return Respuesta(NO_HECHO, error)
    fallo = que_falla(raiz, borrador)
    if not fallo:
        return Respuesta(NO_HECHO, "No reproduce el fallo: la comprobación ya está en verde.")
    _guardar(raiz, {**borrador, "estado": PROPUESTO, "fecha": date.today().isoformat(), "visto_en_rojo": fallo})
    return Respuesta(HECHO, f"Propuesto {borrador['id']}, en rojo: {fallo}. Arregla el arnés y pide que se acepte.")


def aceptar(raiz, identificador, persona):
    incidente = next((i for i in leer_incidentes(raiz) if i["id"] == identificador), None)
    if not incidente or incidente["estado"] != PROPUESTO:
        return Respuesta(NO_HECHO, f"No hay ningún incidente propuesto con el id {identificador}.")
    if not persona:
        return Respuesta(NO_HECHO, "Falta --persona: un incidente solo entra en la suite si alguien lo revisa.")
    fallo = que_falla(raiz, incidente)
    if fallo:
        return Respuesta(NO_HECHO, f"Sigue en rojo: {fallo}.")
    _guardar(raiz, {**incidente, "estado": ACEPTADO, "aceptado_por": persona, "sello": sellar(incidente["comprobacion"])})
    return Respuesta(HECHO, f"Aceptado {identificador}: desde ahora la suite falla si vuelve.")


def _describir(incidente, fallo):
    if fallo:
        return f"[ROJO ] {incidente['id']} ({incidente['estado']}): {fallo}"
    return f"[VERDE] {incidente['id']} ({incidente['estado']})"


def ejecutar(raiz):
    resultados = [(incidente, que_falla(raiz, incidente)) for incidente in leer_incidentes(raiz)]
    lineas = [_describir(incidente, fallo) for incidente, fallo in resultados]
    aceptados = [fallo for incidente, fallo in resultados if incidente["estado"] == ACEPTADO]
    rojos = sum(bool(fallo) for fallo in aceptados)
    resumen = f"{len(aceptados)} en la suite, {rojos} en rojo; {len(resultados) - len(aceptados)} por revisar."
    return Respuesta(int(rojos > 0), "\n".join([*lineas, resumen]))


def leer_argumentos(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("ruta", nargs="?", default=".")
    lector.add_argument("--persona", default="")
    accion = lector.add_mutually_exclusive_group()
    accion.add_argument("--proponer", metavar="ARCHIVO")
    accion.add_argument("--aceptar", metavar="ID")
    return lector.parse_args(argumentos)


def decidir(raiz, opciones):
    if opciones.proponer:
        return proponer(raiz, json.loads(Path(opciones.proponer).read_text(encoding="utf-8")))
    if opciones.aceptar:
        return aceptar(raiz, opciones.aceptar, opciones.persona)
    return ejecutar(raiz)


def main(argumentos):
    opciones = leer_argumentos(argumentos)
    respuesta = decidir(Path(opciones.ruta).resolve(), opciones)
    print(respuesta.mensaje)
    return respuesta.codigo


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
