"""La limpieza del mes: código sin uso, excepciones a las normas y órdenes que ya no existen. Solo lee.

Uso: python limpieza.py [RUTA] [--descargar]
Con --descargar puede traer knip o vulture, con la versión fijada, si no están instalados.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

import auditar
import sin_uso
import tarjeta

MAX_POR_LISTA = 20
SOLO_INSTALADAS, PUEDE_DESCARGAR = "solo_instaladas", "puede_descargar"
SIN_FECHA = "sin commit "
DIRECTIVAS = r"eslint-disable(?:-next-line|-line)?|@ts-ignore|@ts-expect-error|@ts-nocheck|noqa|type: ignore|(?:norma|style): (?:permitir|allow)"
# Con el signo de comentario pegado delante: nombrar una excepción en un texto no es usarla.
EXCEPCION = re.compile(rf"(?://|/\*|#)\s*({DIRECTIVAS})(.*)")
MOTIVO = re.compile(r"\s--+\s*\w")
# Las de TypeScript llevan el motivo detrás, sin guiones.
MOTIVO_DE_TYPESCRIPT = re.compile(r"\w{3}")
CODIGO = ("*.js", "*.jsx", "*.mjs", "*.cjs", "*.ts", "*.tsx", "*.mts", "*.cts", "*.vue", "*.svelte", "*.py")
COMO_INSTALAR = {
    "knip": f"npm install --save-dev knip@{sin_uso.VERSION_DE_KNIP}",
    "vulture": f"python -m pip install vulture=={sin_uso.VERSION_DE_VULTURE}",
}


class Excepcion(NamedTuple):
    fecha: str
    archivo: str
    numero: int
    directiva: str
    con_motivo: bool


def _orden_de_knip(raiz, permiso):
    instalado = shutil.which("knip", path=str(raiz / "node_modules" / ".bin"))
    if instalado:
        return (instalado,)
    if permiso == PUEDE_DESCARGAR:
        return ("npx", "--yes", f"knip@{sin_uso.VERSION_DE_KNIP}")
    return ()


def _orden_de_vulture(_, permiso):
    if importlib.util.find_spec("vulture"):
        return (sys.executable, "-m", "vulture")
    if shutil.which("vulture"):
        return ("vulture",)
    if permiso == PUEDE_DESCARGAR:
        return ("uvx", f"vulture=={sin_uso.VERSION_DE_VULTURE}")
    return ()


def herramientas_de(raiz, permiso):
    halladas = []
    if (raiz / "package.json").is_file():
        halladas = [sin_uso.Herramienta("knip", _orden_de_knip(raiz, permiso))]
    if tarjeta._lanzar_git(raiz, "ls-files", "--", "*.py").stdout.strip():
        halladas = [*halladas, sin_uso.Herramienta("vulture", _orden_de_vulture(raiz, permiso))]
    return halladas


def _fechas_por_archivo(raiz):
    """El día del último cambio de cada archivo, con una sola pasada por el historial."""
    fechas, dia = {}, ""
    for trozo in tarjeta._lanzar_git(raiz, "log", "--format=%x01%cs", "--name-only", "-z").stdout.replace("\n", "\0").split("\0"):
        if trozo.startswith("\x01"):
            dia = trozo[1:]
            continue
        fechas.setdefault(trozo, dia)
    return fechas


def _recortar(lineas):
    if len(lineas) <= MAX_POR_LISTA:
        return lineas
    return [*lineas[:MAX_POR_LISTA], f"… y {len(lineas) - MAX_POR_LISTA} más"]


def _bloque(titulo, lineas, si_no_hay):
    if not lineas:
        return f"{titulo}: {si_no_hay}"
    visibles = "\n".join(f"  {tarjeta._en_una_linea(linea)}" for linea in _recortar(lineas))
    return f"{titulo}: {len(lineas)}\n{visibles}"


def _describir(hallazgo):
    if not hallazgo.nombre:
        return f"{hallazgo.tipo} {hallazgo.archivo}"
    return f"{hallazgo.tipo} {hallazgo.nombre} en {hallazgo.archivo}"


def _lineas_sin_uso(raiz, herramienta, fechas):
    if not herramienta.orden:
        raise sin_uso.NoSeHaPodidoMirar(f"falta {herramienta.nombre} ({COMO_INSTALAR[herramienta.nombre]}, o --descargar)")
    hallazgos = sin_uso.mirar_carpeta(raiz, herramienta)
    return sorted(f"{fechas.get(uno.archivo, SIN_FECHA)}  {_describir(uno)}" for uno in hallazgos)


def _bloque_sin_uso(raiz, herramienta, fechas):
    titulo = f"Código sin uso ({herramienta.nombre})"
    try:  # norma: permitir try -- que falte una herramienta no puede quitar las otras listas
        bloque = _bloque(titulo, _lineas_sin_uso(raiz, herramienta, fechas), "nada")
    except sin_uso.NoSeHaPodidoMirar as motivo:
        return f"{titulo}: no se ha podido mirar: {motivo}"
    nota = sin_uso.nota_de(raiz, herramienta)
    return "\n".join(filter(None, (bloque, nota and f"  Ojo: {nota}")))


def _lleva_motivo(directiva, resto):
    if directiva.startswith("@ts-"):
        return bool(MOTIVO_DE_TYPESCRIPT.search(resto))
    return bool(MOTIVO.search(resto))


def _dia_de(marca):
    return datetime.fromtimestamp(int(marca), timezone.utc).date().isoformat()


def _excepciones_de(raiz, archivo):
    culpas = tarjeta._lanzar_git(raiz, "blame", "--line-porcelain", "HEAD", "--", archivo).stdout
    dia, numero = "", 0
    for linea in culpas.split("\n"):
        if linea.startswith("committer-time "):
            dia = _dia_de(linea.removeprefix("committer-time "))
        # En este formato, la línea del archivo es la que empieza por un tabulador.
        if not linea.startswith("\t"):
            continue
        numero += 1
        hallada = EXCEPCION.search(linea)
        if hallada:
            yield Excepcion(dia, archivo, numero, hallada[1], _lleva_motivo(hallada[1], hallada[2]))


def excepciones(raiz):
    posibles = tarjeta._lanzar_git(raiz, "grep", "-l", "-z", "-I", "-E", "eslint-disable|@ts-|noqa|type: ignore|norma: |style: ", "HEAD", "--", *CODIGO)
    archivos = [ruta.removeprefix("HEAD:") for ruta in posibles.stdout.split("\0") if ruta]
    return sorted(una for archivo in archivos for una in _excepciones_de(raiz, archivo))


def _linea_de_excepciones(iguales):
    primera = iguales[0]
    aviso = {True: "", False: "  SIN MOTIVO"}[primera.con_motivo]
    veces = {1: ""}.get(len(iguales), f"  ({len(iguales)} veces)")
    return f"{primera.fecha}  {primera.archivo}:{primera.numero}  {primera.directiva}{aviso}{veces}"


def _bloque_de_excepciones(raiz):
    halladas, grupos = excepciones(raiz), {}
    for una in halladas:
        grupos.setdefault((una.archivo, una.directiva, una.con_motivo), []).append(una)
    bloque = _bloque("Excepciones a las normas", [_linea_de_excepciones(iguales) for iguales in grupos.values()], "ninguna")
    return bloque.replace(f": {len(grupos)}\n", f": {len(halladas)} en {len(grupos)} líneas\n", 1)


def escribir_informe(raiz, permiso=SOLO_INSTALADAS):
    fechas = _fechas_por_archivo(raiz)
    return "\n\n".join(
        [
            *(_bloque_sin_uso(raiz, herramienta, fechas) for herramienta in herramientas_de(raiz, permiso)),
            _bloque_de_excepciones(raiz),
            _bloque("Órdenes citadas que ya no existen", auditar.ordenes_que_faltan(raiz), "ninguna"),
            "Lo más antiguo, primero. Que nadie lo llame en el código no demuestra que no se use en producción.",
        ]
    )


def principal():
    sys.stdout.reconfigure(encoding="utf-8")
    lector = argparse.ArgumentParser(description="La limpieza del mes. Solo lee.", allow_abbrev=False)
    lector.add_argument("ruta", nargs="?", default=".", type=Path)
    lector.add_argument("--descargar", action="store_const", const=PUEDE_DESCARGAR, default=SOLO_INSTALADAS)
    argumentos = lector.parse_args()
    raiz = argumentos.ruta.resolve()
    tarjeta._git(raiz, "rev-parse", "HEAD")
    print(escribir_informe(raiz, argumentos.descargar))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
