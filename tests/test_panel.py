"""Pruebas del panel de agentes: el cálculo de quién está dentro, el servidor local y los hooks que lo alimentan."""

import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

RAIZ_DEL_PLUGIN = Path(__file__).resolve().parents[1]
ESPECIFICACION = importlib.util.spec_from_file_location("panel", RAIZ_DEL_PLUGIN / "scripts" / "panel.py")
panel = importlib.util.module_from_spec(ESPECIFICACION)
ESPECIFICACION.loader.exec_module(panel)

AHORA = 1_800_000_000_000
SEGUNDO = 1000
MINUTO = 60 * SEGUNDO
HAY_NODE = shutil.which("node") is not None
PRINCIPAL_DE_S1 = panel.clave_del_principal("s1")


def evento(nombre, segundos_antes, agente=panel.PRINCIPAL, agente_id="", **extra):
    comun = {"v": 1, "sesion": "s1", "agente": agente, "agente_id": agente_id}
    return {**comun, "ts": AHORA - segundos_antes * SEGUNDO, "tipo": nombre, **extra}


def tramo_de(resumen, clave):
    return next(tramo for tramo in resumen["tramos"] if tramo["clave"] == clave)


class PruebasDeQuienEstaDentro(unittest.TestCase):
    def test_un_subagente_que_entra_y_no_sale_esta_dentro(self):
        eventos = [evento("agent.start", 30, "guardrails:planner", "a1")]
        resumen = panel.resumir(eventos, AHORA)
        self.assertEqual(tramo_de(resumen, "a1")["estado"], "dentro")
        self.assertEqual(resumen["totales"]["dentro"], 1)

    def test_un_subagente_que_sale_figura_como_salio(self):
        eventos = [evento("agent.start", 60, "guardrails:planner", "a1"), evento("agent.end", 10, "guardrails:planner", "a1")]
        resumen = panel.resumir(eventos, AHORA)
        self.assertEqual(tramo_de(resumen, "a1")["estado"], "salio")
        self.assertEqual((resumen["totales"]["entradas"], resumen["totales"]["salidas"], resumen["totales"]["dentro"]), (1, 1, 0))

    def test_un_subagente_sin_senal_de_salida_pasada_media_hora_se_avisa(self):
        eventos = [evento("agent.start", 45 * 60, "guardrails:reviewer", "a2")]
        self.assertEqual(tramo_de(panel.resumir(eventos, AHORA), "a2")["estado"], "sin_salida")

    def test_las_llamadas_y_los_bloqueos_se_cuentan_al_agente_que_los_hace(self):
        eventos = [
            evento("agent.start", 50, "guardrails:implementer", "a3"),
            evento("tool.invoked", 40, "guardrails:implementer", "a3", herramienta="Edit"),
            evento("tool.invoked", 30, "guardrails:implementer", "a3", herramienta="Bash"),
            evento("tool.blocked", 29, "guardrails:implementer", "a3", herramienta="Bash", orden="push"),
            evento("tool.invoked", 20),
        ]
        resumen = panel.resumir(eventos, AHORA)
        self.assertEqual((tramo_de(resumen, "a3")["herramientas"], tramo_de(resumen, "a3")["bloqueos"]), (2, 1))
        self.assertEqual(tramo_de(resumen, PRINCIPAL_DE_S1)["herramientas"], 1)
        self.assertEqual((resumen["totales"]["bloqueos"], resumen["totales"]["herramientas"]), (1, 3))

    def test_el_principal_esta_activo_si_acaba_de_hacer_algo_y_esperando_si_no(self):
        reciente = panel.resumir([evento("tool.invoked", 5)], AHORA)
        antiguo = panel.resumir([evento("tool.invoked", 120)], AHORA)
        self.assertEqual(tramo_de(reciente, PRINCIPAL_DE_S1)["estado"], "activo")
        self.assertEqual(tramo_de(antiguo, PRINCIPAL_DE_S1)["estado"], "esperando")

    def test_terminar_la_sesion_saca_al_principal(self):
        eventos = [evento("tool.invoked", 30), evento("session.end", 5)]
        self.assertEqual(tramo_de(panel.resumir(eventos, AHORA), PRINCIPAL_DE_S1)["estado"], "salio")

    def test_terminar_una_sesion_no_saca_al_principal_de_otra(self):
        eventos = [evento("tool.invoked", 300), {**evento("session.start", 60), "sesion": "s2"}, {**evento("session.end", 5), "sesion": "s2"}]
        resumen = panel.resumir(eventos, AHORA)
        self.assertEqual(tramo_de(resumen, PRINCIPAL_DE_S1)["estado"], "esperando")
        self.assertEqual(tramo_de(resumen, panel.clave_del_principal("s2"))["estado"], "salio")

    def test_el_registro_va_por_hora_aunque_se_escriba_tarde(self):
        eventos = [evento("session.end", 5), evento("session.checkpoint", 30)]
        self.assertEqual([e["tipo"] for e in panel.resumir(eventos, AHORA)["ultimos"]], ["session.checkpoint", "session.end"])

    def test_solo_se_muestran_los_ultimos_eventos(self):
        eventos = [evento("tool.invoked", 1000 - n) for n in range(panel.MAX_EVENTOS_MOSTRADOS + 25)]
        self.assertEqual(len(panel.resumir(eventos, AHORA)["ultimos"]), panel.MAX_EVENTOS_MOSTRADOS)


class PruebasDeLaLecturaDeEventos(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.raiz = Path(carpeta.name)

    def _escribir(self, contenido):
        (self.raiz / ".guardrails").mkdir()
        (self.raiz / panel.EVENTOS).write_text(contenido, encoding="utf-8")

    def test_sin_archivo_no_hay_eventos(self):
        self.assertEqual(panel.leer_eventos(self.raiz), [])

    def test_las_lineas_rotas_o_sin_forma_de_evento_se_ignoran(self):
        buena = json.dumps(evento("agent.start", 5, "x", "a1"))
        self._escribir(f"{buena}\nesto no es json\n[1, 2]\n{{\"ts\": 1}}\n")
        self.assertEqual(len(panel.leer_eventos(self.raiz)), 1)


class PruebasDelServidor(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.servidor = panel.crear_servidor(Path(carpeta.name), 0)
        self.addCleanup(self.servidor.server_close)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.shutdown)
        self.direccion = f"http://{panel.DIRECCION_LOCAL}:{self.servidor.server_address[1]}"

    def test_solo_escucha_en_el_equipo_local(self):
        self.assertEqual(self.servidor.server_address[0], "127.0.0.1")

    def test_la_pagina_y_el_estado_responden(self):
        with urllib.request.urlopen(self.direccion + "/") as respuesta:
            self.assertIn("Panel de agentes", respuesta.read().decode("utf-8"))
        with urllib.request.urlopen(self.direccion + "/api/estado") as respuesta:
            self.assertEqual(json.loads(respuesta.read())["totales"]["dentro"], 0)

    def test_el_icono_de_la_pestana_no_da_error(self):
        with urllib.request.urlopen(self.direccion + "/favicon.ico") as respuesta:
            self.assertEqual(respuesta.status, 204)

    def test_una_ruta_desconocida_da_404(self):
        with self.assertRaises(urllib.error.HTTPError) as fallo:
            urllib.request.urlopen(self.direccion + "/otra")
        self.assertEqual(fallo.exception.code, 404)


@unittest.skipUnless(HAY_NODE, "hace falta Node para probar los hooks")
class PruebasDeLosHooks(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.proyecto = Path(carpeta.name)

    def _lanzar(self, hook, entrada):
        entorno = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.proyecto)}
        return subprocess.run(
            ["node", str(RAIZ_DEL_PLUGIN / "hooks" / hook)],
            input=json.dumps(entrada), capture_output=True, text=True, env=entorno, timeout=20,
        )

    def _apuntes(self):
        ruta = self.proyecto / panel.EVENTOS
        if not ruta.exists():
            return []
        return [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines()]

    def test_registrar_evento_apunta_quien_y_que_pero_nunca_el_comando(self):
        entrada = {
            "hook_event_name": "PreToolUse", "session_id": "abcdef123456", "agent_type": "guardrails:reviewer",
            "agent_id": "a9", "tool_name": "Bash", "tool_input": {"command": "echo CLAVE_SECRETA"},
        }
        proceso = self._lanzar("registrar-evento.js", entrada)
        apunte = self._apuntes()[0]
        self.assertEqual(proceso.returncode, 0)
        self.assertEqual((apunte["tipo"], apunte["agente"], apunte["agente_id"], apunte["herramienta"]), ("tool.invoked", "guardrails:reviewer", "a9", "Bash"))
        self.assertNotIn("CLAVE_SECRETA", (self.proyecto / panel.EVENTOS).read_text(encoding="utf-8"))

    def test_registrar_evento_con_entrada_rota_no_falla_ni_escribe(self):
        entorno = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.proyecto)}
        proceso = subprocess.run(["node", str(RAIZ_DEL_PLUGIN / "hooks" / "registrar-evento.js")], input="no es json", capture_output=True, text=True, env=entorno, timeout=20)
        self.assertEqual(proceso.returncode, 0)
        self.assertEqual(self._apuntes(), [])

    def test_bloquear_git_sigue_bloqueando_y_lo_apunta_sin_guardar_el_comando(self):
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "git -C . push origin main"}}
        proceso = self._lanzar("bloquear-git.js", entrada)
        self.assertEqual(proceso.returncode, 2)
        self.assertIn("push", proceso.stderr)
        apunte = self._apuntes()[0]
        self.assertEqual((apunte["tipo"], apunte["regla"]), ("tool.blocked", "git.push"))
        self.assertNotIn("origin", (self.proyecto / panel.EVENTOS).read_text(encoding="utf-8"))

    def test_bloquear_git_deja_pasar_un_comando_normal_y_no_apunta_nada(self):
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "ls -la"}}
        proceso = self._lanzar("bloquear-git.js", entrada)
        self.assertEqual(proceso.returncode, 0)
        self.assertEqual(self._apuntes(), [])


if __name__ == "__main__":
    unittest.main()
