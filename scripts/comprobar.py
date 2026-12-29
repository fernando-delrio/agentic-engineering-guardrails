"""Ejecuta las comprobaciones que citan los fallos aprendidos y, si se pide, reintroduce el fallo.

Uso: python comprobar.py [ruta_del_repositorio] [--romper]

Nivel 1 (siempre): cada prueba citada en `Comprobación:` se ejecuta y tiene que pasar.
Nivel 2 (`--romper`): las entradas con un campo `Rompe:` se prueban rompiendo el arreglo a propósito:
la prueba tiene que fallar. El archivo se restaura siempre, también si algo se interrumpe.

Formato del campo, en una línea y con tres textos entre comillas inversas:
    **Rompe:** en `ruta/archivo.py` cambiar `texto que hay` por `texto que reintroduce el fallo`

Las órdenes para ejecutar las pruebas se leen de `.guardrails/config.json` (clave `ejecutar`, por
extensión: `py`, `ts`; una terminación más larga como `spec.ts` manda sobre `ts`). La clave opcional `carpeta` da la carpeta desde la que se ejecuta cada extensión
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
PRUEBA_DE_TYPESCRIPT = re.compile(r"\.(test|spec)\.tsx?$")
CAMPO_ROMPE = re.compile(r"\*\*Rompe:\*\*\s*(.+)")
LINEA_DE_FALLO = re.compile(r"^FAILED\s+(\S+)", re.MULTILINE)
TEXTOS_DE_ROMPE = 3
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
    return None


def _clave_de_la_orden(referencia, ordenes):
    archivo = referencia.split(auditar.SEPARADOR_DE_PRUEBA)[0]
    propias = [clave for clave in ordenes if archivo.endswith(f".{clave}")]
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
        comando, cwd=raiz / carpeta, env=entorno, capture_output=True, text=True, timeout=SEGUNDOS_POR_EJECUCION
    )
    return proceso.returncode, proceso.stdout + proceso.stderr


def fallidas(salida, referencias):
    falladas = LINEA_DE_FALLO.findall(salida)
    return [r for r in referencias if any(f == r or f.startswith(r) for f in falladas)]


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


def controlar_ejecucion(raiz):
    citadas = [r for c in comprobaciones_citadas(raiz) for r in c["referencias"]]
    if not citadas:
        return auditar.Control("Comprobaciones ejecutadas", auditar.NO_APLICA, "sin comprobaciones citadas")
    ordenes, carpetas = leer_ordenes(raiz), leer_carpetas(raiz)
    grupos = _agrupar_por_orden(citadas, ordenes)
    falladas, ejecutadas, sin_ejecutar = [], 0, 0
    for extension, referencias in grupos.items():
        if extension not in ordenes:
            sin_ejecutar += len(referencias)
            continue
        codigo, salida = ejecutar_pruebas(raiz, ordenes[extension], referencias, carpetas.get(extension, ""))
        ejecutadas += len(referencias)
        falladas += fallidas(salida, referencias) or (referencias if codigo else [])
    _anotar_ejecuciones(raiz, ordenes, falladas)
    return _resumir_ejecucion(ejecutadas, sin_ejecutar, falladas)


def _resumir_ejecucion(ejecutadas, sin_ejecutar, falladas):
    if falladas:
        return auditar.Control("Comprobaciones ejecutadas", auditar.FALLO, f"no pasan: {', '.join(sorted(set(falladas)))}")
    detalle = f"{ejecutadas} ejecutadas y pasan; {sin_ejecutar} no son pruebas ejecutables (reglas, CI o sin orden configurada)"
    return auditar.Control("Comprobaciones ejecutadas", auditar.AVISO if sin_ejecutar else auditar.OK, detalle)


def romper_y_probar(raiz, comprobacion, ordenes):
    rompe = comprobacion["rompe"]
    archivo = raiz / rompe["archivo"]
    # En bytes: con write_text, Windows cambiaría los saltos de línea al restaurar.
    original = archivo.read_bytes()
    buscado = rompe["original"].encode()
    if buscado not in original:
        return "obsoleto"
    # Si ya falla sin romper nada (falta pytest, error de importación), su fallo no demuestra nada.
    if _codigo_de_la_prueba(raiz, comprobacion, ordenes):
        return "no_pasa_sin_romper"
    archivo.write_bytes(original.replace(buscado, rompe["roto"].encode(), 1))
    try:
        codigo = _codigo_de_la_prueba(raiz, comprobacion, ordenes)
    finally:
        archivo.write_bytes(original)
    return "detecta" if codigo else "no_detecta"


def _codigo_de_la_prueba(raiz, comprobacion, ordenes):
    clave = _clave_de_la_orden(comprobacion["referencias"][0], ordenes)
    carpeta = leer_carpetas(raiz).get(clave, "")
    codigo, _ = ejecutar_pruebas(raiz, ordenes[clave], comprobacion["referencias"], carpeta)
    return codigo


def controlar_rotura(raiz):
    con_rompe = [c for c in comprobaciones_citadas(raiz) if c["rompe"]]
    if not con_rompe:
        return auditar.Control("Comprobaciones que detectan el fallo", auditar.AVISO, "ninguna entrada tiene campo Rompe; no se sabe si las pruebas detectarían el fallo")
    ordenes = leer_ordenes(raiz)
    resultados = {c["titulo"]: _probar_rotura(raiz, c, ordenes) for c in con_rompe}
    for titulo, resultado in resultados.items():
        _anotar_resultado(raiz, titulo, {"nivel": "romper", "resultado": RESULTADO[resultado == "detecta"]})
    malos = {titulo: r for titulo, r in resultados.items() if r != "detecta"}
    if malos:
        return auditar.Control("Comprobaciones que detectan el fallo", auditar.FALLO, "; ".join(f"{t}: {r}" for t, r in malos.items()))
    return auditar.Control("Comprobaciones que detectan el fallo", auditar.OK, f"{len(resultados)} prueba(s) fallan al reintroducir el fallo")


def _probar_rotura(raiz, comprobacion, ordenes):
    if comprobacion["rompe"].get("invalido"):
        return "formato_invalido"
    if _clave_de_la_orden(comprobacion["referencias"][0], ordenes) not in ordenes:
        return "sin_orden_para_ejecutar"
    return romper_y_probar(raiz, comprobacion, ordenes)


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
