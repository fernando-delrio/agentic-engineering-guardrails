"""Lo que decide la CI de un proyecto: qué es nuevo en el cambio, si está todo bien y la tarjeta de quien revisa.

Se copia en .githooks/ junto a tarjeta.py, que necesita al lado. Solo biblioteca estándar.

Uso: python barreras_ci.py (--base | --rango | --librerias OSV_SCANNER | --listo | --resumen BASE) [--raiz RUTA]
De la CI lee EVENTO, ANTERIOR (el commit que había antes de la subida), PRINCIPAL (la rama principal) y NECESITA
(el resultado de cada trabajo).
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import NamedTuple

import tarjeta

VERSION = "0.17.3"

BIEN = "success"
CON_PRUEBAS = ("pruebas", "navegador")
# Avisa y no para: sus fallos y sus aciertos no cuentan para «Listo».
SIN_USO = "sin_uso"
PASA, PARA = 0, 1
SIN_ARCHIVO_DE_VERSIONES = 128
LARGO_DE_UN_COMMIT = 40
MAX_LINEAS_POR_BLOQUE = 20
# Con sangría es texto literal: el nombre de un archivo no puede escribir títulos ni enlaces en el resumen.
LITERAL = "    "
# El árbol vacío de git: comparar con él es mirarlo todo.
DESDE_EL_PRINCIPIO = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
VERSIONES_DE_NODE = ("package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb")
VERSIONES_DE_PYTHON = ("uv.lock", "poetry.lock", "pdm.lock", "Pipfile.lock", "requirements*.txt")
OTRAS_VERSIONES = ("Cargo.lock", "go.mod", "Gemfile.lock", "composer.lock", "gradle.lockfile", "pom.xml")
TODAS_LAS_VERSIONES = (*VERSIONES_DE_NODE, *VERSIONES_DE_PYTHON, *OTRAS_VERSIONES)
VERSIONES_POR_MANIFIESTO = {"package.json": VERSIONES_DE_NODE, "pyproject.toml": VERSIONES_DE_PYTHON, "Pipfile": VERSIONES_DE_PYTHON}


class Fallo(NamedTuple):
    nombre: str
    version: str
    ids: tuple
    gravedad: str


class Subida(NamedTuple):
    evento: str
    anterior: str
    principal: str


def _commit(raiz, referencia):
    leido = tarjeta._lanzar_git(raiz, "rev-parse", "--verify", "--quiet", f"{referencia}^{{commit}}")
    if leido.returncode:
        return ""
    return leido.stdout.strip()


def _es_un_commit(texto):
    return len(texto) == LARGO_DE_UN_COMMIT and all(letra in "0123456789abcdef" for letra in texto)


def _base_de_un_pull_request(raiz, _):
    # GitHub prepara la fusión: su primer padre es la rama de destino.
    hallada = _commit(raiz, "HEAD^1")
    if not hallada:
        raise SystemExit("barreras: no hay un commit anterior con el que comparar (¿falta fetch-depth: 0?)")
    return hallada


def _base_de_una_subida(raiz, subida):
    # Una rama nueva o reescrita no tiene anterior: mirar solo el último commit dejaría fuera los demás.
    if not _es_un_commit(subida.anterior):
        return DESDE_EL_PRINCIPIO
    return _commit(raiz, subida.anterior) or DESDE_EL_PRINCIPIO


def _base_a_mano(raiz, subida):
    comun = tarjeta._lanzar_git(raiz, "merge-base", f"origin/{subida.principal}", "HEAD")
    if comun.returncode or comun.stdout.strip() == _commit(raiz, "HEAD"):
        return DESDE_EL_PRINCIPIO
    return comun.stdout.strip()


BASE_POR_EVENTO = {"pull_request": _base_de_un_pull_request, "workflow_dispatch": _base_a_mano}


def base_del_cambio(raiz, subida):
    return BASE_POR_EVENTO.get(subida.evento, _base_de_una_subida)(raiz, subida)


def rango_de(base):
    if base == DESDE_EL_PRINCIPIO:
        return "HEAD"
    return f"{base}..HEAD"


def _fallos_de(informe):
    for origen in informe.get("results") or []:
        for paquete in origen.get("packages") or []:
            yield from _fallos_del_paquete(paquete)


def _fallos_del_paquete(paquete):
    libreria = paquete["package"]
    for grupo in paquete.get("groups") or []:
        yield Fallo(libreria["name"], libreria.get("version", ""), tuple(grupo["ids"]), grupo.get("max_severity") or "sin nota")


def fallos_nuevos(antes, despues):
    # Sin la versión: subir una librería que ya tenía ese fallo no lo convierte en nuevo.
    conocidos = {(uno.nombre, identificador) for uno in _fallos_de(antes) for identificador in uno.ids}
    return [uno for uno in _fallos_de(despues) if not any((uno.nombre, identificador) in conocidos for identificador in uno.ids)]


def _escanear(osv, carpeta):
    """El informe de osv-scanner, o None si no hay ningún archivo de versiones."""
    with tempfile.TemporaryDirectory() as temporal:
        informe = Path(temporal) / "informe.json"
        orden = [osv, "scan", "source", "-r", "--format", "json", "--output-file", str(informe), str(carpeta)]
        codigo = subprocess.run(orden, stdout=subprocess.DEVNULL).returncode
        if codigo == SIN_ARCHIVO_DE_VERSIONES:
            return None
        # 0 es «sin fallos» y 1 «con fallos»: cualquier otro es que no ha podido mirar.
        if codigo not in (0, 1):
            raise SystemExit(f"barreras: osv-scanner ha terminado con error {codigo}; las librerías no se han revisado")
        return json.loads(informe.read_text(encoding="utf-8"))


def _escanear_los_dos(raiz, osv, base):
    if base == DESDE_EL_PRINCIPIO:
        return None, _escanear(osv, raiz)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporal:
        antes = Path(temporal) / "antes"
        tarjeta._git(raiz, "worktree", "add", "--detach", "--quiet", str(antes), base)
        try:  # norma: permitir try -- sin except: solo quita la copia aunque el escáner falle
            return _escanear(osv, antes), _escanear(osv, raiz)
        finally:
            tarjeta._lanzar_git(raiz, "worktree", "remove", "--force", str(antes))


def _describir(fallo):
    return tarjeta._en_una_linea(f"{fallo.nombre} {fallo.version}: {', '.join(fallo.ids)} (gravedad {fallo.gravedad})")


def _contar_fallos(titulo, fallos):
    if not fallos:
        return
    print(titulo)
    print("\n".join(f"  {_describir(uno)}" for uno in fallos))


def _archivos_de(raiz, referencia):
    return tarjeta._git(raiz, "ls-tree", "-r", "--name-only", "-z", referencia).split("\0")[:-1]


def _tiene_versiones(archivos, patrones, carpeta=None):
    rutas = [PurePosixPath(archivo) for archivo in archivos]
    nombres = [ruta.name for ruta in rutas if carpeta in (None, ruta.parent)]
    return any(fnmatch.fnmatchcase(nombre, patron) for nombre in nombres for patron in patrones)


def _carpetas_sin_versiones(antes, despues):
    """Las que tenían archivo de versiones y ahora ni lo tienen ni lo heredan de una carpeta de arriba."""
    for manifiesto in map(PurePosixPath, despues):
        patrones = VERSIONES_POR_MANIFIESTO.get(manifiesto.name)
        if not patrones or not _tiene_versiones(antes, patrones, manifiesto.parent):
            continue
        if not any(_tiene_versiones(despues, patrones, carpeta) for carpeta in manifiesto.parents):
            yield str(manifiesto.parent)


def _lo_que_impide_revisar(antes, despues):
    if not _tiene_versiones(despues, TODAS_LAS_VERSIONES):
        return "Sin archivo de versiones (package-lock.json, uv.lock…) no se puede revisar ninguna librería: súbelo o quita este trabajo"
    perdidas = sorted(set(_carpetas_sin_versiones(antes, despues)))
    if perdidas:
        return f"El cambio quita el archivo de versiones de: {tarjeta._en_una_linea(', '.join(perdidas))}"
    return ""


def revisar_librerias(raiz, osv, base):
    archivos_antes, archivos_despues = _archivos_de(raiz, base), _archivos_de(raiz, "HEAD")
    problema = _lo_que_impide_revisar(archivos_antes, archivos_despues)
    if problema:
        print(f"::error::{problema}")
        return PARA
    antes, despues = _escanear_los_dos(raiz, osv, base)
    if despues is None:
        print("::warning::El archivo de versiones no tiene ninguna librería que osv-scanner sepa revisar")
    if not _tiene_versiones(archivos_antes, TODAS_LAS_VERSIONES):
        _contar_fallos("Primera revisión. Ya venían con fallos conocidos:", list(_fallos_de(despues or {})))
        return PASA
    return _juzgar_librerias(antes or {}, despues or {})


def _juzgar_librerias(antes, despues):
    nuevos = fallos_nuevos(antes, despues)
    _contar_fallos("Ya estaban antes de este cambio (no lo paran):", [uno for uno in _fallos_de(despues) if uno not in nuevos])
    if not nuevos:
        print("El cambio no añade librerías con fallos conocidos.")
        return PASA
    _contar_fallos("::error::El cambio añade librerías con fallos conocidos:", nuevos)
    return PARA


def _resultados(necesita):
    return {trabajo: datos.get("result") or "sin resultado" for trabajo, datos in json.loads(necesita).items() if trabajo != SIN_USO}


def esta_listo(necesita):
    resultados = _resultados(necesita)
    malos = {trabajo: resultado for trabajo, resultado in resultados.items() if resultado != BIEN}
    if malos or not resultados:
        print("\n".join(f"::error::{trabajo}: {resultado}" for trabajo, resultado in malos.items()) or "::error::ningún trabajo que mirar")
        return PARA
    print(f"Listo: {', '.join(resultados)}")
    return PASA


def _lo_demostrado(resultados):
    bien = [trabajo for trabajo, resultado in resultados.items() if resultado == BIEN]
    if not bien:
        return [tarjeta._linea(tarjeta.INFO, "nada: no ha pasado ningún trabajo")]
    return [tarjeta._linea(tarjeta.OK, f"ha pasado en esta CI: {', '.join(bien)}")]


def _lo_que_falta(resultados):
    malos = [tarjeta._linea(tarjeta.AVISO, f"{trabajo}: {resultado}") for trabajo, resultado in resultados.items() if resultado != BIEN]
    if any(resultados.get(trabajo) == BIEN for trabajo in CON_PRUEBAS):
        return malos
    return [*malos, tarjeta._linea(tarjeta.AVISO, "no hay pruebas en verde")]


# De la rama de destino: si no, el propio cambio podría decir que ninguna de sus rutas es delicada.
def _patrones_de_la_base(raiz, base):
    leido = tarjeta._lanzar_git(raiz, "show", f"{base}:{tarjeta.CONFIGURACION}")
    if leido.returncode:
        return tarjeta.RUTAS_DE_RIESGO
    with tempfile.TemporaryDirectory() as temporal:
        copia = Path(temporal) / tarjeta.CONFIGURACION
        copia.parent.mkdir(parents=True)
        copia.write_text(leido.stdout, encoding="utf-8")
        return tarjeta._patrones_de_riesgo(Path(temporal))


def _riesgo(cambios, patrones):
    halladas = [(cambio.ruta, tarjeta._patron_de(cambio.ruta, patrones)) for cambio in cambios]
    return [tarjeta._linea(tarjeta.AVISO, f"{ruta} ({patron})") for ruta, patron in halladas if patron]


def _lineas(etiqueta, lineas):
    a_la_vista = [f"{tarjeta.MARCAS[una['nivel']]} {etiqueta}: {una['texto']}" for una in lineas[:MAX_LINEAS_POR_BLOQUE]]
    if len(lineas) <= MAX_LINEAS_POR_BLOQUE:
        return a_la_vista
    return [*a_la_vista, f"  … y {len(lineas) - MAX_LINEAS_POR_BLOQUE} más"]


def _describir_sin_uso(hallazgo):
    nombre, archivo = hallazgo.get("nombre"), hallazgo.get("archivo")
    donde = " en ".join(filter(None, (nombre, archivo)))
    coletilla = {True: " (solo lo usan las pruebas o las herramientas)"}.get(hallazgo.get("solo_pruebas"), "")
    return tarjeta._linea(tarjeta.AVISO, f"{hallazgo.get('tipo')} {donde}{coletilla}")


def _se_ha_mirado(informe):
    if not isinstance(informe, dict) or informe.get("mirado") is not True or not isinstance(informe.get("nuevos"), list):
        return False
    return all(isinstance(uno, dict) for uno in informe["nuevos"])


def _lo_que_no_se_usa(necesita):
    datos = json.loads(necesita).get(SIN_USO)
    if datos is None:
        return []
    informe = tarjeta._leer_json((datos.get("outputs") or {}).get("informe") or "null")
    if not _se_ha_mirado(informe):
        motivo = (isinstance(informe, dict) and informe.get("motivo")) or "el trabajo no ha dejado su informe"
        return [tarjeta._linea(tarjeta.INFO, f"no se ha podido mirar: {motivo}")]
    if not informe["nuevos"]:
        return [tarjeta._linea(tarjeta.INFO, "nada nuevo")]
    notas = [tarjeta._linea(tarjeta.INFO, nota) for nota in (informe.get("nota"),) if nota]
    return [*notas, *map(_describir_sin_uso, informe["nuevos"])]


def escribir_resumen(raiz, base, necesita):
    rango, resultados = f"{base}..HEAD", _resultados(necesita)
    cambios = tarjeta.cambios_de_la_subida(raiz, rango)
    trampas = tarjeta.buscar_trampas(tarjeta._diff_de(raiz, rango), tarjeta._mensajes_de(raiz, rango))
    cuerpo = [
        tarjeta._linea_de_cambios(tarjeta._resumen_de_cambios(cambios)),
        *_lineas("Demostrado", _lo_demostrado(resultados)),
        *_lineas("Sin comprobar", _lo_que_falta(resultados)),
        *_lineas("Ojo", trampas),
        *_lineas("Sin uso", _lo_que_no_se_usa(necesita)),
        *_lineas("Riesgo", _riesgo(cambios, _patrones_de_la_base(raiz, base))),
    ]
    literal = "\n".join(LITERAL + tarjeta._en_una_linea(linea) for linea in cuerpo)
    return f"### Tarjeta del cambio\n\n{literal}\n\nSale de git y de lo que ha ejecutado esta CI, no de lo que diga el agente. Informa: decide quien revisa.\n"


def _leer_argumentos():
    lector = argparse.ArgumentParser(description="Lo que decide la CI de un proyecto.", allow_abbrev=False)
    modo = lector.add_mutually_exclusive_group(required=True)
    modo.add_argument("--base", action="store_true", help="el commit con el que se compara el cambio")
    modo.add_argument("--rango", action="store_true", help="los commits del cambio, como los pide git log")
    modo.add_argument("--librerias", metavar="OSV_SCANNER", help="para si el cambio añade librerías con fallos conocidos")
    modo.add_argument("--listo", action="store_true", help="para si algún trabajo no ha pasado")
    modo.add_argument("--resumen", metavar="BASE", help="la tarjeta, en Markdown")
    lector.add_argument("--raiz", default=".", type=Path)
    return lector.parse_args()


def principal():
    sys.stdout.reconfigure(encoding="utf-8")
    argumentos = _leer_argumentos()
    necesita = os.environ.get("NECESITA", "{}")
    if argumentos.listo:
        return esta_listo(necesita)
    if argumentos.resumen:
        print(escribir_resumen(argumentos.raiz, argumentos.resumen, necesita))
        return PASA
    subida = Subida(*(os.environ.get(nombre, "") for nombre in ("EVENTO", "ANTERIOR", "PRINCIPAL")))
    base = base_del_cambio(argumentos.raiz, subida)
    if argumentos.librerias:
        return revisar_librerias(argumentos.raiz, argumentos.librerias, base)
    print({True: rango_de(base), False: base}[argumentos.rango])
    return PASA


if __name__ == "__main__":
    sys.exit(principal())
