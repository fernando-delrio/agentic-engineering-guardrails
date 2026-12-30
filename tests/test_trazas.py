"""Revisión de trazas: clasifica con una lista cerrada, agrupa lo que se repite y no saca nada del contenido."""

import ctypes
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ_DEL_PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_DEL_PLUGIN / "scripts"))
import trazas  # noqa: E402

SECRETO = "CLAVE_QUE_NO_SALE"
HORA = "2026-12-23T10:00:00.000Z"
CARACTERES_DE_RUTA = 1024


def uso_de_herramienta(identificador, nombre):
    bloque = {"type": "tool_use", "id": identificador, "name": nombre, "input": {"command": SECRETO}}
    return {"type": "assistant", "timestamp": HORA, "message": {"role": "assistant", "content": [bloque]}}


def error_de_herramienta(identificador, texto):
    bloque = {"type": "tool_result", "tool_use_id": identificador, "is_error": True, "content": texto}
    return {"type": "user", "timestamp": HORA, "message": {"role": "user", "content": [bloque]}}


def mensaje_de_la_persona(texto, **extra):
    return {"type": "user", "timestamp": HORA, "message": {"role": "user", "content": texto}, **extra}


def editar_sin_leer(identificador):
    texto = f"<tool_use_error>File has not been read yet. Read it first. {SECRETO}</tool_use_error>"
    return [uso_de_herramienta(identificador, "Edit"), error_de_herramienta(identificador, texto)]


def nombre_corto(ruta):
    espacio = ctypes.create_unicode_buffer(CARACTERES_DE_RUTA)
    ctypes.windll.kernel32.GetShortPathNameW(str(ruta), espacio, CARACTERES_DE_RUTA)
    return espacio.value


def escribir_jsonl(ruta, lineas):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(json.dumps(linea, separators=(",", ":")) for linea in lineas) + "\n", encoding="utf-8")


class ConTranscripciones(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name) / "proyecto"
        self.raiz.mkdir()
        self.configuracion = Path(temporal.name) / "config"
        nombre = trazas.NO_ALFANUMERICO.sub("-", str(self.raiz))
        self.carpeta = self.configuracion / trazas.CARPETA_DE_PROYECTOS / nombre
        entorno = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.configuracion)})
        entorno.start()
        self.addCleanup(entorno.stop)

    def sesion(self, nombre, lineas):
        escribir_jsonl(self.carpeta / f"{nombre}.jsonl", lineas)

    def claves(self):
        return [patron.clave for patron in trazas.agrupar(trazas.leer_senales(self.raiz))]


class PruebasDeClasificacion(ConTranscripciones):
    def test_cada_error_tiene_su_clase_y_su_herramienta(self):
        self.sesion("uno", editar_sin_leer("a1"))
        senal = trazas.leer_senales(self.raiz)[0]
        self.assertEqual((senal.clase, senal.herramienta, senal.referencia), ("editar_sin_leer", "Edit", "uno:2"))

    def test_un_hook_que_deniega_cuenta_como_hook_y_no_como_permiso(self):
        texto = "PreToolUse:Bash hook error: Permission for this action was denied"
        self.sesion("uno", [uso_de_herramienta("a1", "Bash"), error_de_herramienta("a1", texto)])
        self.assertEqual(trazas.leer_senales(self.raiz)[0].clase, "bloqueo_de_hook")

    def test_las_herramientas_mcp_se_agrupan_por_servidor(self):
        lineas = [uso_de_herramienta("a1", "mcp__playwright__browser_click"), error_de_herramienta("a1", "Exit code 1")]
        self.sesion("uno", lineas)
        self.assertEqual(trazas.leer_senales(self.raiz)[0].herramienta, "mcp__playwright")

    def test_la_correccion_y_la_interrupcion_de_la_persona_son_senales(self):
        lineas = [mensaje_de_la_persona("no, eso no es lo que pedí"), mensaje_de_la_persona("[Request interrupted by user]")]
        self.sesion("uno", lineas)
        self.assertEqual([senal.clase for senal in trazas.leer_senales(self.raiz)], ["correccion", "interrupcion"])

    def test_una_frase_con_no_en_medio_ni_un_aviso_del_sistema_son_correcciones(self):
        lineas = [
            mensaje_de_la_persona("¿por qué no funciona el login?"),
            mensaje_de_la_persona("<system-reminder>no, para</system-reminder>"),
            mensaje_de_la_persona("no, para", isMeta=True),
        ]
        self.sesion("uno", lineas)
        self.assertEqual(trazas.leer_senales(self.raiz), [])

    def test_los_subagentes_cuentan_con_su_sesion(self):
        escribir_jsonl(self.carpeta / "uno" / "subagents" / "agent-x.jsonl", editar_sin_leer("a1"))
        senal = trazas.leer_senales(self.raiz)[0]
        self.assertEqual((senal.sesion, senal.referencia), ("uno", "uno/agent-x:2"))

    def test_la_copia_del_historial_que_guarda_claude_code_no_cuenta_dos_veces(self):
        uso, error = editar_sin_leer("a1")
        copia = {"type": "api-request-blob", "sessionId": "uno", "message": error["message"]}
        self.sesion("uno", [uso, error, copia])
        self.assertEqual(len(trazas.leer_senales(self.raiz)), 1)

    def test_una_hora_mal_escrita_no_para_la_revision(self):
        uso, error = editar_sin_leer("a1")
        self.sesion("uno", [uso, {**error, "timestamp": "ayer por la tarde"}])
        self.assertEqual(trazas.leer_senales(self.raiz)[0].ts, 0)

    def test_cada_clase_tiene_su_destino(self):
        clases = {clase for clase, _ in (*trazas.CLASES_DE_ERROR, *trazas.CLASES_DE_MENSAJE)} | {trazas.OTRO}
        self.assertEqual(clases, set(trazas.DESTINO_POR_CLASE))
        self.assertEqual(set(trazas.DESTINO_POR_CLASE.values()), set(trazas.QUE_HACER))

    def test_una_linea_rota_no_para_la_revision(self):
        self.carpeta.mkdir(parents=True)
        (self.carpeta / "uno.jsonl").write_text('{"type":"user", roto\n', encoding="utf-8")
        self.assertEqual(trazas.leer_senales(self.raiz), [])


class PruebasDeAgrupacion(ConTranscripciones):
    def test_lo_que_pasa_en_dos_sesiones_se_repite(self):
        self.sesion("uno", editar_sin_leer("a1"))
        self.sesion("dos", editar_sin_leer("b1"))
        self.assertEqual(self.claves(), ["Edit: editar_sin_leer"])

    def test_una_sola_vez_no_es_un_patron(self):
        self.sesion("uno", editar_sin_leer("a1"))
        self.assertEqual(self.claves(), [])

    def test_tres_veces_en_la_misma_sesion_tambien_se_repite(self):
        self.sesion("uno", [*editar_sin_leer("a1"), *editar_sin_leer("a2"), *editar_sin_leer("a3")])
        self.assertEqual(self.claves(), ["Edit: editar_sin_leer"])

    def test_las_lineas_que_leer_vienen_de_sesiones_distintas(self):
        self.sesion("uno", [*editar_sin_leer("a1"), *editar_sin_leer("a2")])
        self.sesion("dos", editar_sin_leer("b1"))
        patron = trazas.agrupar(trazas.leer_senales(self.raiz))[0]
        self.assertEqual(sorted(patron.lineas_que_leer), ["dos:2", "uno:2"])


class PruebasDeLaMuestraDeMensajes(ConTranscripciones):
    def trabajo_y_mensajes(self, identificador, textos):
        return [mensaje_de_la_persona("hazme esto"), uso_de_herramienta(identificador, "Edit"),
                *[mensaje_de_la_persona(texto) for texto in textos]]

    def referencias(self, cuantos=30):
        return [senal.referencia for senal in trazas.muestra_de_mensajes(self.raiz, cuantos)]

    def test_salen_los_mensajes_que_siguen_a_un_trabajo_empiecen_como_empiecen(self):
        self.sesion("uno", self.trabajo_y_mensajes("a1", ["esto no era lo que te pedi", "vale"]))

        self.assertEqual(self.referencias(), ["uno:3", "uno:4"])

    def test_no_salen_los_avisos_del_sistema_ni_los_resultados_ni_el_primer_encargo(self):
        self.sesion("uno", [
            mensaje_de_la_persona("primer encargo"), uso_de_herramienta("a1", "Edit"), error_de_herramienta("a1", "Exit code 1"),
            mensaje_de_la_persona("<command-name>/x</command-name>"), mensaje_de_la_persona("Caveat: esto"),
            mensaje_de_la_persona("This session is being continued from a previous one"),
            mensaje_de_la_persona("metido por el programa", isMeta=True),
        ])

        self.assertEqual(self.referencias(), [])

    def test_la_muestra_se_reparte_entre_sesiones_y_a_lo_largo_de_cada_una(self):
        self.sesion("larga", self.trabajo_y_mensajes("a1", [f"mensaje {n}" for n in range(10)]))
        self.sesion("corta", self.trabajo_y_mensajes("b1", ["solo uno"]))

        self.assertEqual(sorted(self.referencias(4)), ["corta:3", "larga:3", "larga:6", "larga:9"])

    def test_la_salida_no_saca_nada_del_contenido(self):
        self.sesion("uno", self.trabajo_y_mensajes("a1", [SECRETO]))
        with mock.patch("sys.stdout", new_callable=io.StringIO) as salida:
            trazas.main([str(self.raiz), "--mensajes", "5"])

        self.assertIn("uno:3", salida.getvalue())
        self.assertNotIn(SECRETO, salida.getvalue())


class PruebasDelInforme(ConTranscripciones):
    def ejecutar(self, *opciones):
        orden = [sys.executable, str(RAIZ_DEL_PLUGIN / "scripts" / "trazas.py"), str(self.raiz), *opciones]
        entorno = {**os.environ, "CLAUDE_CONFIG_DIR": str(self.configuracion), "PYTHONUTF8": "1"}
        return subprocess.run(orden, capture_output=True, encoding="utf-8", env=entorno)

    def test_no_saca_nada_del_contenido(self):
        self.sesion("uno", editar_sin_leer("a1"))
        self.sesion("dos", editar_sin_leer("b1"))
        for opciones in [(), ("--json",)]:
            self.comprobar_que_no_sale_el_secreto(opciones)

    def comprobar_que_no_sale_el_secreto(self, opciones):
        with self.subTest(opciones=opciones):
            proceso = self.ejecutar(*opciones)
            self.assertEqual(proceso.returncode, trazas.HECHO)
            self.assertIn("editar_sin_leer", proceso.stdout)
            self.assertNotIn(SECRETO, proceso.stdout)

    def test_sin_transcripciones_lo_dice_y_sale_con_error(self):
        proceso = self.ejecutar()
        self.assertEqual(proceso.returncode, trazas.NO_HECHO)
        self.assertIn("No hay transcripciones", proceso.stdout)

    # En el runner de Windows la carpeta temporal tiene nombre corto (RUNNER~1) y resolve() lo alarga: así falló la CI.
    @unittest.skipUnless(sys.platform == "win32", "los nombres cortos 8.3 solo existen en Windows")
    def test_encuentra_la_carpeta_con_el_nombre_corto_de_windows(self):
        largo = self.raiz / "carpeta con nombre largo"
        largo.mkdir()
        corto = nombre_corto(largo)
        if corto == str(largo):
            self.skipTest("este disco no guarda nombres cortos")
        self.raiz = Path(corto)
        self.carpeta = self.configuracion / trazas.CARPETA_DE_PROYECTOS / trazas.NO_ALFANUMERICO.sub("-", corto)
        self.sesion("uno", editar_sin_leer("a1"))
        self.sesion("dos", editar_sin_leer("b1"))
        self.assertEqual(self.ejecutar().returncode, trazas.HECHO)

    def test_encuentra_la_carpeta_aunque_cambie_la_mayuscula_de_la_unidad(self):
        self.carpeta = self.carpeta.with_name(self.carpeta.name.swapcase())
        self.sesion("uno", editar_sin_leer("a1"))
        self.assertEqual(len(trazas.leer_senales(self.raiz)), 1)


if __name__ == "__main__":
    unittest.main()
