"""Hook lecciones: al empezar la sesión, los modos de fallo que anotó la persona entran como contexto, y solo los recientes."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

RAIZ_DEL_PLUGIN = Path(__file__).resolve().parents[1]
HAY_NODE = shutil.which("node") is not None
DIA = 24 * 60 * 60
MILISEGUNDOS = 1000


def anotacion(modo, primer_error, dias_atras=1):
    ts = int((time.time() - dias_atras * DIA) * MILISEGUNDOS)
    return {"ts": ts, "clave": "Edit: editar_sin_leer", "referencia": "uno:2", "modo": modo, "primer_error": primer_error, "persona": "responsable"}


@unittest.skipUnless(HAY_NODE, "hace falta Node para probar los hooks")
class PruebasDelHookDeLecciones(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)

    def escribir(self, lineas):
        ruta = self.raiz / ".guardrails" / "anotaciones.jsonl"
        ruta.parent.mkdir(exist_ok=True)
        ruta.write_text("".join(f"{linea}\n" for linea in lineas), encoding="utf-8")

    def ejecutar(self):
        entrada = {"hook_event_name": "SessionStart", "session_id": "s1", "source": "startup", "cwd": str(self.raiz)}
        proceso = subprocess.run(
            ["node", str(RAIZ_DEL_PLUGIN / "hooks" / "lecciones.js")],
            input=json.dumps(entrada),
            capture_output=True,
            encoding="utf-8",
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.raiz)},
            timeout=20,
        )
        self.assertEqual(proceso.returncode, 0, proceso.stderr)
        return proceso.stdout

    def contexto(self):
        salida = json.loads(self.ejecutar())
        self.assertEqual(salida["hookSpecificOutput"]["hookEventName"], "SessionStart")
        return salida["hookSpecificOutput"]["additionalContext"]

    def test_sin_anotaciones_no_dice_nada(self):
        self.assertEqual(self.ejecutar(), "")

    def test_los_modos_mas_repetidos_primero_con_su_ultima_frase(self):
        self.escribir([
            json.dumps(anotacion("usa-una-ruta-que-no-existe", "Buscó en frontend/ y el proyecto no tiene esa carpeta.")),
            json.dumps(anotacion("edita-a-ciegas", "Editó rutas.py sin abrirlo antes.", dias_atras=3)),
            json.dumps(anotacion("edita-a-ciegas", "Editó el modelo sin leer la migración.", dias_atras=2)),
        ])
        texto = self.contexto()
        self.assertLess(texto.index("edita-a-ciegas"), texto.index("usa-una-ruta-que-no-existe"))
        self.assertIn("2 veces", texto)
        self.assertIn("Editó el modelo sin leer la migración.", texto)
        self.assertNotIn("Editó rutas.py sin abrirlo antes.", texto)

    def test_lo_viejo_no_entra(self):
        self.escribir([json.dumps(anotacion("edita-a-ciegas", "Editó rutas.py sin abrirlo antes.", dias_atras=45))])
        self.assertEqual(self.ejecutar(), "")

    def test_como_mucho_tres_modos(self):
        self.escribir([json.dumps(anotacion(f"modo-{numero}", "Una frase de error de prueba.")) for numero in range(5)])
        self.assertEqual(self.contexto().count("modo-"), 3)

    def test_una_linea_rota_o_una_frase_larguisima_no_lo_rompen(self):
        self.escribir(["{roto", json.dumps(anotacion("edita-a-ciegas", "x" * 5000))])
        self.assertLess(len(self.contexto()), 1000)


if __name__ == "__main__":
    unittest.main()
