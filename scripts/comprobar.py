"""Ejecuta las comprobaciones que citan los fallos aprendidos y, si se pide, reintroduce el fallo.

Uso: python comprobar.py [ruta_del_repositorio] [--romper]

Nivel 1 (siempre): cada prueba citada en `Comprobación:` se ejecuta y tiene que pasar. Saltada no es pasar.
Nivel 2 (`--romper`): las entradas con un campo `Rompe:` se prueban rompiendo el arreglo a propósito:
la prueba tiene que fallar. El archivo se restaura siempre, también si algo se interrumpe.

Formato del campo, en una línea y con tres textos entre comillas inversas:
    **Rompe:** en `ruta/archivo.py` cambiar `texto que hay` por `texto que reintroduce el fallo`

Las órdenes para ejecutar las pruebas se leen de `.guardrails/config.json` (clave `ejecutar`, por
extensión: `py`, `ts`, `js`; una terminación más larga como `spec.ts` manda sobre `ts`). La clave opcional `carpeta` da la carpeta desde la que se ejecuta cada extensión
(por ejemplo `frontend` para Vitest) y las referencias se pasan relativas a ella. `{refs}` se sustituye por las referencias separadas por espacios. Sin
configuración se usa `python -m pytest {refs} -q -rf -p no:cacheprovider` para Python y no se
ejecutan las demás. Sale con 1 si algo falla. Solo biblioteca estándar.
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import auditar  # noqa: E402
import eventos  # noqa: E402

CONFIGURACION = Path(".guardrails") / "config.json"
ORDENES_POR_DEFECTO = {"py": "python -m pytest {refs} -q -rf -p no:cacheprovider"}
PRUEBA_DE_PYTHON = re.compile(r"(^|/)(test_[^/]*|[^/]*_test)\.py$")
PRUEBA_DE_TYPESCRIPT = re.compile(r"\.(test|spec)\.([mc]?ts|tsx)$")
PRUEBA_DE_JAVASCRIPT = re.compile(r"\.(test|spec)\.([mc]?js|jsx)$")
CAMPO_ROMPE = re.compile(r"\*\*Rompe:\*\*\s*(.+)")
LINEA_DE_FALLO = re.compile(r"^FAILED\s+(\S+)", re.MULTILINE)
TEXTOS_DE_ROMPE = 3
EJECUTADAS = "Comprobaciones ejecutadas"
DETECTAN = "Comprobaciones que detectan el fallo"
MALAS = {"falla": "no pasan", "nada": "saltadas o vacías, no han comprobado nada"}
A_MEDIAS = {"una_parte": "con alguna prueba saltada dentro"}
COLORES = re.compile(r"\x1b\[[0-9;]*m")
# Líneas de resumen de cada herramienta. Todas terminan en 0 aunque se lo hayan saltado todo.
RESUMEN_EN_UNA_LINEA = re.compile(r"^(?:=+ |\s*Tests:?\s+|\s*)(?=\d+ [a-z])(.*)$", re.MULTILINE)
CUENTA = re.compile(r"(\d+) (passed|xfailed|xpassed|failed|flaky|skipped|todo)\b")
CUENTA_DE_NODE = re.compile(r"^(?:ℹ|#) (pass|fail|skipped|todo) (\d+)\s*$", re.MULTILINE)
CUENTA_DE_UNITTEST = re.compile(r"^Ran (\d+) tests?\b", re.MULTILINE)
SALTADAS_DE_UNITTEST = re.compile(r"^(?:OK|FAILED) \(.*\bskipped=(\d+)", re.MULTILINE)
SIN_PRUEBAS = re.compile(r"no tests ran|No tests? (files )?found|no tests to run", re.IGNORECASE)
NO_COMPROBADAS = {"skipped", "todo"}
NO_HA_ARRANCADO = re.compile(
    r"Executable doesn't exist at|config\.webServer|ERR_CONNECTION_REFUSED|errors? during collection|No module named pytest"
)
# De más a menos preciso; si no hay ninguno, vale la última línea.
MOTIVOS = [
    re.compile(r"^FAILED .*? - (.+)$", re.MULTILINE),
    re.compile(r"^E\s+(\S.*)$", re.MULTILINE),
    re.compile(r"^\s*(\w*(?:Error|Exception)\b.*)$", re.MULTILINE),
    re.compile(r"(\S[^\n]*)\s*\Z"),
]
LARGO_DEL_MOTIVO = 160
RESULTADO = {True: "pasa", False: "falla"}
SEGUNDOS_POR_EJECUCION = 900
# Un .pyc escrito en el mismo segundo que se rompe el archivo haría ejecutar el código de antes.
SIN_CACHE_DE_PYTHON = {"PYTHONDONTWRITEBYTECODE": "1"}


def _extension(referencia):
    archivo = referencia.split(auditar.SEPARADOR_DE_PRUEBA)[0]
    if PRUEBA_DE_PYTHON.search(archivo):
        return "py"
    if PRUEBA_DE_TYPESCRIPT.search(archivo):
        return "ts"
    if PRUEBA_DE_JAVASCRIPT.search(archivo):
        return "js"
    return None


def _clave_de_la_orden(referencia, ordenes):
    archivo, _, prueba = referencia.partition(auditar.SEPARADOR_DE_PRUEBA)
    is_prueba = bool(prueba or _extension(referencia))
    # Un programa citado junto a su prueba no es una prueba, salvo que tenga una orden propia (`navegador.py`).
    propias = [clave for clave in ordenes if archivo.endswith(f".{clave}") and (is_prueba or "." in clave)]
    return max(propias, key=len, default=_extension(referencia))


def _leer_configuracion(raiz):
    ruta = raiz / CONFIGURACION
    if not ruta.exists():
        return {}
    return json.loads(ruta.read_text(encoding="utf-8"))


def leer_ordenes(raiz):
    return {**ORDENES_POR_DEFECTO, **_leer_configuracion(raiz).get("ejecutar", {})}


def leer_carpetas(raiz):
    return _leer_configuracion(raiz).get("carpeta", {})


def comprobaciones_citadas(raiz):
    registro = raiz / "ERRORES_APRENDIDOS.md"
    entradas = auditar._entradas_de_errores(auditar._leer(registro))
    cubiertas = [e for e in entradas if auditar._clasificar(e, raiz) == "con_comprobacion"]
    return [
        {
            "titulo": entrada.splitlines()[0].lstrip("# ").strip(),
            "referencias": auditar._referencias_a_archivos(auditar.CAMPO_DE_COMPROBACION.search(entrada).group(1)),
            "rompe": _leer_rompe(entrada),
        }
        for entrada in cubiertas
    ]


def _leer_rompe(entrada):
    campo = CAMPO_ROMPE.search(entrada)
    if not campo:
        return None
    textos = auditar.REFERENCIA_ENTRE_COMILLAS.findall(campo.group(1))
    if len(textos) != TEXTOS_DE_ROMPE:
        return {"invalido": True}
    return dict(zip(("archivo", "original", "roto"), textos))


def _resolver_ejecutable(raiz, comando):
    candidato = raiz / comando[0]
    if len(Path(comando[0]).parts) > 1 and candidato.exists():
        return [str(candidato), *comando[1:]]
    return comando


def ejecutar_pruebas(raiz, orden, referencias, carpeta=""):
    relativas = [r.removeprefix(carpeta + "/") if carpeta else r for r in referencias]
    comando = _resolver_ejecutable(raiz, shlex.split(orden.format(refs=" ".join(relativas))))
    entorno = {**os.environ, **SIN_CACHE_DE_PYTHON}
    proceso = subprocess.run(
        comando,
        cwd=raiz / carpeta,
        env=entorno,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=SEGUNDOS_POR_EJECUCION,
    )
    return proceso.returncode, proceso.stdout + proceso.stderr


def fallidas(salida, referencias):
    falladas = LINEA_DE_FALLO.findall(salida)
    return [r for r in referencias if any(f == r or f.startswith(r) for f in falladas)]


def _cuentas(salida):
    """Pares (cuántas, qué les pasó) de los resúmenes que se reconocen; vacío si no hay ninguno."""
    lineas = " ".join(RESUMEN_EN_UNA_LINEA.findall(salida))
    saltadas = [(int(total), "skipped") for total in SALTADAS_DE_UNITTEST.findall(salida)]
    lanzadas = sum(int(total) for total in CUENTA_DE_UNITTEST.findall(salida))
    return [
        *((int(total), que) for total, que in CUENTA.findall(lineas)),
        *((int(total), que) for que, total in CUENTA_DE_NODE.findall(salida)),
        *saltadas,
        *((lanzadas - sum(total for total, _ in saltadas), "passed") for _ in CUENTA_DE_UNITTEST.findall(salida)[:1]),
    ]


def lo_probado(salida):
    """«nada», «una_parte» o «todo». Sin un resumen conocido se da por bueno el código de salida."""
    limpia = COLORES.sub("", salida)
    cuentas = _cuentas(limpia)
    comprobadas = sum(total for total, que in cuentas if que not in NO_COMPROBADAS)
    if not comprobadas and (cuentas or SIN_PRUEBAS.search(limpia)):
        return "nada"
    if any(total for total, que in cuentas if que in NO_COMPROBADAS):
        return "una_parte"
    return "todo"


def motivo_del_fallo(salida):
    limpia = COLORES.sub("", salida)
    encontrados = [hallado.group(1).strip() for hallado in (patron.search(limpia) for patron in MOTIVOS) if hallado]
    return next(iter(encontrados), "sin salida")[:LARGO_DEL_MOTIVO]


def _agrupar_por_orden(referencias, ordenes):
    grupos = {}
    for referencia in sorted(set(referencias)):
        grupos.setdefault(_clave_de_la_orden(referencia, ordenes), []).append(referencia)
    return grupos


def _anotar_resultado(raiz, titulo, datos):
    eventos.anotar_evento(raiz, "check.executed", {"fallo_id": eventos.identificar_fallo(titulo), **datos})


def _anotar_ejecuciones(raiz, ordenes, falladas):
    for comprobacion in comprobaciones_citadas(raiz):
        referencias = [r for r in comprobacion["referencias"] if _clave_de_la_orden(r, ordenes) in ordenes]
        if referencias:
            han_pasado = not set(referencias) & set(falladas)
            _anotar_resultado(raiz, comprobacion["titulo"], {"nivel": "ejecutar", "resultado": RESULTADO[han_pasado]})


def _probar_grupo(raiz, clave, referencias):
    orden, carpeta = leer_ordenes(raiz)[clave], leer_carpetas(raiz).get(clave, "")
    codigo, salida = ejecutar_pruebas(raiz, orden, referencias, carpeta)
    falladas = fallidas(salida, referencias)
    if codigo and not falladas:
        return dict.fromkeys(referencias, "falla")
    probado = lo_probado(salida)
    dudosas = [r for r in referencias if r not in falladas]
    estados = {**dict.fromkeys(dudosas, probado), **dict.fromkeys(falladas, "falla")}
    if probado == "todo" or len(referencias) == 1:
        return estados
    # Juntas, una saltada se esconde detrás de las que pasan: se repiten de una en una.
    return {**estados, **{r: _probar_grupo(raiz, clave, [r])[r] for r in dudosas}}


def probar_referencias(raiz, referencias):
    """Qué da cada referencia: «falla», «nada», «una_parte» o «todo». Las que no tienen orden no salen."""
    ordenes = leer_ordenes(raiz)
    grupos = _agrupar_por_orden(referencias, ordenes)
    con_orden = [_probar_grupo(raiz, clave, grupo) for clave, grupo in grupos.items() if clave in ordenes]
    return {referencia: estado for grupo in con_orden for referencia, estado in grupo.items()}


def controlar_ejecucion(raiz):
    citadas = {r for c in comprobaciones_citadas(raiz) for r in c["referencias"]}
    if not citadas:
        return auditar.Control(EJECUTADAS, auditar.NO_APLICA, "sin comprobaciones citadas")
    estados = probar_referencias(raiz, citadas)
    _anotar_ejecuciones(raiz, leer_ordenes(raiz), _con_estado(estados, "falla") + _con_estado(estados, "nada"))
    return _resumir_ejecucion(estados, len(citadas) - len(estados), _citadas_sin_lanzar(raiz, estados))


def _citadas_sin_lanzar(raiz, estados):
    """Pasan, pero nadie las lanza antes de publicar. Si nada se lanza solo, ya lo dice el auditor."""
    mirado = auditar.mirar_pruebas_sin_lanzar(raiz)
    if not mirado or not mirado.fuentes:
        return []
    return sorted({archivo for archivo in (r.split(auditar.SEPARADOR_DE_PRUEBA)[0] for r in estados) if archivo in mirado.sin_lanzar})


def _con_estado(estados, buscado):
    return sorted(referencia for referencia, estado in estados.items() if estado == buscado)


def _frases(estados, textos):
    con_referencias = [(texto, _con_estado(estados, estado)) for estado, texto in textos.items()]
    return [f"{texto}: {', '.join(referencias)}" for texto, referencias in con_referencias if referencias]


def _resumir_ejecucion(estados, sin_ejecutar, sin_lanzar):
    malas = _frases(estados, MALAS)
    if malas:
        return auditar.Control(EJECUTADAS, auditar.FALLO, "; ".join(malas))
    a_medias = _frases(estados, A_MEDIAS) + [f"no protegen solas, nadie las lanza antes de publicar: {', '.join(sin_lanzar)}"] * bool(sin_lanzar)
    detalle = f"{len(estados)} ejecutadas y pasan; {sin_ejecutar} no son pruebas ejecutables (reglas, CI o sin orden configurada)"
    if a_medias or sin_ejecutar:
        return auditar.Control(EJECUTADAS, auditar.AVISO, "; ".join([detalle, *a_medias]))
    return auditar.Control(EJECUTADAS, auditar.OK, detalle)


def romper_y_probar(raiz, comprobacion):
    """El resultado y, si la prueba ha llegado a fallar, su motivo."""
    rompe = comprobacion["rompe"]
    archivo = raiz / rompe["archivo"]
    # En bytes: con write_text, Windows cambiaría los saltos de línea al restaurar.
    original = archivo.read_bytes()
    buscado = rompe["original"].encode()
    if buscado not in original:
        return "obsoleto", ""
    codigo, salida = _ejecutar_comprobacion(raiz, comprobacion)
    # Si ya falla sin romper nada (falta pytest, error de importación), su fallo no demuestra nada.
    if codigo:
        return "no_pasa_sin_romper", motivo_del_fallo(salida)
    if lo_probado(salida) == "nada":
        return "saltada", ""
    archivo.write_bytes(original.replace(buscado, rompe["roto"].encode(), 1))
    try:
        codigo, salida = _ejecutar_comprobacion(raiz, comprobacion)
    finally:
        archivo.write_bytes(original)
    return _juzgar_rotura(codigo, salida)


def _juzgar_rotura(codigo, salida):
    if not codigo:
        return "no_detecta", ""
    # Si no arranca, fallaría con cualquier rotura: no demuestra que vea esta.
    if NO_HA_ARRANCADO.search(salida):
        return "falla_por_otra_cosa", motivo_del_fallo(salida)
    return "detecta", motivo_del_fallo(salida)


def _ejecutar_comprobacion(raiz, comprobacion):
    ordenes = leer_ordenes(raiz)
    clave = _clave_de_la_orden(comprobacion["referencias"][0], ordenes)
    return ejecutar_pruebas(raiz, ordenes[clave], comprobacion["referencias"], leer_carpetas(raiz).get(clave, ""))


def controlar_rotura(raiz):
    con_rompe = [c for c in comprobaciones_citadas(raiz) if c["rompe"]]
    if not con_rompe:
        return auditar.Control(DETECTAN, auditar.AVISO, "ninguna entrada tiene campo Rompe; no se sabe si las pruebas detectarían el fallo")
    resultados = {c["titulo"]: probar_rotura(raiz, c) for c in con_rompe}
    for titulo, (resultado, _) in resultados.items():
        _anotar_resultado(raiz, titulo, {"nivel": "romper", "resultado": RESULTADO[resultado == "detecta"]})
    malos = {titulo: r for titulo, r in resultados.items() if r[0] != "detecta"}
    if malos:
        return auditar.Control(DETECTAN, auditar.FALLO, _explicar(malos))
    detalle = f"{len(resultados)} prueba(s) fallan al reintroducir el fallo. Mira que el motivo sea ese: {_explicar(resultados)}"
    return auditar.Control(DETECTAN, auditar.OK, detalle)


def _explicar(resultados):
    return "; ".join(": ".join(filter(None, [titulo, *resultado])) for titulo, resultado in resultados.items())


def probar_rotura(raiz, comprobacion):
    if comprobacion["rompe"].get("invalido"):
        return "formato_invalido", ""
    ordenes = leer_ordenes(raiz)
    if _clave_de_la_orden(comprobacion["referencias"][0], ordenes) not in ordenes:
        return "sin_orden_para_ejecutar", ""
    return romper_y_probar(raiz, comprobacion)


def main(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("ruta", nargs="?", default=".")
    lector.add_argument("--romper", action="store_true")
    opciones = lector.parse_args(argumentos)
    raiz = Path(opciones.ruta).resolve()
    controles = [controlar_ejecucion(raiz)] + ([controlar_rotura(raiz)] if opciones.romper else [])
    auditar.imprimir_informe(controles)
    return int(any(control.estado == auditar.FALLO for control in controles))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
