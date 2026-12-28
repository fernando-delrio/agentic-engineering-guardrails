"""Lo que aprende: cada patrón de las trazas con su estado, de «sin leer» a «aprendido», sin nada del contenido."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

RAIZ_DEL_PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_DEL_PLUGIN / "scripts"))
import anotaciones  # noqa: E402
import aprendizaje  # noqa: E402
import mejorar  # noqa: E402
import panel  # noqa: E402
import trazas  # noqa: E402

HAY_NODE = shutil.which("node") is not None
SECRETO = "CLAVE_QUE_NO_SALE"
PERSONA = "responsable"
CLAVE = "Edit: editar_sin_leer"
DIA = 24 * 60 * 60
HACE_UNA_HORA = -60 * 60
MILISEGUNDOS = 1000
SEGUNDOS_DE_ESPERA = 20


def hora_iso(segundos):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() + segundos))


def editar_sin_leer(identificador, segundos=HACE_UNA_HORA):
    uso = {"type": "tool_use", "id": identificador, "name": "Edit", "input": {"file_path": SECRETO}}
    error = {"type": "tool_result", "tool_use_id": identificador, "is_error": True, "content": f"File has not been read yet. {SECRETO}"}
    hora = hora_iso(segundos)
    return [
        {"type": "assistant", "timestamp": hora, "message": {"content": [uso]}},
        {"type": "user", "timestamp": hora, "message": {"content": [error]}},
    ]


def anotacion(referencia, modo="edita-a-ciegas", primer_error="Editó el archivo sin abrirlo antes."):
    return {"referencia": referencia, "modo": modo, "primer_error": primer_error, "persona": PERSONA}


class ConProyecto(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name) / "proyecto"
        self.raiz.mkdir()
        configuracion = Path(temporal.name) / "config"
        nombre = trazas.NO_ALFANUMERICO.sub("-", str(self.raiz))
        self.carpeta = configuracion / trazas.CARPETA_DE_PROYECTOS / nombre
        casa = str(Path(temporal.name) / "casa")
        entorno = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(configuracion), "HOME": casa, "USERPROFILE": casa})
        entorno.start()
        self.addCleanup(entorno.stop)
        self.sesion("uno", editar_sin_leer("a1"))
        self.sesion("dos", editar_sin_leer("b1"))

    # Lo que hace la persona al escribir «aprobar HUELLA» en el chat: una lección sin aprobar no cuenta.
    def aprobar_lo_anotado(self):
        ruta = anotaciones.ruta_de_decisiones()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        lineas = [json.dumps({"ts": 1, "huella": anotaciones.huella_de(una), "decision": anotaciones.APROBADA}) for una in anotaciones.leer_anotaciones(self.raiz)]
        ruta.write_text("".join(f"{linea}\n" for linea in lineas), encoding="utf-8")

    def sesion(self, nombre, lineas):
        ruta = self.carpeta / f"{nombre}.jsonl"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("".join(json.dumps(linea, separators=(",", ":")) + "\n" for linea in lineas), encoding="utf-8")

    def estado_del_patron(self):
        return next(patron for patron in aprendizaje.calcular(self.raiz)["patrones"] if patron["clave"] == CLAVE)["estado"]

    def envejecer_las_anotaciones(self, dias):
        ruta = self.raiz / anotaciones.ANOTACIONES
        viejas = [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines()]
        desfase = dias * DIA * MILISEGUNDOS
        lineas = [json.dumps({**anotada, "ts": anotada["ts"] - desfase}) + "\n" for anotada in viejas]
        ruta.write_text("".join(lineas), encoding="utf-8")


class PruebasDelEstado(ConProyecto):
    def test_un_patron_que_nadie_ha_leido(self):
        self.assertEqual(self.estado_del_patron(), aprendizaje.SIN_LEER)

    def test_anotado_hace_poco_es_una_leccion_activa_y_si_es_viejo_solo_anotado(self):
        anotaciones.anotar(self.raiz, anotacion("uno:2"))
        self.assertEqual(self.estado_del_patron(), aprendizaje.ANOTADO)
        self.aprobar_lo_anotado()
        self.assertEqual(self.estado_del_patron(), aprendizaje.LECCION)
        self.envejecer_las_anotaciones(anotaciones.DIAS_DE_VIGENCIA + 15)
        self.assertEqual(self.estado_del_patron(), aprendizaje.ANOTADO)

    def test_en_medida_mientras_la_mejora_esta_abierta_y_aprendido_cuando_se_conserva(self):
        anotaciones.anotar(self.raiz, anotacion("uno:2"))
        mejora = mejorar.crear_mejora(mejorar.TRAZA, CLAVE)
        mejorar.anotar(self.raiz, mejora, {"accion": mejorar.EMPEZADA, "persona": PERSONA, "medida": {}})
        self.assertEqual(self.estado_del_patron(), aprendizaje.EN_MEDIDA)
        mejorar.anotar(self.raiz, mejora, {"accion": mejorar.CONSERVADA, "medida": {}})
        self.assertEqual(self.estado_del_patron(), aprendizaje.APRENDIDO)

    def test_el_resumen_cuenta_cada_paso(self):
        anotaciones.anotar(self.raiz, anotacion("uno:2"))
        self.aprobar_lo_anotado()
        resumen = aprendizaje.calcular(self.raiz)["resumen"]
        self.assertEqual((resumen["patrones"], resumen["leidos"], resumen["lecciones"], resumen["aprendidos"]), (1, 1, 1, 0))

    def test_no_saca_nada_del_contenido(self):
        anotaciones.anotar(self.raiz, anotacion("uno:2"))
        self.assertNotIn(SECRETO, json.dumps(aprendizaje.calcular(self.raiz), ensure_ascii=False))

    def test_sin_transcripciones_no_falla(self):
        shutil.rmtree(self.carpeta)
        self.assertEqual(aprendizaje.calcular(self.raiz)["patrones"], [])


@unittest.skipUnless(HAY_NODE, "hace falta Node para probar los hooks")
class PruebasDeQueElHookYElPanelCoinciden(ConProyecto):
    def test_las_mismas_lecciones_en_node_y_en_python(self):
        self.sesion("tres", editar_sin_leer("c1"))
        anotaciones.anotar(self.raiz, anotacion("uno:2", modo="modo-a", primer_error="Primera frase del modo a."))
        anotaciones.anotar(self.raiz, anotacion("dos:2", modo="modo-b", primer_error="Primera frase del modo b."))
        anotaciones.anotar(self.raiz, anotacion("tres:2", modo="modo-b", primer_error="Segunda frase del modo b."))
        self.aprobar_lo_anotado()
        entrada = {"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(self.raiz)}
        proceso = subprocess.run(
            ["node", str(RAIZ_DEL_PLUGIN / "hooks" / "lecciones.js")],
            input=json.dumps(entrada), capture_output=True, encoding="utf-8", timeout=SEGUNDOS_DE_ESPERA,
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.raiz)},
        )
        contexto = json.loads(proceso.stdout)["hookSpecificOutput"]["additionalContext"]
        lecciones = anotaciones.lecciones_vigentes(self.raiz)
        self.assertEqual([leccion["modo"] for leccion in lecciones], ["modo-b", "modo-a"])
        for leccion in lecciones:
            self.assertIn(f"- {leccion['modo']}, {leccion['veces']} ", contexto)
            self.assertIn(f"«{leccion['frase']}»", contexto)


class PruebasDelPanel(ConProyecto):
    def test_el_panel_lo_sirve_en_su_propia_direccion(self):
        servidor = panel.crear_servidor(self.raiz, 0)
        self.addCleanup(servidor.server_close)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.shutdown)
        direccion = f"http://{panel.DIRECCION_LOCAL}:{servidor.server_address[1]}/api/aprendizaje"
        with urllib.request.urlopen(direccion) as respuesta:
            self.assertEqual(json.loads(respuesta.read())["resumen"]["patrones"], 1)


if __name__ == "__main__":
    unittest.main()
