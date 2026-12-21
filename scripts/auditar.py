"""Audita un repositorio contra el arnés de guardarraíles. Solo biblioteca estándar.

Uso: python auditar.py [ruta_del_repositorio]
Salida: un informe y el código 0 sin fallos o 1 si algún control falla. Los avisos no hacen fallar.
"""

import re
import sys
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


CONTROLES = (
    controlar_documentos_base,
    controlar_claude_importa_agents,
    controlar_memoria,
    controlar_permisos,
    controlar_pre_push,
    controlar_rutas_citadas,
    controlar_mapa_de_specs,
    controlar_errores_aprendidos,
    controlar_evals,
)


def auditar(raiz):
    return [controlar(raiz) for controlar in CONTROLES]


def imprimir_informe(controles):
    for control in controles:
        print(f"[{control.estado.upper():<5}] {control.nombre}: {control.detalle}")
    fallos = [control for control in controles if control.estado == FALLO]
    print(f"\n{len(fallos)} fallos, {sum(c.estado == AVISO for c in controles)} avisos.")


def main(argumentos):
    raiz = Path(*(argumentos[:1] or ["."])).resolve()
    controles = auditar(raiz)
    imprimir_informe(controles)
    return int(any(control.estado == FALLO for control in controles))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
