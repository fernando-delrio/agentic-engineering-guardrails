"""Revisión de trazas: lee las transcripciones de Claude Code del proyecto y agrupa los fallos que se repiten.

Uso: python trazas.py [ruta] [--carpeta CARPETA] [--json] [--mensajes N]

Hace la parte mecánica del método de Husain (leer trazas reales y agrupar los fallos): clasifica, cuenta y dice qué
líneas leer, de sesiones distintas. No enseña ni guarda nada del contenido: solo una clase de una lista cerrada, la
herramienta y dónde mirar (sesión y línea). Una persona lee esas líneas y decide si es un incidente, un fallo o nada.
Solo biblioteca estándar.
"""

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime
from itertools import groupby
from pathlib import Path
from typing import NamedTuple

# Claude Code guarda cada proyecto en una carpeta con su ruta y cada carácter que no es letra ni cifra cambiado por «-».
NO_ALFANUMERICO = re.compile(r"[^A-Za-z0-9]")
CARPETA_DE_PROYECTOS = "projects"
CARPETA_DE_SUBAGENTES = "subagents"
# Antes de leer el JSON se mira si la línea puede interesar: las transcripciones pesan decenas de megas.
MARCAS_DE_INTERES = ('"tool_use"', '"is_error":true', '"type":"user"')
# Claude Code guarda también copias del historial (líneas `api-request-blob`): contarlas repetiría cada error.
TIPOS_DE_LA_CONVERSACION = ("user", "assistant")
HORA_ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?")
DESCONOCIDA = "desconocida"
PREFIJO_MCP = "mcp__"
OTRO = "otro"
CARACTERES_DE_LA_SESION = 8
CARACTERES_DEL_ID = 8
MILISEGUNDOS = 1000
MENSAJE = "mensaje"
# Lo que Claude Code mete como si lo hubiera escrito la persona.
NO_LO_ESCRIBIO_LA_PERSONA = ("<", "Caveat:", "This session is being continued", "[Request interrupted")
MIN_SESIONES = 2
MIN_VECES = 3
MAX_LINEAS_QUE_LEER = 3
HECHO, NO_HECHO = 0, 1
ARNES, METODO, ENTORNO, PRODUCTO, PERSONA = "arnes", "metodo", "entorno", "producto", "persona"

# El orden importa: gana la primera que encaja. Un hook que bloquea también dice «denied», y tiene que contar como hook.
CLASES_DE_ERROR = (
    ("bloqueo_de_hook", re.compile(r"hook error|hook.{0,40}(deny|denied|bloque)", re.I)),
    ("permiso_denegado", re.compile(r"Permission for this (action|command) was denied|denied by the Claude Code", re.I)),
    ("editar_sin_leer", re.compile(r"has not been read yet", re.I)),
    ("archivo_cambiado", re.compile(r"modified since read", re.I)),
    ("texto_no_encontrado", re.compile(r"String to replace not found", re.I)),
    ("parametros_invalidos", re.compile(r"InputValidationError|Input validation error|Invalid arguments", re.I)),
    ("tiempo_agotado", re.compile(r"timed out", re.I)),
    ("herramienta_ausente", re.compile(r"is not installed|command not found|is not recognized as", re.I)),
    ("ruta_inexistente", re.compile(r"File does not exist|No such file|cannot access|cannot find the path", re.I)),
    ("excepcion", re.compile(r"Traceback \(most recent call last\)")),
    ("orden_fallida", re.compile(r"^Exit code \d+")),
)
# La corrección de la persona es la señal más fuerte. Solo se mira el principio del mensaje para no confundir
# una corrección con una frase que contiene «no».
FRASES_DE_CORRECCION = (
    r"no[,.!]", r"eso no", r"as[ií] no", r"para[,.!]", r"para ya", r"te (he dicho|dije)", r"otra vez",
    r"est[aá] mal", r"mal hecho", r"that'?s (wrong|not)", r"stop\b",
)
CLASES_DE_MENSAJE = (
    ("interrupcion", re.compile(r"^\[Request interrupted by user")),
    ("correccion", re.compile(r"^\s*(" + "|".join(FRASES_DE_CORRECCION) + ")", re.I)),
)
DESTINO_POR_CLASE = {
    "bloqueo_de_hook": ARNES,
    "permiso_denegado": ARNES,
    "editar_sin_leer": METODO,
    "archivo_cambiado": METODO,
    "texto_no_encontrado": METODO,
    "parametros_invalidos": METODO,
    "tiempo_agotado": ENTORNO,
    "herramienta_ausente": ENTORNO,
    "ruta_inexistente": ENTORNO,
    "excepcion": PRODUCTO,
    "orden_fallida": PRODUCTO,
    "interrupcion": PERSONA,
    "correccion": PERSONA,
    OTRO: PRODUCTO,
}
QUE_HACER = {
    ARNES: "Choca con el arnés: si la instrucción lo lleva a intentarlo, aclárala; "
    "si el arnés debía pararlo antes, /guardrails:incidente.",
    METODO: "Error de método del agente: una línea en AGENTS.md o en la skill, o mejor una comprobación que lo impida.",
    ENTORNO: "Le falta saber algo del entorno: escribe en AGENTS.md la ruta, la orden o la herramienta buena.",
    PRODUCTO: "Puede ser un fallo del producto o un rojo buscado a propósito: "
    "léelo y, si es un fallo real, /guardrails:fallo.",
    PERSONA: "La persona tuvo que corregir o parar al agente: "
    "lee qué pidió y cuál fue el primer error del agente antes de eso.",
}
# Los del producto los resuelve /guardrails:fallo; al ciclo de mejora del arnés solo pasan los que dependen del arnés.
DESTINOS_DEL_ARNES = (ARNES, METODO, ENTORNO, PERSONA)


class Senal(NamedTuple):
    clase: str
    herramienta: str
    sesion: str
    referencia: str
    ts: int


class Patron(NamedTuple):
    id: str
    clave: str
    clase: str
    destino: str
    veces: int
    sesiones: int
    lineas_que_leer: list


class Lugar(NamedTuple):
    archivo: Path
    sesion: str
    numero: int
    herramientas: dict


class Respuesta(NamedTuple):
    codigo: int
    mensaje: str


def carpeta_de_transcripciones(raiz):
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / CARPETA_DE_PROYECTOS
    if not base.is_dir():
        return None
    # Claude Code nombra la carpeta con la ruta tal como la vio, y en Windows puede ser la corta (RUNNER~1) o la larga.
    nombres = {NO_ALFANUMERICO.sub("-", str(forma)).lower() for forma in (raiz, raiz.resolve())}
    return next((carpeta for carpeta in base.iterdir() if carpeta.name.lower() in nombres), None)


def transcripciones(carpeta):
    if not carpeta:
        return []
    return sorted([*carpeta.glob("*.jsonl"), *carpeta.glob(f"*/{CARPETA_DE_SUBAGENTES}/*.jsonl")])


def _es_de_subagente(archivo):
    return archivo.parent.name == CARPETA_DE_SUBAGENTES


def _leer_json(linea):
    try:  # norma: permitir try -- una línea rota de la transcripción no puede parar la revisión; igual que eventos.py
        return json.loads(linea)
    except ValueError:
        return None


def _leer_si_interesa(linea):
    if not any(marca in linea for marca in MARCAS_DE_INTERES):
        return None
    apunte = _leer_json(linea)
    if not isinstance(apunte, dict) or apunte.get("type") not in TIPOS_DE_LA_CONVERSACION:
        return None
    return apunte


def _bloques(apunte):
    mensaje = apunte.get("message")
    if not isinstance(mensaje, dict):
        return []
    contenido = mensaje.get("content")
    if isinstance(contenido, str):
        return [{"type": "text", "text": contenido}]
    if not isinstance(contenido, list):
        return []
    return [bloque for bloque in contenido if isinstance(bloque, dict)]


def _texto(contenido):
    if isinstance(contenido, str):
        return contenido
    return json.dumps(contenido, ensure_ascii=False)


def _nombre_corto(nombre):
    if not nombre.startswith(PREFIJO_MCP):
        return nombre
    return PREFIJO_MCP + nombre.removeprefix(PREFIJO_MCP).split("__")[0]


def _primera_clase(tabla, texto, por_defecto):
    return next((clase for clase, patron in tabla if patron.search(texto.strip())), por_defecto)


def _milisegundos(apunte):
    marca = apunte.get("timestamp")
    if not isinstance(marca, str) or not HORA_ISO.fullmatch(marca):
        return 0
    return int(datetime.fromisoformat(marca.replace("Z", "+00:00")).timestamp() * MILISEGUNDOS)


def _sesion(archivo):
    if _es_de_subagente(archivo):
        return archivo.parent.parent.name
    return archivo.stem


def _referencia(lugar):
    corta = lugar.sesion[:CARACTERES_DE_LA_SESION]
    if _es_de_subagente(lugar.archivo):
        return f"{corta}/{lugar.archivo.stem}:{lugar.numero}"
    return f"{corta}:{lugar.numero}"


def _clase_del_bloque(bloque, apunte):
    if bloque.get("type") == "tool_result" and bloque.get("is_error"):
        return _primera_clase(CLASES_DE_ERROR, _texto(bloque.get("content", "")), OTRO)
    es_mensaje_de_la_persona = apunte.get("type") == "user" and bloque.get("type") == "text" and not apunte.get("isMeta")
    if es_mensaje_de_la_persona:
        return _primera_clase(CLASES_DE_MENSAJE, bloque.get("text", ""), "")
    return ""


def _herramienta_del_bloque(bloque, herramientas):
    if bloque.get("type") != "tool_result":
        return PERSONA
    return _nombre_corto(herramientas.get(bloque.get("tool_use_id"), DESCONOCIDA))


def _senal(bloque, apunte, lugar):
    clase = _clase_del_bloque(bloque, apunte)
    if not clase:
        return None
    herramienta = _herramienta_del_bloque(bloque, lugar.herramientas)
    return Senal(clase, herramienta, lugar.sesion, _referencia(lugar), _milisegundos(apunte))


def _senales_del_archivo(archivo):
    lineas = archivo.read_text(encoding="utf-8", errors="replace").splitlines()
    apuntes = [(numero, apunte) for numero, apunte in enumerate(map(_leer_si_interesa, lineas), start=1) if apunte]
    usos = [bloque for _, apunte in apuntes for bloque in _bloques(apunte) if bloque.get("type") == "tool_use"]
    herramientas = {uso.get("id"): uso.get("name", DESCONOCIDA) for uso in usos}
    sesion = _sesion(archivo)
    senales = [
        _senal(bloque, apunte, Lugar(archivo, sesion, numero, herramientas))
        for numero, apunte in apuntes
        for bloque in _bloques(apunte)
    ]
    return [senal for senal in senales if senal]


def leer_senales(raiz, carpeta=None):
    archivos = transcripciones(carpeta or carpeta_de_transcripciones(raiz))
    return [senal for archivo in archivos for senal in _senales_del_archivo(archivo)]


def sesiones_desde(raiz, desde, carpeta=None):
    archivos = transcripciones(carpeta or carpeta_de_transcripciones(raiz))
    return {_sesion(archivo) for archivo in archivos if archivo.stat().st_mtime * MILISEGUNDOS > desde}


def _es_un_mensaje_suyo(apunte):
    if apunte.get("type") != "user" or apunte.get("isMeta"):
        return False
    texto = " ".join(b.get("text", "") for b in _bloques(apunte) if b.get("type") == "text").strip()
    return bool(texto) and not texto.startswith(NO_LO_ESCRIBIO_LA_PERSONA)


def _usa_una_herramienta(apunte):
    return any(bloque.get("type") == "tool_use" for bloque in _bloques(apunte))


# Solo lo que escribió después de que el agente hiciera algo: antes no había nada que corregir.
def _mensajes_del_archivo(archivo):
    lineas = archivo.read_text(encoding="utf-8", errors="replace").splitlines()
    apuntes = [(numero, apunte) for numero, apunte in enumerate(map(_leer_si_interesa, lineas), start=1) if apunte]
    primer_trabajo = next((numero for numero, apunte in apuntes if _usa_una_herramienta(apunte)), len(lineas))
    return [
        Senal(MENSAJE, PERSONA, archivo.stem, _referencia(Lugar(archivo, archivo.stem, numero, {})), _milisegundos(apunte))
        for numero, apunte in apuntes
        if numero > primer_trabajo and _es_un_mensaje_suyo(apunte)
    ]


def leer_mensajes(raiz, carpeta=None):
    archivos = transcripciones(carpeta or carpeta_de_transcripciones(raiz))
    principales = [archivo for archivo in archivos if not _es_de_subagente(archivo)]
    return [mensaje for archivo in principales for mensaje in _mensajes_del_archivo(archivo)]


def _cupos(grupos, cuantos):
    turnos = [indice for vuelta in range(cuantos) for indice, grupo in enumerate(grupos) if vuelta < len(grupo)]
    return Counter(turnos[:cuantos])


def _repartidos(grupo, cuantos):
    return [grupo[indice * len(grupo) // cuantos] for indice in range(cuantos)]


def muestra_de_mensajes(raiz, cuantos, carpeta=None):
    grupos = [list(grupo) for _, grupo in groupby(leer_mensajes(raiz, carpeta), key=lambda una: una.sesion)]
    cupos = _cupos(grupos, cuantos)
    return [mensaje for indice, grupo in enumerate(grupos) for mensaje in _repartidos(grupo, cupos[indice])]


def clave_de(senal):
    return f"{senal.herramienta}: {senal.clase}"


# Una línea de cada sesión distinta antes que tres de la misma: es la muestra variada que piden Husain y Shankar.
def _lineas_que_leer(senales):
    primera_por_sesion = {senal.sesion: senal.referencia for senal in reversed(senales)}
    sesiones_en_orden = dict.fromkeys(senal.sesion for senal in senales)
    return [primera_por_sesion[sesion] for sesion in sesiones_en_orden][:MAX_LINEAS_QUE_LEER]


def _patron(clave, senales):
    sesiones = len({senal.sesion for senal in senales})
    identificador = hashlib.sha256(clave.encode()).hexdigest()[:CARACTERES_DEL_ID]
    clase = senales[0].clase
    return Patron(identificador, clave, clase, DESTINO_POR_CLASE[clase], len(senales), sesiones, _lineas_que_leer(senales))


def _se_repite(patron):
    return patron.sesiones >= MIN_SESIONES or patron.veces >= MIN_VECES


def agrupar(senales):
    ordenadas = sorted(senales, key=lambda senal: (clave_de(senal), senal.ts))
    patrones = [_patron(clave, list(grupo)) for clave, grupo in groupby(ordenadas, key=clave_de)]
    return sorted(filter(_se_repite, patrones), key=lambda patron: (-patron.sesiones, -patron.veces, patron.clave))


def describir(patron):
    return f"{patron.veces} veces en {patron.sesiones} sesiones; leer {', '.join(patron.lineas_que_leer)}"


def _informe(patrones, senales, carpeta):
    sesiones = len({senal.sesion for senal in senales})
    cabecera = f"Trazas en {carpeta}: {len(senales)} señales en {sesiones} sesiones, {len(patrones)} patrones que se repiten."
    bloques = [f"\n[{p.id}] {p.clave} — {describir(p)}\n    Qué hacer: {QUE_HACER[p.destino]}" for p in patrones]
    aviso = "\nLee cada línea citada y anota el primer error del agente, no la causa. Decide una persona."
    return "\n".join([cabecera, *bloques, aviso])


def _en_json(patrones, senales, carpeta):
    return json.dumps([patron._asdict() for patron in patrones], ensure_ascii=False, indent=2)


FORMATO_POR_OPCION = {False: _informe, True: _en_json}


def revisar(raiz, carpeta, formatear):
    encontrada = carpeta or carpeta_de_transcripciones(raiz)
    if not encontrada:
        return Respuesta(NO_HECHO, f"No hay transcripciones de Claude Code para {raiz}.")
    senales = leer_senales(raiz, encontrada)
    return Respuesta(HECHO, formatear(agrupar(senales), senales, encontrada))


def _ensenar_muestra(raiz, carpeta, cuantos):
    muestra = muestra_de_mensajes(raiz, cuantos, carpeta)
    if not muestra:
        return Respuesta(NO_HECHO, f"No hay mensajes tuyos que leer en las transcripciones de {raiz}.")
    total = len(leer_mensajes(raiz, carpeta))
    cabecera = f"{len(muestra)} de {total} mensajes tuyos, repartidos entre sesiones. Lee cada uno y di si estabas corrigiendo."
    return Respuesta(HECHO, "\n".join([cabecera, *(f"- {mensaje.referencia}" for mensaje in muestra)]))


def _al_menos_uno(texto):
    numero = int(texto)
    if numero < 1:
        raise argparse.ArgumentTypeError("tiene que ser 1 o más")
    return numero


def leer_argumentos(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("ruta", nargs="?", default=".")
    lector.add_argument("--carpeta", type=Path, help="carpeta de transcripciones, si no es la de Claude Code")
    lector.add_argument("--json", action="store_true", dest="como_json")
    lector.add_argument("--mensajes", type=_al_menos_uno, metavar="N", help="muestra de N mensajes de la persona para leer")
    return lector.parse_args(argumentos)


def main(argumentos):
    opciones = leer_argumentos(argumentos)
    formatear = FORMATO_POR_OPCION[opciones.como_json]
    raiz = Path(opciones.ruta).absolute()
    if opciones.mensajes:
        return _contestar(_ensenar_muestra(raiz, opciones.carpeta, opciones.mensajes))
    return _contestar(revisar(raiz, opciones.carpeta, formatear))


def _contestar(respuesta):
    print(respuesta.mensaje)
    return respuesta.codigo


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
