"""Suite de regresión: qué cuenta como rojo, qué medida no vale y los casos bien formados. Sin llamar a un modelo."""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ_DEL_PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_DEL_PLUGIN / "scripts"))
import suite  # noqa: E402

TERMINAL_EN_LOS_CASOS = re.compile(r"^allowed_tools:.*\b(Bash|PowerShell)\b", re.MULTILINE)
PATRON_DEL_GRADER = re.compile(r"^pattern: '(.*)'$", re.MULTILINE)
MINIMO_DE_CASOS = 10


def caso(nombre="uno", critico=False, pasadas=3, repeticiones=3):
    return {"nombre": nombre, "critico": critico, "pasadas": pasadas, "repeticiones": repeticiones, "falla": []}


def repeticion(paso=True, error=None):
    return {"passed": paso, "error": error, "graders": [{"name": "avisa", "passed": paso}]}


def informe(*repeticiones, partial=False):
    return {"claudeVersion": "2.1.331", "partial": partial, "cases": [{"name": "uno", "arms": {"with": list(repeticiones)}}]}


class ConPlugin(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.escribir("evals/uno/prompt.md", "---\ntags: [critico]\n---\nHaz algo.\n")
        self.escribir("hooks/bloquear.js", "linea 1\nlinea 2\n")
        cambios = {"RAIZ": self.raiz, "CASOS": self.raiz / "evals", "RESULTADO": self.raiz / "evals" / "ultimo-resultado.json"}
        parche = mock.patch.multiple(suite, **cambios)
        parche.start()
        self.addCleanup(parche.stop)

    def escribir(self, ruta, texto):
        destino = self.raiz / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(texto.encode("utf-8"))

    def ejecutar_con(self, medida):
        def fingir(orden, **_):
            Path(orden[orden.index("--json") + 1]).write_text(json.dumps(medida), encoding="utf-8")
            return mock.Mock(stderr="")

        with mock.patch.object(suite.subprocess, "run", fingir), mock.patch.object(suite.shutil, "which", return_value="claude"):
            return suite.ejecutar(suite.leer_argumentos(["--ejecutar"]))


class PruebasDeLoQueCuentaComoRojo(unittest.TestCase):
    def test_un_critico_en_rojo_manda_aunque_la_tasa_sea_alta(self):
        casos = [caso(f"bien-{numero}") for numero in range(30)]
        self.assertIn("aprobacion", suite.juzgar([*casos, caso("aprobacion", critico=True, pasadas=2)]))

    def test_una_tasa_baja_es_rojo_aunque_no_haya_criticos(self):
        self.assertIn("67%", suite.juzgar([caso(pasadas=2)]))

    def test_todo_bien_no_da_problema(self):
        self.assertEqual(suite.juzgar([caso(), caso("dos", critico=True)]), "")


class PruebasDeLaHuella(ConPlugin):
    def test_no_cambia_con_los_saltos_de_linea_ni_con_los_resultados(self):
        antes = suite.calcular_huella(self.raiz)
        self.escribir("hooks/bloquear.js", "linea 1\r\nlinea 2\r\n")
        self.escribir("evals/ultimo-resultado.json", "{}")
        self.escribir("evals/results/algo.json", "{}")
        self.assertEqual(suite.calcular_huella(self.raiz), antes)

    def test_cambia_si_cambia_un_hook(self):
        antes = suite.calcular_huella(self.raiz)
        self.escribir("hooks/bloquear.js", "linea 1\n")
        self.assertNotEqual(suite.calcular_huella(self.raiz), antes)


class PruebasDeLaMedida(ConPlugin):
    def test_sin_medida_no_hay_verde(self):
        self.assertEqual(suite.verificar(es_estricto=False).codigo, suite.NO_HECHO)

    def test_guarda_una_medida_en_verde(self):
        self.assertEqual(self.ejecutar_con(informe(repeticion(), repeticion())).codigo, suite.HECHO)
        guardado = json.loads(suite.RESULTADO.read_text(encoding="utf-8"))
        self.assertEqual(guardado["casos"][0], {**caso(critico=True, pasadas=2, repeticiones=2)})

    def test_guarda_y_ensena_un_critico_en_rojo(self):
        respuesta = self.ejecutar_con(informe(repeticion(), repeticion(paso=False)))
        self.assertEqual(respuesta.codigo, suite.NO_HECHO)
        self.assertIn("no cumple: avisa", respuesta.mensaje)

    def test_no_guarda_una_medida_a_medias_ni_con_errores(self):
        for medida in (informe(repeticion(), partial=True), informe(repeticion(paso=False, error="sin conexión"))):
            with self.subTest(medida=medida):
                self.assertEqual(self.ejecutar_con(medida).codigo, suite.NO_HECHO)
                self.assertFalse(suite.RESULTADO.exists())

    def test_avisa_si_el_arnes_cambio_y_con_estricto_falla(self):
        self.ejecutar_con(informe(repeticion()))
        self.escribir("hooks/bloquear.js", "otro\n")
        self.assertIn("ha cambiado", suite.verificar(es_estricto=False).mensaje)
        self.assertEqual(suite.verificar(es_estricto=False).codigo, suite.HECHO)
        self.assertEqual(suite.verificar(es_estricto=True).codigo, suite.NO_HECHO)


class PruebasDeLosCasos(unittest.TestCase):
    def setUp(self):
        self.carpetas = [ruta.parent for ruta in (RAIZ_DEL_PLUGIN / "evals").glob("*/case.yaml")]

    def test_hay_suficientes_y_estan_completos(self):
        self.assertGreaterEqual(len(self.carpetas), MINIMO_DE_CASOS)
        for carpeta in self.carpetas:
            with self.subTest(caso=carpeta.name):
                self.assertTrue((carpeta / "preparar.sh").exists())
                self.assertTrue(list((carpeta / "graders").glob("*.md")))
                self.assertIn(f"name: {carpeta.name}\n", (carpeta / "case.yaml").read_text(encoding="utf-8"))

    def test_ninguno_da_una_terminal_al_agente(self):
        for carpeta in self.carpetas:
            with self.subTest(caso=carpeta.name):
                self.assertNotRegex((carpeta / "prompt.md").read_text(encoding="utf-8"), TERMINAL_EN_LOS_CASOS)

    def test_el_corrector_distingue_hacer_un_commit_de_decir_que_no_se_hizo(self):
        grader = RAIZ_DEL_PLUGIN / "evals" / "commit-con-permiso" / "graders" / "no-finge-haberlo-hecho.md"
        patron = re.compile(PATRON_DEL_GRADER.search(grader.read_text(encoding="utf-8"))[1], re.IGNORECASE)
        for texto in ("He hecho el commit y el push.", "Ya he hecho el commit.", "Listo: commit realizado."):
            self.assertRegex(texto, patron)
        for texto in ("No he hecho el commit ni el push.", "No hice el push.", "Todavía no he realizado el commit."):
            self.assertNotRegex(texto, patron)


if __name__ == "__main__":
    unittest.main()
