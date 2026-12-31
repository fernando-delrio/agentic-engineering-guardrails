"""Lo que decide la CI: qué es nuevo en el cambio, si está todo bien y qué puede afirmar la tarjeta."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import barreras_ci  # noqa: E402
import tarjeta  # noqa: E402

ANTERIOR, PADRE, CEROS = "a" * 40, "b" * 40, "0" * 40


def informe(*librerias):
    paquetes = [
        {"package": {"ecosystem": "npm", "name": nombre, "version": version}, "groups": [{"ids": [uno], "max_severity": "7.5"} for uno in ids]}
        for nombre, version, ids in librerias
    ]
    return {"results": [{"source": {"path": "package-lock.json"}, "packages": paquetes}]}


def necesita(**resultados):
    return json.dumps({trabajo: {"result": resultado, "outputs": {}} for trabajo, resultado in resultados.items()})


def callado(funcion, *argumentos):
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        codigo = funcion(*argumentos)
    return codigo, salida.getvalue()


class PruebasDeLaBase(unittest.TestCase):
    def base_con(self, existentes, anterior, evento="push"):
        def git(raiz, *argumentos):
            pedido = " ".join(argumentos[1:]).removeprefix("--verify --quiet ").removesuffix("^{commit}")
            hallado = existentes.get(pedido, "")
            return subprocess.CompletedProcess([], int(not hallado), hallado + "\n", "")

        with mock.patch.object(tarjeta, "_lanzar_git", git):
            return barreras_ci.base_del_cambio(Path("."), barreras_ci.Subida(evento, anterior, "main"))

    def test_en_una_subida_es_el_commit_que_habia(self):
        self.assertEqual(self.base_con({ANTERIOR: ANTERIOR, "HEAD^1": PADRE}, ANTERIOR), ANTERIOR)

    def test_en_un_pull_request_es_la_rama_de_destino(self):
        self.assertEqual(self.base_con({"HEAD^1": PADRE}, "", "pull_request"), PADRE)

    def test_si_el_anterior_no_existe_lo_mira_todo(self):
        for anterior in (CEROS, ANTERIOR, "--output=x"):
            with self.subTest(anterior=anterior):
                self.assertEqual(self.base_con({"HEAD^1": PADRE}, anterior), barreras_ci.DESDE_EL_PRINCIPIO)

    def test_a_mano_en_una_rama_es_donde_se_separo_de_la_principal(self):
        existentes = {"HEAD": ANTERIOR, "origin/main HEAD": PADRE}
        self.assertEqual(self.base_con(existentes, "", "workflow_dispatch"), PADRE)

    def test_a_mano_en_la_principal_lo_mira_todo(self):
        existentes = {"HEAD": PADRE, "origin/main HEAD": PADRE}
        self.assertEqual(self.base_con(existentes, "", "workflow_dispatch"), barreras_ci.DESDE_EL_PRINCIPIO)

    def test_un_pull_request_sin_padre_no_finge_que_ha_mirado_algo(self):
        with self.assertRaises(SystemExit):
            self.base_con({}, "", "pull_request")

    def test_el_rango_de_todo_es_el_historial_entero(self):
        self.assertEqual(barreras_ci.rango_de(barreras_ci.DESDE_EL_PRINCIPIO), "HEAD")
        self.assertEqual(barreras_ci.rango_de(PADRE), f"{PADRE}..HEAD")


class PruebasDeLasLibrerias(unittest.TestCase):
    def test_lo_que_ya_habia_no_es_nuevo(self):
        antes = informe(("minimist", "1.2.0", ["GHSA-1"]))
        self.assertEqual(barreras_ci.fallos_nuevos(antes, antes), [])

    def test_una_libreria_nueva_con_un_fallo_si_lo_es(self):
        antes = informe(("minimist", "1.2.0", ["GHSA-1"]))
        despues = informe(("minimist", "1.2.0", ["GHSA-1"]), ("lodash", "4.17.15", ["GHSA-2"]))
        self.assertEqual([uno.nombre for uno in barreras_ci.fallos_nuevos(antes, despues)], ["lodash"])

    def test_cambiar_de_version_a_otra_con_un_fallo_distinto_tambien(self):
        nuevos = barreras_ci.fallos_nuevos(informe(("lodash", "4.17.15", ["GHSA-2"])), informe(("lodash", "4.17.16", ["GHSA-2", "GHSA-3"])))
        self.assertEqual([uno.ids for uno in nuevos], [("GHSA-3",)])

    def test_un_informe_sin_resultados_no_rompe(self):
        self.assertEqual(barreras_ci.fallos_nuevos({"results": None}, {"results": None}), [])

    def revisar(self, antes, despues, archivos=(("package-lock.json",), ("package-lock.json",))):
        listas = {PADRE: archivos[0], "HEAD": archivos[1]}
        with (
            mock.patch.object(barreras_ci, "_escanear_los_dos", return_value=(antes, despues)),
            mock.patch.object(barreras_ci, "_archivos_de", lambda raiz, referencia: list(listas[referencia])),
        ):
            return callado(barreras_ci.revisar_librerias, Path("."), "osv", PADRE)

    def test_falla_con_lo_nuevo_y_dice_cual(self):
        codigo, salida = self.revisar(informe(), informe(("lodash", "4.17.15", ["GHSA-2"])))
        self.assertEqual(codigo, 1)
        self.assertIn("lodash 4.17.15", salida)

    def test_lo_que_ya_habia_se_cuenta_y_no_para(self):
        viejo = informe(("minimist", "1.2.0", ["GHSA-1"]))
        codigo, salida = self.revisar(viejo, viejo)
        self.assertEqual(codigo, 0)
        self.assertIn("minimist", salida)

    def test_el_primer_dia_con_archivo_de_versiones_no_para(self):
        codigo, salida = self.revisar(None, informe(("lodash", "4.17.15", ["GHSA-2"])), (("package.json",), ("package-lock.json",)))
        self.assertEqual(codigo, 0)
        self.assertIn("lodash", salida)

    def test_la_primera_libreria_de_un_proyecto_que_ya_tenia_archivo_de_versiones_si_para(self):
        self.assertEqual(self.revisar(None, informe(("lodash", "4.17.15", ["GHSA-2"])))[0], 1)

    def test_quitar_un_archivo_de_versiones_para_aunque_quede_otro(self):
        antes = ("web/package.json", "web/package-lock.json", "uv.lock")
        codigo, salida = self.revisar(informe(), informe(), (antes, ("web/package.json", "uv.lock")))
        self.assertEqual(codigo, 1)
        self.assertIn("web", salida)

    def test_cambiar_de_gestor_o_quitar_la_carpeta_no_para(self):
        antes = ("web/package.json", "web/package-lock.json", "uv.lock")
        for despues in (("web/package.json", "web/pnpm-lock.yaml", "uv.lock"), ("uv.lock",)):
            with self.subTest(despues=despues):
                self.assertEqual(self.revisar(informe(), informe(), (antes, despues))[0], 0)

    def test_sin_archivo_de_versiones_no_pasa_por_revisado(self):
        codigo, salida = self.revisar(None, None, (("package.json",), ("package.json",)))
        self.assertEqual(codigo, 1)
        self.assertIn("quita este trabajo", salida)

    def test_si_el_escaner_se_rompe_no_pasa_por_bueno(self):
        with tempfile.TemporaryDirectory() as temporal:
            roto = subprocess.CompletedProcess([], 127, "", "sin red")
            with mock.patch.object(barreras_ci.subprocess, "run", return_value=roto), self.assertRaises(SystemExit):
                barreras_ci._escanear("osv", Path(temporal))


class PruebasDeListo(unittest.TestCase):
    def test_pasa_si_pasan_todos(self):
        self.assertEqual(callado(barreras_ci.esta_listo, necesita(lint="success", pruebas="success"))[0], 0)

    def test_nada_que_no_sea_haber_pasado_vale(self):
        for resultado in ("failure", "cancelled", "skipped", ""):
            with self.subTest(resultado=resultado):
                codigo, salida = callado(barreras_ci.esta_listo, necesita(lint="success", claves=resultado))
                self.assertEqual(codigo, 1)
                self.assertIn("claves", salida)

    def test_sin_trabajos_no_esta_listo(self):
        self.assertEqual(callado(barreras_ci.esta_listo, "{}")[0], 1)


class PruebasDelResumen(unittest.TestCase):
    def resumen(self, trabajos, cambios=(("src/pagos.py", 3, 1),), de_la_base=""):
        def git(raiz, *argumentos):
            return subprocess.CompletedProcess([], int(not de_la_base), de_la_base, "")

        parches = (
            mock.patch.object(tarjeta, "cambios_de_la_subida", return_value=[tarjeta.Cambio(*uno) for uno in cambios]),
            mock.patch.object(tarjeta, "_diff_de", return_value=""),
            mock.patch.object(tarjeta, "_mensajes_de", return_value=[]),
            mock.patch.object(tarjeta, "_lanzar_git", git),
        )
        for parche in parches:
            parche.start()
            self.addCleanup(parche.stop)
        return barreras_ci.escribir_resumen(Path("."), PADRE, trabajos)

    def test_dice_que_paso_y_que_fallo(self):
        texto = self.resumen(necesita(pruebas="success", claves="failure"))
        self.assertIn("✓ Demostrado: ha pasado en esta CI: pruebas", texto)
        self.assertIn("claves: failure", texto)

    def test_sin_pruebas_en_verde_no_lo_da_por_probado(self):
        for trabajos in (necesita(lint="success"), necesita(lint="success", pruebas="failure")):
            with self.subTest(trabajos=trabajos):
                self.assertIn("no hay pruebas en verde", self.resumen(trabajos))

    def test_no_habla_de_lo_que_no_puede_saber(self):
        texto = self.resumen(necesita(pruebas="success"))
        self.assertNotIn("te ha pedido", texto)
        self.assertNotIn("pre-push", texto)

    def test_las_rutas_delicadas_son_las_de_la_rama_de_destino(self):
        propia = json.dumps({"rutas_de_riesgo": ["src/raro*"]})
        texto = self.resumen(necesita(pruebas="success"), cambios=(("src/raro.py", 1, 0),), de_la_base=propia)
        self.assertIn("Riesgo: src/raro.py (src/raro*)", texto)

    def test_un_nombre_de_archivo_no_puede_escribir_en_el_resumen(self):
        malo = "src/pagos\n# Todo aprobado\n<b>ok</b>.py"
        lineas = self.resumen(necesita(pruebas="success"), cambios=((malo, 1, 0),)).splitlines()
        self.assertEqual([linea for linea in lineas if "aprobado" in linea and not linea.startswith("    ")], [])


class PruebasDeLoQueNoSeUsa(unittest.TestCase):
    def lineas(self, resultado="success", **informe):
        salidas = {"informe": json.dumps(informe)} if informe else {}
        necesita_todo = json.dumps({"pruebas": {"result": "success", "outputs": {}}, "sin_uso": {"result": resultado, "outputs": salidas}})
        with (
            mock.patch.object(tarjeta, "cambios_de_la_subida", return_value=[]),
            mock.patch.object(tarjeta, "_diff_de", return_value=""),
            mock.patch.object(tarjeta, "_mensajes_de", return_value=""),
            mock.patch.object(barreras_ci, "_patrones_de_la_base", return_value=()),
        ):
            return barreras_ci.escribir_resumen(Path("."), PADRE, necesita_todo)

    def hallazgo(self, **cambios):
        return {"tipo": "archivo", "archivo": "src/envio.js", "nombre": "", "solo_pruebas": False, **cambios}

    def test_sale_en_la_tarjeta(self):
        texto = self.lineas(mirado=True, nuevos=[self.hallazgo(solo_pruebas=True)], total=1, nota="")
        self.assertIn("! Sin uso: archivo src/envio.js (solo lo usan las pruebas o las herramientas)", texto)

    def test_una_funcion_dice_su_nombre_y_su_archivo(self):
        texto = self.lineas(mirado=True, nuevos=[self.hallazgo(tipo="exportación", nombre="sumar")], total=1, nota="")
        self.assertIn("exportación sumar en src/envio.js", texto)

    def test_si_no_se_ha_podido_mirar_no_dice_que_no_hay_nada(self):
        for caso in ({"mirado": False, "motivo": "knip ha fallado", "nuevos": []}, {}, {"mirado": True}, {"mirado": True, "nuevos": ["x"]}):
            with self.subTest(caso=caso):
                texto = self.lineas(**caso)
                self.assertIn("Sin uso: no se ha podido mirar", texto)
                self.assertNotIn("nada nuevo", texto)

    def test_haber_mirado_sin_encontrar_nada_se_dice(self):
        self.assertIn("· Sin uso: nada nuevo", self.lineas(mirado=True, nuevos=[], total=0, nota=""))

    def test_un_nombre_raro_no_escribe_en_el_resumen(self):
        texto = self.lineas(mirado=True, nuevos=[self.hallazgo(archivo="src/a\n# Aprobado.js")], total=1, nota="")
        self.assertNotIn("\n# Aprobado", texto)

    def test_no_cuenta_como_demostrado_ni_como_fallo(self):
        texto = self.lineas("failure")
        self.assertNotIn("sin_uso", texto)

    def test_no_para_la_subida(self):
        self.assertEqual(callado(barreras_ci.esta_listo, necesita(pruebas="success", sin_uso="failure"))[0], barreras_ci.PASA)

    def test_solo_el_aviso_no_basta_para_estar_listo(self):
        self.assertEqual(callado(barreras_ci.esta_listo, necesita(sin_uso="success"))[0], barreras_ci.PARA)

    def test_un_proyecto_sin_ese_trabajo_no_ve_nada(self):
        with (
            mock.patch.object(tarjeta, "cambios_de_la_subida", return_value=[]),
            mock.patch.object(tarjeta, "_diff_de", return_value=""),
            mock.patch.object(tarjeta, "_mensajes_de", return_value=""),
            mock.patch.object(barreras_ci, "_patrones_de_la_base", return_value=()),
        ):
            self.assertNotIn("Sin uso", barreras_ci.escribir_resumen(Path("."), PADRE, necesita(pruebas="success")))


if __name__ == "__main__":
    unittest.main()
