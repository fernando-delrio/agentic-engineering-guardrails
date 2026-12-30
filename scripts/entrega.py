"""La entrega: el mensaje del pull request con cada casilla unida a su prueba.

Los datos salen de git, del registro de pruebas y de GitHub; el agente solo escribe el qué y el porqué.
Se publica el texto exacto que aprobó la persona. Después, la casilla de la CI la mantiene casilla_ci.py.

Uso: python entrega.py (--datos | --proponer | --publicar HUELLA) [--raiz RUTA]
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple

import casilla_ci
import tarjeta

CARPETA = ".guardrails/entrega"
CARPETAS_DE_LA_PLANTILLA = (".github", ".", "docs")
NOMBRE_DE_LA_PLANTILLA = "pull_request_template"
PLANTILLA_POR_DEFECTO = """## Qué y por qué

## Cómo se ha probado

## Sin probar

## Casillas

- [ ] Las pruebas pasan
- [ ] La CI está en verde
"""
SEGUNDOS_PARA_PUBLICAR = 30
LARGO_DE_LA_HUELLA = 16
HUELLA = re.compile(rf"[0-9a-f]{{{LARGO_DE_LA_HUELLA}}}")
URL_DEL_REMOTO = re.compile(r"(?:https?://|ssh://)?(?:[^@/]+@)?([\w.-]+)(?::\d+)?[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?")
SIN_PR, SIN_CUERPO = "nuevo", "-"

CI, PRUEBAS, PERSONA = "ci", "pruebas", "persona"
# Solo frases enteras que afirman una cosa. Con dos afirmaciones, o ante la duda, la casilla es de la persona.
FRASES = (
    (CI, re.compile(r"(the |all )?ci( is| checks?)? (green|pass(es|ing|ed)?)|(la )?ci (est[áa] )?(en verde|pasa)", re.IGNORECASE)),
    (PRUEBAS, re.compile(
        r"(all )?(the )?tests? (are )?pass(es|ing|ed)?|`(npm|pnpm|yarn) test` pass(es|ing)?|`pytest` pass(es|ing)?"
        r"|(todas )?(las pruebas|los tests) (pasan|en verde)", re.IGNORECASE)),
)
# Una lista dentro de otra en la misma línea: GitHub la pinta marcada y aquí no se sabría qué la demuestra.
CASILLA_RARA = re.compile(r"^(?:[ \t]*(?:>|[-*+][ \t]|\d{1,9}[.)][ \t]))+[ \t]*\[[xX]\](?:[ \t]|$)")
COMMIT_ANOTADO = re.compile(r" \(`[0-9a-f]+`\)$")
NINGUNA = "ninguna"

BAJO, MEDIO, ALTO = "bajo", "medio", "alto"
SIN_RIESGO = ("*.md", "*.txt", "*.png", "*.jpg", "*.jpeg", "*.gif", "*.svg", "*.webp", "docs/*")
QUE_Y_POR_QUE = "¿Qué cambia y por qué?"
QUE_SE_ROMPE = "¿Qué puede romperse y a quién le afectaría?"
QUE_LO_DETECTA = "¿Qué prueba fallaría si estuviera mal?"
COMO_SE_DESHACE = "¿Cómo se deshace?"
# Con riesgo alto se pregunta siempre. Un equipo que esté aprendiendo puede pedirlo también en el medio.
PREGUNTAR_DESDE = {BAJO: (BAJO, MEDIO, ALTO), MEDIO: (MEDIO, ALTO), ALTO: (ALTO,)}
PREGUNTAS = {
    BAJO: [],
    MEDIO: [QUE_Y_POR_QUE, QUE_SE_ROMPE],
    ALTO: [QUE_Y_POR_QUE, QUE_SE_ROMPE, QUE_LO_DETECTA, COMO_SE_DESHACE],
}

APARTADO_SIN_PROBAR = re.compile(r"^#{1,6} .*(sin probar|sin comprobar|not tested|untested|not verified|unverified)", re.IGNORECASE | re.MULTILINE)
NO_DEBE_SALIR = (
    ("una ruta de tu carpeta personal", re.compile(r"[a-z]:[\\/]+users[\\/]+\w|(?<![\w.])/(home|users)/\w", re.IGNORECASE)),
    ("algo con forma de clave", re.compile(
        r"\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}|\b[sr]k[-_][\w-]{20,}|\bAKIA[0-9A-Z]{16}\b|\bxox[a-z]-[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY")),
)
# Controles y marcas que cambian el orden de lectura: lo aprobado no sería lo que se vio.
INVISIBLES = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\ufeff]")


class Lugar(NamedTuple):
    destino: str
    base: str
    duenno: str
    rama: str
    commit: str
    rango: str


class Abierto(NamedTuple):
    url: str
    titulo: str
    cuerpo: str


class Propuesta(NamedTuple):
    titulo: str
    destino: str
    base: str
    rama: str
    commit: str
    pr: str
    anterior: str
    sin_prueba: str
    cuerpo: str


class Resultado(NamedTuple):
    huella: str
    texto: str
    sin_prueba: list


def _git(raiz, *argumentos):
    return tarjeta._git(raiz, *argumentos).strip()


def _github(argumentos, datos=None):
    entrada = None
    if datos:
        entrada = json.dumps(datos)
    try:  # norma: permitir try -- el fallo de gh se cuenta en una frase, no con una traza
        return json.loads(casilla_ci._gh(argumentos, entrada, SEGUNDOS_PARA_PUBLICAR))
    except casilla_ci.SinGitHub as fallo:
        raise SystemExit(f"entrega: no se ha podido hablar con GitHub ({fallo})") from fallo


def _url_de_origin(raiz):
    return _git(raiz, "remote", "get-url", "origin")


def _partes_del_remoto(url):
    hallado = URL_DEL_REMOTO.fullmatch(url)
    if not hallado:
        raise SystemExit("entrega: el remoto origin no parece un repositorio de GitHub")
    return hallado.groups()


def _ver_repositorio(nombre):
    return _github(["repo", "view", nombre, "--json", "nameWithOwner,parent,defaultBranchRef"])


def _repositorio_de_destino(servidor, repositorio):
    padre = repositorio.get("parent")
    if not padre:
        return repositorio
    # Desde un fork, el PR va al repositorio original.
    return _ver_repositorio(f"{servidor}/{padre['owner']['login']}/{padre['name']}")


def _referencia_de_la_base(raiz, destino, base):
    remotos = _git(raiz, "remote").split()
    es_el_destino = {remoto: destino.lower() in _git(raiz, "remote", "get-url", remoto).lower() for remoto in remotos}
    candidatos = sorted(remotos, key=lambda remoto: (not es_el_destino[remoto], remoto != "origin"))
    hallada = next((f"{remoto}/{base}" for remoto in candidatos if tarjeta._existe(raiz, f"{remoto}/{base}")), None)
    if not hallada:
        raise SystemExit(f"entrega: no encuentro la rama {base} del destino en este ordenador; haz antes un git fetch")
    return hallada


def situar(raiz):
    servidor, duenno, nombre = _partes_del_remoto(_url_de_origin(raiz))
    repositorio = _repositorio_de_destino(servidor, _ver_repositorio(f"{servidor}/{duenno}/{nombre}"))
    destino, base = repositorio["nameWithOwner"], repositorio["defaultBranchRef"]["name"]
    rama = _git(raiz, "branch", "--show-current")
    if rama in ("", base):
        raise SystemExit(f"entrega: hace falta estar en una rama propia, no en {rama or 'un commit suelto'}")
    comun = _git(raiz, "merge-base", _referencia_de_la_base(raiz, destino, base), "HEAD")
    commit = _git(raiz, "rev-parse", "HEAD")
    return Lugar(f"{servidor}/{destino}", base, duenno, rama, commit, f"{comun}..HEAD")


def _saltos_simples(texto):
    return (texto or "").replace("\r\n", "\n")


def pr_abierto(lugar):
    campos = "url,title,body,headRepositoryOwner"
    abiertos = _github(["pr", "list", "-R", lugar.destino, "--head", lugar.rama, "--state", "open", "--json", campos])
    suyos = [uno for uno in abiertos if (uno["headRepositoryOwner"] or {}).get("login", "").lower() == lugar.duenno.lower()]
    if not suyos:
        return None
    return Abierto(suyos[0]["url"], suyos[0]["title"], _saltos_simples(suyos[0]["body"]))


def _es_la_plantilla(ruta):
    nombre = NOMBRE_DE_LA_PLANTILLA
    return ruta.is_file() and ruta.suffix.lower() == ".md" and nombre in (ruta.stem.lower(), ruta.parent.name.lower())


def leer_plantilla(raiz):
    carpetas = [raiz / carpeta for carpeta in CARPETAS_DE_LA_PLANTILLA]
    rutas = [ruta for carpeta in carpetas for patron in ("*", "*/*.md") for ruta in sorted(carpeta.glob(patron))]
    hallada = next(filter(_es_la_plantilla, rutas), None)
    if not hallada:
        return PLANTILLA_POR_DEFECTO
    return _saltos_simples(hallada.read_text(encoding="utf-8", errors="replace"))


def _ajustes(raiz):
    propios = tarjeta._configuracion(raiz).get("entrega")
    if not isinstance(propios, dict):
        return {}
    return propios


def _casillas_del_proyecto(raiz):
    casillas = _ajustes(raiz).get("casillas")
    if not isinstance(casillas, list):
        return []
    return casillas


def _preguntas_para(raiz, nivel):
    desde = str(_ajustes(raiz).get("preguntar_desde"))
    if nivel not in PREGUNTAR_DESDE.get(desde, PREGUNTAR_DESDE[ALTO]):
        return []
    return PREGUNTAS[nivel]


def _vale_para(regla, texto):
    if not isinstance(regla, dict) or regla.get("demuestra") not in (CI, PRUEBAS, PERSONA):
        return False
    contiene = regla.get("contiene")
    return isinstance(contiene, str) and bool(contiene) and contiene.lower() in texto.lower()


def quien_demuestra(texto, propias):
    propia = next((regla["demuestra"] for regla in propias if _vale_para(regla, texto)), None)
    if propia:
        return propia
    frase = texto.strip().rstrip(".")
    return next((quien for quien, patron in FRASES if patron.fullmatch(frase)), PERSONA)


def _texto_de(casilla):
    return COMMIT_ANOTADO.sub("", casilla[3])


def leer_casillas(cuerpo, propias):
    halladas = [casilla for _, casilla in casilla_ci.lineas_con_casillas(cuerpo) if casilla]
    return [
        {"texto": _texto_de(una), "marcada": una[2] != " ", "demuestra": quien_demuestra(_texto_de(una), propias)} for una in halladas
    ]


def _marca_de(casilla, demuestra, han_pasado):
    marcas = {CI: " ", PRUEBAS: {True: "x", False: " "}[han_pasado], PERSONA: casilla[2]}
    return marcas[demuestra]


def _con_sus_marcas(cuerpo, propias, han_pasado):
    def linea_final(linea, casilla):
        if not casilla:
            return linea
        texto = _texto_de(casilla)
        return f"{casilla[1]}[{_marca_de(casilla, quien_demuestra(texto, propias), han_pasado)}] {texto}"

    return "\n".join(linea_final(linea, casilla) for linea, casilla in casilla_ci.lineas_con_casillas(cuerpo))


def _coincide(ruta, patrones):
    return any(fnmatch.fnmatchcase(ruta.lower(), patron) for patron in patrones)


def _nivel_de(ruta, delicados):
    if _coincide(ruta, delicados):
        return ALTO
    if _coincide(ruta, SIN_RIESGO):
        return BAJO
    return MEDIO


def riesgo_de(raiz, rutas):
    delicados = tarjeta._patrones_de_riesgo(raiz)
    por_ruta = {ruta: _nivel_de(ruta, delicados) for ruta in rutas}
    nivel = next((uno for uno in (ALTO, MEDIO) if uno in por_ruta.values()), BAJO)
    return {"nivel": nivel, "delicados": [ruta for ruta in rutas if por_ruta[ruta] == ALTO], "preguntas": _preguntas_para(raiz, nivel)}


def _textos(lineas, nivel):
    return [una["texto"] for una in lineas if una["nivel"] == nivel]


def _lo_que_dice_la_tarjeta(raiz, rango):
    leida = tarjeta.construir_tarjeta(raiz, rango, [])
    return {
        "demostrado": _textos(leida["demuestra"], tarjeta.OK),
        "sin_comprobar": _textos(leida["sin_comprobar"], tarjeta.AVISO),
        "ojo": _textos(leida["trampas"], tarjeta.AVISO),
    }


def reunir_datos(raiz):
    # Antes de que el agente escriba el borrador: si git lo viera, el repositorio parecería tener cambios sin commitear.
    _preparar_carpeta(raiz)
    lugar = situar(raiz)
    abierto = pr_abierto(lugar) or Abierto(None, "", leer_plantilla(raiz))
    rutas = [cambio.ruta for cambio in tarjeta.cambios_de_la_subida(raiz, lugar.rango)]
    return {
        "destino": lugar.destino, "base": lugar.base, "rama": f"{lugar.duenno}:{lugar.rama}", "pr": abierto.url,
        "titulo": abierto.titulo, "texto": abierto.cuerpo,
        "casillas": leer_casillas(abierto.cuerpo, _casillas_del_proyecto(raiz)),
        "archivos": rutas, "commits": _git(raiz, "log", "--format=%s", lugar.rango).splitlines(),
        "riesgo": riesgo_de(raiz, rutas), **_lo_que_dice_la_tarjeta(raiz, lugar.rango),
        "borrador": str(ruta_del_borrador(raiz, lugar.rama)),
    }


def ruta_del_borrador(raiz, rama):
    return raiz / CARPETA / f"borrador-{re.sub(r'[^A-Za-z0-9_-]', '-', rama)}.md"


def ruta_de_la_propuesta(raiz, huella):
    if not HUELLA.fullmatch(huella):
        raise SystemExit("entrega: esa huella no tiene la forma de una huella")
    return raiz / CARPETA / f"{huella}.md"


def _preparar_carpeta(raiz):
    carpeta = raiz / CARPETA
    carpeta.mkdir(parents=True, exist_ok=True)
    # Se ignora sola: en un repositorio ajeno no se puede tocar su .gitignore.
    (carpeta / ".gitignore").write_text("*\n", encoding="utf-8")


def _leer_borrador(raiz, rama):
    ruta = ruta_del_borrador(raiz, rama)
    if not ruta.is_file():
        raise SystemExit(f"entrega: falta el borrador en {ruta}")
    cabecera, _, cuerpo = _saltos_simples(ruta.read_text(encoding="utf-8")).partition("\n")
    etiqueta, _, titulo = cabecera.partition(":")
    if etiqueta != "Título" or not titulo.strip():
        raise SystemExit("entrega: la primera línea del borrador tiene que ser «Título: …»")
    return titulo.strip(), cuerpo.strip("\n") + "\n"


def _es_una_casilla_rara(linea):
    return bool(CASILLA_RARA.match(linea)) and not casilla_ci.CASILLA.match(linea)


def _revisar(titulo, cuerpo):
    todo = f"{titulo}\n{cuerpo}"
    hallado = next((nombre for nombre, patron in NO_DEBE_SALIR if patron.search(todo)), None)
    if hallado:
        raise SystemExit(f"entrega: el mensaje lleva {hallado}, y eso no debe salir")
    if INVISIBLES.search(todo):
        raise SystemExit("entrega: el mensaje lleva caracteres invisibles que la persona no vería al aprobarlo")
    if any(_es_una_casilla_rara(linea) for linea, es_codigo in casilla_ci.lineas_con_su_sitio(cuerpo) if not es_codigo):
        raise SystemExit("entrega: hay una casilla marcada que no se sabe leer; escríbela como «- [ ] texto»")
    if not APARTADO_SIN_PROBAR.search(cuerpo):
        raise SystemExit("entrega: falta el apartado de lo que queda sin probar («## Sin probar», «## Not tested»)")


def _huella_de(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:LARGO_DE_LA_HUELLA]


def _sin_la_marca_de_la_ci(cuerpo, propias):
    def linea_final(linea, casilla):
        if not casilla or quien_demuestra(_texto_de(casilla), propias) != CI:
            return linea
        return f"{casilla[1]}[ ] {_texto_de(casilla)}"

    return "\n".join(linea_final(linea, casilla) for linea, casilla in casilla_ci.lineas_con_casillas(cuerpo))


def _huella_de_lo_publicado(abierto, propias):
    # La casilla de la CI cambia sola: no cuenta como una edición de otra persona. Todo lo demás, sí.
    return _huella_de(f"{abierto.titulo}\n{_sin_la_marca_de_la_ci(abierto.cuerpo, propias)}")


def _como_texto(propuesta):
    cabeceras = (
        ("Título", propuesta.titulo), ("Destino", propuesta.destino), ("Base", propuesta.base), ("Rama", propuesta.rama),
        ("Commit", propuesta.commit), ("PR", propuesta.pr), ("Texto anterior", propuesta.anterior),
        ("Marcado sin prueba", propuesta.sin_prueba),
    )
    return "\n".join(f"{nombre}: {valor}" for nombre, valor in cabeceras) + "\n\n" + propuesta.cuerpo


def leer_propuesta(raiz, huella):
    ruta = ruta_de_la_propuesta(raiz, huella)
    if not ruta.is_file():
        raise SystemExit("entrega: no hay ninguna propuesta con esa huella")
    texto = ruta.read_bytes().decode("utf-8")
    if _huella_de(texto) != huella:
        raise SystemExit("entrega: el mensaje no coincide con su huella; hay que proponerlo otra vez")
    cabeceras, _, cuerpo = texto.partition("\n\n")
    return Propuesta(*(linea.split(": ", 1)[1] for linea in cabeceras.split("\n")), cuerpo)


def _anterior_de(abierto, propias):
    if not abierto:
        return SIN_PR, SIN_CUERPO
    return abierto.url, _huella_de_lo_publicado(abierto, propias)


def proponer(raiz):
    _preparar_carpeta(raiz)
    lugar, propias = situar(raiz), _casillas_del_proyecto(raiz)
    titulo, borrador = _leer_borrador(raiz, lugar.rama)
    _revisar(titulo, borrador)
    cuerpo = _con_sus_marcas(borrador, propias, tarjeta.han_pasado_todas_las_pruebas(raiz, lugar.rango))
    pr, anterior = _anterior_de(pr_abierto(lugar), propias)
    sin_prueba = [una["texto"] for una in leer_casillas(cuerpo, propias) if una["marcada"] and una["demuestra"] == PERSONA]
    marcado, rama = " · ".join(sin_prueba) or NINGUNA, f"{lugar.duenno}:{lugar.rama}"
    texto = _como_texto(Propuesta(titulo, lugar.destino, lugar.base, rama, lugar.commit, pr, anterior, marcado, cuerpo))
    huella = _huella_de(texto)
    ruta_de_la_propuesta(raiz, huella).write_bytes(texto.encode("utf-8"))
    return Resultado(huella, texto, sin_prueba)


def _comprobar_que_sigue_igual(raiz, propuesta, lugar):
    if propuesta.commit != lugar.commit:
        raise SystemExit("entrega: hay otro commit desde la propuesta; hay que proponerla otra vez")
    subido = _git(raiz, "ls-remote", "origin", f"refs/heads/{lugar.rama}").split("\t")[0]
    if subido != lugar.commit:
        raise SystemExit("entrega: falta subir la rama; hazlo tú y vuelve a publicar")
    if _anterior_de(pr_abierto(lugar), _casillas_del_proyecto(raiz)) != (propuesta.pr, propuesta.anterior):
        raise SystemExit("entrega: el PR ha cambiado en GitHub desde la propuesta; hay que proponerla otra vez")


def _enviar(propuesta):
    servidor, repositorio = propuesta.destino.split("/", 1)
    datos = {"title": propuesta.titulo, "body": propuesta.cuerpo}
    if propuesta.pr == SIN_PR:
        metodo, ruta = "POST", f"repos/{repositorio}/pulls"
        datos = {**datos, "head": propuesta.rama, "base": propuesta.base}
    if propuesta.pr != SIN_PR:
        metodo, ruta = "PATCH", f"repos/{repositorio}/pulls/{propuesta.pr.rsplit('/', 1)[1]}"
    return _github(["api", "--hostname", servidor, "-X", metodo, ruta, "--input", "-"], datos)["html_url"]


def _cuidar_las_casillas(raiz, propuesta, url):
    casillas = leer_casillas(propuesta.cuerpo, _casillas_del_proyecto(raiz))
    de_la_ci = next((una["texto"] for una in casillas if una["demuestra"] == CI), "")
    de_las_pruebas = tuple(una["texto"] for una in casillas if una["demuestra"] == PRUEBAS)
    if not de_la_ci and not de_las_pruebas:
        return
    rama = propuesta.rama.split(":", 1)[1]
    casilla_ci.guardar_permiso(casilla_ci.Permiso(url, de_la_ci, str(raiz), rama, de_las_pruebas, propuesta.commit))
    if de_la_ci:
        casilla_ci.vigilar_de_fondo(raiz, rama, propuesta.commit)


def publicar(raiz, huella):
    propuesta = leer_propuesta(raiz, huella)
    _comprobar_que_sigue_igual(raiz, propuesta, situar(raiz))
    url = _enviar(propuesta)
    _cuidar_las_casillas(raiz, propuesta, url)
    return url


def aviso_de_la_copia(raiz):
    copia = Path(raiz) / ".githooks" / "casilla_ci.py"
    if not copia.is_file() or f'VERSION = "{casilla_ci.VERSION}"' in copia.read_text(encoding="utf-8", errors="replace"):
        return ""
    return "Ojo: .githooks/casilla_ci.py es de otra versión y al subir otro commit no desmarcaría nada. Cópiala de nuevo del plugin."


def _contar_propuesta(resultado):
    avisos = [f"Marcada sin prueba, confírmala tú: {texto}" for texto in resultado.sin_prueba]
    return "\n".join([resultado.texto, "---", *avisos, f"Huella del mensaje: {resultado.huella}"])


def _leer_argumentos():
    lector = argparse.ArgumentParser(description="El mensaje del pull request, con cada casilla unida a su prueba.", allow_abbrev=False)
    modo = lector.add_mutually_exclusive_group(required=True)
    modo.add_argument("--datos", action="store_true", help="lo que hace falta para escribir el borrador, en JSON")
    modo.add_argument("--proponer", action="store_true", help="revisa el borrador y da el mensaje con su huella")
    modo.add_argument("--publicar", metavar="HUELLA", help="publica ese mensaje exacto; necesita la aprobación de la persona")
    lector.add_argument("--raiz", default=".")
    return lector.parse_args()


def principal():
    sys.stdout.reconfigure(encoding="utf-8")
    argumentos = _leer_argumentos()
    raiz = Path(tarjeta._git(argumentos.raiz, "rev-parse", "--show-toplevel").strip())
    if argumentos.datos:
        return print(json.dumps(reunir_datos(raiz), ensure_ascii=False, indent=2))
    if argumentos.proponer:
        return print(_contar_propuesta(proponer(raiz)))
    print(publicar(raiz, argumentos.publicar))
    return print(aviso_de_la_copia(raiz), end="")


if __name__ == "__main__":
    principal()
