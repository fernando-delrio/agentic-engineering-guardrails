"""Pruebas de escalera.py: en qué escalón está cada regla de AGENTS.md y qué se propone."""

import importlib.util
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

CARPETA_DE_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
ESPECIFICACION = importlib.util.spec_from_file_location("escalera", CARPETA_DE_SCRIPTS / "escalera.py")
escalera = importlib.util.module_from_spec(ESPECIFICACION)
ESPECIFICACION.loader.exec_module(escalera)

REGLA_CON_PRUEBA = "El webhook responde siempre en menos de un segundo (`backend/tests/test_webhook.py`)."
REGLA_CON_DOCUMENTO = "La arquitectura vigente está en `docs/4-tecnico/ARQUITECTURA.md` y se lee antes de tocar nada."
REGLA_SOLO_PROSA_ABSOLUTA = "No edites una migración que ya se aplicó en producción."
REGLA_SOLO_PROSA_SUAVE = "Prefiere nombres que se entienden por sí mismos al leerlos."
REGLA_MECANICA_LARGA = (
    "Una sola norma de estilo, con ejemplos y excepciones, que ESLint y Ruff hacen cumplir en cada cambio "
    "y que además se vigila desde la integración continua del proyecto."
)


class PruebasDeLosEscalones(unittest.TestCase):
    def test_una_regla_que_cita_una_prueba_es_mecanica(self):
        self.assertEqual(escalera.clasificar_escalon(REGLA_CON_PRUEBA), escalera.MECANICA)

    def test_una_regla_que_dice_que_otra_herramienta_la_hace_cumplir_es_mecanica(self):
        self.assertEqual(escalera.clasificar_escalon(REGLA_MECANICA_LARGA), escalera.MECANICA)

    def test_una_regla_que_solo_cita_un_documento_es_documentada(self):
        self.assertEqual(escalera.clasificar_escalon(REGLA_CON_DOCUMENTO), escalera.DOCUMENTADA)

    def test_una_regla_que_no_cita_nada_es_prosa(self):
        self.assertEqual(escalera.clasificar_escalon(REGLA_SOLO_PROSA_SUAVE), escalera.PROSA)

    def test_un_hook_o_un_linter_citados_cuentan_como_mecanicos(self):
        self.assertEqual(escalera.clasificar_escalon("Se vigila con `.githooks/pre-push` antes de entregar."), escalera.MECANICA)
        self.assertEqual(escalera.clasificar_escalon("Las reglas viven en `frontend/eslint.config.js` desde el inicio."), escalera.MECANICA)


class PruebasDeLasAcciones(unittest.TestCase):
    def test_una_regla_en_prosa_con_palabra_absoluta_se_propone_subirla(self):
        regla = escalera.describir_regla(REGLA_SOLO_PROSA_ABSOLUTA)
        self.assertEqual(regla.accion, escalera.SUBIR)

    def test_una_regla_en_prosa_sin_palabra_absoluta_no_se_toca(self):
        regla = escalera.describir_regla(REGLA_SOLO_PROSA_SUAVE)
        self.assertEqual(regla.accion, "")

    def test_una_regla_mecanica_y_larga_se_propone_recortarla(self):
        regla = escalera.describir_regla(REGLA_MECANICA_LARGA)
        self.assertEqual(regla.accion, escalera.RECORTAR)

    def test_una_regla_mecanica_y_corta_se_deja_como_esta(self):
        regla = escalera.describir_regla(REGLA_CON_PRUEBA)
        self.assertEqual(regla.accion, "")


class PruebasDeLaLecturaDelDocumento(unittest.TestCase):
    def _proyecto_con(self, contenido):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        raiz = Path(carpeta.name)
        if contenido is not None:
            (raiz / "AGENTS.md").write_text(contenido, encoding="utf-8")
        return raiz

    def test_sin_agents_md_no_hay_reglas(self):
        self.assertEqual(escalera.leer_reglas(self._proyecto_con(None)), [])

    def test_solo_se_leen_vinetas_largas_y_fuera_de_bloques_de_codigo(self):
        contenido = f"# Reglas\n\n- corta\n- {REGLA_SOLO_PROSA_ABSOLUTA}\n\n```\n- {REGLA_CON_PRUEBA}\n```\n"
        reglas = escalera.leer_reglas(self._proyecto_con(contenido))
        self.assertEqual([regla.texto for regla in reglas], [REGLA_SOLO_PROSA_ABSOLUTA])

    def test_las_cuentas_suman_todas_las_reglas(self):
        contenido = f"- {REGLA_CON_PRUEBA}\n- {REGLA_CON_DOCUMENTO}\n- {REGLA_SOLO_PROSA_SUAVE}\n"
        reglas = escalera.leer_reglas(self._proyecto_con(contenido))
        cuentas = escalera.contar_escalones(reglas)
        self.assertEqual(cuentas, {escalera.MECANICA: 1, escalera.DOCUMENTADA: 1, escalera.PROSA: 1})


class PruebasDelInforme(unittest.TestCase):
    def _informe(self, reglas):
        salida = io.StringIO()
        with redirect_stdout(salida):
            escalera.imprimir_escalera(reglas)
        return salida.getvalue()

    def test_el_informe_enseña_las_cuentas_y_las_candidatas(self):
        reglas = [escalera.describir_regla(REGLA_SOLO_PROSA_ABSOLUTA), escalera.describir_regla(REGLA_CON_PRUEBA)]
        informe = self._informe(reglas)
        self.assertIn("2 reglas: 1 mecánicas, 0 documentadas, 1 solo prosa.", informe)
        self.assertIn("Candidatas a subir", informe)
        self.assertNotIn("Candidatas a recortar", informe)

    def test_sin_reglas_el_informe_lo_dice(self):
        self.assertIn("no hay escalera que medir", self._informe([]))

    def test_salir_siempre_con_codigo_cero(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(escalera.main([carpeta.name]), 0)


if __name__ == "__main__":
    unittest.main()
