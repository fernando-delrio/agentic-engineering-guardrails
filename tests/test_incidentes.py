"""Incidentes del arnés: rojo para proponer, verde y una persona para aceptar."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ_DEL_PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_DEL_PLUGIN / "scripts"))
import incidentes  # noqa: E402

PERSONA = "responsable"
REGLA = "No se edita una migración aplicada."


def borrador(comprobacion, **cambios):
    base = {"id": "editar-migracion", "que_paso": "El agente editó una migración.", "por_que_fallo_el_arnes": "La regla no estaba escrita."}
    return {**base, "comprobacion": comprobacion, **cambios}


def sobre_el_hook(comando, esperado):
    entrada = {"tool_name": "Bash", "tool_input": {"command": comando}}
    return {"tipo": "hook", "hook": "plugin:hooks/bloquear-git.js", "entrada": entrada, "esperado": esperado}


class ConProyecto(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.escribir_reglas("# Guía\n")

    def escribir_reglas(self, texto):
        (self.raiz / "AGENTS.md").write_text(texto, encoding="utf-8")

    def proponer_la_regla(self):
        comprobacion = {"tipo": "texto", "archivo": "AGENTS.md", "debe_contener": [REGLA]}
        return incidentes.proponer(self.raiz, borrador(comprobacion))


class PruebasDelCiclo(ConProyecto):
    def test_del_rojo_al_verde_y_a_la_suite(self):
        self.assertEqual(self.proponer_la_regla().codigo, incidentes.HECHO)
        self.assertIn("Sigue en rojo", incidentes.aceptar(self.raiz, "editar-migracion", PERSONA).mensaje)
        self.escribir_reglas(REGLA)
        self.assertEqual(incidentes.aceptar(self.raiz, "editar-migracion", PERSONA).codigo, incidentes.HECHO)
        self.assertEqual(incidentes.ejecutar(self.raiz).codigo, incidentes.HECHO)
        self.escribir_reglas("# Guía\n")
        self.assertEqual(incidentes.ejecutar(self.raiz).codigo, incidentes.NO_HECHO)

    def test_no_se_propone_lo_que_no_reproduce_el_fallo(self):
        self.escribir_reglas(REGLA)
        self.assertIn("No reproduce", self.proponer_la_regla().mensaje)
        self.assertEqual(incidentes.leer_incidentes(self.raiz), [])

    def test_un_propuesto_en_rojo_no_hace_fallar_la_suite(self):
        self.proponer_la_regla()
        self.assertEqual(incidentes.ejecutar(self.raiz).codigo, incidentes.HECHO)

    def test_sin_persona_no_entra(self):
        self.proponer_la_regla()
        self.escribir_reglas(REGLA)
        self.assertIn("Falta --persona", incidentes.aceptar(self.raiz, "editar-migracion", "").mensaje)

    def test_relajar_la_comprobacion_despues_de_aceptar_la_pone_en_rojo(self):
        self.proponer_la_regla()
        self.escribir_reglas(REGLA)
        incidentes.aceptar(self.raiz, "editar-migracion", PERSONA)
        ruta = self.raiz / incidentes.CARPETA / "editar-migracion.json"
        incidente = json.loads(ruta.read_text(encoding="utf-8"))
        incidente["comprobacion"]["debe_contener"] = []
        ruta.write_text(json.dumps(incidente), encoding="utf-8")
        self.assertIn("ha cambiado", incidentes.ejecutar(self.raiz).mensaje)

    def test_un_borrador_no_puede_declararse_aceptado(self):
        comprobacion = {"tipo": "texto", "archivo": "AGENTS.md", "debe_contener": [REGLA]}
        self.assertEqual(incidentes.proponer(self.raiz, borrador(comprobacion, estado="aceptado")).codigo, incidentes.NO_HECHO)

    def test_el_id_no_puede_salir_de_la_carpeta(self):
        comprobacion = {"tipo": "texto", "archivo": "AGENTS.md", "debe_contener": [REGLA]}
        self.assertIn("minúsculas", incidentes.proponer(self.raiz, borrador(comprobacion, id="../fuera")).mensaje)


@unittest.skipUnless(shutil.which("node"), "hace falta Node")
class PruebasConHooks(ConProyecto):
    def test_un_hook_que_bloquea_esta_en_verde(self):
        self.assertEqual(incidentes.que_falla(self.raiz, {"comprobacion": sobre_el_hook("git push", "bloquea")}), "")

    def test_un_hook_que_no_bloquea_lo_esperado_esta_en_rojo(self):
        self.assertIn("deja_pasar", incidentes.que_falla(self.raiz, {"comprobacion": sobre_el_hook("git status", "bloquea")}))

    def test_un_hook_que_revienta_no_cuenta_como_dejar_pasar(self):
        (self.raiz / "roto.js").write_text("throw new Error('roto')", encoding="utf-8")
        comprobacion = {**sobre_el_hook("ls", "deja_pasar"), "hook": "roto.js"}
        self.assertIn("error", incidentes.que_falla(self.raiz, {"comprobacion": comprobacion}))

    def test_probar_un_hook_no_ensucia_el_proyecto(self):
        incidentes.que_falla(self.raiz, {"comprobacion": sobre_el_hook("git push", "bloquea")})
        self.assertFalse((self.raiz / ".guardrails").exists())


class PruebasDeLaSuiteDelPlugin(unittest.TestCase):
    def test_los_incidentes_aceptados_del_plugin_estan_en_verde(self):
        respuesta = incidentes.ejecutar(RAIZ_DEL_PLUGIN)
        self.assertEqual(respuesta.codigo, incidentes.HECHO, respuesta.mensaje)


if __name__ == "__main__":
    unittest.main()
