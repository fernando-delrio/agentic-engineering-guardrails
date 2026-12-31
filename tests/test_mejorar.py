"""Pruebas de mejorar.py: qué propone, quién lo aprueba y cuándo se conserva un cambio."""

import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mejorar  # noqa: E402

PERSONA = "responsable"
REGLA_EN_PROSA = "- No edites una migración que ya se aplicó en producción.\n"
REGLA_CON_PRUEBA = "- Las migraciones aplicadas no se editan (`tests/test_suma.py`).\n"
PRUEBA_BUENA = "from suma import sumar\n\n\ndef test_suma():\n    assert sumar(2, 3) == 5\n"
PRUEBA_QUE_NO_PROTEGE = "def test_suma():\n    assert True\n"
FALLO = "## 21/12/2026 — la suma restaba\n\n**Comprobación:** {comprobacion}\n"
CITA = "`tests/test_suma.py::test_suma`"
ROMPE = "\n**Rompe:** en `suma.py` cambiar `a + b` por `a - b`\n"
ORDEN = {"ejecutar": {"py": f'"{Path(sys.executable).as_posix()}" ejecutor.py {{refs}}'}}
# Hace de pytest con la biblioteca estándar: importa el archivo citado y llama a la prueba.
EJECUTOR = (
    "import runpy, sys\n"
    "sys.path.insert(0, '.')\n"
    "archivo, _, prueba = sys.argv[1].partition('::')\n"
    "runpy.run_path(archivo)[prueba]()\n"
)


class ConProyecto(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.escribir("AGENTS.md", "# Guía\n")
        self.escribir("suma.py", "def sumar(a, b):\n    return a + b\n")
        self.escribir("ejecutor.py", EJECUTOR)
        self.escribir("tests/test_suma.py", PRUEBA_BUENA)
        self.escribir(".guardrails/config.json", json.dumps(ORDEN))

    def escribir(self, relativa, contenido):
        ruta = self.raiz / relativa
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(contenido, encoding="utf-8")

    def de_origen(self, origen):
        return [m for m in mejorar.detectar(self.raiz, mejorar.leer_registro(self.raiz)) if m.origen == origen]

    def empezar_la_primera(self, origen):
        mejora = self.de_origen(origen)[0]
        self.assertEqual(mejorar.empezar(self.raiz, mejora.id, PERSONA).codigo, mejorar.HECHO)
        return mejora

    def apuntar_eventos(self, eventos):
        ruta = self.raiz / ".guardrails" / "eventos.jsonl"
        with ruta.open("a", encoding="utf-8") as archivo:
            archivo.writelines(json.dumps(evento) + "\n" for evento in eventos)


def bloqueo(segundos=0):
    ts = int((time.time() + segundos) * 1000)
    return {"v": 1, "ts": ts, "tipo": "tool.blocked", "agente": "principal", "agente_id": "", "sesion": "s0", "herramienta": "Bash", "regla": "git.push"}


class PruebasDeLoQueDetecta(ConProyecto):
    def test_un_fallo_pendiente_se_propone(self):
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion="pendiente"))
        self.assertEqual([m.clave for m in self.de_origen(mejorar.PENDIENTE)], ["21/12/2026 — la suma restaba"])

    def test_una_prueba_sin_rompe_se_propone_y_con_rompe_ya_no(self):
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion=CITA))
        self.assertEqual(len(self.de_origen(mejorar.DEMOSTRAR)), 1)
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion=CITA) + ROMPE)
        self.assertEqual(self.de_origen(mejorar.DEMOSTRAR), [])

    def test_solo_los_bloqueos_repetidos_son_una_senal(self):
        self.apuntar_eventos([bloqueo(-9), bloqueo(-8)])
        self.assertEqual(self.de_origen(mejorar.BLOQUEO), [])
        self.apuntar_eventos([bloqueo(-7)])
        self.assertEqual(self.de_origen(mejorar.BLOQUEO)[0].detalle, "3 veces")

    def test_los_controles_en_fallo_van_antes_que_las_reglas(self):
        self.escribir("AGENTS.md", REGLA_EN_PROSA)
        origenes = [m.origen for m in mejorar.detectar(self.raiz, [])]
        self.assertEqual((origenes[0], origenes[-1]), (mejorar.CONTROL, mejorar.REGLA))


class PruebasDeLaPuertaHumana(ConProyecto):
    def setUp(self):
        super().setUp()
        self.escribir("AGENTS.md", REGLA_EN_PROSA)
        self.mejora = self.de_origen(mejorar.REGLA)[0]

    def test_sin_persona_no_empieza_ni_se_anota_nada(self):
        self.assertEqual(mejorar.empezar(self.raiz, self.mejora.id, "").codigo, mejorar.NO_HECHO)
        self.assertEqual(mejorar.leer_registro(self.raiz), [])

    def test_solo_hay_una_mejora_abierta_cada_vez(self):
        mejorar.empezar(self.raiz, self.mejora.id, PERSONA)
        self.assertEqual(mejorar.empezar(self.raiz, self.mejora.id, PERSONA).codigo, mejorar.NO_HECHO)

    def test_lo_descartado_no_se_vuelve_a_proponer(self):
        decision = {"persona": PERSONA, "motivo": "la vigila el servidor"}
        self.assertEqual(mejorar.descartar(self.raiz, self.mejora.id, decision).codigo, mejorar.HECHO)
        self.assertEqual(self.de_origen(mejorar.REGLA), [])

    def test_descartar_exige_un_motivo(self):
        decision = {"persona": PERSONA, "motivo": "no"}
        self.assertEqual(mejorar.descartar(self.raiz, self.mejora.id, decision).codigo, mejorar.NO_HECHO)


class PruebasDeLoQueSeConserva(ConProyecto):
    def test_una_regla_convertida_en_prueba_se_conserva(self):
        self.escribir("AGENTS.md", REGLA_EN_PROSA)
        self.empezar_la_primera(mejorar.REGLA)
        self.assertIn("la señal sigue ahí", mejorar.cerrar(self.raiz).mensaje)
        self.escribir("AGENTS.md", REGLA_CON_PRUEBA)
        self.assertEqual(mejorar.cerrar(self.raiz).codigo, mejorar.HECHO)

    def test_borrar_la_regla_no_cuenta_como_mejora(self):
        self.escribir("AGENTS.md", REGLA_EN_PROSA)
        self.empezar_la_primera(mejorar.REGLA)
        self.escribir("AGENTS.md", "# Guía\n")
        self.assertIn("mecanicas no ha subido", mejorar.cerrar(self.raiz).mensaje)

    def test_borrar_el_fallo_del_registro_no_se_conserva_y_se_recuerda(self):
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion="pendiente"))
        mejora = self.empezar_la_primera(mejorar.PENDIENTE)
        self.escribir("ERRORES_APRENDIDOS.md", "")
        self.assertIn("baja fallos", mejorar.cerrar(self.raiz).mensaje)
        ultima = mejorar.leer_registro(self.raiz)[-1]
        self.assertEqual((ultima["id"], ultima["accion"]), (mejora.id, mejorar.NO_CONSERVADA))

    def test_declararlo_no_automatizable_no_cuenta_como_mejora(self):
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion="pendiente"))
        self.empezar_la_primera(mejorar.PENDIENTE)
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion="no automatizable — es muy difícil"))
        self.assertIn("con_comprobacion no ha subido", mejorar.cerrar(self.raiz).mensaje)

    def test_un_bloqueo_se_mide_con_sesiones_nuevas(self):
        self.apuntar_eventos([bloqueo(-9), bloqueo(-8), bloqueo(-7)])
        self.empezar_la_primera(mejorar.BLOQUEO)
        self.assertIn("0 de 3 sesiones", mejorar.cerrar(self.raiz).mensaje)
        self.apuntar_eventos([{"v": 1, "ts": bloqueo(60)["ts"], "tipo": "session.end", "agente": "principal", "agente_id": "", "sesion": f"s{n}"} for n in range(3)])
        self.assertEqual(mejorar.cerrar(self.raiz).codigo, mejorar.HECHO)

    def test_un_bloqueo_que_vuelve_no_se_cierra(self):
        self.apuntar_eventos([bloqueo(-9), bloqueo(-8), bloqueo(-7)])
        self.empezar_la_primera(mejorar.BLOQUEO)
        self.apuntar_eventos([bloqueo(60)])
        self.assertIn("ha vuelto a pasar", mejorar.cerrar(self.raiz).mensaje)


class PruebasConIncidentes(ConProyecto):
    def setUp(self):
        super().setUp()
        comprobacion = {"tipo": "texto", "archivo": "AGENTS.md", "debe_contener": ["regla nueva"]}
        borrador = {"id": "sin-regla", "que_paso": "x", "por_que_fallo_el_arnes": "y", "comprobacion": comprobacion}
        mejorar.incidentes.proponer(self.raiz, borrador)

    def test_se_cierra_cuando_una_persona_lo_acepta(self):
        self.empezar_la_primera(mejorar.INCIDENTE)
        self.escribir("AGENTS.md", "regla nueva\n")
        self.assertIn("la señal sigue ahí", mejorar.cerrar(self.raiz).mensaje)
        mejorar.incidentes.aceptar(self.raiz, "sin-regla", PERSONA)
        self.assertEqual(mejorar.cerrar(self.raiz).codigo, mejorar.HECHO)

    def test_borrar_el_incidente_no_se_conserva(self):
        self.empezar_la_primera(mejorar.INCIDENTE)
        (self.raiz / mejorar.incidentes.CARPETA / "sin-regla.json").unlink()
        self.assertIn("baja incidentes", mejorar.cerrar(self.raiz).mensaje)


class PruebasQueEjecutanDeVerdad(ConProyecto):
    def _demostrar_con(self, prueba):
        self.escribir("tests/test_suma.py", prueba)
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion=CITA))
        self.empezar_la_primera(mejorar.DEMOSTRAR)
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion=CITA) + ROMPE)
        return mejorar.cerrar(self.raiz)

    def test_una_prueba_que_detecta_el_fallo_se_conserva(self):
        self.assertEqual(self._demostrar_con(PRUEBA_BUENA).codigo, mejorar.HECHO)

    def test_una_prueba_que_no_protege_no_se_cierra(self):
        self.assertIn("no_detecta", self._demostrar_con(PRUEBA_QUE_NO_PROTEGE).mensaje)

    def test_un_pendiente_solo_se_cierra_si_su_prueba_pasa(self):
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion="pendiente"))
        self.empezar_la_primera(mejorar.PENDIENTE)
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion=CITA))
        self.escribir("tests/test_suma.py", "def test_suma():\n    assert False\n")
        self.assertIn("no pasa", mejorar.cerrar(self.raiz).mensaje)
        self.escribir("tests/test_suma.py", PRUEBA_BUENA)
        self.assertEqual(mejorar.cerrar(self.raiz).codigo, mejorar.HECHO)

    def test_romper_deja_el_archivo_identico_byte_a_byte(self):
        original = b"def sumar(a, b):\n    return a + b\n"
        (self.raiz / "suma.py").write_bytes(original)
        self._demostrar_con(PRUEBA_BUENA)
        self.assertEqual((self.raiz / "suma.py").read_bytes(), original)

    def test_un_pendiente_no_se_cierra_con_una_prueba_saltada(self):
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion="pendiente"))
        self.empezar_la_primera(mejorar.PENDIENTE)
        self.escribir("ERRORES_APRENDIDOS.md", FALLO.format(comprobacion=CITA))
        self.escribir("tests/test_suma.py", "def test_suma():\n    print('1 skipped in 0.01s')\n")

        self.assertIn("saltada", mejorar.cerrar(self.raiz).mensaje)


def hora_iso(segundos):
    return datetime.fromtimestamp(time.time() + segundos, timezone.utc).isoformat().replace("+00:00", "Z")


def editar_sin_leer(identificador, segundos):
    uso = {"type": "tool_use", "id": identificador, "name": "Edit", "input": {}}
    error = {"type": "tool_result", "tool_use_id": identificador, "is_error": True, "content": "File has not been read yet."}
    hora = hora_iso(segundos)
    return [
        {"type": "assistant", "timestamp": hora, "message": {"content": [uso]}},
        {"type": "user", "timestamp": hora, "message": {"content": [error]}},
    ]


class PruebasConTrazas(ConProyecto):
    def setUp(self):
        super().setUp()
        configuracion = tempfile.TemporaryDirectory()
        self.addCleanup(configuracion.cleanup)
        nombre = mejorar.trazas.NO_ALFANUMERICO.sub("-", str(self.raiz))
        self.carpeta = Path(configuracion.name) / mejorar.trazas.CARPETA_DE_PROYECTOS / nombre
        entorno = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": configuracion.name})
        entorno.start()
        self.addCleanup(entorno.stop)

    def sesion(self, nombre, lineas, segundos=-60):
        ruta = self.carpeta / f"{nombre}.jsonl"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("".join(json.dumps(linea, separators=(",", ":")) + "\n" for linea in lineas), encoding="utf-8")
        momento = time.time() + segundos
        os.utime(ruta, (momento, momento))

    def test_un_fallo_que_se_repite_en_las_trazas_se_propone(self):
        self.sesion("uno", editar_sin_leer("a1", -90))
        self.assertEqual(self.de_origen(mejorar.TRAZA), [])
        self.sesion("dos", editar_sin_leer("b1", -80))
        mejora = self.de_origen(mejorar.TRAZA)[0]
        self.assertEqual(mejora.clave, "Edit: editar_sin_leer")
        self.assertIn("2 veces en 2 sesiones", mejora.detalle)

    def test_la_mejora_dice_si_alguien_ha_leido_el_patron_y_que_modo_anoto(self):
        self.sesion("uno", editar_sin_leer("a1", -90))
        self.sesion("dos", editar_sin_leer("b1", -80))
        self.assertIn("nadie ha leído", self.de_origen(mejorar.TRAZA)[0].detalle)
        anotacion = {"referencia": "uno:2", "modo": "edita-a-ciegas", "primer_error": "Editó sin abrir el archivo.", "persona": PERSONA}
        self.assertEqual(mejorar.anotaciones.anotar(self.raiz, anotacion).codigo, mejorar.HECHO)
        self.assertIn("modo anotado: edita-a-ciegas", self.de_origen(mejorar.TRAZA)[0].detalle)

    def test_los_rojos_del_producto_no_pasan_al_ciclo_del_arnes(self):
        uso = {"type": "tool_use", "id": "a1", "name": "Bash", "input": {}}
        error = {"type": "tool_result", "tool_use_id": "a1", "is_error": True, "content": "Exit code 1"}
        rojo = [{"type": "assistant", "message": {"content": [uso]}}, {"type": "user", "message": {"content": [error]}}]
        self.sesion("uno", rojo)
        self.sesion("dos", rojo)
        self.assertEqual(self.de_origen(mejorar.TRAZA), [])

    def test_una_traza_se_cierra_con_tres_sesiones_nuevas_sin_que_vuelva(self):
        self.sesion("uno", editar_sin_leer("a1", -90))
        self.sesion("dos", editar_sin_leer("b1", -80))
        self.empezar_la_primera(mejorar.TRAZA)
        self.assertIn("0 de 3 sesiones", mejorar.cerrar(self.raiz).mensaje)
        for nombre in ("tres", "cuatro", "cinco"):
            self.sesion(nombre, [{"type": "user", "timestamp": hora_iso(60), "message": {"content": "hola"}}], segundos=60)
        self.assertEqual(mejorar.cerrar(self.raiz).codigo, mejorar.HECHO)

    def test_una_traza_que_vuelve_no_se_cierra(self):
        self.sesion("uno", editar_sin_leer("a1", -90))
        self.sesion("dos", editar_sin_leer("b1", -80))
        self.empezar_la_primera(mejorar.TRAZA)
        self.sesion("tres", editar_sin_leer("c1", 60), segundos=60)
        self.assertIn("ha vuelto a pasar", mejorar.cerrar(self.raiz).mensaje)


if __name__ == "__main__":
    unittest.main()
