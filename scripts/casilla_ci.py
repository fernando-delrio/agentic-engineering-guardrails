"""La casilla de la CI de un pull request: marcada solo si la CI está en verde en su último commit.

Actúa solo en los PR que la persona aprobó con /guardrails:entrega, y solo cambia esa línea.
Es autocontenida porque montar-guardarrailes la copia en .githooks/: el pre-push la desmarca al subir otro commit.

Uso: python casilla_ci.py (--al-subir | --vigilar) --rama RAMA --commit SHA [--raiz RUTA]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

VERSION = "0.16.0"

VERDE, ROJA, PENDIENTE, SIN_DATOS = "verde", "roja", "pendiente", "sin_datos"
ACABADAS_BIEN = ("SUCCESS", "NEUTRAL", "SKIPPED")
SIN_ACABAR = ("PENDING", "EXPECTED")
CON_EXITO = "SUCCESS"
ABIERTO = "OPEN"
# Se mira dos veces antes de marcar: hay flujos que arrancan tarde y el PR parece en verde sin ellos.
SEGUNDOS_ENTRE_MIRADAS = 30
SEGUNDOS_MAXIMOS = 30 * 60
SEGUNDOS_POR_LLAMADA = 5
LARGO_DEL_COMMIT = 7
CARACTERES_DE_LA_CLAVE = 16
URL_DE_UN_PR = re.compile(r"https://([\w.-]+)/([\w-][\w.-]*)/([\w-][\w.-]*)/pull/(\d+)")
CAMPOS = "headRefOid,state,body,statusCheckRollup"


class SinGitHub(Exception):
    """No se ha podido leer o escribir en GitHub."""


class Permiso(NamedTuple):
    url: str
    casilla: str
    raiz: str
    rama: str


def _gh(argumentos, entrada=None, segundos=SEGUNDOS_POR_LLAMADA):
    programa = shutil.which("gh")
    if not programa:
        raise SinGitHub("no está instalado gh")
    datos = (entrada or "").encode("utf-8")
    try:  # norma: permitir try -- sin red o sin sesión, quien llama decide: la subida nunca se bloquea
        proceso = subprocess.run([programa, *argumentos], input=datos, capture_output=True, timeout=segundos)
    except (OSError, subprocess.TimeoutExpired) as fallo:
        raise SinGitHub(type(fallo).__name__) from fallo
    if proceso.returncode:
        raise SinGitHub(f"gh ha terminado con error {proceso.returncode}")
    return proceso.stdout.decode("utf-8")


def leer_pr(url):
    return json.loads(_gh(["pr", "view", url, "--json", CAMPOS]))


def _escribir_cuerpo(url, cuerpo):
    servidor, duenno, repositorio, numero = URL_DE_UN_PR.fullmatch(url).groups()
    ruta = f"repos/{duenno}/{repositorio}/pulls/{numero}"
    _gh(["api", "--hostname", servidor, "-X", "PATCH", ruta, "--input", "-"], json.dumps({"body": cuerpo}))


# GitHub mezcla dos formas: las de Actions traen status y conclusion; las de otros servicios, solo state.
def _resultado_de(comprobacion):
    if "state" in comprobacion:
        return comprobacion["state"]
    if comprobacion.get("status") != "COMPLETED":
        return "PENDING"
    return comprobacion.get("conclusion")


def estado_de_la_ci(comprobaciones):
    resultados = [_resultado_de(una) for una in comprobaciones or []]
    if any(uno in SIN_ACABAR for uno in resultados):
        return PENDIENTE
    if any(uno not in ACABADAS_BIEN for uno in resultados):
        return ROJA
    if CON_EXITO not in resultados:
        return SIN_DATOS
    return VERDE


def _linea_de(casilla):
    return re.compile(rf"^([ \t]*[-*+][ \t]+)\[[ xX]\]([ \t]+{re.escape(casilla)})(?: \(`[0-9a-f]+`\))?(?=[ \t]*\r?$)", re.MULTILINE)


def _con_la_linea(cuerpo, casilla, partes):
    marca, cola = partes
    linea = _linea_de(casilla)
    if len(linea.findall(cuerpo)) != 1:
        return None
    return linea.sub(lambda hallada: f"{hallada[1]}[{marca}]{hallada[2]}{cola}", cuerpo)


def cuerpo_marcado(cuerpo, casilla, commit):
    return _con_la_linea(cuerpo, casilla, ("x", f" (`{commit[:LARGO_DEL_COMMIT]}`)"))


def cuerpo_desmarcado(cuerpo, casilla):
    return _con_la_linea(cuerpo, casilla, (" ", ""))


def _dejar(permiso, leido, nuevo):
    if nuevo is None or nuevo == leido["body"]:
        return
    _escribir_cuerpo(permiso.url, nuevo)


def desmarcar(permiso):
    leido = leer_pr(permiso.url)
    if leido["state"] != ABIERTO:
        return olvidar(permiso)
    _dejar(permiso, leido, cuerpo_desmarcado(leido["body"], permiso.casilla))


def _mirar(permiso):
    try:  # norma: permitir try -- un corte de red durante la espera es una mirada perdida, no el final
        return leer_pr(permiso.url)
    except SinGitHub:
        return None


def _es_verde_dos_veces(antes, ahora):
    if not antes or antes["headRefOid"] != ahora["headRefOid"]:
        return False
    return all(estado_de_la_ci(uno["statusCheckRollup"]) == VERDE for uno in (antes, ahora))


def _atender(permiso, antes, ahora):
    """Deja la casilla como toca y dice si ya no hay nada que esperar."""
    if ahora["state"] != ABIERTO:
        olvidar(permiso)
        return True
    if _es_verde_dos_veces(antes, ahora):
        _dejar(permiso, ahora, cuerpo_marcado(ahora["body"], permiso.casilla, ahora["headRefOid"]))
        return True
    estado = estado_de_la_ci(ahora["statusCheckRollup"])
    if estado == VERDE:
        return False
    _dejar(permiso, ahora, cuerpo_desmarcado(ahora["body"], permiso.casilla))
    return estado == ROJA


def _atender_sin_cortar(permiso, antes, ahora):
    try:  # norma: permitir try -- si no se pudo escribir, se vuelve a intentar en la siguiente mirada
        return _atender(permiso, antes, ahora)
    except SinGitHub:
        return False


def _miradas(permiso):
    yield _mirar(permiso)
    for _ in range(SEGUNDOS_MAXIMOS // SEGUNDOS_ENTRE_MIRADAS):
        time.sleep(SEGUNDOS_ENTRE_MIRADAS)
        yield _mirar(permiso)


def vigilar(permiso, commit):
    antes, ha_llegado = None, False
    for ahora in filter(None, _miradas(permiso)):
        # Hasta que GitHub no tenga el commit que se está subiendo, lo que enseña es la CI del anterior.
        ha_llegado = ha_llegado or ahora["headRefOid"] == commit or ahora["state"] != ABIERTO
        if ha_llegado and _atender_sin_cortar(permiso, antes, ahora):
            return
        antes = ahora


def _carpeta():
    return Path.home() / ".claude" / "guardrails" / "entregas"


def _archivo_de(permiso):
    clave = hashlib.sha256(permiso.url.encode()).hexdigest()[:CARACTERES_DE_LA_CLAVE]
    return _carpeta() / f"{clave}.json"


def guardar_permiso(permiso):
    if not URL_DE_UN_PR.fullmatch(permiso.url):
        raise ValueError("la dirección no es la de un pull request")
    _carpeta().mkdir(parents=True, exist_ok=True)
    _archivo_de(permiso).write_text(json.dumps(permiso._asdict()), encoding="utf-8")


def olvidar(permiso):
    _archivo_de(permiso).unlink(missing_ok=True)


def _leer_permiso(archivo):
    try:  # norma: permitir try -- un permiso estropeado no vale, y no puede parar una subida
        permiso = Permiso(**json.loads(archivo.read_text(encoding="utf-8")))
        es_valido = all(isinstance(campo, str) for campo in permiso) and URL_DE_UN_PR.fullmatch(permiso.url)
    except (OSError, ValueError, TypeError):
        return None
    if not es_valido:
        return None
    return permiso


def permisos_de(raiz, rama):
    leidos = filter(None, map(_leer_permiso, sorted(_carpeta().glob("*.json"))))
    return [permiso for permiso in leidos if permiso.rama == rama and Path(permiso.raiz).resolve() == Path(raiz).resolve()]


def _opciones_de_proceso():
    if sys.platform != "win32":
        return {"start_new_session": True}
    # Sin ventana propia: con DETACHED_PROCESS, cada gh que lanzara abriría una.
    return {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}


def vigilar_de_fondo(raiz, rama, commit):
    orden = [sys.executable, str(Path(__file__).resolve()), "--vigilar", "--raiz", str(raiz), "--rama", rama, "--commit", commit]
    nada = subprocess.DEVNULL
    subprocess.Popen(orden, stdin=nada, stdout=nada, stderr=nada, **_opciones_de_proceso())


def al_subir(raiz, rama, commit):
    permisos = permisos_de(raiz, rama)
    if not permisos:
        return
    # Primero se lanza la vigilancia: si falla la red ahora, ella lo corrige después.
    vigilar_de_fondo(raiz, rama, commit)
    for permiso in permisos:
        _desmarcar_y_contarlo(permiso)


def _desmarcar_y_contarlo(permiso):
    try:  # norma: permitir try -- la red nunca bloquea una subida
        desmarcar(permiso)
    except SinGitHub as fallo:
        print(f"guardrails: no se ha podido desmarcar «{permiso.casilla}» ({fallo})")


def _vigilar_todos(raiz, rama, commit):
    for permiso in permisos_de(raiz, rama):
        vigilar(permiso, commit)


def _leer_argumentos():
    lector = argparse.ArgumentParser(description="La casilla de la CI de un pull request.")
    modo = lector.add_mutually_exclusive_group(required=True)
    modo.add_argument("--al-subir", dest="hacer", action="store_const", const=al_subir)
    modo.add_argument("--vigilar", dest="hacer", action="store_const", const=_vigilar_todos)
    lector.add_argument("--rama", required=True)
    lector.add_argument("--commit", required=True)
    lector.add_argument("--raiz", default=".")
    return lector.parse_args()


def principal():
    sys.stdout.reconfigure(encoding="utf-8")
    argumentos = _leer_argumentos()
    argumentos.hacer(argumentos.raiz, argumentos.rama, argumentos.commit)


if __name__ == "__main__":
    principal()
