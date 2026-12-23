"""Panel local para ver qué agentes entran, trabajan, salen o son bloqueados. Solo biblioteca estándar.

Uso: python panel.py [ruta_del_repositorio] [--puerto 8765]
     python panel.py [ruta_del_repositorio] --resumen     una línea por sesión, sin abrir el servidor
Lee .guardrails/eventos.jsonl, que escriben los hooks del plugin, y lo enseña en http://127.0.0.1:<puerto>.
Solo escucha en el propio equipo y solo lee: no cambia nada del proyecto.
"""

import argparse
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aprendizaje  # noqa: E402
from eventos import EVENTOS, PRINCIPAL, leer_eventos  # noqa: E402, F401

PAGINA = Path(__file__).resolve().parent / "panel.html"
DIRECCION_LOCAL = "127.0.0.1"
PUERTO_POR_DEFECTO = 8765
MAX_EVENTOS_MOSTRADOS = 60
SEGUNDOS_DE_ACTIVIDAD = 20
SEGUNDOS_SIN_SALIDA = 30 * 60
MILISEGUNDOS = 1000
MAX_SESIONES_MOSTRADAS = 10
CAMPOS_DE_USO = ("entrada", "salida", "cache_escritura", "cache_lectura")


def clave_del_principal(sesion):
    return f"{PRINCIPAL}:{sesion}"


def _tramo_nuevo(clave, evento):
    return {
        "clave": clave,
        "sesion": evento.get("sesion", ""),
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
    "agent.start": _entra,
    "agent.end": _sale,
    "session.start": _entra,
    "session.end": _sale,
    "tool.invoked": _usa_herramienta,
    "tool.blocked": _es_bloqueado,
}


def _aplicar(tramos, evento):
    # Cada sesión tiene su agente principal: si no, al terminar una sacaría también al de la otra.
    clave = evento.get("agente_id") or clave_del_principal(evento.get("sesion", ""))
    tramo = tramos.setdefault(clave, _tramo_nuevo(clave, evento))
    ACCIONES.get(evento["tipo"], lambda *_: None)(tramo, evento)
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
    if tramo["agente"] == PRINCIPAL and reposo <= SEGUNDOS_DE_ACTIVIDAD:
        return "activo"
    if tramo["agente"] == PRINCIPAL:
        return "esperando"
    if reposo > SEGUNDOS_SIN_SALIDA:
        return "sin_salida"
    return "dentro"


def _contar(eventos, tipo):
    return sum(evento["tipo"] == tipo for evento in eventos)


def resumir(eventos, ahora):
    tramos = [{**tramo, "estado": clasificar_estado(tramo, ahora)} for tramo in construir_tramos(eventos)]
    dentro = [t for t in tramos if t["estado"] == "dentro"]
    return {
        "ahora": ahora,
        "tramos": tramos,
        # Los hooks en segundo plano pueden escribir algo tarde: el registro va por hora, no por orden de escritura.
        "ultimos": sorted(eventos, key=lambda evento: evento["ts"])[-MAX_EVENTOS_MOSTRADOS:],
        "totales": {
            "dentro": len(dentro),
            "entradas": _contar(eventos, "agent.start"),
            "salidas": _contar(eventos, "agent.end"),
            "bloqueos": _contar(eventos, "tool.blocked"),
            "herramientas": _contar(eventos, "tool.invoked"),
            "aprobaciones": _contar(eventos, "approval.granted"),
        },
        "sesiones": resumir_sesiones(eventos),
    }


def _sesion_nueva(evento):
    return {"sesion": evento["sesion"], "inicio": evento["ts"], "fin": None, "ultima": evento["ts"], "agentes": 0, "herramientas": 0,
            "bloqueos": 0, "aprobaciones": 0, "uso": {}, "coste_estimado_usd": None}  # fmt: skip


def _sumar(sesion, campo):
    sesion[campo] += 1


def _apuntar_uso(sesion, evento):
    sesion["uso"][evento["modelo"]] = {campo: evento[campo] for campo in ("mensajes", *CAMPOS_DE_USO)}


def _apuntar_coste(sesion, evento):
    sesion["coste_estimado_usd"] = evento["usd"]


def _abrir(sesion, evento):
    sesion["fin"] = None


def _cerrar(sesion, evento):
    sesion["fin"] = evento["ts"]


# Cada medida de uso es el total de la sesión hasta ese momento: manda la última de cada modelo.
ACCIONES_DE_SESION = {
    "session.start": _abrir,
    "session.end": _cerrar,
    "agent.start": lambda sesion, _: _sumar(sesion, "agentes"),
    "tool.invoked": lambda sesion, _: _sumar(sesion, "herramientas"),
    "tool.blocked": lambda sesion, _: _sumar(sesion, "bloqueos"),
    "approval.granted": lambda sesion, _: _sumar(sesion, "aprobaciones"),
    "session.usage": _apuntar_uso,
    "session.cost_estimate": _apuntar_coste,
}


def _totalizar(sesion):
    tokens = {campo: sum(uso[campo] for uso in sesion["uso"].values()) for campo in CAMPOS_DE_USO}
    return {**sesion, "tokens": tokens, "modelos": sorted(sesion["uso"])}


def resumir_sesiones(eventos):
    sesiones = {}
    for evento in eventos:
        sesion = sesiones.setdefault(evento["sesion"], _sesion_nueva(evento))
        ACCIONES_DE_SESION.get(evento["tipo"], lambda *_: None)(sesion, evento)
        sesion["ultima"] = max(sesion["ultima"], evento["ts"])
    recientes = sorted(sesiones.values(), key=lambda sesion: sesion["inicio"], reverse=True)[:MAX_SESIONES_MOSTRADAS]
    return [_totalizar(sesion) for sesion in recientes]


def calcular_estado(raiz):
    return resumir(leer_eventos(raiz), int(time.time() * MILISEGUNDOS))


def crear_manejador(raiz):
    class Manejador(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/estado":
                return self._responder(json.dumps(calcular_estado(raiz)).encode("utf-8"), "application/json")
            if self.path == "/api/aprendizaje":
                return self._responder(json.dumps(aprendizaje.calcular(raiz)).encode("utf-8"), "application/json")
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


def _coste(sesion):
    if sesion["coste_estimado_usd"] is None:
        return "sin estimación de coste todavía"
    return f"{sesion['coste_estimado_usd']:.2f} $ estimados por Claude Code"


def describir_sesion(sesion):
    tokens = sesion["tokens"]
    minutos = ((sesion["fin"] or sesion["ultima"]) - sesion["inicio"]) // (60 * MILISEGUNDOS)
    actividad = f"{sesion['agentes']} subagentes, {sesion['herramientas']} herramientas, {sesion['bloqueos']} bloqueos, {sesion['aprobaciones']} aprobaciones"
    uso = f"{tokens['entrada'] + tokens['cache_escritura']} tokens nuevos, {tokens['cache_lectura']} de caché y {tokens['salida']} de salida"
    return f"{sesion['sesion']}: {minutos} min · {actividad} · {uso} · {_coste(sesion)}"


def leer_argumentos(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("ruta", nargs="?", default=".")
    lector.add_argument("--puerto", type=int, default=PUERTO_POR_DEFECTO)
    lector.add_argument("--resumen", action="store_true")
    return lector.parse_args(argumentos)


def main(argumentos):
    opciones = leer_argumentos(argumentos)
    if opciones.resumen:
        print("\n".join(map(describir_sesion, resumir_sesiones(leer_eventos(Path(opciones.ruta).resolve())))) or "Sin sesiones apuntadas.")
        return 0
    servidor = crear_servidor(Path(opciones.ruta).resolve(), opciones.puerto)
    print(f"Panel en http://{DIRECCION_LOCAL}:{servidor.server_address[1]}  (Ctrl+C para cerrarlo)", flush=True)
    servidor.serve_forever()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
