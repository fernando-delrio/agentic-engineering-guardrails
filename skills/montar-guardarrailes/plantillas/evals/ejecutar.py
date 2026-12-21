"""Ejecuta los casos de evals contra un sistema y guarda un resultado que se puede versionar.

Uso: python evals/ejecutar.py --version v1 [--iteraciones 3] [--minimo 0.9]

El sistema a medir se define en evals/sistema.py con `responder(entrada: str) -> str`. Un caso es un
JSON en evals/casos/ con `id`, `critico`, `entrada`, `debe_contener` y `no_debe_contener`. Un caso
pasa si acierta en todas las iteraciones. La regla de aceptación está en REGLA_DE_ACEPTACION.md.
Código de salida 1 si algún caso crítico falla o si la tasa de acierto queda por debajo del mínimo.
"""

import argparse
import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
ITERACIONES_POR_DEFECTO = 3
MINIMO_POR_DEFECTO = 0.9


def cargar_sistema():
    especificacion = importlib.util.spec_from_file_location("sistema", CARPETA / "sistema.py")
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo.responder


def cargar_casos():
    return [json.loads(ruta.read_text(encoding="utf-8")) for ruta in sorted((CARPETA / "casos").glob("*.json"))]


def acierta(caso, respuesta):
    texto = respuesta.lower()
    falta = [frase for frase in caso.get("debe_contener", []) if frase.lower() not in texto]
    sobra = [frase for frase in caso.get("no_debe_contener", []) if frase.lower() in texto]
    return not falta and not sobra


def medir_caso(caso, responder, iteraciones):
    aciertos = sum(acierta(caso, responder(caso["entrada"])) for _ in range(iteraciones))
    return {"id": caso["id"], "critico": caso.get("critico", False), "aciertos": aciertos, "iteraciones": iteraciones}


def resumir(resultados, version, minimo):
    fallidos = [r for r in resultados if r["aciertos"] < r["iteraciones"]]
    criticos_en_rojo = [r["id"] for r in fallidos if r["critico"]]
    tasa = sum(r["aciertos"] for r in resultados) / max(1, sum(r["iteraciones"] for r in resultados))
    return {
        "fecha": date.today().isoformat(),
        "version": version,
        "tasa_de_acierto": round(tasa, 4),
        "criticos_en_rojo": criticos_en_rojo,
        "casos": resultados,
        "aceptado": not criticos_en_rojo and tasa >= minimo,
    }


def guardar(resumen):
    destino = CARPETA / "resultados"
    destino.mkdir(exist_ok=True)
    ruta = destino / f"{resumen['fecha']}_{resumen['version']}.json"
    ruta.write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    return ruta


def leer_argumentos(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("--version", required=True)
    lector.add_argument("--iteraciones", type=int, default=ITERACIONES_POR_DEFECTO)
    lector.add_argument("--minimo", type=float, default=MINIMO_POR_DEFECTO)
    return lector.parse_args(argumentos)


def main(argumentos):
    opciones = leer_argumentos(argumentos)
    responder = cargar_sistema()
    resultados = [medir_caso(caso, responder, opciones.iteraciones) for caso in cargar_casos()]
    resumen = resumir(resultados, opciones.version, opciones.minimo)
    ruta = guardar(resumen)
    print(f"Tasa de acierto {resumen['tasa_de_acierto']:.0%}; críticos en rojo: {resumen['criticos_en_rojo']}")
    print(f"Resultado guardado en {ruta}")
    return int(not resumen["aceptado"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
