"""La casilla de la CI de un pull request: marcada solo si la CI está en verde en su último commit.

Al subir otro commit desmarca también las de las pruebas: las del registro pasaron en el commit anterior.
Actúa solo en los PR que la persona aprobó con /guardrails:entrega, y solo cambia esas líneas.
Es autocontenida porque montar-guardarrailes la copia en .githooks/: el pre-push la llama en cada subida.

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

VERSION = "0.18.0"

VERDE, ROJA, PENDIENTE, SIN_DATOS = "verde", "roja", "pendiente", "sin_datos"
ACABADAS_BIEN = ("SUCCESS", "NEUTRAL", "SKIPPED")
SIN_ACABAR = ("PENDING", "EXPECTED")
CON_EXITO = "SUCCESS"
ABIERTO, FUSIONADO = "OPEN", "MERGED"
CON_CONFLICTOS = "CONFLICTING"
EJECUCION_ACABADA, ESPERA_PERMISO = "completed", "action_required"
EJECUCIONES_POR_PAGINA = 100
# Se mira dos veces antes de marcar: hay flujos que arrancan tarde y el PR parece en verde sin ellos.
SEGUNDOS_ENTRE_MIRADAS = 30
SEGUNDOS_MAXIMOS = 30 * 60
SEGUNDOS_POR_LLAMADA = 5
LARGO_DEL_COMMIT = 7
CASILLA = re.compile(r"^((?:[ \t]*>)*[ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+)\[([ xX])\][ \t]+(.+?)([ \t]*\r?)$")
VALLA = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
CARACTERES_DE_LA_CLAVE = 16
URL_DE_UN_PR = re.compile(r"https://([\w.-]+)/([\w-][\w.-]*)/([\w-][\w.-]*)/pull/(\d+)")
CAMPOS = "headRefOid,state,body,mergeable,statusCheckRollup"


class SinGitHub(Exception):
    """No se ha podido leer o escribir en GitHub."""


class SinCasilla(Exception):
    """La casilla ya no está en el mensaje del pull request."""


class Permiso(NamedTuple):
    url: str
    casilla: str
    raiz: str
    rama: str
    pruebas: tuple = ()
    commit: str = ""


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


def _faltan_ejecuciones(permiso, commit):
    """Las que esperan permiso o turno no salen en el PR, que parece en verde sin ellas."""
    servidor, duenno, repositorio, _ = URL_DE_UN_PR.fullmatch(permiso.url).groups()
    ruta = f"repos/{duenno}/{repositorio}/actions/runs?head_sha={commit}&per_page={EJECUCIONES_POR_PAGINA}"
    ejecuciones = json.loads(_gh(["api", "--hostname", servidor, ruta]))["workflow_runs"]
    return any(una["status"] != EJECUCION_ACABADA or una["conclusion"] == ESPERA_PERMISO for una in ejecuciones)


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


def _valla_tras(abierta, linea):
    """La valla de código que queda abierta después de esa línea, como la lee GitHub."""
    valla = VALLA.match(linea.rstrip())
    if not valla:
        return abierta
    marca, resto = valla.groups()
    if abierta:
        cierra = marca.startswith(abierta) and not resto.strip()
        return {True: "", False: abierta}[cierra]
    if marca.startswith("`") and "`" in resto:
        return ""
    return marca


def lineas_con_su_sitio(cuerpo):
    """Cada línea, y si está dentro de un bloque de código."""
    abierta = ""
    for linea in cuerpo.split("\n"):
        antes, abierta = abierta, _valla_tras(abierta, linea)
        yield linea, bool(antes or abierta)


def lineas_con_casillas(cuerpo):
    """Cada línea con su casilla, o None si no la tiene o está dentro de un bloque de código."""
    for linea, es_codigo in lineas_con_su_sitio(cuerpo):
        if es_codigo:
            yield linea, None
            continue
        yield linea, CASILLA.match(linea)


def _con_las_suyas(cuerpo, casilla):
    # Detrás de la nota con el commit alguien puede haber escrito algo: sigue siendo la misma casilla.
    suya = re.compile(rf"{re.escape(casilla)}(?: \(`[0-9a-f]+`\)(.*))?")
    return [(linea, hallada, hallada and suya.fullmatch(hallada[3])) for linea, hallada in lineas_con_casillas(cuerpo)]


def _reescribir(lineas, casilla, partes):
    marca, nota = partes

    def linea_final(linea, hallada, suya):
        if not suya:
            return linea
        hasta_el_texto = linea[: hallada.start(2)] + marca + linea[hallada.end(2) : hallada.start(3)]
        return f"{hasta_el_texto}{casilla}{nota}{suya[1] or ''}{hallada[4]}"

    return "\n".join(linea_final(*una) for una in lineas)


def _cuantas(lineas):
    return sum(bool(suya) for _, _, suya in lineas)


def cuerpo_marcado(cuerpo, casilla, commit):
    lineas = _con_las_suyas(cuerpo, casilla)
    if _cuantas(lineas) != 1:
        return None
    return _reescribir(lineas, casilla, ("x", f" (`{commit[:LARGO_DEL_COMMIT]}`)"))


# Al desmarcar valen todas: una copia marcada diría que la CI está en verde.
def cuerpo_desmarcado(cuerpo, casilla):
    lineas = _con_las_suyas(cuerpo, casilla)
    if not _cuantas(lineas):
        return None
    return _reescribir(lineas, casilla, (" ", ""))


def _sin_lo_caducado(cuerpo, permiso):
    """El mensaje sin lo que solo valía para el commit anterior, y las casillas que ya no encuentra."""
    faltan = []
    for casilla in filter(None, (permiso.casilla, *permiso.pruebas)):
        nuevo = cuerpo_desmarcado(cuerpo, casilla)
        faltan += [casilla] * (nuevo is None)
        cuerpo = nuevo or cuerpo
    return cuerpo, faltan


def _dejar(permiso, leido, nuevo):
    if nuevo is None or nuevo == leido["body"]:
        return
    _escribir_cuerpo(permiso.url, nuevo)


def desmarcar(permiso):
    leido = leer_pr(permiso.url)
    if leido["state"] == FUSIONADO:
        return olvidar(permiso)
    nuevo, faltan = _sin_lo_caducado(leido["body"], permiso)
    _dejar(permiso, leido, nuevo)
    if faltan:
        raise SinCasilla(f"ya no está en el mensaje: {', '.join(faltan)}")


def _mirar(permiso):
    try:  # norma: permitir try -- un corte de red durante la espera es una mirada perdida, no el final
        return leer_pr(permiso.url)
    except SinGitHub:
        return None


def _es_verde_dos_veces(antes, ahora):
    if not antes or antes["headRefOid"] != ahora["headRefOid"]:
        return False
    return all(estado_de_la_ci(uno["statusCheckRollup"]) == VERDE for uno in (antes, ahora))


def _marcar(permiso, ahora):
    commit = ahora["headRefOid"]
    # Con conflictos GitHub no lanza los flujos del pull request: lo que se ve en verde no es toda la CI.
    if cuerpo_marcado(ahora["body"], permiso.casilla, commit) == ahora["body"] or ahora.get("mergeable") == CON_CONFLICTOS:
        return
    if _faltan_ejecuciones(permiso, commit):
        return
    # Se vuelve a leer justo antes de escribir para no pisar lo que alguien acabe de editar.
    fresco = leer_pr(permiso.url)
    if fresco["state"] != ABIERTO or not _es_verde_dos_veces(ahora, fresco):
        return
    _dejar(permiso, fresco, cuerpo_marcado(fresco["body"], permiso.casilla, commit))


def _atender(permiso, antes, ahora):
    """Deja la casilla como toca y dice si ya no hay nada que esperar."""
    if ahora["state"] == FUSIONADO:
        olvidar(permiso)
    if ahora["state"] != ABIERTO:
        return True
    if estado_de_la_ci(ahora["statusCheckRollup"]) != VERDE:
        _dejar(permiso, ahora, cuerpo_desmarcado(ahora["body"], permiso.casilla))
    if _es_verde_dos_veces(antes, ahora):
        _marcar(permiso, ahora)
    # Aunque ya esté marcada se sigue mirando: una comprobación puede llegar tarde o relanzarse.
    return False


def _atender_sin_cortar(permiso, antes, ahora):
    try:  # norma: permitir try -- si no se pudo escribir, se vuelve a intentar en la siguiente mirada
        return _atender(permiso, antes, ahora)
    except SinGitHub:
        return False


def _desmarcar_sin_cortar(permiso):
    """Dice si ya no queda nada que desmarcar: sin red, se vuelve a intentar en la siguiente mirada."""
    try:  # norma: permitir try -- la espera sigue aunque falle la red o alguien haya quitado la casilla
        desmarcar(permiso)
    except SinGitHub:
        return False
    except SinCasilla:
        return True
    return True


def _miradas(permiso):
    yield _mirar(permiso)
    for _ in range(SEGUNDOS_MAXIMOS // SEGUNDOS_ENTRE_MIRADAS):
        time.sleep(SEGUNDOS_ENTRE_MIRADAS)
        yield _mirar(permiso)


def vigilar(permiso, commit):
    antes, ha_llegado = None, False
    # Una sola vez: si después la persona las vuelve a marcar, es cosa suya.
    estan_al_dia = not permiso.pruebas or commit == permiso.commit
    for ahora in filter(None, _miradas(permiso)):
        # Hasta que GitHub no tenga el commit que se está subiendo, lo que enseña es la CI del anterior.
        ha_llegado = ha_llegado or ahora["headRefOid"] == commit or ahora["state"] != ABIERTO
        if ha_llegado and not estan_al_dia:
            estan_al_dia = _desmarcar_sin_cortar(permiso)
            ahora = _mirar(permiso) or ahora
        if estan_al_dia and not permiso.casilla:
            return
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
        leido = json.loads(archivo.read_text(encoding="utf-8"))
        permiso = Permiso(**{**leido, "pruebas": tuple(leido.get("pruebas", ()))})
        textos = (*permiso._replace(pruebas=""), *permiso.pruebas)
        es_valido = all(isinstance(campo, str) for campo in textos) and URL_DE_UN_PR.fullmatch(permiso.url)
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
    except (SinGitHub, SinCasilla) as fallo:
        print(f"guardrails: no se ha podido desmarcar una casilla del PR ({fallo})")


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
