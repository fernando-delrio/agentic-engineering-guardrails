"""Tokens y coste por sesión: se cuentan una vez, solo las cifras, y la tabla de sesiones los suma bien."""

import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RAIZ_DEL_PLUGIN = Path(__file__).resolve().parents[1]
ESPECIFICACION = importlib.util.spec_from_file_location("panel", RAIZ_DEL_PLUGIN / "scripts" / "panel.py")
panel = importlib.util.module_from_spec(ESPECIFICACION)
ESPECIFICACION.loader.exec_module(panel)

SECRETO = "CLAVE_QUE_NO_SALE"


def respuesta(identificador, modelo, entrada, salida, lectura=0):
    uso = {"input_tokens": entrada, "output_tokens": salida, "cache_creation_input_tokens": 0, "cache_read_input_tokens": lectura}
    mensaje = {"id": identificador, "model": modelo, "usage": uso, "content": [{"type": "text", "text": SECRETO}]}
    return {"type": "assistant", "message": mensaje}


def escribir_jsonl(ruta, lineas):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(json.dumps(linea) for linea in lineas) + "\n", encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "hace falta Node")
class PruebasDelHookQueMide(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.transcripcion = self.raiz / "transcripciones" / "sesion1.jsonl"

    def medir(self, transcripcion):
        entrada = {"hook_event_name": "Stop", "session_id": "sesion1-larga", "transcript_path": str(transcripcion)}
        entorno = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.raiz)}
        proceso = subprocess.run(["node", str(RAIZ_DEL_PLUGIN / "hooks" / "medir-uso.js")], input=json.dumps(entrada), env=entorno, capture_output=True, encoding="utf-8", timeout=20)
        archivo = self.raiz / panel.EVENTOS
        self.assertEqual(proceso.returncode, 0)
        if not archivo.exists():
            return []
        return [json.loads(linea) for linea in archivo.read_text(encoding="utf-8").splitlines()]

    def preparar_sesion(self):
        escribir_jsonl(self.transcripcion, [
            {"type": "user", "message": {"content": f'"usage" escrito por la persona {SECRETO}'}},
            respuesta("m1", "claude-sonnet-5-5", 10, 100, lectura=1000),
            respuesta("m1", "claude-sonnet-5-5", 10, 100, lectura=1000),
            respuesta("m2", "claude-sonnet-5-5", 5, 50),
            respuesta("m3", "<synthetic>", 0, 0),
            {"type": "cost-state", "totalCostUSD": 1.25},
            {"type": "cost-state", "totalCostUSD": 0.5},
            "no es json \"usage\"",
        ])  # fmt: skip
        escribir_jsonl(self.transcripcion.parent / "sesion1" / "subagents" / "agent-a1.jsonl", [
            respuesta("m9", "claude-haiku-5-5", 3, 30),
            {"type": "cost-state", "totalCostUSD": 99},
        ])  # fmt: skip

    def test_suma_por_modelo_sin_contar_dos_veces_una_respuesta(self):
        self.preparar_sesion()
        usos = {evento["modelo"]: evento for evento in self.medir(self.transcripcion) if evento["tipo"] == "session.usage"}
        self.assertEqual(sorted(usos), ["claude-haiku-5-5", "claude-sonnet-5-5"])
        self.assertEqual({k: usos["claude-sonnet-5-5"][k] for k in ("mensajes", "entrada", "salida", "cache_lectura")}, {"mensajes": 2, "entrada": 15, "salida": 150, "cache_lectura": 1000})
        self.assertEqual(usos["claude-haiku-5-5"]["salida"], 30)

    def test_el_coste_suma_los_tramos_que_estima_claude_code_en_la_sesion_principal(self):
        self.preparar_sesion()
        costes = [evento for evento in self.medir(self.transcripcion) if evento["tipo"] == "session.cost_estimate"]
        self.assertEqual([(c["usd"], c["fuente"]) for c in costes], [(1.75, "claude-code")])

    def test_no_copia_nada_del_contenido(self):
        self.preparar_sesion()
        self.medir(self.transcripcion)
        self.assertNotIn(SECRETO, (self.raiz / panel.EVENTOS).read_text(encoding="utf-8"))

    def test_sin_transcripcion_no_apunta_nada(self):
        self.assertEqual(self.medir(self.raiz / "no-existe.jsonl"), [])


def evento(tipo, minutos_antes, sesion="s1", **datos):
    return {"v": 1, "ts": 10_000_000 - minutos_antes * 60_000, "tipo": tipo, "sesion": sesion, "agente": "principal", "agente_id": "", **datos}


def uso(minutos_antes, modelo, salida, sesion="s1"):
    return evento("session.usage", minutos_antes, sesion, modelo=modelo, mensajes=1, entrada=10, salida=salida, cache_escritura=0, cache_lectura=5)


class PruebasDeLaTablaDeSesiones(unittest.TestCase):
    def test_manda_la_ultima_medida_de_cada_modelo_y_se_suman_los_modelos(self):
        eventos = [evento("session.start", 30), uso(20, "sonnet", 100), uso(10, "sonnet", 300), uso(9, "haiku", 7)]
        sesion = panel.resumir_sesiones(eventos)[0]
        self.assertEqual((sesion["tokens"]["salida"], sesion["tokens"]["entrada"], sesion["modelos"]), (307, 20, ["haiku", "sonnet"]))

    def test_cuenta_lo_que_paso_y_cuando_acabo(self):
        eventos = [
            evento("session.start", 30), evento("agent.start", 25), evento("tool.invoked", 24),
            evento("tool.blocked", 23, herramienta="Bash", regla="git.push"),
            evento("approval.granted", 22, huella="0123abcd", regla="publicar"),
            evento("session.cost_estimate", 21, usd=0.5, fuente="claude-code"), evento("session.end", 20),
        ]  # fmt: skip
        sesion = panel.resumir_sesiones(eventos)[0]
        resumen = {campo: sesion[campo] for campo in ("agentes", "herramientas", "bloqueos", "aprobaciones", "coste_estimado_usd")}
        self.assertEqual(resumen, {"agentes": 1, "herramientas": 1, "bloqueos": 1, "aprobaciones": 1, "coste_estimado_usd": 0.5})
        self.assertEqual(sesion["fin"] - sesion["inicio"], 10 * 60_000)

    def test_reanudar_vuelve_a_abrir_la_sesion(self):
        eventos = [evento("session.start", 30), evento("session.end", 20), evento("session.start", 5)]
        self.assertIsNone(panel.resumir_sesiones(eventos)[0]["fin"])

    def test_el_resumen_de_texto_copia_las_cifras_sin_calcular_otras(self):
        eventos = [evento("session.start", 30), uso(10, "sonnet", 300), evento("session.cost_estimate", 9, usd=0.456, fuente="claude-code"), evento("session.end", 0)]
        linea = panel.describir_sesion(panel.resumir_sesiones(eventos)[0])
        self.assertEqual(linea, "s1: 30 min · 0 subagentes, 0 herramientas, 0 bloqueos, 0 aprobaciones · 10 tokens nuevos, 5 de caché y 300 de salida · 0.46 $ estimados por Claude Code")

    def test_sin_estimacion_lo_dice(self):
        linea = panel.describir_sesion(panel.resumir_sesiones([evento("session.start", 3)])[0])
        self.assertTrue(linea.endswith("sin estimación de coste todavía"))

    def test_las_mas_recientes_primero_y_con_limite(self):
        eventos = [evento("session.start", 100 - numero, sesion=f"s{numero}") for numero in range(panel.MAX_SESIONES_MOSTRADAS + 3)]
        sesiones = panel.resumir_sesiones(eventos)
        self.assertEqual(len(sesiones), panel.MAX_SESIONES_MOSTRADAS)
        self.assertEqual(sesiones[0]["sesion"], f"s{panel.MAX_SESIONES_MOSTRADAS + 2}")


if __name__ == "__main__":
    unittest.main()
