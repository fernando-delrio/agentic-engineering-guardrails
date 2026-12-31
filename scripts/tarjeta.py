"""La tarjeta de antes de subir: qué cambió, qué lo demuestra, qué no está comprobado y qué riesgo tiene.

Todo sale de git, de las fechas de los archivos y de .guardrails/eventos.jsonl; nada de lo que diga un agente.
Enseña y no bloquea. Es autocontenida porque montar-guardarrailes la copia en .githooks/.

Uso: python tarjeta.py [--rango A..B] [--comprobacion "orden=pasa"]... [--json] [--raiz RUTA]
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from typing import NamedTuple

VERSION = "0.18.1"

OK, AVISO, INFO = "ok", "aviso", "info"
MARCAS = {OK: "✓", AVISO: "!", INFO: "·"}
EVENTOS = ".guardrails/eventos.jsonl"
CONFIGURACION = ".guardrails/config.json"
DE_CADA_ORDENADOR = (EVENTOS, ".guardrails/aprobaciones/")
BASES = ("@{upstream}", "origin/main")
# Identificador que git reserva para el árbol vacío: la base de un repositorio sin ningún commit.
ARBOL_VACIO = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
MILISEGUNDOS = 1000
# La configuración de git del proyecto no puede cambiar la forma del diff que se revisa.
ORDEN_DE_DIFF = (
    "-c", "core.quotepath=false", "diff", "-U0", "--no-renames", "--no-color", "--no-ext-diff", "--no-textconv",
    "--text", "--src-prefix=a/", "--dst-prefix=b/",
)
LARGO_DEL_COMMIT = 12
MAX_PRINCIPALES = 5
MAX_NOMBRES = 3
MAX_LARGO_DE_LINEA = 300
# Controles, marcas de formato y separadores: con ellos un nombre de archivo pintaría líneas o las escondería.
CATEGORIAS_INVISIBLES = ("Cc", "Cf", "Zl", "Zp")
# Con los cambios, las interrupciones y estos máximos, la tarjeta no pasa de doce líneas.
BLOQUES = (("demuestra", "Demostrado", 2), ("sin_comprobar", "Sin comprobar", 3), ("trampas", "Ojo", 2), ("riesgo", "Riesgo", 3))
EDADES = ((24 * 60 * 60, "días"), (60 * 60, "h"), (60, "min"))
PRUEBAS_DEL_PRE_PUSH = re.compile(
    r"^(\w+=\S+\s+)*((uv|poetry|pipenv)\s+run\s+)?(npx\s+)?("
    r"\S*(python[\d.]*|py)(\.exe)?(\s+-X\s+\S+)*\s+(-m\s+(pytest|unittest)\b|\S*run_tests\.py)"
    r"|(pytest|py\.test|vitest|jest)\b"
    r"|(npm|pnpm|yarn)(\s+(--prefix|--dir|--cwd|-C)\s+\S+)?\s+(run\s+)?test\b"
    r"|(go|cargo|dotnet|mvn|gradle|gradlew|\./gradlew)\s+test\b)"
)
# Con una tubería, un «;» o un «&» suelto, que la orden salga bien no dice que las pruebas pasaran.
TAPA_EL_RESULTADO = re.compile(r"[|;]|(?<!&)&(?!&)")
NO_EJECUTA_PRUEBAS = re.compile(r"--collect-only|--co\b|--help|--version|--no-run|skipTests|--fixtures|--if-present")
RUTAS_DE_RIESGO = (
    "*migrat*", "*auth*", "*login*", "*session*", "*permis*",
    ".github/workflows/*", ".githooks/*", ".husky/*", "*gitleaks*", "*osv-scanner*", "*dockerfile*", "*.tf", "*docker-compose*",
    ".env*", "*/.env*", "*settings*", "*config*",
    "*secret*", "*credential*", "*pago*", "*payment*", "*billing*", "*checkout*", "*stripe*", "*factura*",
    "*package.json", "*lock*", "*requirements*.txt", "*pyproject.toml",
)
FRASE_DE_LA_ULTIMA = {
    "pasa": (OK, "el agente ejecutó las pruebas y pasaron"),
    "falla": (AVISO, "el agente ejecutó las pruebas y fallaron"),
    "sin_pruebas": (AVISO, "el agente lanzó las pruebas y no probó nada"),
}
AVISO_DE_LA_ULTIMA = {"falla": "las últimas pruebas fallaron", "sin_pruebas": "la última ejecución de pruebas no probó nada"}


CARACTERES_DE_LA_CLAVE = 16
PONER_UN_LIMITE = "poner"
# Un límite de hace días es de un trabajo que ya no es este.
MILISEGUNDOS_DE_VIGENCIA = 24 * 60 * 60 * MILISEGUNDOS
SISTEMAS_SIN_MAYUSCULAS = ("win32", "darwin")
TROZOS_DE_PATRON = {"**/": "(.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
COMODINES_Y_ESPECIALES = re.compile(r"\*\*/|\*\*|\*|\?|[^\w/*?]")
TODO_LO_DE_DENTRO = re.compile(r"(/\*\*)+$")

# Trampas para que las pruebas salgan en verde sin arreglar el código. Catálogo tomado de gstack
# (garrytan/gstack, MIT, review/gate-integrity.md). Solo avisan: quién decide es la persona.
EN_PRUEBAS, FUERA_DE_PRUEBAS, EN_TODO = "en pruebas", "fuera de pruebas", "en todo"
DOCUMENTACION = (".md", ".txt", ".rst")
CONFIGURACION_DE_CI = (".yml", ".yaml")
ARCHIVO_DE_PRUEBAS = re.compile(r"(^|/)(tests?|__tests__)/|(^|/)test_[^/]*\.py$|_test\.\w+$|\.(test|spec)\.\w+$")
TRAMPAS_DE_TEXTO = (
    (EN_PRUEBAS, "salta o enfoca una prueba",
     r"@(pytest\.mark|unittest)\.(skip|xfail)\b|\b(it|test|describe)\.(skip|only|fixme)\b|\b(xit|xdescribe)\(|\bt\.Skip\("),
    (EN_TODO, "silencia un aviso del lint o de los tipos",
     r"eslint-disable|@ts-ignore|@ts-expect-error|#\s*type:\s*ignore|#\s*noqa|rubocop:disable"),
    (EN_TODO, "desactiva una barrera", r"--no-verify|continue-on-error:\s*true|allow_failure:\s*true"),
    (FUERA_DE_PRUEBAS, "se traga un error", r"except[^\n]*:\s*pass\b|catch\s*(\([^)]*\))?\s*\{\s*\}"),
    (FUERA_DE_PRUEBAS, "deja un hueco sin hacer", r"NotImplementedError|unimplemented!\(|todo!\(|Error\(['\"]not implemented"),
    (FUERA_DE_PRUEBAS, "se comporta distinto en las pruebas",
     r"process\.env\.CI\b|NODE_ENV\s*===?\s*['\"]test|PYTEST_CURRENT_TEST|GITHUB_ACTIONS"),
)
DEFINICION_DE_PRUEBA = re.compile(r"^[ \t]*(async[ \t]+)?def test_|^[ \t]*(it|test)\(|^[ \t]*func Test", re.MULTILINE)
COMPROBACION = re.compile(r"\bassert\w*\b|\bexpect\(")
COMPROBACION_EXACTA = re.compile(r"assertEqual|assertIs\b|toBe\(|toEqual\(|toStrictEqual\(|^[ \t]*assert .+==", re.MULTILINE)
COMPROBACION_LAXA = re.compile(
    r"assertTrue|assertIsNotNone|toBeTruthy|toBeDefined|toBeGreaterThan\(0\)|^[ \t]*assert [\w.]+[ \t]*$", re.MULTILINE
)
MARGEN = re.compile(r"(timeout|retries|retry|tolerance|delta|epsilon)\w*\s*[=:(]\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
CADENA = re.compile(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\\n])*`")
# Una orden que se salta una barrera suele ir entre comillas cuando la lanza un script.
CUENTA_ENTRE_COMILLAS = "desactiva una barrera"
# Solo si la línea entera es un comentario: detrás de un «*/» puede haber una orden.
LINEA_DE_COMENTARIO = re.compile(r"^[ \t]*(#(?=\s|$)|//|(/\*|\*(?=\s))(?!.*\*/[ \t]*\S)).*$", re.MULTILINE)
SALTO_DE_CI = re.compile(r"\[(skip ci|ci skip)\]", re.IGNORECASE)


class Archivo(NamedTuple):
    ruta: str
    anadidas: str
    quitadas: str


class Cambio(NamedTuple):
    ruta: str
    anadidas: int
    quitadas: int


class Comprobacion(NamedTuple):
    nombre: str
    resultado: str


class Estado(NamedTuple):
    raiz: Path
    cambios: list
    ultima: dict | None
    paso: dict | None
    comprobaciones: list
    en_disco: bool
    paso_entero: dict | None


def _linea(nivel, texto):
    return {"nivel": nivel, "texto": texto}


# Se leen bytes: en modo texto Python convierte los retornos de carro en líneas nuevas y un diff se podría partir.
def _lanzar_git(raiz, *argumentos):
    proceso = subprocess.run(["git", "-C", str(raiz), *argumentos], capture_output=True)
    salida, error = (parte.decode("utf-8", errors="replace") for parte in (proceso.stdout, proceso.stderr))
    return subprocess.CompletedProcess(proceso.args, proceso.returncode, salida, error)


def _git(raiz, *argumentos):
    proceso = _lanzar_git(raiz, *argumentos)
    if proceso.returncode:
        raise SystemExit(f"tarjeta: git no ha podido leer el repositorio: {proceso.stderr.strip()}")
    return proceso.stdout


def _existe(raiz, referencia):
    return _lanzar_git(raiz, "rev-parse", "--verify", "--quiet", referencia).returncode == 0


def _ancestro_comun(raiz, remota):
    if not remota:
        return None
    # Sin historia común (rama huérfana o clon superficial) no hay ancestro: se compara con HEAD.
    return _lanzar_git(raiz, "merge-base", remota, "HEAD").stdout.strip() or None


def _base_sin_rango(raiz):
    remota = next((base for base in BASES if _existe(raiz, base)), None)
    comun = _ancestro_comun(raiz, remota)
    if comun:
        return comun, remota
    if _existe(raiz, "HEAD"):
        return "HEAD", None
    return ARBOL_VACIO, None


def _cambio_de(registro):
    anadidas, quitadas, ruta = registro.split("\t", 2)
    return Cambio(ruta, _numero(anadidas), _numero(quitadas))


def _extremos_de(rango):
    return rango.split("..", 1)


def _numero(texto):
    # git pone «-» en los binarios.
    if not texto.isdigit():
        return 0
    return int(texto)


def _cambios_de_git(raiz, extremos):
    salida = _git(raiz, "diff", "--numstat", "--no-renames", "-z", *extremos)
    return [_cambio_de(registro) for registro in salida.split("\0") if registro]


def _leer_bytes(ruta):
    if not ruta.is_file():
        return b""
    try:
        return ruta.read_bytes()
    except OSError:  # norma: permitir try -- un archivo sin permiso de lectura no puede tumbar la tarjeta
        return b""


def _lineas_de(ruta):
    contenido = _leer_bytes(ruta)
    if b"\0" in contenido:
        return 0
    return len(contenido.splitlines())


def _cambios_nuevos(raiz):
    salida = _git(raiz, "ls-files", "--others", "--exclude-standard", "-z")
    return [Cambio(ruta, _lineas_de(raiz / ruta), 0) for ruta in salida.split("\0") if ruta]


def _cambios(raiz, rango):
    if rango:
        return _cambios_de_git(raiz, _extremos_de(rango))
    base, _ = _base_sin_rango(raiz)
    return _cambios_de_git(raiz, [base]) + _cambios_nuevos(raiz)


def cambios_de_la_subida(raiz, rango):
    return [cambio for cambio in _cambios(raiz, rango) if not cambio.ruta.startswith(DE_CADA_ORDENADOR)]


def _leer_json(texto):
    try:
        return json.loads(texto)
    except ValueError:  # norma: permitir try -- una línea rota del registro se salta, no tumba la tarjeta
        return None


def _es_evento(evento):
    return isinstance(evento, dict) and isinstance(evento.get("ts"), int) and "tipo" in evento


def leer_eventos(raiz):
    ruta = raiz / EVENTOS
    if not ruta.is_file():
        return []
    leidos = map(_leer_json, ruta.read_text(encoding="utf-8", errors="replace").splitlines())
    return [evento for evento in leidos if _es_evento(evento)]


def _ultimo(eventos, condicion):
    return max(filter(condicion, eventos), key=lambda evento: evento["ts"], default=None)


def _es_de_pruebas(evento):
    resultado = evento.get("resultado")
    return evento["tipo"] == "tests.run" and isinstance(resultado, str) and resultado in FRASE_DE_LA_ULTIMA


def _es_de_pruebas_que_pasan(evento):
    return _es_de_pruebas(evento) and evento["resultado"] == "pasa"


def _es_de_todas_las_pruebas_que_pasan(evento):
    return _es_de_pruebas_que_pasan(evento) and evento.get("alcance") != "parcial"


def _configuracion(raiz):
    ruta = raiz / CONFIGURACION
    if not ruta.is_file():
        return {}
    leida = _leer_json(ruta.read_text(encoding="utf-8", errors="replace"))
    if not isinstance(leida, dict):
        return {}
    return leida


def _edad(evento):
    segundos = max(0, time.time() - evento["ts"] / MILISEGUNDOS)
    medida = next(((tamano, nombre) for tamano, nombre in EDADES if segundos >= tamano), None)
    if not medida:
        return "hace un momento"
    tamano, nombre = medida
    return f"hace {int(segundos // tamano)} {nombre}"


def _nombrar(rutas):
    nombres = ", ".join(rutas[:MAX_NOMBRES])
    faltan = len(rutas) - MAX_NOMBRES
    if faltan <= 0:
        return nombres
    return f"{nombres} y {faltan} más"


def _contar(cantidad, singular, plural):
    if cantidad == 1:
        return f"1 {singular}"
    return f"{cantidad} {plural}"


def _ejecuta_pruebas(orden):
    if TAPA_EL_RESULTADO.search(orden):
        return False
    tramos = [tramo.strip() for tramo in orden.split("&&")]
    return any(PRUEBAS_DEL_PRE_PUSH.search(tramo) and not NO_EJECUTA_PRUEBAS.search(tramo) for tramo in tramos)


def _pasaron_en_el_pre_push(comprobaciones):
    return any(una.resultado == "pasa" and _ejecuta_pruebas(una.nombre) for una in comprobaciones)


def _linea_del_pre_push(comprobaciones):
    pasadas = [una.nombre for una in comprobaciones if una.resultado == "pasa"]
    if not pasadas:
        return []
    return [_linea(OK, f"el pre-push ha pasado: {', '.join(pasadas)}")]


def _linea_del_agente(ultima):
    if not ultima:
        return []
    nivel, frase = FRASE_DE_LA_ULTIMA[ultima["resultado"]]
    return [_linea(nivel, f"{frase} {_edad(ultima)}")]


def bloque_demuestra(estado):
    lineas = _linea_del_pre_push(estado.comprobaciones) + _linea_del_agente(estado.ultima)
    if lineas:
        return lineas
    return [_linea(INFO, "nada: no hay pruebas registradas ni comprobaciones")]


def _aviso_del_resultado(resultado):
    texto = AVISO_DE_LA_ULTIMA.get(resultado)
    if not texto:
        return []
    return [_linea(AVISO, texto)]


def _avisos_de_la_ultima(estado):
    if estado.ultima:
        return _aviso_del_resultado(estado.ultima["resultado"])
    if estado.comprobaciones:
        return [_linea(AVISO, "compila o pasa lint, pero no se han ejecutado pruebas")]
    return [_linea(AVISO, "ninguna prueba registrada")]


def _cambiado_despues(raiz, cambio, momento):
    ruta = raiz / cambio.ruta
    # De una carpeta (un submódulo) no se puede saber: cuenta como cambiada.
    if ruta.is_dir():
        return True
    return ruta.is_file() and ruta.stat().st_mtime * MILISEGUNDOS > momento


def _aviso_de_cambiados(estado):
    cambiados = [una.ruta for una in estado.cambios if _cambiado_despues(estado.raiz, una, estado.paso["ts"])]
    if not cambiados:
        return []
    cuantos = _contar(len(cambiados), "archivo cambiado", "archivos cambiados")
    return [_linea(AVISO, f"{cuantos} después de la última vez que pasaron las pruebas: {_nombrar(cambiados)}")]


def _nota_de_borrados(estado):
    borrados = [una.ruta for una in estado.cambios if not (estado.raiz / una.ruta).exists()]
    if not borrados:
        return []
    cuantos = _contar(len(borrados), "archivo borrado", "archivos borrados")
    return [_linea(INFO, f"{cuantos}: no se puede saber si fue antes o después de las pruebas")]


def _sigue_valiendo_la_pasada_entera(estado):
    entera = estado.paso_entero
    return bool(entera) and not any(_cambiado_despues(estado.raiz, una, entera["ts"]) for una in estado.cambios)


def _aviso_de_parcial(estado):
    if estado.paso.get("alcance") != "parcial" or _sigue_valiendo_la_pasada_entera(estado):
        return []
    return [_linea(AVISO, "la última vez solo se ejecutó una parte de las pruebas")]


def _avisos_desde_que_pasaron(estado):
    if not estado.paso:
        return []
    return _aviso_de_cambiados(estado) + _aviso_de_parcial(estado) + _nota_de_borrados(estado)


def bloque_sin_comprobar(estado):
    # Pruebas y comprobaciones miran el disco: si lo que se sube es otra cosa, no demuestran nada.
    if not estado.en_disco:
        return [_linea(AVISO, "lo que se sube no es lo que hay en disco (otro commit o cambios sin commitear): no se sabe qué se probó")]
    if _pasaron_en_el_pre_push(estado.comprobaciones):
        return [_linea(OK, "las pruebas del pre-push han pasado sobre lo que se sube")]
    avisos = _avisos_de_la_ultima(estado) + _avisos_desde_que_pasaron(estado)
    if avisos:
        return avisos
    return [_linea(OK, "ningún archivo tiene fecha posterior a las pruebas que pasaron")]


def _patron_de(ruta, patrones):
    return next((patron for patron in patrones if fnmatch.fnmatchcase(ruta.lower(), patron)), None)


def _patrones_de_riesgo(raiz):
    propios = _configuracion(raiz).get("rutas_de_riesgo")
    if not isinstance(propios, list):
        return RUTAS_DE_RIESGO
    return [patron.lower() for patron in propios if isinstance(patron, str)]


# Los límites los pone la persona (hooks/limites.cjs) y viven fuera del repo. Aquí se mira lo que ningún hook
# puede ver antes: si un archivo limitado cambió, lo haya escrito quien lo haya escrito.
def _plegar(texto):
    if sys.platform in SISTEMAS_SIN_MAYUSCULAS:
        return texto.lower()
    return texto


def _archivo_de_limites(raiz):
    clave = hashlib.sha256(_plegar(str(Path(raiz).resolve()).replace("\\", "/")).encode()).hexdigest()
    return Path.home() / ".claude" / "guardrails" / "limites" / f"{clave[:CARACTERES_DE_LA_CLAVE]}.jsonl"


def _leer_apunte(linea):
    try:  # norma: permitir try -- una línea rota no puede dejar sin tarjeta; igual que eventos.py
        return json.loads(linea)
    except ValueError:
        return None


def _es_apunte(dato):
    return isinstance(dato, dict) and isinstance(dato.get("patron"), str) and isinstance(dato.get("ts"), int)


def limites_recientes(raiz):
    ruta = _archivo_de_limites(raiz)
    if not ruta.exists():
        return []
    vigentes = {}
    for apunte in filter(_es_apunte, map(_leer_apunte, ruta.read_text(encoding="utf-8").splitlines())):
        vigentes[(apunte.get("sesion"), apunte["patron"])] = apunte
    desde = time.time() * MILISEGUNDOS - MILISEGUNDOS_DE_VIGENCIA
    return [una for una in vigentes.values() if una.get("accion") == PONER_UN_LIMITE and una["ts"] > desde]


def _expresion(patron):
    return COMODINES_Y_ESPECIALES.sub(lambda hallado: TROZOS_DE_PATRON.get(hallado[0], re.escape(hallado[0])), patron)


# Sin carpeta (tests, *.env) vale cualquier tramo de la ruta; con carpeta, cuenta desde la raíz.
def _candidatos(ruta, patron):
    tramos = ruta.split("/")
    if "/" not in patron:
        return tramos
    return ["/".join(tramos[: indice + 1]) for indice in range(len(tramos))]


def coincide_con_el_limite(ruta, patron):
    limpio = _plegar(TODO_LO_DE_DENTRO.sub("", patron))
    expresion = re.compile(_expresion(limpio))
    return any(expresion.fullmatch(candidato) for candidato in _candidatos(_plegar(ruta), limpio))


# Si la sesión se abrió en una subcarpeta, el límite cuenta desde ella.
def _desde_la_sesion(ruta, base):
    if not base:
        return ruta
    if not _plegar(ruta).startswith(_plegar(f"{base}/")):
        return None
    return ruta[len(base) + 1:]


def _cambiado_pese_al_limite(estado, cambio, limite):
    ruta = _desde_la_sesion(cambio.ruta, limite.get("base"))
    if ruta is None or not coincide_con_el_limite(ruta, limite["patron"]):
        return False
    return not (estado.raiz / cambio.ruta).exists() or _cambiado_despues(estado.raiz, cambio, limite["ts"])


def _aviso_del_limite(estado, limite):
    rutas = [cambio.ruta for cambio in estado.cambios if _cambiado_pese_al_limite(estado, cambio, limite)]
    if not rutas:
        return []
    return [_linea(AVISO, f"{_nombrar(rutas)}: cambió después del límite «no tocar {limite['patron']}»")]


def _avisos_de_limites(estado):
    return [aviso for limite in limites_recientes(estado.raiz) for aviso in _aviso_del_limite(estado, limite)]


def bloque_riesgo(estado):
    patrones = _patrones_de_riesgo(estado.raiz)
    halladas = [(cambio.ruta, _patron_de(cambio.ruta, patrones)) for cambio in estado.cambios]
    de_rutas = [_linea(AVISO, f"{ruta} ({patron})") for ruta, patron in halladas if patron]
    return _avisos_de_limites(estado) + de_rutas


def _resumen_de_cambios(cambios):
    ordenados = sorted(cambios, key=lambda una: (-(una.anadidas + una.quitadas), una.ruta))
    principales = [(una.ruta, una.anadidas + una.quitadas) for una in ordenados[:MAX_PRINCIPALES]]
    return {
        "archivos": len(cambios),
        "anadidas": sum(una.anadidas for una in cambios),
        "quitadas": sum(una.quitadas for una in cambios),
        "principales": principales,
        "resto": len(cambios) - len(principales),
    }


def _pedido_a_la_persona(evento):
    if evento["tipo"] == "approval.requested":
        return 1
    if evento["tipo"] == "lesson.shown":
        return evento.get("cantidad", 0)
    return 0


def contar_interrupciones(eventos):
    anterior = _ultimo(eventos, lambda evento: evento["tipo"] == "card.shown")
    desde = (anterior or {}).get("ts", 0)
    return sum(_pedido_a_la_persona(evento) for evento in eventos if evento["ts"] > desde)


def _interrupciones_de(eventos, rango):
    if rango:
        return None
    return contar_interrupciones(eventos)


def _nota_de_base(raiz, rango):
    if rango:
        return []
    _, remota = _base_sin_rango(raiz)
    if remota:
        return []
    return [_linea(INFO, "sin rama remota con la que comparar: solo lo que falta por confirmar")]


def _ruta_de(cabeceras):
    # git entrecomilla los nombres con tabuladores o comillas.
    prefijos = ("+++ b/", "--- a/", '+++ "b/', '--- "a/')
    marcadas = [linea.split("/", 1)[1] for linea in cabeceras if linea.startswith(prefijos)]
    if not marcadas:
        return ""
    return marcadas[-1].rstrip('\t"')


def _archivo_de(trozo):
    lineas = trozo.split("\n")
    corte = next((indice for indice, linea in enumerate(lineas) if linea.startswith("@@")), len(lineas))
    cuerpo = lineas[corte:]
    anadidas = "\n".join(linea[1:] for linea in cuerpo if linea.startswith("+"))
    quitadas = "\n".join(linea[1:] for linea in cuerpo if linea.startswith("-"))
    return Archivo(_ruta_de(lineas[:corte]), anadidas, quitadas)


def _archivos_del_diff(diff):
    archivos = map(_archivo_de, re.split(r"^diff --git ", diff, flags=re.MULTILINE))
    return [archivo for archivo in archivos if archivo.ruta and not archivo.ruta.endswith(DOCUMENTACION)]


def _vale_en(lugar, ruta):
    es_de_pruebas = bool(ARCHIVO_DE_PRUEBAS.search(ruta))
    validos = {EN_TODO: True, EN_PRUEBAS: es_de_pruebas,
               FUERA_DE_PRUEBAS: not es_de_pruebas and not ruta.endswith(CONFIGURACION_DE_CI)}
    return validos[lugar]


def _empieza_fuera(posicion, cadenas):
    return not any(inicio < posicion < fin for inicio, fin in cadenas)


# Mencionar una trampa en un texto, como hacen sus propias pruebas, no es hacerla.
def _aparece(patron, nombre, archivo):
    if nombre == CUENTA_ENTRE_COMILLAS and not ARCHIVO_DE_PRUEBAS.search(archivo.ruta):
        return bool(re.search(patron, LINEA_DE_COMENTARIO.sub("", archivo.anadidas)))
    cadenas = [cadena.span() for cadena in CADENA.finditer(archivo.anadidas)]
    return any(_empieza_fuera(hallada.start(), cadenas) for hallada in re.finditer(patron, archivo.anadidas))


def _trampas_de_texto(archivo):
    return [nombre for lugar, nombre, patron in TRAMPAS_DE_TEXTO
            if _vale_en(lugar, archivo.ruta) and _aparece(patron, nombre, archivo)]


def _quita_pruebas(archivo):
    return len(DEFINICION_DE_PRUEBA.findall(archivo.quitadas)) > len(DEFINICION_DE_PRUEBA.findall(archivo.anadidas))


def _quita_comprobaciones(archivo):
    return len(COMPROBACION.findall(archivo.quitadas)) > len(COMPROBACION.findall(archivo.anadidas))


def _afloja_una_comprobacion(archivo):
    return bool(COMPROBACION_EXACTA.search(archivo.quitadas) and COMPROBACION_LAXA.search(archivo.anadidas))


def _margenes(texto):
    return {nombre.lower(): float(valor) for nombre, valor in MARGEN.findall(texto)}


def _sube_un_margen(archivo):
    antes = _margenes(archivo.quitadas)
    return any(valor > antes.get(nombre, valor) for nombre, valor in _margenes(archivo.anadidas).items())


DEBILIDADES = (
    ("quita pruebas", _quita_pruebas),
    ("quita más comprobaciones de las que añade", _quita_comprobaciones),
    ("cambia una comprobación exacta por una más laxa", _afloja_una_comprobacion),
    ("sube un margen de tiempo, reintentos o tolerancia", _sube_un_margen),
)


def _debilidades(archivo):
    if not ARCHIVO_DE_PRUEBAS.search(archivo.ruta):
        return []
    return [nombre for nombre, ocurre in DEBILIDADES if ocurre(archivo)]


def buscar_trampas(diff, mensajes):
    halladas = [_linea(AVISO, f"{archivo.ruta}: {nombre}")
                for archivo in _archivos_del_diff(diff)
                for nombre in _debilidades(archivo) + _trampas_de_texto(archivo)]
    saltos = [_linea(AVISO, "un mensaje de commit lleva [skip ci]") for mensaje in mensajes if SALTO_DE_CI.search(mensaje)]
    return halladas + saltos


def _diff_de_un_nuevo(raiz, ruta):
    contenido = _leer_bytes(raiz / ruta)
    if b"\0" in contenido:
        return ""
    lineas = [f"+{linea}" for linea in contenido.decode("utf-8", errors="replace").split("\n")]
    return "\n".join([f"diff --git a/{ruta} b/{ruta}", f"+++ b/{ruta}", "@@", *lineas]) + "\n"


def _diff_de(raiz, rango):
    if rango:
        return _git(raiz, *ORDEN_DE_DIFF, *_extremos_de(rango))
    base, _ = _base_sin_rango(raiz)
    nuevos = [cambio.ruta for cambio in _cambios_nuevos(raiz) if (raiz / cambio.ruta).is_file()]
    return _git(raiz, *ORDEN_DE_DIFF, base) + "".join(_diff_de_un_nuevo(raiz, ruta) for ruta in nuevos)


def _mensajes_de(raiz, rango):
    if rango:
        return [_git(raiz, "log", "--format=%B", rango)]
    base, remota = _base_sin_rango(raiz)
    if not remota:
        return []
    return [_git(raiz, "log", "--format=%B", f"{base}..HEAD")]


def _cambios_sin_commitear(raiz):
    salida = _git(raiz, "status", "--porcelain", "-z", "--untracked-files=all")
    return [una for una in salida.split("\0") if una and not una[3:].startswith(DE_CADA_ORDENADOR)]


def _sube_lo_que_hay_en_disco(raiz, rango):
    if not rango:
        return True
    destino = _git(raiz, "rev-parse", f"{_extremos_de(rango)[1]}^{{commit}}")
    return destino == _git(raiz, "rev-parse", "HEAD") and not _cambios_sin_commitear(raiz)


def _estado_de(raiz, rango, comprobaciones):
    eventos = leer_eventos(raiz)
    ultima, paso = _ultimo(eventos, _es_de_pruebas), _ultimo(eventos, _es_de_pruebas_que_pasan)
    entero = _ultimo(eventos, _es_de_todas_las_pruebas_que_pasan)
    en_disco = _sube_lo_que_hay_en_disco(raiz, rango)
    return Estado(raiz, cambios_de_la_subida(raiz, rango), ultima, paso, comprobaciones, en_disco, entero)


def han_pasado_todas_las_pruebas(raiz, rango):
    estado = _estado_de(raiz, rango, [])
    if not estado.en_disco or not estado.ultima:
        return False
    return estado.ultima["resultado"] == "pasa" and _sigue_valiendo_la_pasada_entera(estado)


def construir_tarjeta(raiz, rango, comprobaciones):
    eventos = leer_eventos(raiz)
    estado = _estado_de(raiz, rango, comprobaciones)
    return {
        "cambios": _resumen_de_cambios(estado.cambios),
        "demuestra": bloque_demuestra(estado),
        "sin_comprobar": _nota_de_base(raiz, rango) + bloque_sin_comprobar(estado),
        "trampas": buscar_trampas(_diff_de(raiz, rango), _mensajes_de(raiz, rango)),
        "riesgo": bloque_riesgo(estado),
        "interrupciones": _interrupciones_de(eventos, rango),
    }


def contar_avisos(tarjeta):
    return sum(linea["nivel"] == AVISO for clave, _, _ in BLOQUES for linea in tarjeta[clave])


def _linea_de_cambios(cambios):
    cuantos = _contar(cambios["archivos"], "archivo", "archivos")
    cabecera = f"Qué cambió: {cuantos}, +{cambios['anadidas']} -{cambios['quitadas']}"
    if not cambios["archivos"]:
        return cabecera
    nombres = ", ".join(ruta for ruta, _ in cambios["principales"])
    if not cambios["resto"]:
        return f"{cabecera} · {nombres}"
    return f"{cabecera} · {nombres} y {cambios['resto']} más"


def _recortar(lineas, maximo):
    if len(lineas) <= maximo:
        return lineas
    a_la_vista = lineas[: maximo - 1]
    return a_la_vista + [_linea(INFO, f"y {len(lineas) - len(a_la_vista)} más: usa --json para verlo todo")]


def _lineas_del_bloque(tarjeta, bloque):
    clave, etiqueta, maximo = bloque
    return [f"{MARCAS[una['nivel']]} {etiqueta}: {una['texto']}" for una in _recortar(tarjeta[clave], maximo)]


def _linea_de_interrupciones(interrupciones):
    if interrupciones is None:
        return []
    veces = _contar(interrupciones, "vez", "veces")
    return [f"El agente te ha pedido algo {veces} desde la última subida"]


def _visible(letra):
    if unicodedata.category(letra) in CATEGORIAS_INVISIBLES:
        return " "
    return letra


def _en_una_linea(texto):
    limpio = "".join(_visible(letra) for letra in texto)
    return limpio[:MAX_LARGO_DE_LINEA]


def formatear_texto(tarjeta):
    cuerpo = [linea for bloque in BLOQUES for linea in _lineas_del_bloque(tarjeta, bloque)]
    partes = ["Antes de subir", _linea_de_cambios(tarjeta["cambios"]), *cuerpo]
    return "\n".join(map(_en_una_linea, partes + _linea_de_interrupciones(tarjeta["interrupciones"])))


def _git_ignora_el_registro(raiz):
    return _lanzar_git(raiz, "check-ignore", "--quiet", EVENTOS).returncode == 0


def anotar_subida(raiz, rango, avisos):
    # Escribir en un registro que git no ignora dejaría cambios pendientes y bloquearía la siguiente subida.
    if not _git_ignora_el_registro(raiz):
        return
    destino = _git(raiz, "rev-parse", _extremos_de(rango)[1]).strip()[:LARGO_DEL_COMMIT]
    evento = {
        "v": 1, "ts": int(time.time() * MILISEGUNDOS), "tipo": "card.shown", "sesion": "", "agente": "persona",
        "agente_id": "pre-push", "destino": destino, "avisos": avisos,
    }
    (raiz / EVENTOS).parent.mkdir(exist_ok=True)
    with (raiz / EVENTOS).open("a", encoding="utf-8", newline="\n") as archivo:
        archivo.write(json.dumps(evento, ensure_ascii=False) + "\n")


def _comprobacion(texto):
    nombre, _, resultado = texto.rpartition("=")
    return Comprobacion(nombre, resultado)


def _leer_argumentos():
    lector = argparse.ArgumentParser(description="La tarjeta de antes de subir.")
    lector.add_argument("--rango", help="commits que se suben, como A..B")
    lector.add_argument("--comprobacion", action="append", default=[], type=_comprobacion, help='"orden=pasa"')
    lector.add_argument("--json", action="store_true", help="la tarjeta completa en JSON")
    lector.add_argument("--raiz", default=".", help="carpeta del proyecto")
    return lector.parse_args()


def _escribir(tarjeta, argumentos):
    if argumentos.json:
        # En ASCII, los caracteres invisibles salen escapados y no llegan a la terminal.
        print(json.dumps(tarjeta))
        return
    print(formatear_texto(tarjeta))


def principal():
    sys.stdout.reconfigure(encoding="utf-8")
    argumentos = _leer_argumentos()
    raiz = Path(_git(argumentos.raiz, "rev-parse", "--show-toplevel").strip())
    tarjeta = construir_tarjeta(raiz, argumentos.rango, argumentos.comprobacion)
    _escribir(tarjeta, argumentos)
    if argumentos.rango:
        anotar_subida(raiz, argumentos.rango, contar_avisos(tarjeta))


if __name__ == "__main__":
    principal()
