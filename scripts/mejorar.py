"""Ciclo de mejora del arnés: detecta, propone, espera la aprobación de una persona y mide si el cambio vale.

Uso: python mejorar.py [ruta] [--json]                                   lista de mejoras, de más a menos urgente
     python mejorar.py [ruta] --empezar ID --persona NOMBRE              guarda la medida de partida
     python mejorar.py [ruta] --cerrar                                   mide y dice si el cambio se conserva
     python mejorar.py [ruta] --descartar ID --persona NOMBRE --motivo TEXTO

Nunca edita las reglas ni el código: propone y mide. Lo decidido queda en `.guardrails/mejoras.jsonl`, y por eso
no vuelve a proponer lo descartado y recuerda lo que ya se intentó sin éxito. Solo biblioteca estándar.
"""

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anotaciones  # noqa: E402
import auditar  # noqa: E402
import comprobar  # noqa: E402
import escalera  # noqa: E402
import eventos as registro_de_eventos  # noqa: E402
import incidentes  # noqa: E402
import trazas  # noqa: E402

REGISTRO = Path(".guardrails") / "mejoras.jsonl"
CONTROL, INCIDENTE, PENDIENTE = "control", "incidente", "pendiente"
BLOQUEO, TRAZA, DEMOSTRAR, REGLA = "bloqueo", "traza", "demostrar", "regla"
ORIGENES_POR_URGENCIA = (CONTROL, INCIDENTE, PENDIENTE, BLOQUEO, TRAZA, DEMOSTRAR, REGLA)
PROPUESTAS = {
    CONTROL: "Corrige lo que señala el auditor.",
    INCIDENTE: "Arregla el arnés hasta verlo en verde y pide a una persona que lo acepte.",
    PENDIENTE: "Escribe la prueba que falta, mírala fallar sin el arreglo y cítala en `Comprobación:`.",
    BLOQUEO: "El agente choca una y otra vez con el hook: aclara la instrucción que lo lleva a intentarlo.",
    TRAZA: "Un error se repite en las transcripciones: lee las líneas citadas, anota el primer error del agente "
    "y corrige la instrucción, la skill o el hook que lo provoca.",
    DEMOSTRAR: "Añade `Rompe:` para demostrar que la prueba detecta el fallo si vuelve.",
    REGLA: "Convierte la regla en una prueba, un linter o un hook, y cítalo en `AGENTS.md`.",
}
# Sin esto bastaría con borrar la regla o escribir «no automatizable» para dar la mejora por hecha.
METRICA_QUE_TIENE_QUE_SUBIR = {PENDIENTE: "con_comprobacion", DEMOSTRAR: "demostradas", REGLA: "mecanicas"}
METRICAS_QUE_NO_PUEDEN_BAJAR = ("incidentes", "fallos", "con_comprobacion", "demostradas", "mecanicas")
GRAVEDAD = {auditar.NO_APLICA: 0, auditar.OK: 0, auditar.AVISO: 1, auditar.FALLO: 2}
# Registrar un fallo nuevo pone este control en aviso, y eso no es empeorar: lo vigilan las métricas.
CONTROL_DEL_REGISTRO = "Fallos con comprobación"
EMPEZADA, CONSERVADA, NO_CONSERVADA, DESCARTADA = "empezada", "conservada", "no_conservada", "descartada"
MIN_BLOQUEOS_REPETIDOS = 3
MIN_SESIONES_PARA_MEDIR = 3
MAX_MEJORAS_MOSTRADAS = 10
CARACTERES_DEL_ID = 8
MILISEGUNDOS = 1000
HECHO, NO_HECHO = 0, 1


class Mejora(NamedTuple):
    id: str
    origen: str
    clave: str
    detalle: str


class Respuesta(NamedTuple):
    codigo: int
    mensaje: str


def crear_mejora(origen, clave, detalle=""):
    huella = hashlib.sha256(f"{origen}|{clave}".encode()).hexdigest()
    return Mejora(huella[:CARACTERES_DEL_ID], origen, clave, detalle)


def leer_registro(raiz):
    ruta = raiz / REGISTRO
    if not ruta.exists():
        return []
    return [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines() if linea.strip()]


def anotar(raiz, mejora, datos):
    ruta = raiz / REGISTRO
    ruta.parent.mkdir(exist_ok=True)
    linea = {"ts": int(time.time() * MILISEGUNDOS), **mejora._asdict(), **datos}
    with ruta.open("a", encoding="utf-8", newline="\n") as archivo:
        archivo.write(json.dumps(linea, ensure_ascii=False) + "\n")


def ultimas_decisiones(registro):
    return {apunte["id"]: apunte for apunte in registro}


def buscar_abierta(registro):
    abiertas = [apunte for apunte in ultimas_decisiones(registro).values() if apunte["accion"] == EMPEZADA]
    return next(iter(abiertas), None)


def _entradas(raiz):
    return auditar._entradas_de_errores(auditar._leer(raiz / "ERRORES_APRENDIDOS.md"))


def _titulo(entrada):
    return entrada.splitlines()[0].lstrip("# ").strip()


def _es_control_mejorable(control):
    if control.nombre == CONTROL_DEL_REGISTRO:
        return control.estado == auditar.FALLO
    return GRAVEDAD[control.estado] > 0


def _de_controles(raiz):
    return [crear_mejora(CONTROL, c.nombre, c.detalle) for c in auditar.auditar(raiz) if _es_control_mejorable(c)]


def _describir_incidente(incidente, fallo):
    if fallo:
        return f"{incidente['estado']}, en rojo: {fallo}"
    return "en verde, falta que una persona lo acepte"


def _de_incidentes(raiz):
    resultados = [(i, incidentes.que_falla(raiz, i)) for i in incidentes.leer_incidentes(raiz)]
    abiertos = [(i, fallo) for i, fallo in resultados if fallo or i["estado"] == incidentes.PROPUESTO]
    return [crear_mejora(INCIDENTE, i["id"], _describir_incidente(i, fallo)) for i, fallo in abiertos]


def _de_pendientes(raiz):
    pendientes = [entrada for entrada in _entradas(raiz) if auditar._clasificar(entrada, raiz) == "pendiente"]
    return [crear_mejora(PENDIENTE, _titulo(entrada)) for entrada in pendientes]


def _de_comprobaciones_sin_demostrar(raiz):
    sin_rompe = [c for c in comprobar.comprobaciones_citadas(raiz) if not c["rompe"]]
    ordenes = comprobar.leer_ordenes(raiz)
    ejecutables = [c for c in sin_rompe if comprobar._extension(c["referencias"][0]) in ordenes]
    return [crear_mejora(DEMOSTRAR, c["titulo"], ", ".join(c["referencias"])) for c in ejecutables]


def _de_reglas(raiz):
    return [crear_mejora(REGLA, r.texto) for r in escalera.leer_reglas(raiz) if r.accion == escalera.SUBIR]


def _bloqueos(eventos):
    return Counter(f"{e['agente']}: {e['regla']}" for e in eventos if e["tipo"] == "tool.blocked")


def _de_bloqueos(raiz, registro):
    eventos, decisiones = registro_de_eventos.leer_eventos(raiz), ultimas_decisiones(registro)
    mejoras = []
    for clave in _bloqueos(eventos):
        mejora = crear_mejora(BLOQUEO, clave)
        desde = decisiones.get(mejora.id, {}).get("ts", 0)
        veces = _bloqueos(e for e in eventos if e["ts"] > desde)[clave]
        if veces >= MIN_BLOQUEOS_REPETIDOS:
            mejoras.append(mejora._replace(detalle=f"{veces} veces"))
    return mejoras


# Husain y Shankar: se lee y se anota antes de cambiar nada. La mejora lo recuerda si nadie lo ha hecho.
def _lectura_del_patron(raiz, clave):
    modo = anotaciones.modo_principal(raiz, clave)
    if not modo:
        return "nadie ha leído sus líneas: anota una antes de cambiar nada"
    return f"modo anotado: {modo}"


def _mejora_de_traza(raiz, clave, senales, decisiones):
    mejora = crear_mejora(TRAZA, clave)
    desde = decisiones.get(mejora.id, {}).get("ts", 0)
    recientes = trazas.agrupar([senal for senal in senales if senal.ts > desde])
    patron = next((candidato for candidato in recientes if candidato.clave == clave), None)
    if not patron:
        return None
    return mejora._replace(detalle=f"{trazas.describir(patron)}; {_lectura_del_patron(raiz, clave)}")


def _de_trazas(raiz, registro):
    senales, decisiones = trazas.leer_senales(raiz), ultimas_decisiones(registro)
    claves_del_arnes = [p.clave for p in trazas.agrupar(senales) if p.destino in trazas.DESTINOS_DEL_ARNES]
    mejoras = [_mejora_de_traza(raiz, clave, senales, decisiones) for clave in claves_del_arnes]
    return [mejora for mejora in mejoras if mejora]


def detectar(raiz, registro):
    encontradas = [
        *_de_controles(raiz),
        *_de_incidentes(raiz),
        *_de_pendientes(raiz),
        *_de_bloqueos(raiz, registro),
        *_de_trazas(raiz, registro),
        *_de_comprobaciones_sin_demostrar(raiz),
        *_de_reglas(raiz),
    ]
    decisiones = ultimas_decisiones(registro)
    vigentes = [m for m in encontradas if decisiones.get(m.id, {}).get("accion") != DESCARTADA]
    intentos = Counter(apunte["id"] for apunte in registro if apunte["accion"] == NO_CONSERVADA)
    return sorted(vigentes, key=lambda m: (ORIGENES_POR_URGENCIA.index(m.origen), intentos[m.id]))


def medir(raiz):
    entradas = _entradas(raiz)
    citadas = comprobar.comprobaciones_citadas(raiz)
    return {
        "controles": {c.nombre: GRAVEDAD[c.estado] for c in auditar.auditar(raiz) if c.nombre != CONTROL_DEL_REGISTRO},
        "incidentes": len(incidentes.leer_incidentes(raiz)),
        "fallos": len(entradas),
        "con_comprobacion": len(citadas),
        "demostradas": sum(bool(c["rompe"]) and "invalido" not in c["rompe"] for c in citadas),
        "mecanicas": escalera.contar_escalones(escalera.leer_reglas(raiz))[escalera.MECANICA],
    }


def comparar(antes, ahora):
    controles = [n for n, gravedad in ahora["controles"].items() if gravedad > antes["controles"].get(n, 0)]
    metricas = [m for m in METRICAS_QUE_NO_PUEDEN_BAJAR if ahora[m] < antes[m]]
    return [f"empeora el control «{nombre}»" for nombre in controles] + [
        f"baja {metrica}: de {antes[metrica]} a {ahora[metrica]}" for metrica in metricas
    ]


def _falta_sin_repetirse(veces, sesiones):
    if veces:
        return f"ha vuelto a pasar {veces} vez/veces desde que se empezó"
    if sesiones < MIN_SESIONES_PARA_MEDIR:
        return f"solo hay {sesiones} de {MIN_SESIONES_PARA_MEDIR} sesiones para medirlo"
    return ""


def _falta_en_bloqueo(raiz, abierta):
    posteriores = [evento for evento in registro_de_eventos.leer_eventos(raiz) if evento["ts"] > abierta["ts"]]
    sesiones = len({evento["sesion"] for evento in posteriores})
    return _falta_sin_repetirse(_bloqueos(posteriores)[abierta["clave"]], sesiones)


def _falta_en_traza(raiz, abierta):
    posteriores = [s for s in trazas.leer_senales(raiz) if s.ts > abierta["ts"] and trazas.clave_de(s) == abierta["clave"]]
    return _falta_sin_repetirse(len(posteriores), len(trazas.sesiones_desde(raiz, abierta["ts"])))


# Estas señales salen del uso: desaparecen de la lista en cuanto se empiezan, así que se miden con sesiones nuevas.
FALTA_EN_EL_USO = {BLOQUEO: _falta_en_bloqueo, TRAZA: _falta_en_traza}


def _citada(raiz, titulo):
    return next(c for c in comprobar.comprobaciones_citadas(raiz) if c["titulo"] == titulo)


def _falta_que_pase(raiz, abierta):
    citada, ordenes = _citada(raiz, abierta["clave"]), comprobar.leer_ordenes(raiz)
    extension = comprobar._extension(citada["referencias"][0])
    if extension not in ordenes:
        return ""
    carpeta = comprobar.leer_carpetas(raiz).get(extension, "")
    codigo, _ = comprobar.ejecutar_pruebas(raiz, ordenes[extension], citada["referencias"], carpeta)
    if codigo:
        return "la prueba citada no pasa"
    return ""


def _falta_que_detecte(raiz, abierta):
    resultado = comprobar._probar_rotura(raiz, _citada(raiz, abierta["clave"]), comprobar.leer_ordenes(raiz))
    if resultado == "detecta":
        return ""
    return f"al reintroducir el fallo, el resultado es «{resultado}»"


PRUEBA_FINAL = {PENDIENTE: _falta_que_pase, DEMOSTRAR: _falta_que_detecte}


def que_falta(raiz, abierta, ahora):
    medir_en_el_uso = FALTA_EN_EL_USO.get(abierta["origen"])
    if medir_en_el_uso:
        return medir_en_el_uso(raiz, abierta)
    if abierta["id"] in {mejora.id for mejora in detectar(raiz, [])}:
        return "la señal sigue ahí"
    metrica = METRICA_QUE_TIENE_QUE_SUBIR.get(abierta["origen"])
    if metrica and ahora[metrica] <= abierta["medida"][metrica]:
        return f"la señal ha desaparecido, pero {metrica} no ha subido"
    probar = PRUEBA_FINAL.get(abierta["origen"])
    if not probar:
        return ""
    return probar(raiz, abierta)


def empezar(raiz, identificador, persona):
    registro = leer_registro(raiz)
    abierta = buscar_abierta(registro)
    if abierta:
        return Respuesta(NO_HECHO, f"Ya hay una mejora abierta ({abierta['id']}). Una cada vez: ciérrala o descártala.")
    if not persona:
        return Respuesta(NO_HECHO, "Falta --persona: una mejora solo empieza si alguien la aprueba.")
    mejora = next((m for m in detectar(raiz, registro) if m.id == identificador), None)
    if not mejora:
        return Respuesta(NO_HECHO, f"No hay ninguna mejora con el id {identificador}.")
    anotar(raiz, mejora, {"accion": EMPEZADA, "persona": persona, "medida": medir(raiz)})
    return Respuesta(HECHO, f"Empezada {identificador}. Medida de partida guardada; al terminar, --cerrar.")


def cerrar(raiz):
    abierta = buscar_abierta(leer_registro(raiz))
    if not abierta:
        return Respuesta(NO_HECHO, "No hay ninguna mejora abierta.")
    mejora = Mejora(*(abierta[campo] for campo in Mejora._fields))
    ahora = medir(raiz)
    empeora = comparar(abierta["medida"], ahora)
    if empeora:
        anotar(raiz, mejora, {"accion": NO_CONSERVADA, "motivo": "; ".join(empeora)})
        return Respuesta(NO_HECHO, f"No se conserva: {'; '.join(empeora)}. Deshaz el cambio.")
    falta = que_falta(raiz, abierta, ahora)
    if falta:
        return Respuesta(NO_HECHO, f"Sigue abierta: {falta}.")
    anotar(raiz, mejora, {"accion": CONSERVADA, "medida": ahora})
    return Respuesta(HECHO, f"Se conserva {mejora.id}: la señal ha desaparecido y nada ha empeorado.")


def descartar(raiz, identificador, decision):
    registro = leer_registro(raiz)
    abierta = buscar_abierta(registro)
    candidatas = detectar(raiz, registro)
    if abierta:
        candidatas.append(Mejora(*(abierta[campo] for campo in Mejora._fields)))
    mejora = next((m for m in candidatas if m.id == identificador), None)
    if not mejora:
        return Respuesta(NO_HECHO, f"No hay ninguna mejora con el id {identificador}.")
    if not decision["persona"] or len(decision["motivo"]) < auditar.MIN_CARACTERES_DE_MOTIVO:
        return Respuesta(NO_HECHO, "Para descartar hacen falta --persona y un --motivo que se entienda.")
    anotar(raiz, mejora, {"accion": DESCARTADA, **decision})
    return Respuesta(HECHO, f"Descartada {identificador}: no se volverá a proponer.")


def _imprimir_mejora(mejora, registro):
    print(f"\n[{mejora.id}] {mejora.origen}: {escalera._extracto(mejora.clave)}")
    if mejora.detalle:
        print(f"    Señal: {mejora.detalle}")
    print(f"    Propuesta: {PROPUESTAS[mejora.origen]}")
    for apunte in registro:
        if apunte["id"] == mejora.id and apunte["accion"] == NO_CONSERVADA:
            print(f"    Ya se intentó y no se conservó: {apunte['motivo']}")


def imprimir_lista(mejoras, registro):
    print(f"{len(mejoras)} mejoras posibles. Se muestran las {min(len(mejoras), MAX_MEJORAS_MOSTRADAS)} más urgentes.")
    for mejora in mejoras[:MAX_MEJORAS_MOSTRADAS]:
        _imprimir_mejora(mejora, registro)
    cuenta = Counter(apunte["accion"] for apunte in registro)
    print(f"\nHasta hoy: {cuenta[CONSERVADA]} conservadas, {cuenta[NO_CONSERVADA]} no conservadas, {cuenta[DESCARTADA]} descartadas.")
    abierta = buscar_abierta(registro)
    if abierta:
        print(f"Abierta ahora: {abierta['id']} ({escalera._extracto(abierta['clave'])}).")


def leer_argumentos(argumentos):
    lector = argparse.ArgumentParser()
    lector.add_argument("ruta", nargs="?", default=".")
    lector.add_argument("--persona", default="")
    lector.add_argument("--motivo", default="")
    accion = lector.add_mutually_exclusive_group()
    accion.add_argument("--json", action="store_true", dest="como_json")
    accion.add_argument("--empezar", metavar="ID")
    accion.add_argument("--cerrar", action="store_true")
    accion.add_argument("--descartar", metavar="ID")
    return lector.parse_args(argumentos)


def decidir(raiz, opciones):
    if opciones.empezar:
        return empezar(raiz, opciones.empezar, opciones.persona)
    if opciones.descartar:
        return descartar(raiz, opciones.descartar, {"persona": opciones.persona, "motivo": opciones.motivo})
    return cerrar(raiz)


def main(argumentos):
    opciones = leer_argumentos(argumentos)
    raiz = Path(opciones.ruta).absolute()
    if opciones.empezar or opciones.descartar or opciones.cerrar:
        respuesta = decidir(raiz, opciones)
        print(respuesta.mensaje)
        return respuesta.codigo
    registro = leer_registro(raiz)
    mejoras = detectar(raiz, registro)
    if opciones.como_json:
        print(json.dumps([mejora._asdict() for mejora in mejoras], ensure_ascii=False, indent=2))
        return HECHO
    imprimir_lista(mejoras, registro)
    return HECHO


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
