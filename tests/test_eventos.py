"""El contrato de eventos es una lista cerrada, y los hooks (Node) y los scripts (Python) lo aplican igual."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import eventos  # noqa: E402

COMUN = {"v": 1, "ts": 1, "sesion": "s", "agente": "principal", "agente_id": ""}
VALIDOS = [
    {**COMUN, "tipo": "session.start", "motivo": "startup"},
    {**COMUN, "tipo": "agent.end"},
    {**COMUN, "tipo": "tool.invoked", "herramienta": "Bash"},
    {**COMUN, "tipo": "approval.granted", "huella": "0123abcd", "regla": "publicar"},
    {**COMUN, "tipo": "check.executed", "fallo_id": "0123abcd", "nivel": "romper", "resultado": "falla"},
    {**COMUN, "tipo": "session.usage", "modelo": "claude-sonnet-5-5", "mensajes": 2, "entrada": 1, "salida": 2, "cache_escritura": 0, "cache_lectura": 9},
    {**COMUN, "tipo": "session.cost_estimate", "usd": 1.25, "fuente": "claude-code"},
    {**COMUN, "tipo": "tests.run", "resultado": "sin_pruebas", "alcance": "parcial"},
    {**COMUN, "tipo": "lesson.shown", "cantidad": 2},
    {**COMUN, "tipo": "card.shown", "destino": "0123456789ab", "avisos": 0},
]
INVALIDOS = [
    {**COMUN, "tipo": "tests.run", "resultado": "pasa", "alcance": "total", "comando": "pytest"},
    {**COMUN, "tipo": "tests.run", "resultado": "ok", "alcance": "total"},
    {**COMUN, "tipo": "tests.run", "resultado": "pasa"},
    {**COMUN, "tipo": "lesson.shown", "cantidad": 1, "huella": "0123abcd"},
    {**COMUN, "tipo": "card.shown", "destino": "0123456789ab", "avisos": 1, "archivos": "src/x.py"},
    {**COMUN, "tipo": "comun"},
    {**COMUN, "tipo": "inventado"},
    {**COMUN, "tipo": "tool.invoked"},
    {**COMUN, "tipo": "tool.invoked", "herramienta": "Bash", "comando": "echo CLAVE"},
    {**COMUN, "tipo": "tool.invoked", "herramienta": "Bash", "coste": 1},
    {**COMUN, "tipo": "tool.invoked", "herramienta": 3},
    {**COMUN, "tipo": "tool.invoked", "herramienta": "B" * 121},
    {**COMUN, "tipo": "check.executed", "fallo_id": "x", "nivel": "romper", "resultado": "quizá"},
    {**COMUN, "v": 2, "tipo": "agent.end"},
    {**COMUN, "tipo": "session.usage", "modelo": "m", "mensajes": 1, "entrada": 1, "salida": 1, "cache_escritura": 0, "cache_lectura": 0, "texto": "hola"},
    {**COMUN, "tipo": "session.usage", "modelo": "m", "mensajes": 1, "entrada": "1", "salida": 1, "cache_escritura": 0, "cache_lectura": 0},
    {**COMUN, "tipo": "session.cost_estimate", "usd": "1.25", "fuente": "claude-code"},
    {**COMUN, "tipo": "session.cost_estimate", "usd": 1.25, "fuente": "calculado-a-ojo"},
]
ENTRADAS_DE_CLAUDE_CODE = {
    "SessionStart": ({"source": "startup"}, "session.start"),
    "PreCompact": ({"trigger": "auto"}, "session.checkpoint"),
    "SessionEnd": ({"reason": "clear"}, "session.end"),
    "SubagentStart": ({}, "agent.start"),
    "SubagentStop": ({}, "agent.end"),
    "PreToolUse": ({"tool_name": "Read"}, "tool.invoked"),
}


class PruebasDelContrato(unittest.TestCase):
    def test_acepta_lo_que_esta_en_la_lista(self):
        for evento in VALIDOS:
            self.assertTrue(eventos.cumple_el_contrato(evento), evento)

    def test_rechaza_todo_lo_demas(self):
        for evento in INVALIDOS:
            self.assertFalse(eventos.cumple_el_contrato(evento), evento)

    def test_cada_tipo_del_contrato_esta_en_el_esquema_publicado(self):
        esquema = json.loads((RAIZ / "hooks" / "evento.schema.json").read_text(encoding="utf-8"))
        publicados = {opcion["$ref"].removeprefix("#/$defs/") for opcion in esquema["oneOf"]}
        self.assertEqual(publicados, set(esquema["$defs"]) - {"comun"})

    def test_escribir_fuera_del_contrato_es_un_error(self):
        with tempfile.TemporaryDirectory() as carpeta, self.assertRaises(ValueError):
            eventos.anotar_evento(Path(carpeta), "tool.invoked", {"herramienta": "Bash", "coste": 1})


@unittest.skipUnless(shutil.which("node"), "hace falta Node")
class PruebasDeQueNodeYPythonCoinciden(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.entorno = {**os.environ, "CLAUDE_PROJECT_DIR": temporal.name}

    def _anotar_con_node(self, evento):
        ruta = json.dumps(str(RAIZ / "hooks" / "eventos.cjs"))
        codigo = f"const {{tipo, ...datos}} = {json.dumps(evento)}; require({ruta}).anotarEvento({{}}, tipo, datos)"
        subprocess.run(["node", "-e", codigo], env=self.entorno, check=True)
        archivo = self.raiz / eventos.EVENTOS
        escrito = archivo.exists()
        archivo.unlink(missing_ok=True)
        return escrito

    def test_los_mismos_eventos_valen_en_los_dos(self):
        for evento in VALIDOS + INVALIDOS:
            with self.subTest(evento=evento):
                self.assertEqual(self._anotar_con_node(evento), eventos.cumple_el_contrato(evento))

    def test_cada_evento_de_claude_code_se_traduce(self):
        for nombre, (datos, tipo) in ENTRADAS_DE_CLAUDE_CODE.items():
            entrada = json.dumps({"hook_event_name": nombre, "session_id": "s1", **datos})
            subprocess.run(["node", str(RAIZ / "hooks" / "registrar-evento.js")], input=entrada, env=self.entorno, encoding="utf-8", check=True)
            self.assertEqual(eventos.leer_eventos(self.raiz)[-1]["tipo"], tipo)


if __name__ == "__main__":
    unittest.main()
