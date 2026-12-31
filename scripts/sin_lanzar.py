"""Qué pruebas de un proyecto no lanza nada antes de publicar. Solo lee texto: no ejecuta nada del proyecto.

Uso: python sin_lanzar.py [ruta_del_repositorio]

Busca los archivos de prueba, las órdenes que saltan solas (`.githooks`, `.husky` y los flujos de GitHub con
`push` o `pull_request`) y qué archivos abarca cada una. Si no entiende una orden lo dice: nunca «todo bien».
Lo que se lanza a mano a propósito se apunta, con su motivo, en `.guardrails/config.json`:
    "solo_a_mano": {"e2e": "necesita Chrome y PostgreSQL"}
Entiende pytest, unittest, Vitest, Jest, `node --test` y Playwright. Solo biblioteca estándar.
"""

import fnmatch
import json
import os
import posixpath
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

CI, ANTES_DE_SUBIR = "ci", "antes de subir"
SE_LANZA, DUDA, NO_SE_LANZA = "se lanza", "duda", "no se lanza"
CARPETAS_AJENAS = {"node_modules", ".venv", "venv", ".git", "dist", "build"}
MIN_CARACTERES_DE_MOTIVO = 8
VUELTAS_COMO_MUCHO = 6

NOMBRE_DE_JAVASCRIPT = re.compile(r"\.(test|spec)\.([mc]?[jt]s|[jt]sx)$")
NOMBRES_DE_PYTEST = ("test_*.py", "*_test.py")
IMPORTA_PRUEBAS = re.compile(r"^\s*(?:import|from)\s+(?:pytest|unittest|playwright)\b", re.MULTILINE)
DEFINE_PRUEBAS = re.compile(r"^\s*(?:async\s+)?def test_", re.MULTILINE)

FLUJOS = re.compile(r"\.github/workflows/[^/]+\.ya?ml$")
GANCHOS = re.compile(r"\.(?:githooks|husky)/pre-(?:push|commit)$")
SALTA_AL_SUBIR = re.compile(r"\b(?:push|pull_request|pull_request_target|merge_group|workflow_call)\b")
CUANDO_SALTA = re.compile(r"^[\"']?on[\"']?:.*(?:\n(?:[ \t].*)?)*", re.MULTILINE)
LINEA_DE_COMENTARIO = re.compile(r"^[ \t]*#.*$", re.MULTILINE)
CLAVE_RUN = re.compile(r"^\s*(?:-\s+)?(?=run:)")
INICIO_DE_PASO = re.compile(r"^\s*-\s+")
ENTRE_COMILLAS = re.compile(r"^([\"'])(.*)\1$")
BLOQUE_DE_YAML = re.compile(r"^([|>])[+-]?\d?\s*$")
CARPETA_POR_DEFECTO = re.compile(r"^([ \t]*)defaults:\s*\n\1[ \t]+run:\s*\n(?:\1[ \t]+.*\n)*?\1[ \t]+working-directory:\s*(\S+)", re.MULTILINE)

COMENTARIO = re.compile(r"(?:^|\s)#.*$", re.MULTILINE)
SEPARADORES = re.compile(r"\n|&&|\|\||;|\|")
FALLO_TAPADO = re.compile(r"\|\|\s*(?:true|:|exit 0|echo)(?!.*exit [1-9])")
PALABRAS_DE_DELANTE = re.compile(r"^(?:(?:if|then|else|elif|do|!|\{|\(|exec|time|env|sudo|npx|\w+=\S*)\s+)+")
NO_LANZA_NADA = re.compile(
    r"^(?:echo|printf|git|cat|grep|ls|which|rm|cp|mkdir|export|test|\[)\s"
    r"|\b(?:pip3?|npm|pnpm|yarn|uv|poetry|bun|pipx|apt|apt-get|brew|playwright)(?:\.cmd)?\s+(?:-\S+\s+|pip\s+)*"
    r"(?:install|add|ci|i|sync|uninstall|audit)\b"
)
NO_SE_ENTIENDE = re.compile(
    r"^(?:tox|nox)\b"
    r"|^(?:make|just|task|hatch|invoke)(?:\s+-\S+)*(?:\s*$|\s.*(?:test|check|verif))"
    r"|\b(?:turbo|nx|lerna)\b.*test"
    r"|\b(?:npm|pnpm|yarn)\b(?=.*test).*\s(?:-r|--recursive|-w|--workspaces?|--filter|workspaces?)\b"
    r"|^(?:npm-run-all2?|run-s|run-p|concurrently|wireit)\b"
    r"|\b(?:mocha|ava|cypress run|karma|jasmine|deno test|ng test|react-scripts test)\b"
)
CAMBIO_DE_CARPETA = re.compile(r"^cd\s+[\"']?([^\"'\s]+)")
GUION_DE_NPM = re.compile(r"\b(?:npm|pnpm|yarn)(?:\.cmd)?\s(?:.*?\s)?(?:(?:run|run-script)\s+([\w:.-]+)|(test|t)(?=\s|$))(.*)")
GUION_SIN_RUN = re.compile(r"\b(?:pnpm|yarn)(?:\.cmd)?\s+([\w:.-]+)(.*)")
PREFIJO_DE_NPM = re.compile(r"\s(?:--prefix|-C|--dir|--cwd)[ =][\"']?([^\"'\s]+)[\"']?")
PROGRAMA = re.compile(r"(?:^|[\s/\\])[\"']?(?:\S*python[\d.]*(?:\.exe)?|py|\$\{?\w+\}?|node|sh|bash|tsx|ts-node|bun)[\"']?\s+(?:-X\s+\S+\s+|--?\S+\s+)*(?:run\s+)?[\"']?([\w./-]+\.(?:py|sh|[mc]?[jt]s))(?=[\"'\s]|$)(.*)")
PARECE_DE_PRUEBAS = re.compile(r"test|spec|prueba", re.IGNORECASE)
MODULO = re.compile(r"\s-m\s+([\w.]+)(.*)")
PROGRAMA_DIRECTO = re.compile(r"^\.?/?([\w./-]+\.(?:py|sh))(?=\s|$)(.*)")

# Lo que un programa propio puede lanzar por dentro, escrito entre comillas en su código.
DENTRO_DE_UN_PROGRAMA = {"pytest": "pytest", "unittest": "python -m unittest discover", "vitest": "vitest run", "playwright": "playwright test"}


class Orden(NamedTuple):
    texto: str
    carpeta: str
    origen: str


class Alcance(NamedTuple):
    """Archivos que lanza una orden: bajo `carpetas`, con nombre de `nombres` y algún trozo de `trozos`."""

    lenguaje: str
    carpetas: tuple
    nombres: tuple
    trozos: tuple = ()
    excluidas: tuple = ()
    is_con_filtro: bool = False


class Mirado(NamedTuple):
    total: int
    sin_lanzar: list
    dudosas: list
    solo_antes_de_subir: list
    a_mano: list
    sin_motivo: list
    no_entendidas: list
    fuentes: list


def _leer(ruta):
    if not ruta.is_file():
        return ""
    return ruta.read_text(encoding="utf-8", errors="replace")


def _leer_json(ruta):
    try:  # norma: permitir try -- un JSON estropeado no puede tumbar el informe
        datos = json.loads(_leer(ruta) or "{}")
    except json.JSONDecodeError:
        return {}
    if not isinstance(datos, dict):
        return {}
    return datos


def _unir(carpeta, ruta):
    limpia = re.sub(r"\$\{\{\s*github\.workspace\s*\}\}/?", "", ruta.strip("\"'")).replace("\\", "/")
    unida = posixpath.normpath(posixpath.join(carpeta, limpia))
    return re.sub(r"^\.$", "", unida)


def archivos_del_proyecto(raiz):
    """Los de Git, también los nuevos sin guardar; sin Git, los de la carpeta."""
    orden = ["git", "-C", str(raiz), "-c", "core.quotepath=off", "ls-files", "-co", "--exclude-standard"]
    proceso = subprocess.run(orden, capture_output=True, encoding="utf-8", errors="replace")
    rutas = proceso.stdout.splitlines()
    if proceso.returncode:
        rutas = _recorrer(raiz)
    return sorted(ruta for ruta in set(rutas) if not CARPETAS_AJENAS & set(ruta.split("/")))


def _recorrer(raiz):
    rutas = []
    for carpeta, subcarpetas, archivos in os.walk(raiz):
        subcarpetas[:] = [nombre for nombre in subcarpetas if nombre not in CARPETAS_AJENAS]
        rutas += [(Path(carpeta) / archivo).relative_to(raiz).as_posix() for archivo in archivos]
    return rutas


def _is_prueba_de_python(raiz, archivo):
    if not archivo.endswith(".py"):
        return False
    texto = _leer(raiz / archivo)
    if not DEFINE_PRUEBAS.search(texto):
        return False
    nombre = posixpath.basename(archivo)
    return bool(IMPORTA_PRUEBAS.search(texto)) or any(fnmatch.fnmatch(nombre, patron) for patron in NOMBRES_DE_PYTEST)


def pruebas_del_proyecto(raiz, archivos):
    # Git sigue nombrando los borrados sin guardar.
    de_javascript = [archivo for archivo in archivos if NOMBRE_DE_JAVASCRIPT.search(archivo) and (raiz / archivo).is_file()]
    return sorted(de_javascript + [archivo for archivo in archivos if _is_prueba_de_python(raiz, archivo)])


# Órdenes que saltan solas


def _sangria(linea):
    return len(linea) - len(linea.lstrip())


def _seguir_mientras(lineas, desde, minimo):
    """Índice de la primera línea, a partir de `desde`, con menos sangría que `minimo`."""
    fuera = (i for i in range(desde, len(lineas)) if lineas[i].strip() and _sangria(lineas[i]) < minimo)
    return next(fuera, len(lineas))


def _claves_a(lineas, columna):
    """Las claves escritas justo en esa columna, también la que va detrás del guion del paso."""
    con_guion = [linea[columna:] for linea in lineas if len(linea) > columna and not linea[:columna].strip(" -") and linea[columna] != " "]
    return dict(clave.split(":", 1) for clave in con_guion if ":" in clave)


def _is_consentido(claves):
    return claves.get("continue-on-error", "").strip() == "true"


def _trabajo_de(lineas, paso):
    cabecera = next((i for i in range(paso, -1, -1) if lineas[i].strip() == "steps:"), 0)
    sangria = _sangria(lineas[cabecera])
    arriba = next((i for i in range(cabecera, -1, -1) if lineas[i].strip() and _sangria(lineas[i]) < sangria), 0)
    return lineas[arriba + 1 : _seguir_mientras(lineas, cabecera, sangria)], sangria


def _carpeta_del_paso(claves, trabajo, texto):
    del_trabajo = CARPETA_POR_DEFECTO.search("\n".join(trabajo) + "\n")
    del_flujo = re.search(CARPETA_POR_DEFECTO.pattern.replace("^([ \\t]*)", "^()", 1), texto, re.MULTILINE)
    por_defecto = [hallada.group(2) for hallada in (del_trabajo, del_flujo) if hallada]
    return _unir("", next(iter([*filter(None, [claves.get("working-directory", "").strip()]), *por_defecto]), "."))


def _texto_del_run(valor, cuerpo):
    bloque = BLOQUE_DE_YAML.match(valor)
    if not bloque:
        return ENTRE_COMILLAS.sub(r"\2", " ".join([valor, *(linea.strip() for linea in cuerpo)]))
    return {"|": "\n", ">": " "}[bloque.group(1)].join(linea.strip() for linea in cuerpo)


def _paso_en(lineas, donde, texto):
    columna = CLAVE_RUN.match(lineas[donde]).end()
    valor = lineas[donde][columna:].split(":", 1)[1].strip()
    if not valor:
        return []
    guiones = (i for i in range(donde, -1, -1) if (m := INICIO_DE_PASO.match(lineas[i])) and m.end() == columna)
    inicio = next(guiones, donde)
    claves = _claves_a(lineas[inicio : _seguir_mientras(lineas, inicio + 1, columna)], columna)
    trabajo, sangria = _trabajo_de(lineas, inicio)
    if _is_consentido(claves) or _is_consentido(_claves_a(trabajo, sangria)):
        return []
    cuerpo = lineas[donde + 1 : _seguir_mientras(lineas, donde + 1, columna + 1)]
    return [Orden(_texto_del_run(valor, cuerpo), _carpeta_del_paso(claves, trabajo, texto), CI)]


def _ordenes_del_flujo(texto):
    limpio = LINEA_DE_COMENTARIO.sub("", texto.replace("\r\n", "\n"))
    cuando = CUANDO_SALTA.search(limpio)
    if not cuando or not SALTA_AL_SUBIR.search(cuando.group(0)):
        return []
    lineas = limpio.split("\n")
    return [orden for i, linea in enumerate(lineas) if CLAVE_RUN.match(linea) for orden in _paso_en(lineas, i, limpio)]


def _ordenes_automaticas(raiz, archivos):
    de_la_ci = [orden for archivo in archivos if FLUJOS.fullmatch(archivo) for orden in _ordenes_del_flujo(_leer(raiz / archivo))]
    de_ganchos = [Orden(_leer(raiz / archivo), "", ANTES_DE_SUBIR) for archivo in archivos if GANCHOS.fullmatch(archivo)]
    return de_la_ci + de_ganchos


# De una orden a los archivos que abarca


def _trocear(texto):
    try:  # norma: permitir try -- unas comillas sin cerrar no pueden tumbar el informe
        return shlex.split(texto, posix=True)
    except ValueError:
        return texto.split()


REGLAS_DE_GLOB = (
    (r"\?\(([^)]*)\)", lambda m: f"(?:{m.group(1)})?"),
    (r"\*\*/", lambda m: "(?:.*/)?"),
    (r"\*\*", lambda m: ".*"),
    (r"\*", lambda m: "[^/]*"),
    (r"\{", lambda m: "(?:"),
    (r"\}", lambda m: ")"),
    (r",", lambda m: "|"),
    (r"\[[^\]]*\]", lambda m: m.group(0)),
    (r"[^*{},]", lambda m: re.escape(m.group(0))),
)
CUALQUIER_REGLA = re.compile("|".join(f"(?:{re.sub(r'(?<!\\)\((?!\?)', '(?:', patron)})" for patron, _ in REGLAS_DE_GLOB))


def _traducir_trozo(trozo):
    return next(traducir(hallado) for patron, traducir in REGLAS_DE_GLOB if (hallado := re.fullmatch(patron, trozo.group(0))))


def _regex_de_glob(glob):
    return re.compile(CUALQUIER_REGLA.sub(_traducir_trozo, glob.removeprefix("./")) + r"\Z")


PATRONES_DE_VITEST = ("**/*.{test,spec}.?(c|m)[jt]s?(x)",)
PATRONES_DE_NODE = ("**/*.test.?(c|m)[jt]s", "**/test/**")
AJUSTES_DE_PYTEST = ("pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg")
EXPRESION_DE_GITHUB = re.compile(r"\$\{\{.*?\}\}")
VARIABLE_QUE_NO_ELIGE = re.compile(r"\s--[\w-]+(?:=|\s+)\S*\$\S*|\s[\"']?\$[@*][\"']?(?=\s|$)")
TEXTOS = re.compile(r"[\"'`]([^\"'`]+)[\"'`]")


def _separar(argumentos, con_valor):
    """Los argumentos sueltos, sin las opciones ni el valor que llevan detrás."""
    anteriores = ["", *argumentos]
    return [uno for uno, antes in zip(argumentos, anteriores) if not uno.startswith("-") and antes not in con_valor and not re.match(r"\d*[<>&]", uno)]


def _is_filtrada(argumentos, filtros):
    return any(uno.split("=")[0] in filtros for uno in argumentos)


def _ajuste_de_pytest(raiz, carpeta, clave):
    ajuste = re.compile(rf"^{clave}\s*=\s*(\[[^\]]*\]|.*(?:\n[ \t]+\S.*)*)", re.MULTILINE)
    textos = [_leer(raiz / donde / archivo) for donde in dict.fromkeys((carpeta, "")) for archivo in AJUSTES_DE_PYTEST]
    hallado = next(filter(None, map(ajuste.search, textos)), None)
    if not hallado:
        return []
    return re.findall(r"[^\s\"',\[\]]+", hallado.group(1))


def _alcance_de_pytest(raiz, carpeta, argumentos):
    todos = [*_ajuste_de_pytest(raiz, carpeta, "addopts"), *argumentos]
    sueltos = _separar(argumentos, {"-k", "-m", "-p", "-c", "-n", "-o", "-W", "--rootdir", "--ignore", "--deselect", "--junitxml", "--maxfail", "--dist"})
    rutas = sueltos or _ajuste_de_pytest(raiz, carpeta, "testpaths") or ["."]
    is_con_filtro = _is_filtrada(todos, {"-k", "-m", "--ignore", "--ignore-glob", "--deselect", "--lf"}) or any("::" in ruta for ruta in sueltos)
    nombres = _ajuste_de_pytest(raiz, carpeta, "python_files") or NOMBRES_DE_PYTEST
    carpetas = tuple(_unir(carpeta, ruta.split("::")[0].split("*")[0]) for ruta in rutas)
    return Alcance("py", carpetas, tuple(re.compile(r"(?:.*/)?" + fnmatch.translate(n)) for n in nombres), is_con_filtro=is_con_filtro)


def _valor_de(argumentos, opciones):
    return next((valor for opcion, valor in zip(argumentos, argumentos[1:]) if opcion in opciones), None)


def _alcance_de_unittest(raiz, carpeta, argumentos):
    sueltos = _separar(argumentos, {"-s", "-p", "-t", "-k", "--start-directory", "--pattern", "--top-level-directory"})
    is_con_filtro = _is_filtrada(argumentos, {"-k"})
    if sueltos and sueltos[0] != "discover":
        rutas = [_unir(carpeta, nombre.removesuffix(".py").replace(".", "/")) for nombre in sueltos]
        # `tests.test_uno.Clase` señala una parte del archivo: la carpeta de encima es, en realidad, el archivo.
        con_clase = [posixpath.dirname(r) + ".py" for r in rutas if (raiz / (posixpath.dirname(r) + ".py")).is_file()]
        return Alcance("py", tuple([*(r + ".py" for r in rutas), *con_clase]), (), is_con_filtro=is_con_filtro or bool(con_clase))
    inicio = _valor_de(argumentos, {"-s", "--start-directory"}) or next(iter(sueltos[1:]), ".")
    patron = _valor_de(argumentos, {"-p", "--pattern"}) or "test*.py"
    return Alcance("py", (_unir(carpeta, inicio),), (re.compile(r"(?:.*/)?" + fnmatch.translate(patron)),), is_con_filtro=is_con_filtro)


def _configuracion_de(raiz, carpeta, nombres):
    halladas = [_leer(raiz / carpeta / f"{nombre}.config.{ext}") for nombre in nombres for ext in ("ts", "js", "mts", "mjs", "cjs")]
    return re.sub(r"^\s*//.*$", "", next(filter(None, halladas), ""), flags=re.MULTILINE)


def _lista_de(configuracion, clave):
    return [TEXTOS.findall(lista) for lista in re.findall(rf"\b{clave}:\s*\[([^\]]*(?:\[[^\]]*\][^\]]*)*)\]", configuracion)]


def _alcance_de_vitest(raiz, carpeta, argumentos):
    configuracion = _configuracion_de(raiz, carpeta, ("vitest", "vite"))
    # `coverage` tiene su propio `include`: el de las pruebas es el que nombra pruebas.
    incluidos = next((lista for lista in _lista_de(configuracion, "include") if re.search(r"test|spec", " ".join(lista))), PATRONES_DE_VITEST)
    excluidos = [glob for lista in _lista_de(re.sub(r"coverage:\s*\{[^}]*\}", "", configuracion), "exclude") for glob in lista]
    trozos = _separar(argumentos, {"--root", "--dir", "-t", "--testNamePattern", "--project", "--reporter", "--config", "-c", "--shard", "--pool"})
    donde = _unir(carpeta, _valor_de(argumentos, {"--root", "--dir"}) or ".")
    return Alcance(
        "js",
        (donde,),
        tuple(map(_regex_de_glob, incluidos)),
        tuple(trozo for trozo in trozos if trozo not in {"run", "watch"}),
        tuple(map(_regex_de_glob, excluidos)),
        _is_filtrada(argumentos, {"-t", "--testNamePattern", "--project", "--changed"}),
    )


def _alcance_de_jest(raiz, carpeta, argumentos):
    configuracion = _configuracion_de(raiz, carpeta, ("jest",)) + _leer(raiz / carpeta / "package.json")
    trozos = _separar(argumentos, {"-t", "--testNamePattern", "-c", "--config", "--maxWorkers", "-w", "--shard", "--reporters"})
    is_con_filtro = _is_filtrada(argumentos, {"-t", "--testNamePattern", "--onlyChanged", "-o", "--changedSince"})
    is_a_medida = bool(re.search(r"\btest(?:Match|Regex|PathIgnorePatterns)\b", configuracion))
    return Alcance("js", (_unir(carpeta, "."),), tuple(map(_regex_de_glob, PATRONES_DE_VITEST)), tuple(trozos), is_con_filtro=is_con_filtro or is_a_medida)


def _globs_de_node(rutas):
    if not rutas:
        return PATRONES_DE_NODE
    # Una ruta fija puede ser un archivo o una carpeta entera.
    return [glob for ruta in rutas for glob in {True: (ruta,), False: (ruta, f"{ruta}/**")}["*" in ruta]]


def _alcance_de_node(raiz, carpeta, argumentos):
    rutas = [_unir("", ruta) for ruta in _separar(argumentos, {"--import", "--require", "-r", "--test-reporter", "--test-reporter-destination"})]
    is_con_filtro = _is_filtrada(argumentos, {"--test-name-pattern", "--test-only", "--test-skip-pattern"})
    return Alcance("js", (_unir(carpeta, "."),), tuple(map(_regex_de_glob, _globs_de_node(rutas))), is_con_filtro=is_con_filtro)


def _alcance_de_playwright(raiz, carpeta, argumentos):
    configuracion = _configuracion_de(raiz, carpeta, ("playwright",))
    con_valor = {"-c", "--config", "-g", "--grep", "--grep-invert", "--project", "--reporter", "-j", "--workers", "--retries", "--shard"}
    propia = _valor_de(argumentos, {"-c", "--config"})
    if propia:
        configuracion = _leer(raiz / _unir(carpeta, propia))
    donde = next(iter(re.findall(r"\btestDir:\s*[\"'`]([^\"'`]+)", configuracion)), ".")
    base = _unir(carpeta, posixpath.dirname(propia or ""))
    carpeta_de_pruebas = _unir(base, donde)
    is_con_filtro = _is_filtrada(argumentos, {"-g", "--grep", "--grep-invert", "--only-changed", "--last-failed"})
    trozos = tuple(_separar(argumentos, con_valor))
    return Alcance("js", (carpeta_de_pruebas,), tuple(map(_regex_de_glob, PATRONES_DE_VITEST)), trozos, is_con_filtro=is_con_filtro)


LANZADORES = (
    (re.compile(r"(?:^|[\s/\\])(?:pytest|py\.test)(?:\.exe)?(?=\s|$)(.*)", re.DOTALL), _alcance_de_pytest),
    (re.compile(r"\s-m\s+unittest(?=\s|$)(.*)", re.DOTALL), _alcance_de_unittest),
    (re.compile(r"(?:^|[\s/\\])vitest(?:\.mjs|\.cmd)?(?=\s|$)(.*)", re.DOTALL), _alcance_de_vitest),
    (re.compile(r"(?:^|[\s/\\])jest(?:\.js|\.cmd)?(?=\s|$)(.*)|\bbun test(?=\s|$)(.*)", re.DOTALL), _alcance_de_jest),
    (re.compile(r"\bnode\b.*?\s--test(?=\s|$)(.*)", re.DOTALL), _alcance_de_node),
    (re.compile(r"(?:^|[\s/\\])playwright(?:\.cmd)?\s+test(?=\s|$)(.*)", re.DOTALL), _alcance_de_playwright),
)


class Rastreo:
    """Sigue una orden por guiones de npm, de consola y programas propios hasta dar con quien lanza las pruebas."""

    def __init__(self, raiz, pruebas):
        self.raiz, self.pruebas = raiz, pruebas
        self.no_entendidas = []

    def alcances_de(self, orden, vueltas=0):
        if vueltas > VUELTAS_COMO_MUCHO:
            return []
        carpeta, alcances = orden.carpeta, []
        for trozo in self._partes(orden.texto):
            cambio = CAMBIO_DE_CARPETA.match(trozo)
            if cambio:
                carpeta = _unir(carpeta, cambio.group(1))
            alcances += self._de_un_trozo(trozo, carpeta, vueltas)
        return alcances

    def _partes(self, texto):
        unido = re.sub(r"\\\n\s*", " ", texto.replace("\r\n", "\n"))
        lineas = [linea for linea in COMENTARIO.sub("", unido).split("\n") if not FALLO_TAPADO.search(linea)]
        return [parte.strip() for parte in SEPARADORES.split("\n".join(lineas)) if parte.strip()]

    def _de_un_trozo(self, trozo, carpeta, vueltas):
        limpio = PALABRAS_DE_DELANTE.sub("", trozo)
        if NO_LANZA_NADA.search(limpio + " "):
            return []
        if NO_SE_ENTIENDE.search(limpio):
            self.no_entendidas.append(trozo)
            return []
        for seguir in (self._de_npm, self._de_un_lanzador, self._de_un_programa):
            alcances = seguir(limpio, carpeta, vueltas)
            if alcances is not None:
                return alcances
        return []

    def _de_npm(self, trozo, carpeta, vueltas):
        guion = GUION_DE_NPM.search(trozo)
        corto = GUION_SIN_RUN.search(trozo)
        if not guion and not corto:
            return None
        prefijo = PREFIJO_DE_NPM.search(trozo)
        donde = _unir(carpeta, (prefijo and prefijo.group(1)) or ".")
        guiones = _leer_json(self.raiz / donde / "package.json").get("scripts") or {}
        if not guion:
            return self._seguir_guion(guiones.get(corto.group(1)), Orden(corto.group(2), donde, CI), vueltas)
        nombre = {"t": "test"}.get(guion.group(2), guion.group(1) or guion.group(2))
        if nombre not in guiones and "--if-present" not in trozo:
            self.no_entendidas.append(trozo)
        return self._seguir_guion(guiones.get(nombre, ""), Orden(PREFIJO_DE_NPM.sub("", guion.group(3)), donde, CI), vueltas)

    def _seguir_guion(self, texto, resto, vueltas):
        if texto is None:
            return None
        argumentos = re.sub(r"(?:^|\s)--(?=\s|$)|--if-present|--silent", " ", resto.texto)
        return self.alcances_de(Orden(f"{texto} {argumentos}", resto.carpeta, resto.origen), vueltas + 1)

    def _de_un_lanzador(self, trozo, carpeta, _vueltas):
        for patron, alcance_de in LANZADORES:
            hallado = patron.search(trozo)
            if hallado:
                return self._con_argumentos(next((grupo for grupo in hallado.groups() if grupo), ""), trozo, lambda uno: alcance_de(self.raiz, carpeta, uno))
        return None

    def _con_argumentos(self, argumentos, trozo, alcance_de):
        """Si los archivos van en una variable no se sabe cuáles son; si solo ajusta una opción, da igual."""
        limpios = VARIABLE_QUE_NO_ELIGE.sub(" ", EXPRESION_DE_GITHUB.sub("$EXPRESION", argumentos))
        if "$" in limpios:
            self.no_entendidas.append(trozo)
            return []
        return [alcance_de(_trocear(limpios))]

    def _de_un_programa(self, trozo, carpeta, vueltas):
        directo = PROGRAMA.search(trozo) or PROGRAMA_DIRECTO.match(trozo)
        modulo = MODULO.search(trozo)
        if not directo and not modulo:
            return None
        nombre, resto = (directo or modulo).groups()
        if not directo:
            nombre = nombre.replace(".", "/") + ".py"
        ruta = _unir(carpeta, nombre)
        if ruta in self.pruebas:
            return [Alcance(_lenguaje(ruta), (ruta,), ())]
        texto = _leer(self.raiz / ruta)
        if ruta.endswith(".sh"):
            return self.alcances_de(Orden(texto, carpeta, CI), vueltas + 1)
        alcances = self._de_un_programa_propio(texto, resto, carpeta)
        if not alcances and PARECE_DE_PRUEBAS.search(posixpath.basename(ruta)):
            self.no_entendidas.append(trozo)
        return alcances

    def _de_un_programa_propio(self, texto, resto, carpeta):
        """Si nombra archivos de prueba, son esos; si solo nombra la herramienta, lo que ella coja por defecto."""
        herramientas = [orden for nombre, orden in DENTRO_DE_UN_PROGRAMA.items() if re.search(rf"[\"']{nombre}[\"']|\b{nombre}\.main\b", texto)]
        nombradas = tuple(prueba for prueba in self.pruebas if prueba in texto)
        if herramientas and nombradas:
            return [Alcance(lenguaje, nombradas, ()) for lenguaje in ("py", "js")]
        return [alcance for orden in herramientas for alcance in self._de_un_lanzador(f" {orden}{resto}", carpeta, 0) or []]


# Qué pruebas quedan dentro


def _lenguaje(archivo):
    if archivo.endswith(".py"):
        return "py"
    return "js"


def _relativa(archivo, carpeta):
    if not carpeta:
        return archivo
    if archivo.startswith(carpeta + "/"):
        return archivo[len(carpeta) + 1 :]
    return None


def _lo_coge(alcance, archivo):
    if alcance.lenguaje != _lenguaje(archivo):
        return False
    if archivo in alcance.carpetas:
        return True
    relativas = [relativa for relativa in (_relativa(archivo, carpeta) for carpeta in alcance.carpetas) if relativa]
    is_del_patron = any(patron.match(relativa) for relativa in relativas for patron in alcance.nombres)
    is_excluida = any(patron.match(relativa) for relativa in relativas for patron in alcance.excluidas)
    is_de_los_trozos = not alcance.trozos or any(trozo.removeprefix("./").strip("/") in archivo for trozo in alcance.trozos)
    return is_del_patron and not is_excluida and is_de_los_trozos


def _estado(archivo, alcances):
    que_lo_cogen = [alcance for alcance in alcances if _lo_coge(alcance, archivo)]
    if any(not alcance.is_con_filtro for alcance in que_lo_cogen):
        return SE_LANZA
    if que_lo_cogen:
        return DUDA
    return NO_SE_LANZA


def _excepciones(raiz):
    """Rutas apuntadas como «a mano»: las que llevan motivo y las que no."""
    apuntadas = _leer_json(raiz / ".guardrails" / "config.json").get("solo_a_mano") or {}
    if not isinstance(apuntadas, dict):
        return [], ["solo_a_mano"]
    limpias = {ruta.strip("/"): str(motivo or "").strip() for ruta, motivo in apuntadas.items()}
    con_motivo = [ruta for ruta, motivo in limpias.items() if len(motivo) >= MIN_CARACTERES_DE_MOTIVO]
    return con_motivo, [ruta for ruta in limpias if ruta not in con_motivo]


def _is_a_mano(archivo, rutas):
    return any(archivo == ruta or archivo.startswith(f"{ruta}/") for ruta in rutas)


def mirar(raiz):
    archivos = archivos_del_proyecto(raiz)
    pruebas = pruebas_del_proyecto(raiz, archivos)
    return _clasificar(raiz, pruebas, _ordenes_automaticas(raiz, archivos))


def _clasificar(raiz, pruebas, ordenes):
    rastreo = Rastreo(raiz, pruebas)
    alcances = {origen: [a for o in ordenes if o.origen == origen for a in rastreo.alcances_de(o)] for origen in (CI, ANTES_DE_SUBIR)}
    estados = {prueba: _estado(prueba, alcances[CI] + alcances[ANTES_DE_SUBIR]) for prueba in pruebas}
    con_motivo, sin_motivo = _excepciones(raiz)
    pendientes = [prueba for prueba, estado in estados.items() if estado != SE_LANZA and not _is_a_mano(prueba, con_motivo)]
    # Con una orden sin entender, lo que falta podría estar dentro de ella.
    dudosas = [prueba for prueba in pendientes if estados[prueba] == DUDA or rastreo.no_entendidas]
    return Mirado(
        total=len(pruebas),
        sin_lanzar=[prueba for prueba in pendientes if prueba not in dudosas],
        dudosas=dudosas,
        solo_antes_de_subir=[p for p, estado in estados.items() if estado == SE_LANZA and _estado(p, alcances[CI]) != SE_LANZA],
        a_mano=[prueba for prueba, estado in estados.items() if estado != SE_LANZA and _is_a_mano(prueba, con_motivo)],
        sin_motivo=sin_motivo,
        no_entendidas=list(dict.fromkeys(rastreo.no_entendidas)),
        fuentes=ordenes,
    )


def main(argumentos):
    mirado = mirar(Path(next(iter(argumentos), ".")).resolve())
    print(json.dumps({**mirado._asdict(), "fuentes": len(mirado.fuentes)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
