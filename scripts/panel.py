"""Panel local para ver qué agentes entran, trabajan, salen o son bloqueados. Solo biblioteca estándar.

Uso: python panel.py [ruta_del_repositorio] [--puerto 8765]
Lee .guardrails/eventos.jsonl, que escriben los hooks del plugin, y lo enseña en http://127.0.0.1:<puerto>.
Solo escucha en el propio equipo y solo lee: no cambia nada del proyecto.
"""

import argparse
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

EVENTOS = Path(".guardrails") / "eventos.jsonl"
PAGINA = Path(__file__).resolve().parent / "panel.html"
DIRECCION_LOCAL = "127.0.0.1"
PUERTO_POR_DEFECTO = 8765
PRINCIPAL = "principal"
MAX_EVENTOS_LEIDOS = 5000
MAX_EVENTOS_MOSTRADOS = 60
SEGUNDOS_DE_ACTIVIDAD = 20
SEGUNDOS_SIN_SALIDA = 30 * 60
MILISEGUNDOS = 1000


def leer_eventos(raiz):
    ruta = raiz / EVENTOS
    if not ruta.exists():
        return []
    lineas = ruta.read_text(encoding="utf-8").splitlines()[-MAX_EVENTOS_LEIDOS:]
    return [evento for evento in (_leer_linea(linea) for linea in lineas) if evento]


def _leer_linea(linea):
    try:
        evento = json.loads(linea)
    except ValueError:
        return None
    if isinstance(evento, dict) and "ts" in evento and "evento" in evento:
        return evento
    return None


def _tramo_nuevo(clave, evento):
    return {
        "clave": clave,
        "agente": evento.get("agente") or PRINCIPAL,
        "inicio": evento["ts"],
        "fin": None,
        "ultima": evento["ts"],
        "herramientas": 0,
        "bloqueos": 0,
    }


def _entra(tramo, evento):
    tramo["inicio"] = evento["ts"]
    tramo["fin"] = None


def _sale(tramo, evento):
    tramo["fin"] = evento["ts"]


def _usa_herramienta(tramo, evento):
    tramo["herramientas"] += 1


def _es_bloqueado(tramo, evento):
    tramo["bloqueos"] += 1


ACCIONES = {
    "SubagentStart": _entra,
    "SubagentStop": _sale,
    "SessionEnd": _sale,
    "PreToolUse": _usa_herramienta,
    "Bloqueado": _es_bloqueado,
}


def _aplicar(tramos, evento):
    clave = evento.get("agente_id") or PRINCIPAL
    tramo = tramos.setdefault(clave, _tramo_nuevo(clave, evento))
    ACCIONES.get(evento["evento"], lambda *_: None)(tramo, evento)
    tramo["ultima"] = max(tramo["ultima"], evento["ts"])


def construir_tramos(eventos):
    tramos = {}
    for evento in eventos:
        _aplicar(tramos, evento)
    return list(tramos.values())


def clasificar_estado(tramo, ahora):
    reposo = (ahora - tramo["ultima"]) / MILISEGUNDOS
    if tramo["fin"] is not None:
        return "salio"
    if tramo["clave"] == PRINCIPAL and reposo <= SEGUNDOS_DE_ACTIVIDAD:
        return "activo"
    if tramo["clave"] == PRINCIPAL:
        return "esperando"
    if reposo > SEGUNDOS_SIN_SALIDA:
        return "sin_salida"
    return "dentro"


def _contar(eventos, nombre):
    return sum(evento["evento"] == nombre for evento in eventos)


def resumir(eventos, ahora):
    tramos = [{**tramo, "estado": clasificar_estado(tramo, ahora)} for tramo in construir_tramos(eventos)]
    dentro = [t for t in tramos if t["estado"] == "dentro"]
    return {
        "ahora": ahora,
        "tramos": tramos,
        "ultimos": eventos[-MAX_EVENTOS_MOSTRADOS:],
        "totales": {
            "dentro": len(dentro),
            "entradas": _contar(eventos, "SubagentStart"),
            "salidas": _contar(eventos, "SubagentStop"),
            "bloqueos": _contar(eventos, "Bloqueado"),
            "herramientas": _contar(eventos, "PreToolUse"),
        },
    }


def calcular_estado(raiz):
    return resumir(leer_eventos(raiz), int(time.time() * MILISEGUNDOS))


def crear_manejador(raiz):
    class Manejador(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/estado":
                return self._responder(json.dumps(calcular_estado(raiz)).encode("utf-8"), "application/json")
            if self.path == "/":
                return self._responder(PAGINA.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/favicon.ico":
                return self._responder_sin_contenido()
            self.send_error(404)

        def _responder_sin_contenido(self):
            self.send_response(204)
            self.end_headers()

        def _responder(self, cuerpo, tipo):
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, formato, *argumentos):
            return

    return Manejador


def crear_servidor(raiz, puerto):
    return ThreadingHTTPServer((DIRECCION_LOCAL, puerto), crear_manejador(raiz))


def leer_argumentos(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("ruta", nargs="?", default=".")
    lector.add_argument("--puerto", type=int, default=PUERTO_POR_DEFECTO)
    return lector.parse_args(argumentos)


def main(argumentos):
    opciones = leer_argumentos(argumentos)
    servidor = crear_servidor(Path(opciones.ruta).resolve(), opciones.puerto)
    print(f"Panel en http://{DIRECCION_LOCAL}:{servidor.server_address[1]}  (Ctrl+C para cerrarlo)", flush=True)
    servidor.serve_forever()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
