"""Código que deja de usarse por un cambio, según knip (JavaScript y TypeScript) o vulture (Python).

Se copia en .githooks/ junto a tarjeta.py, que necesita al lado. Solo biblioteca estándar: la herramienta se le da.

Uso: python sin_uso.py --herramienta (knip | vulture) --base COMMIT [--raiz RUTA] -- ORDEN...
Escribe una línea «informe=…», como la pide GITHUB_OUTPUT. Avisa y nunca para: siempre termina en 0.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import tarjeta

VERSION = "0.18.1"
VERSION_DE_KNIP = "6.59.0"
VERSION_DE_VULTURE = "2.16"

MAX_HALLAZGOS = 50
SEGUNDOS_POR_MIRADA = 180
TIPOS_DE_KNIP = {"files": "archivo", "exports": "exportación", "types": "tipo"}
# Variables e importaciones ya las mira el lint, y aquí solo darían ruido.
TIPOS_DE_VULTURE = {"function": "función", "method": "método", "class": "clase", "property": "propiedad"}
CODIGOS_DE_KNIP = (0, 1)
CODIGOS_DE_VULTURE = (0, 3)
LINEA_DE_VULTURE = re.compile(r"^(.+?):\d+: unused (\w+) '(.+)' \(\d+% confidence\)$")
# vulture salta el archivo que no entiende y termina igual que si lo hubiera mirado: solo lo dice por aquí.
ARCHIVO_SIN_LEER = re.compile(r"^(Error|.+?:\d+: (?!\w*Warning\b))", re.MULTILINE)
PRUEBA_DE_PYTHON = re.compile(r"(^|/)(tests?/.*|test_[^/]*|[^/]*_test|conftest)\.py$")
CONFIGURACIONES_DE_KNIP = ("knip.json", "knip.jsonc", ".knip.json", ".knip.jsonc", "knip.ts", "knip.js", "knip.config.ts", "knip.config.js")
SIN_CONFIGURAR = "sin knip.json, knip supone por dónde entra la aplicación y puede avisar de más"
PRODUCCION, TODO = "produccion", "todo"


class NoSeHaPodidoMirar(Exception):
    pass


class Hallazgo(NamedTuple):
    tipo: str
    archivo: str
    nombre: str


class Herramienta(NamedTuple):
    nombre: str
    orden: tuple


def es_prueba(ruta):
    return bool(PRUEBA_DE_PYTHON.search(ruta))


def _lanzar(orden, carpeta):
    programa = shutil.which(orden[0])
    if not programa:
        raise NoSeHaPodidoMirar(f"no se encuentra {orden[0]}")
    entorno = {**os.environ, "PYTHONUTF8": "1"}
    try:  # norma: permitir try -- una herramienta colgada o que no arranca es «no se ha podido mirar»
        proceso = subprocess.run([programa, *orden[1:]], cwd=carpeta, env=entorno, capture_output=True, timeout=SEGUNDOS_POR_MIRADA)
    except (OSError, subprocess.TimeoutExpired) as problema:
        raise NoSeHaPodidoMirar(f"{orden[0]} no ha terminado: {type(problema).__name__}") from problema
    salida, error = (parte.decode("utf-8", errors="replace") for parte in (proceso.stdout, proceso.stderr))
    return subprocess.CompletedProcess(proceso.args, proceso.returncode, salida, error)


def _hallazgos_de_un_archivo(asunto):
    for clave, tipo in TIPOS_DE_KNIP.items():
        for uno in asunto.get(clave) or []:
            nombre = {"files": ""}.get(clave, uno["name"])
            yield Hallazgo(tipo, asunto["file"], nombre)


def leer_knip(proceso):
    informe = tarjeta._leer_json(proceso.stdout)
    if proceso.returncode not in CODIGOS_DE_KNIP or not isinstance(informe, dict) or "issues" not in informe:
        raise NoSeHaPodidoMirar(f"knip ha terminado con error {proceso.returncode}")
    return [hallazgo for asunto in informe["issues"] for hallazgo in _hallazgos_de_un_archivo(asunto)]


def leer_vulture(proceso):
    if proceso.returncode not in CODIGOS_DE_VULTURE:
        raise NoSeHaPodidoMirar(f"vulture ha terminado con error {proceso.returncode}")
    if ARCHIVO_SIN_LEER.search(proceso.stderr):
        raise NoSeHaPodidoMirar("vulture no ha entendido algún archivo de Python")
    halladas = filter(None, map(LINEA_DE_VULTURE.match, proceso.stdout.splitlines()))
    return [Hallazgo(TIPOS_DE_VULTURE[una[2]], una[1].replace("\\", "/"), una[3]) for una in halladas if una[2] in TIPOS_DE_VULTURE]


def _faltan_las_librerias(carpeta):
    manifiesto = tarjeta._leer_json((carpeta / "package.json").read_text(encoding="utf-8", errors="replace"))
    if not isinstance(manifiesto, dict):
        raise NoSeHaPodidoMirar("package.json no se puede leer")
    return any(manifiesto.get(clave) for clave in ("dependencies", "devDependencies")) and not (carpeta / "node_modules").exists()


def _mirar_con_knip(carpeta, orden, alcance):
    if not (carpeta / "package.json").is_file():
        raise NoSeHaPodidoMirar("no hay package.json")
    # Sin ellas, knip da por roto o sin uso lo que no lo está.
    if _faltan_las_librerias(carpeta):
        raise NoSeHaPodidoMirar("faltan las librerías del proyecto (npm ci)")
    opciones = {PRODUCCION: ("--production",), TODO: ()}[alcance]
    return leer_knip(_lanzar((*orden, *opciones, "--include", ",".join(TIPOS_DE_KNIP), "--reporter", "json", "--no-progress"), carpeta))


def _archivos_de_python(carpeta, alcance):
    archivos = [ruta for ruta in tarjeta._git(carpeta, "ls-files", "-z", "--", "*.py").split("\0") if ruta and (carpeta / ruta).is_file()]
    if alcance == TODO:
        return archivos
    return [ruta for ruta in archivos if not es_prueba(ruta)]


def _mirar_con_vulture(carpeta, orden, alcance):
    archivos = _archivos_de_python(carpeta, alcance)
    if not archivos:
        return []
    return leer_vulture(_lanzar((*orden, "--", *archivos), carpeta))


MIRAR = {"knip": _mirar_con_knip, "vulture": _mirar_con_vulture}


def mirar_carpeta(carpeta, herramienta, alcance=PRODUCCION):
    return MIRAR[herramienta.nombre](Path(carpeta), herramienta.orden, alcance)


def _poner_las_librerias(raiz, copia):
    instaladas, enlace = Path(raiz).resolve() / "node_modules", copia / "node_modules"
    if not instaladas.is_dir() or enlace.exists():
        return
    try:  # norma: permitir try -- Windows puede negar el enlace, y sin librerías la comparación no vale
        enlace.symlink_to(instaladas, target_is_directory=True)
    except OSError as problema:
        raise NoSeHaPodidoMirar("no se han podido enlazar las librerías en la rama de destino") from problema


def _quitar_copia(raiz, copia):
    enlace = copia / "node_modules"
    # Antes que la copia: así nada puede seguir el enlace y borrar las librerías de verdad.
    if enlace.is_symlink():
        enlace.unlink()
    tarjeta._lanzar_git(raiz, "worktree", "remove", "--force", str(copia))


@contextlib.contextmanager
def copia_de(raiz, base):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporal:
        copia = Path(temporal) / "antes"
        if tarjeta._lanzar_git(raiz, "worktree", "add", "--detach", "--quiet", str(copia), base).returncode:
            raise NoSeHaPodidoMirar("no se ha podido abrir la rama de destino")
        try:  # norma: permitir try -- sin except: solo quita la copia aunque la herramienta falle
            _poner_las_librerias(raiz, copia)
            yield copia
        finally:
            _quitar_copia(raiz, copia)


def _nombres_nuevos(raiz, base):
    partes = tarjeta._git(raiz, "diff", "--name-status", "-M", "-z", "--diff-filter=R", base, "HEAD").split("\0")
    return dict(zip(partes[1::3], partes[2::3]))


def _solo_en_el_cambio(antes, despues, renombrados):
    # Se cuentan: dos métodos con el mismo nombre en un archivo no son uno.
    conocidos = Counter(uno._replace(archivo=renombrados.get(uno.archivo, uno.archivo)) for uno in antes)
    return list((Counter(despues) - conocidos).elements())


def _usado_solo_por_pruebas(raiz, herramienta, nuevos):
    if not nuevos:
        return set()
    try:  # norma: permitir try -- es un detalle del aviso: sin él, el aviso sigue valiendo
        return set(nuevos) - set(mirar_carpeta(raiz, herramienta, TODO))
    except NoSeHaPodidoMirar:
        return set()


def nota_de(raiz, herramienta):
    if herramienta.nombre != "knip" or any((Path(raiz) / nombre).exists() for nombre in CONFIGURACIONES_DE_KNIP):
        return ""
    if '"knip"' in (Path(raiz) / "package.json").read_text(encoding="utf-8", errors="replace"):
        return ""
    return SIN_CONFIGURAR


def informe_con(nuevos, de_pruebas=frozenset(), nota=""):
    visibles = [{**uno._asdict(), "solo_pruebas": uno in de_pruebas} for uno in nuevos[:MAX_HALLAZGOS]]
    return {"mirado": True, "motivo": "", "nuevos": visibles, "total": len(nuevos), "nota": nota}


def _comparar(raiz, base, herramienta):
    if base == tarjeta.ARBOL_VACIO:
        raise NoSeHaPodidoMirar("no hay una versión anterior con la que comparar")
    despues = mirar_carpeta(raiz, herramienta)
    with copia_de(raiz, base) as copia:
        antes = mirar_carpeta(copia, herramienta)
    nuevos = _solo_en_el_cambio(antes, despues, _nombres_nuevos(raiz, base))
    return informe_con(nuevos, _usado_solo_por_pruebas(raiz, herramienta, nuevos), nota_de(raiz, herramienta))


def informe_del_cambio(raiz, base, herramienta):
    try:  # norma: permitir try -- el único sitio donde un fallo se convierte en «no se ha podido mirar»
        return _comparar(Path(raiz), base, herramienta)
    except NoSeHaPodidoMirar as motivo:
        return {"mirado": False, "motivo": str(motivo), "nuevos": [], "total": 0, "nota": ""}


def linea_de_salida(informe):
    return f"informe={json.dumps(informe)}"


def _leer_argumentos():
    lector = argparse.ArgumentParser(description="Código que deja de usarse por un cambio.", allow_abbrev=False)
    lector.add_argument("--herramienta", choices=sorted(MIRAR), required=True)
    lector.add_argument("--base", required=True, metavar="COMMIT")
    lector.add_argument("--raiz", default=".", type=Path)
    lector.add_argument("orden", nargs="+", metavar="ORDEN")
    return lector.parse_args()


def principal():
    argumentos = _leer_argumentos()
    herramienta = Herramienta(argumentos.herramienta, tuple(argumentos.orden))
    print(linea_de_salida(informe_del_cambio(argumentos.raiz, argumentos.base, herramienta)))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
