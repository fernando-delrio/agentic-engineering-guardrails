"""Audita un repositorio contra el arnés de guardarraíles. Solo biblioteca estándar.

Uso: python auditar.py [ruta_del_repositorio] [--json] [--guardar]
Salida: un informe y el código 0 sin fallos o 1 si algún control falla. Los avisos no hacen fallar.
--json imprime los controles como JSON. --guardar añade una línea a .guardrails/historial.jsonl y dice si mejora o empeora.
"""

import argparse
import difflib
import importlib
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import NamedTuple

MAX_LINEAS_DE_MEMORIA = 50
OK, AVISO, FALLO, NO_APLICA = "ok", "aviso", "fallo", "n/a"
DOCUMENTOS_BASE = ("AGENTS.md", "CLAUDE.md", "MEMORY.md")
PERMISOS_DENEGADOS = ("Bash(git add", "Bash(git commit", "Bash(git push", "Read(./.env)")
LISTA_DENY = re.compile(r'"deny"\s*:\s*\[(.*?)\]', re.DOTALL)
RUTA_CITADA = re.compile(r"`((?:docs|specs|deploy|scripts|src|app|backend|frontend|tests)/[^`\s]+)`")
SIN_COMPROBAR = ("<", "*", "...", "{")
ENLACE = re.compile(r"\]\(([^)\s#]+)")
CAMPO_DE_COMPROBACION = re.compile(r"\*\*Comprobaci[oó]n:\*\*\s*(.+)")
REFERENCIA_ENTRE_COMILLAS = re.compile(r"`([^`]+)`")
BLOQUE_DE_CODIGO = re.compile(r"```.*?```", re.DOTALL)
ENTRADA_CON_FECHA = re.compile(r"\n(?=## \d{1,2}/\d{1,2}/\d{4})")
TITULO_CON_FECHA = re.compile(r"## \d{1,2}/\d{1,2}/\d{4}")
SEPARADOR_DE_PRUEBA = "::"
EXTENSIONES_DE_ARCHIVO = re.compile(r"\.(py|ts|tsx|js|css|md|toml|json|yml|yaml|sh|txt|ini)$")
NO_AUTOMATIZABLE = "no automatizable"
PENDIENTE = "pendiente"
CARPETAS_DE_EVALS = ("evals", "docs/evals")
MIN_CARACTERES_DE_MOTIVO = 8
PALABRAS_DE_UNA_NORMA = ("estilo", "norma")
UMBRAL_DE_REGLA_REPETIDA = 0.7
MIN_CARACTERES_DE_VINETA = 40
ADORNOS_DE_MARKDOWN = re.compile(r"[`*]")
HISTORIAL = Path(".guardrails") / "historial.jsonl"
ESTADOS = (OK, AVISO, FALLO, NO_APLICA)
PATRONES_DE_RESULTADOS = ("evals/resultados/*.json", "docs/evals/resultados/*.json", "docs/*/resultados/*.json")


PRUEBAS_ENSENADAS = 5
ORDENES_ENSENADAS = 3
COPIAS_DE_LA_CI = ("barreras_ci.py", "sin_uso.py")
ORDEN_CITADA = re.compile(r"\b(?:npm|pnpm|yarn|bun) run (\w[\w:.-]*)")
MANIFIESTOS_DE_NODE = ("package.json", "*/package.json", "*/*/package.json")
CARPETA_DE_LA_CI = Path(".github") / "workflows"
COMENTARIO_DE_YAML = re.compile(r"^\s*#.*$", re.MULTILINE)
# Reconoce herramientas por su nombre: una CI escrita de otra forma puede hacer lo mismo, y por eso solo avisa.
LO_QUE_MIRA_UNA_CI = (
    ("pruebas", re.compile(r"\b((npm|pnpm|yarn) (run )?test|pytest|unittest|vitest|jest|(go|cargo|dotnet|mvn|gradle) test)\b")),
    ("buscar claves", re.compile(r"gitleaks|trufflehog|detect-secrets|ggshield")),
    ("revisar librerías", re.compile(r"osv-scanner|dependency-review|(npm|pnpm|yarn) audit|pip-audit|trivy|snyk")),
    ("permisos escritos", re.compile(r"^permissions:", re.MULTILINE)),
)
ARCHIVOS_DE_VERSIONES = {"package.json": ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb", "npm-shrinkwrap.json")}


VERSION_DE_LA_COPIA = re.compile(r'^VERSION = "([^"]+)"', re.MULTILINE)
# La tarjeta del plugin está al lado del auditor; en la CI de un proyecto, donde solo se copia el auditor, no.


class Control(NamedTuple):
    nombre: str
    estado: str
    detalle: str


def _leer(ruta):
    if not ruta.exists():
        return ""
    return ruta.read_text(encoding="utf-8")


def _rutas_citadas(documento):
    citadas = RUTA_CITADA.findall(_leer(documento))
    return sorted({ruta for ruta in citadas if not any(marca in ruta for marca in SIN_COMPROBAR)})


def controlar_documentos_base(raiz):
    faltan = [nombre for nombre in DOCUMENTOS_BASE if not (raiz / nombre).exists()]
    if faltan:
        return Control("Documentos base", FALLO, f"Faltan: {', '.join(faltan)}")
    return Control("Documentos base", OK, ", ".join(DOCUMENTOS_BASE))


def controlar_claude_importa_agents(raiz):
    if "@AGENTS.md" in _leer(raiz / "CLAUDE.md"):
        return Control("Una sola fuente de reglas", OK, "CLAUDE.md importa AGENTS.md")
    return Control("Una sola fuente de reglas", FALLO, "CLAUDE.md no importa AGENTS.md")


def controlar_memoria(raiz):
    memoria = raiz / "MEMORY.md"
    if not memoria.exists():
        return Control("Memoria del proyecto", FALLO, "No existe MEMORY.md")
    lineas = len(memoria.read_text(encoding="utf-8").splitlines())
    if lineas > MAX_LINEAS_DE_MEMORIA:
        return Control("Memoria del proyecto", FALLO, f"{lineas} líneas; el límite es {MAX_LINEAS_DE_MEMORIA}")
    return Control("Memoria del proyecto", OK, f"{lineas} de {MAX_LINEAS_DE_MEMORIA} líneas")


def controlar_permisos(raiz):
    lista = LISTA_DENY.search(_leer(raiz / ".claude" / "settings.json"))
    if not lista:
        return Control("Permisos del agente", FALLO, ".claude/settings.json sin lista deny")
    faltan = [permiso for permiso in PERMISOS_DENEGADOS if permiso not in lista.group(1)]
    if faltan:
        return Control("Permisos del agente", FALLO, f"deny sin: {', '.join(faltan)}")
    return Control("Permisos del agente", OK, "git add, commit, push y .env denegados")


def controlar_pre_push(raiz):
    if (raiz / ".githooks" / "pre-push").exists():
        return Control("Hook pre-push", OK, ".githooks/pre-push existe")
    return Control("Hook pre-push", FALLO, "Falta .githooks/pre-push")


def controlar_rutas_citadas(raiz):
    inexistentes = [
        f"{documento}: {ruta}"
        for documento in ("AGENTS.md", "CLAUDE.md")
        for ruta in _rutas_citadas(raiz / documento)
        if not (raiz / ruta).exists()
    ]
    if inexistentes:
        return Control("Rutas que citan AGENTS.md y CLAUDE.md", FALLO, "; ".join(inexistentes))
    return Control("Rutas que citan AGENTS.md y CLAUDE.md", OK, "todas existen")


def _guiones_de(manifiesto):
    try:  # norma: permitir try -- un package.json estropeado no puede tumbar el resto de controles
        datos = json.loads(_leer(manifiesto))
    except json.JSONDecodeError:
        return set()
    if not isinstance(datos, dict):
        return set()
    return set(datos.get("scripts") or {})


def _manifiestos_de_node(raiz):
    return [ruta for patron in MANIFIESTOS_DE_NODE for ruta in raiz.glob(patron) if "node_modules" not in ruta.relative_to(raiz).parts]


def ordenes_que_faltan(raiz):
    manifiestos = _manifiestos_de_node(raiz)
    if not manifiestos:
        return []
    # Basta con que exista en alguna carpeta: la cita no siempre dice en cuál se lanza.
    existentes = set().union(*map(_guiones_de, manifiestos))
    citadas = {(documento, nombre.rstrip(".:")) for documento in ("AGENTS.md", "CLAUDE.md") for nombre in ORDEN_CITADA.findall(_leer(raiz / documento))}
    return [f"{documento}: npm run {nombre}" for documento, nombre in sorted(citadas) if nombre not in existentes]


def controlar_ordenes_citadas(raiz):
    nombre = "Órdenes que citan AGENTS.md y CLAUDE.md"
    if not _manifiestos_de_node(raiz):
        return Control(nombre, NO_APLICA, "sin package.json")
    faltan = ordenes_que_faltan(raiz)
    if faltan:
        return Control(nombre, AVISO, f"ya no existen: {'; '.join(faltan)}")
    return Control(nombre, OK, "todas existen")


def controlar_mapa_de_specs(raiz):
    mapa = raiz / "specs" / "MAPA.md"
    if not mapa.exists():
        return Control("Mapa de specs", NO_APLICA, "sin specs/MAPA.md")
    locales = [e for e in ENLACE.findall(_leer(mapa)) if not e.startswith(("http", "mailto"))]
    rotos = [enlace for enlace in locales if not (mapa.parent / enlace).resolve().exists()]
    if rotos:
        return Control("Mapa de specs", FALLO, f"Enlaces rotos: {', '.join(rotos)}")
    return Control("Mapa de specs", OK, f"{len(locales)} enlaces, todos existen")


def _entradas_de_errores(texto):
    sin_ejemplos = BLOQUE_DE_CODIGO.sub("", texto)
    return [parte for parte in ENTRADA_CON_FECHA.split(sin_ejemplos) if TITULO_CON_FECHA.match(parte)]


def _parece_una_ruta(referencia):
    archivo = referencia.split(SEPARADOR_DE_PRUEBA)[0]
    if " " in archivo:
        return False
    return "/" in archivo or bool(EXTENSIONES_DE_ARCHIVO.search(archivo))


def _referencias_a_archivos(valor):
    return [r for r in REFERENCIA_ENTRE_COMILLAS.findall(valor) if _parece_una_ruta(r)]


def _existe(raiz, referencia):
    archivo, _, prueba = referencia.partition(SEPARADOR_DE_PRUEBA)
    ruta = raiz / archivo
    if not ruta.exists():
        return False
    return not prueba or prueba in ruta.read_text(encoding="utf-8")


def _clasificar(entrada, raiz):
    campo = CAMPO_DE_COMPROBACION.search(entrada)
    if not campo:
        return "sin_campo"
    valor = campo.group(1).strip()
    if valor.lower().startswith(PENDIENTE):
        return "pendiente"
    if valor.lower().startswith(NO_AUTOMATIZABLE):
        motivo = valor[len(NO_AUTOMATIZABLE) :].strip(" -—:")
        return "no_automatizable" if len(motivo) >= MIN_CARACTERES_DE_MOTIVO else "sin_campo"
    referencias = _referencias_a_archivos(valor)
    if referencias and all(_existe(raiz, referencia) for referencia in referencias):
        return "con_comprobacion"
    return "ruta_rota"


def controlar_errores_aprendidos(raiz):
    registro = raiz / "ERRORES_APRENDIDOS.md"
    if not registro.exists():
        return Control("Fallos con comprobación", NO_APLICA, "sin ERRORES_APRENDIDOS.md")
    tipos = [_clasificar(entrada, raiz) for entrada in _entradas_de_errores(_leer(registro))]
    cuenta = {tipo: tipos.count(tipo) for tipo in set(tipos)}
    resumen = f"{len(tipos)} fallos: " + ", ".join(f"{n} {tipo}" for tipo, n in sorted(cuenta.items()))
    if cuenta.get("sin_campo") or cuenta.get("ruta_rota"):
        return Control("Fallos con comprobación", FALLO, resumen)
    if cuenta.get("pendiente"):
        return Control("Fallos con comprobación", AVISO, resumen)
    return Control("Fallos con comprobación", OK, resumen)


def controlar_evals(raiz):
    carpetas = [carpeta for carpeta in CARPETAS_DE_EVALS if (raiz / carpeta / "casos").exists()]
    if carpetas:
        return Control("Evals", OK, f"casos en {carpetas[0]}/casos")
    return Control("Evals", AVISO, "Sin casos de evals; si el proyecto usa un modelo, hacen falta")


def _vinetas(documento):
    lineas = _leer(documento).splitlines()
    vinetas = [ADORNOS_DE_MARKDOWN.sub("", linea[2:]).strip().lower() for linea in lineas if linea.startswith("- ")]
    return [vineta for vineta in vinetas if len(vineta) >= MIN_CARACTERES_DE_VINETA]


def _documentos_de_norma(raiz):
    if not (raiz / "docs").exists():
        return []
    return [r for r in (raiz / "docs").rglob("*.md") if any(p in r.name.lower() for p in PALABRAS_DE_UNA_NORMA)]


def _repetidas(vinetas, norma):
    return [
        vineta
        for vineta in vinetas
        if any(difflib.SequenceMatcher(None, vineta, regla).ratio() >= UMBRAL_DE_REGLA_REPETIDA for regla in norma)
    ]


def controlar_reglas_repetidas(raiz):
    normas = _documentos_de_norma(raiz)
    if not normas or not (raiz / "AGENTS.md").exists():
        return Control("Reglas repetidas", NO_APLICA, "sin documento de norma en docs/")
    vinetas_de_la_norma = [vineta for norma in normas for vineta in _vinetas(norma)]
    repetidas = _repetidas(_vinetas(raiz / "AGENTS.md"), vinetas_de_la_norma)
    if repetidas:
        return Control("Reglas repetidas", AVISO, f"AGENTS.md repite {len(repetidas)} regla(s) de la norma; cítala en vez de copiarla")
    return Control("Reglas repetidas", OK, "AGENTS.md no copia la norma")


def _archivos_de_resultados(raiz):
    return sorted({archivo for patron in PATRONES_DE_RESULTADOS for archivo in raiz.glob(patron)}, key=lambda a: a.name)


def _tiene_casos(raiz):
    return any((raiz / carpeta / "casos").exists() for carpeta in CARPETAS_DE_EVALS)


def controlar_resultados_de_evals(raiz):
    if not _tiene_casos(raiz):
        return Control("Resultados de evals", NO_APLICA, "sin casos de evals")
    archivos = _archivos_de_resultados(raiz)
    if not archivos:
        return Control("Resultados de evals", AVISO, "hay casos pero ninguna ejecución guardada: sin archivo de resultados, no hay medida")
    ultimo = archivos[-1]
    try:
        resultado = json.loads(ultimo.read_text(encoding="utf-8"))
    except ValueError:
        return Control("Resultados de evals", FALLO, f"{ultimo.name} no es un JSON válido")
    if resultado.get("aceptado") is True:
        return Control("Resultados de evals", OK, f"{ultimo.name}: aceptado, tasa {resultado.get('tasa_de_acierto')}")
    return Control("Resultados de evals", FALLO, f"{ultimo.name}: no aceptado, críticos en rojo {resultado.get('criticos_en_rojo')}")


def _version_de(ruta):
    hallada = VERSION_DE_LA_COPIA.search(_leer(ruta))
    if not hallada:
        return None
    return hallada.group(1)


def _controlar_copia(raiz, nombre, archivo):
    if not (raiz / ".githooks" / "pre-push").exists():
        return Control(nombre, NO_APLICA, "sin .githooks/pre-push")
    copia = raiz / ".githooks" / archivo
    if not copia.exists():
        return Control(nombre, AVISO, f"Falta .githooks/{archivo}")
    del_plugin = _version_de(Path(__file__).resolve().parent / archivo)
    if del_plugin and _version_de(copia) != del_plugin:
        return Control(nombre, AVISO, f".githooks/{archivo} no es de la versión {del_plugin}: cópiala otra vez")
    return Control(nombre, OK, f".githooks/{archivo} al día")


def controlar_tarjeta(raiz):
    return _controlar_copia(raiz, "Tarjeta antes de subir", "tarjeta.py")


def controlar_casilla_de_la_ci(raiz):
    return _controlar_copia(raiz, "Casilla de la CI", "casilla_ci.py")


def _sin_archivo_de_versiones(raiz):
    return [
        f"archivo de versiones ({posibles[0]})"
        for manifiesto, posibles in ARCHIVOS_DE_VERSIONES.items()
        if (raiz / manifiesto).exists() and not any((raiz / nombre).exists() for nombre in posibles)
    ]


def _es_copia_vieja(raiz, archivo):
    copia, del_plugin = raiz / ".githooks" / archivo, _version_de(Path(__file__).resolve().parent / archivo)
    return bool(copia.exists() and del_plugin and _version_de(copia) != del_plugin)


def _copias_viejas(raiz):
    return [f"volver a copiar .githooks/{archivo}" for archivo in COPIAS_DE_LA_CI if _es_copia_vieja(raiz, archivo)]


def controlar_ci(raiz):
    archivos = sorted((raiz / CARPETA_DE_LA_CI).glob("*.y*ml"))
    if not archivos:
        return Control("CI", AVISO, "sin .github/workflows: nada se comprueba fuera de este ordenador")
    texto = "\n".join(COMENTARIO_DE_YAML.sub("", _leer(archivo)) for archivo in archivos)
    faltan = [nombre for nombre, patron in LO_QUE_MIRA_UNA_CI if not patron.search(texto)]
    faltan += _sin_archivo_de_versiones(raiz) + _copias_viejas(raiz)
    if faltan:
        return Control("CI", AVISO, f"falta: {', '.join(faltan)}")
    return Control("CI", OK, "pruebas, claves, librerías y permisos")


def mirar_pruebas_sin_lanzar(raiz):
    """Lo que ve `sin_lanzar.py`, o None si el auditor se ha copiado sin él, como en la CI de un proyecto."""
    vecino = Path(__file__).resolve().parent
    if not (vecino / "sin_lanzar.py").exists():
        return None
    sys.path[:0] = [str(vecino)]
    return importlib.import_module("sin_lanzar").mirar(raiz)


def _enumerar(rutas, tope=PRUEBAS_ENSENADAS):
    resto = len(rutas) - tope
    ensenadas = ", ".join(rutas[:tope])
    if resto > 0:
        return f"{ensenadas} y {resto} más"
    return ensenadas


def _avisos_de_lanzamiento(mirado):
    dudas = f"no se ha podido saber de {_enumerar(mirado.dudosas)}"
    avisos = {
        f"{_enumerar(mirado.sin_lanzar)}. Solo protegen si alguien las ejecuta a mano": mirado.sin_lanzar,
        f"{dudas}: no entiendo {_enumerar([f'«{orden}»' for orden in mirado.no_entendidas], ORDENES_ENSENADAS)}": mirado.dudosas and mirado.no_entendidas,
        f"{dudas}: se lanzan con un filtro": mirado.dudosas and not mirado.no_entendidas,
        f"en solo_a_mano, sin motivo: {', '.join(mirado.sin_motivo)}": mirado.sin_motivo,
    }
    return [aviso for aviso, is_necesario in avisos.items() if is_necesario]


def controlar_pruebas_sin_lanzar(raiz):
    nombre, mirado = "Pruebas que nadie lanza", mirar_pruebas_sin_lanzar(raiz)
    if mirado is None:
        return Control(nombre, NO_APLICA, "falta sin_lanzar.py al lado del auditor")
    if not mirado.total:
        return Control(nombre, NO_APLICA, "sin pruebas de Python, JavaScript ni TypeScript; otros lenguajes no se miran")
    notas = {
        f"{len(mirado.solo_antes_de_subir)} solo antes de subir, y eso se puede saltar": mirado.solo_antes_de_subir,
        f"{len(mirado.a_mano)} a mano, con su motivo": mirado.a_mano,
    }
    detalles = _avisos_de_lanzamiento(mirado) or [f"ninguna, de {mirado.total} archivos"]
    estado = {True: AVISO, False: OK}[bool(_avisos_de_lanzamiento(mirado))]
    return Control(nombre, estado, "; ".join([*detalles, *(nota for nota, archivos in notas.items() if archivos)]))


CONTROLES = (
    controlar_documentos_base,
    controlar_claude_importa_agents,
    controlar_memoria,
    controlar_permisos,
    controlar_pre_push,
    controlar_tarjeta,
    controlar_casilla_de_la_ci,
    controlar_ci,
    controlar_pruebas_sin_lanzar,
    controlar_rutas_citadas,
    controlar_ordenes_citadas,
    controlar_mapa_de_specs,
    controlar_errores_aprendidos,
    controlar_evals,
    controlar_reglas_repetidas,
    controlar_resultados_de_evals,
)


def auditar(raiz):
    return [controlar(raiz) for controlar in CONTROLES]


def imprimir_informe(controles):
    for control in controles:
        print(f"[{control.estado.upper():<5}] {control.nombre}: {control.detalle}")
    fallos = [control for control in controles if control.estado == FALLO]
    print(f"\n{len(fallos)} fallos, {sum(c.estado == AVISO for c in controles)} avisos.")


def contar_estados(controles):
    return {estado: sum(control.estado == estado for control in controles) for estado in ESTADOS}


def guardar_historial(raiz, controles, fecha):
    ruta = raiz / HISTORIAL
    ruta.parent.mkdir(exist_ok=True)
    linea = {"fecha": fecha, "cuentas": contar_estados(controles), "controles": {c.nombre: c.estado for c in controles}}
    with ruta.open("a", encoding="utf-8") as archivo:
        archivo.write(json.dumps(linea, ensure_ascii=False) + "\n")


def leer_historial(raiz):
    ruta = raiz / HISTORIAL
    if not ruta.exists():
        return []
    return [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines() if linea.strip()]


def _diferencia(anterior, actual, estado):
    return actual["cuentas"].get(estado, 0) - anterior["cuentas"].get(estado, 0)


def describir_tendencia(anterior, actual):
    if anterior is None:
        return "Primera medición guardada: sirve de línea base."
    fallos, avisos = _diferencia(anterior, actual, FALLO), _diferencia(anterior, actual, AVISO)
    if fallos > 0:
        return f"Empeora: {fallos} fallo(s) más que el {anterior['fecha']}."
    if fallos < 0 or avisos < 0:
        return f"Mejora respecto al {anterior['fecha']}: fallos {fallos:+d}, avisos {avisos:+d}."
    return f"Sin cambios respecto al {anterior['fecha']}." if avisos == 0 else f"Más avisos que el {anterior['fecha']}: {avisos:+d}."


def leer_argumentos(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("ruta", nargs="?", default=".")
    lector.add_argument("--json", action="store_true", dest="como_json")
    lector.add_argument("--guardar", action="store_true")
    return lector.parse_args(argumentos)


def main(argumentos):
    opciones = leer_argumentos(argumentos)
    raiz = Path(opciones.ruta).resolve()
    controles = auditar(raiz)
    if opciones.como_json:
        print(json.dumps([control._asdict() for control in controles], ensure_ascii=False, indent=2))
    if not opciones.como_json:
        imprimir_informe(controles)
    if opciones.guardar:
        anteriores = leer_historial(raiz)
        guardar_historial(raiz, controles, date.today().isoformat())
        print(describir_tendencia(anteriores[-1] if anteriores else None, leer_historial(raiz)[-1]))
    return int(any(control.estado == FALLO for control in controles))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
