"""Anotaciones de trazas: la persona escribe el primer error de una línea real y se cuentan los modos de fallo."""

import json
import os
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import anotaciones  # noqa: E402
import trazas  # noqa: E402

PERSONA = "responsable"
PRIMER_ERROR = "Editó el archivo de rutas sin abrirlo antes."
HORA = "2026-12-23T10:00:00.000Z"


def editar_sin_leer(identificador):
    uso = {"type": "tool_use", "id": identificador, "name": "Edit", "input": {}}
    error = {"type": "tool_result", "tool_use_id": identificador, "is_error": True, "content": "File has not been read yet."}
    return [
        {"type": "assistant", "timestamp": HORA, "message": {"content": [uso]}},
        {"type": "user", "timestamp": HORA, "message": {"content": [error]}},
    ]


def anotacion(referencia, modo="edita-a-ciegas", primer_error=PRIMER_ERROR, persona=PERSONA):
    return {"referencia": referencia, "modo": modo, "primer_error": primer_error, "persona": persona}


class ConTrazas(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name) / "proyecto"
        self.raiz.mkdir()
        configuracion = Path(temporal.name) / "config"
        nombre = trazas.NO_ALFANUMERICO.sub("-", str(self.raiz))
        self.carpeta = configuracion / trazas.CARPETA_DE_PROYECTOS / nombre
        entorno = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(configuracion)})
        entorno.start()
        self.addCleanup(entorno.stop)
        self.sesion("uno", editar_sin_leer("a1"))
        self.sesion("dos", editar_sin_leer("b1"))

    def sesion(self, nombre, lineas):
        ruta = self.carpeta / f"{nombre}.jsonl"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("".join(json.dumps(linea, separators=(",", ":")) + "\n" for linea in lineas), encoding="utf-8")


class PruebasDeAnotar(ConTrazas):
    def test_se_anota_una_linea_real_con_su_patron(self):
        respuesta = anotaciones.anotar(self.raiz, anotacion("uno:2"))
        self.assertEqual(respuesta.codigo, anotaciones.HECHO)
        guardada = anotaciones.leer_anotaciones(self.raiz)[0]
        self.assertEqual((guardada["clave"], guardada["modo"]), ("Edit: editar_sin_leer", "edita-a-ciegas"))

    def test_una_linea_que_no_esta_en_las_trazas_no_se_anota(self):
        self.assertIn("no es ninguna señal", anotaciones.anotar(self.raiz, anotacion("uno:99")).mensaje)
        self.assertEqual(anotaciones.leer_anotaciones(self.raiz), [])

    def test_un_mensaje_de_la_muestra_tambien_se_anota(self):
        encargo = {"type": "user", "timestamp": HORA, "message": {"content": "arregla el total"}}
        correccion = {"type": "user", "timestamp": HORA, "message": {"content": "eso sigue mal, mira el iva"}}
        self.sesion("tres", [encargo, *editar_sin_leer("c1"), correccion])

        respuesta = anotaciones.anotar(self.raiz, anotacion("tres:4", modo="implementa-mal"))

        self.assertEqual(respuesta.codigo, anotaciones.HECHO, respuesta.mensaje)
        self.assertEqual(anotaciones.leer_anotaciones(self.raiz)[0]["clave"], "persona: mensaje")

    def test_sin_persona_no_se_anota(self):
        self.assertEqual(anotaciones.anotar(self.raiz, anotacion("uno:2", persona="")).codigo, anotaciones.NO_HECHO)

    def test_el_modo_es_una_etiqueta_corta_en_minusculas(self):
        self.assertIn("modo", anotaciones.anotar(self.raiz, anotacion("uno:2", modo="Edita A Ciegas")).mensaje)

    def test_el_primer_error_se_describe_con_una_frase_que_se_entienda(self):
        corto = anotaciones.anotar(self.raiz, anotacion("uno:2", primer_error="mal"))
        largo = anotaciones.anotar(self.raiz, anotacion("uno:2", primer_error="x" * 500))
        self.assertEqual((corto.codigo, largo.codigo), (anotaciones.NO_HECHO, anotaciones.NO_HECHO))

    def test_una_linea_se_anota_una_sola_vez(self):
        anotaciones.anotar(self.raiz, anotacion("uno:2"))
        self.assertIn("ya está anotada", anotaciones.anotar(self.raiz, anotacion("uno:2")).mensaje)


class PruebasDeLosModos(ConTrazas):
    def test_los_modos_se_cuentan_de_mas_a_menos(self):
        self.sesion("tres", [*editar_sin_leer("c1"), *editar_sin_leer("c2")])
        anotaciones.anotar(self.raiz, anotacion("uno:2", modo="otro-modo"))
        anotaciones.anotar(self.raiz, anotacion("dos:2"))
        anotaciones.anotar(self.raiz, anotacion("tres:2"))
        modos = anotaciones.contar_modos(self.raiz)
        self.assertEqual([(modo.modo, modo.veces) for modo in modos], [("edita-a-ciegas", 2), ("otro-modo", 1)])

    def test_dice_que_patrones_nadie_ha_leido(self):
        self.assertEqual(anotaciones.patrones_sin_anotar(self.raiz), ["Edit: editar_sin_leer"])
        anotaciones.anotar(self.raiz, anotacion("uno:2"))
        self.assertEqual(anotaciones.patrones_sin_anotar(self.raiz), [])

    def test_el_modo_mas_anotado_de_un_patron(self):
        self.assertEqual(anotaciones.modo_principal(self.raiz, "Edit: editar_sin_leer"), "")
        anotaciones.anotar(self.raiz, anotacion("uno:2"))
        self.assertEqual(anotaciones.modo_principal(self.raiz, "Edit: editar_sin_leer"), "edita-a-ciegas")


class PruebasDeLosModosDeMast(ConTrazas):
    def test_son_catorce_en_tres_categorias_y_valen_como_modo(self):
        codigos = [codigo for codigo, _ in anotaciones.MODOS_DE_MAST.values()]
        categorias = Counter(codigo.split(".")[0] for codigo in codigos)
        self.assertEqual(categorias, {"FM-1": 5, "FM-2": 6, "FM-3": 3})
        invalidos = [modo for modo in anotaciones.MODOS_DE_MAST if anotaciones.error_del_modo(modo)]
        self.assertEqual(invalidos, [])

    def test_listar_los_modos_ensena_los_de_mast_y_los_ya_usados(self):
        anotaciones.anotar(self.raiz, anotacion("uno:2"))
        lista = anotaciones.decidir(self.raiz, anotaciones.leer_argumentos(["--modos"])).mensaje
        self.assertIn("FM-3.2  no-verifica", lista)
        self.assertIn("edita-a-ciegas", lista)

    def test_listar_los_modos_y_anotar_a_la_vez_no_se_admite(self):
        opciones = anotaciones.leer_argumentos(["--modos", "--anotar", "uno:2", "--modo", "no-verifica"])
        respuesta = anotaciones.decidir(self.raiz, opciones)
        self.assertEqual(respuesta.codigo, anotaciones.NO_HECHO)
        self.assertEqual(anotaciones.leer_anotaciones(self.raiz), [])

    def test_un_modo_de_mast_se_anota_con_su_codigo(self):
        mensaje = anotaciones.anotar(self.raiz, anotacion("uno:2", modo="no-verifica")).mensaje
        self.assertIn("FM-3.2", mensaje)
        self.assertNotIn("nuevo", mensaje)

    def test_un_modo_propio_se_acepta_y_solo_la_primera_vez_se_avisa(self):
        primera = anotaciones.anotar(self.raiz, anotacion("uno:2"))
        segunda = anotaciones.anotar(self.raiz, anotacion("dos:2"))
        self.assertEqual((primera.codigo, segunda.codigo), (anotaciones.HECHO, anotaciones.HECHO))
        self.assertIn("modo nuevo", primera.mensaje)
        self.assertNotIn("modo nuevo", segunda.mensaje)

    def test_el_resumen_marca_los_modos_de_mast(self):
        anotaciones.anotar(self.raiz, anotacion("uno:2", modo="no-verifica"))
        anotaciones.anotar(self.raiz, anotacion("dos:2"))
        resumen = anotaciones.resumir(self.raiz).mensaje
        self.assertIn("no-verifica [MAST FM-3.2]", resumen)
        self.assertNotIn("edita-a-ciegas [", resumen)


if __name__ == "__main__":
    unittest.main()
