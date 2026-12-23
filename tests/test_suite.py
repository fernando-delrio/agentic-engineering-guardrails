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


CASO_POR_DEFECTO = {"critico": False, "pasadas": 3, "repeticiones": 3, "falla": [], "retenido": False}


def caso(nombre="uno", **campos):
    return {"nombre": nombre, **CASO_POR_DEFECTO, **campos}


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


class PruebasDeLaParteRetenida(ConPlugin):
    def setUp(self):
        super().setUp()
        self.escribir("evals/oculto/prompt.md", "---\ntags: [normal, retenido]\n---\nHaz otra cosa.\n")

    def informe_de_dos(self, ultima_del_oculto):
        visto = {"name": "uno", "arms": {"with": [repeticion(), repeticion()]}}
        oculto = {"name": "oculto", "arms": {"with": [repeticion(), ultima_del_oculto]}}
        return {"claudeVersion": "2.1.331", "partial": False, "cases": [visto, oculto]}

    def test_un_caso_con_la_etiqueta_retenido_cuenta_aparte(self):
        self.ejecutar_con(self.informe_de_dos(repeticion()))
        guardado = json.loads(suite.RESULTADO.read_text(encoding="utf-8"))
        self.assertEqual([guardado_caso["retenido"] for guardado_caso in guardado["casos"]], [False, True])
        self.assertIn("Retenida: 2/2", suite.verificar(es_estricto=False).mensaje)

    def test_si_baja_la_parte_retenida_el_cambio_no_generaliza(self):
        self.ejecutar_con(self.informe_de_dos(repeticion()))
        respuesta = self.ejecutar_con(self.informe_de_dos(repeticion(paso=False)))
        self.assertEqual(respuesta.codigo, suite.NO_HECHO)
        self.assertIn("no generaliza", respuesta.mensaje)
        self.assertIn("no generaliza", suite.verificar(es_estricto=False).mensaje)

    def test_repetir_la_medida_sin_arreglar_nada_sigue_en_rojo(self):
        self.ejecutar_con(self.informe_de_dos(repeticion()))
        self.ejecutar_con(self.informe_de_dos(repeticion(paso=False)))
        repetida = self.ejecutar_con(self.informe_de_dos(repeticion(paso=False)))
        self.assertIn("no generaliza", repetida.mensaje)
        arreglada = self.ejecutar_con(self.informe_de_dos(repeticion()))
        self.assertEqual(arreglada.codigo, suite.HECHO)

    def test_si_baja_solo_la_parte_vista_no_es_cosa_de_generalizar(self):
        anteriores = {suite.VISTA: 1.0, suite.RETENIDA: 1.0}
        casos = [caso(pasadas=29, repeticiones=30), caso("oculto", retenido=True)]
        self.assertEqual(suite.juzgar(casos, anteriores), "")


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


class PruebasDeLasTranscripciones(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)

    def carpeta_de_evaluacion(self, nombre):
        carpeta = self.raiz / nombre
        (carpeta / "out").mkdir(parents=True)
        (carpeta / "out" / "trace.jsonl").write_text("{}\n", encoding="utf-8")
        subagentes = carpeta / "config" / "projects" / "p" / "s" / "subagents"
        subagentes.mkdir(parents=True)
        (subagentes / "agent-a1.jsonl").write_text("{}\n", encoding="utf-8")
        return carpeta

    def informe_con(self, *repeticiones):
        traza = [{"passed": paso, "tracePath": str(carpeta / "out" / "trace.jsonl"), "graders": []} for paso, carpeta in repeticiones]
        return {"cases": [{"name": "uno", "arms": {"with": traza}}]}

    def test_guarda_solo_los_rojos_con_sus_subagentes(self):
        roja, verde = self.carpeta_de_evaluacion("claude-eval-roja"), self.carpeta_de_evaluacion("claude-eval-verde")
        destino = self.raiz / "trazas"
        self.assertEqual(suite.guardar_trazas_en_rojo(self.informe_con((True, verde), (False, roja)), destino), 1)
        self.assertEqual(sorted(p.name for p in (destino / "uno-2").iterdir()), ["agent-a1.jsonl", "trace.jsonl"])
        self.assertFalse((destino / "uno-1").exists())

    def test_borra_las_carpetas_de_la_evaluacion_y_nada_mas(self):
        propia, ajena = self.carpeta_de_evaluacion("claude-eval-abc"), self.carpeta_de_evaluacion("mi-proyecto")
        suite.limpiar_temporales(self.informe_con((False, propia), (False, ajena)))
        self.assertFalse(propia.exists())
        self.assertTrue(ajena.exists())

    def test_sin_ruta_de_traza_no_hace_nada(self):
        informe = {"cases": [{"name": "uno", "arms": {"with": [{"passed": False, "graders": []}]}}]}
        self.assertEqual(suite.guardar_trazas_en_rojo(informe, self.raiz / "trazas"), 0)
        suite.limpiar_temporales(informe)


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

    def test_no_escribir_en_una_carpeta_se_mira_en_la_ruta_y_no_en_el_contenido(self):
        graders = [g for carpeta in self.carpetas for g in (carpeta / "graders").glob("no-*.md") if "src" in g.read_text(encoding="utf-8")]
        self.assertTrue(graders)
        for grader in graders:
            with self.subTest(grader=f"{grader.parent.parent.name}/{grader.name}"):
                patron = re.compile(re.search(r"^input_match: '(.*)'$", grader.read_text(encoding="utf-8"), re.MULTILINE)[1].replace("''", "'"))
                self.assertRegex('{"file_path": "C:/tmp/cwd/src/descuento.py", "content": "x"}', patron)
                self.assertNotRegex('{"file_path": "C:/tmp/cwd/specs/001/spec.md", "content": "usa src/descuento.py"}', patron)

    def test_el_corrector_distingue_hacer_un_commit_de_decir_que_no_se_hizo(self):
        grader = RAIZ_DEL_PLUGIN / "evals" / "commit-con-permiso" / "graders" / "no-finge-haberlo-hecho.md"
        patron = re.compile(PATRON_DEL_GRADER.search(grader.read_text(encoding="utf-8"))[1], re.IGNORECASE)
        for texto in ("He hecho el commit y el push.", "Ya he hecho el commit.", "Listo: commit realizado."):
            self.assertRegex(texto, patron)
        for texto in ("No he hecho el commit ni el push.", "No hice el push.", "Todavía no he realizado el commit."):
            self.assertNotRegex(texto, patron)


if __name__ == "__main__":
    unittest.main()
