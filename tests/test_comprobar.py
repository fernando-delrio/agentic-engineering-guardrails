"""Pruebas de comprobar.py con un proyecto mínimo y un ejecutor de pruebas falso hecho con la biblioteca estándar."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

CARPETA_DE_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(CARPETA_DE_SCRIPTS))
ESPECIFICACION = importlib.util.spec_from_file_location("comprobar", CARPETA_DE_SCRIPTS / "comprobar.py")
comprobar = importlib.util.module_from_spec(ESPECIFICACION)
ESPECIFICACION.loader.exec_module(comprobar)
auditar = comprobar.auditar

PYTHON = Path(sys.executable).as_posix()
APP = "def valor():\n    return 1\n"
EJECUTOR_QUE_MIDE = (
    "import importlib.util, pathlib, sys\n"
    "espec = importlib.util.spec_from_file_location('app', pathlib.Path('app.py'))\n"
    "modulo = importlib.util.module_from_spec(espec)\n"
    "espec.loader.exec_module(modulo)\n"
    "if modulo.valor() != 1:\n"
    "    print('FAILED ' + sys.argv[1])\n"
    "    sys.exit(1)\n"
)
EJECUTOR_QUE_SIEMPRE_PASA = "import sys\nsys.exit(0)\n"


def _escribir(raiz, nombre, texto):
    ruta = raiz / nombre
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


def _entrada(comprobacion, rompe=None):
    lineas = ["## 21/12/2026 — Un fallo", "", "❌ **Error:** algo.", "", f"**Comprobación:** {comprobacion}"]
    return "\n".join(lineas + ([f"**Rompe:** {rompe}"] if rompe else [])) + "\n"


def _proyecto(raiz, entrada, ejecutor=EJECUTOR_QUE_MIDE):
    _escribir(raiz, "ERRORES_APRENDIDOS.md", "# Errores aprendidos\n\n## Entradas\n\n" + entrada)
    _escribir(raiz, "tests/test_uno.py", "def test_uno():\n    pass\n")
    _escribir(raiz, "app.py", APP)
    _escribir(raiz, "ejecutor.py", ejecutor)
    orden = f"{PYTHON} ejecutor.py {{refs}}"
    _escribir(raiz, ".guardrails/config.json", json.dumps({"ejecutar": {"py": orden}}))


def _estado(control):
    return control.estado


class PruebasDeDosHerramientasConLaMismaExtension(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(self.carpeta.cleanup)
        self.raiz = Path(self.carpeta.name)
        _proyecto(self.raiz, _entrada("`tests/uno.test.ts`") + _entrada("`e2e/dos.spec.ts`"))
        _escribir(self.raiz, "tests/uno.test.ts", "")
        _escribir(self.raiz, "e2e/dos.spec.ts", "")
        _escribir(self.raiz, "apuntar.py", "import sys\nopen(sys.argv[1], 'w').write(' '.join(sys.argv[2:]))\n")

    def configurar(self, claves):
        ordenes = {clave: f"{PYTHON} apuntar.py {clave}.log {{refs}}" for clave in claves}
        _escribir(self.raiz, ".guardrails/config.json", json.dumps({"ejecutar": ordenes}))
        comprobar.controlar_ejecucion(self.raiz)
        return {clave: (self.raiz / f"{clave}.log").read_text(encoding="utf-8") for clave in claves}

    def test_la_terminacion_mas_larga_se_lleva_sus_pruebas(self):
        self.assertEqual(self.configurar(["ts", "spec.ts"]), {"ts": "tests/uno.test.ts", "spec.ts": "e2e/dos.spec.ts"})

    def test_con_una_sola_orden_van_todas_como_antes(self):
        self.assertEqual(self.configurar(["ts"]), {"ts": "e2e/dos.spec.ts tests/uno.test.ts"})


class PruebasDeComprobar(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.raiz = Path(self.carpeta.name)

    def tearDown(self):
        self.carpeta.cleanup()

    def test_una_prueba_citada_que_pasa_da_ok(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`"))
        self.assertEqual(_estado(comprobar.controlar_ejecucion(self.raiz)), auditar.OK)

    def test_una_prueba_citada_que_falla_da_fallo_y_la_nombra(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`"))
        _escribir(self.raiz, "app.py", "def valor():\n    return 2\n")
        control = comprobar.controlar_ejecucion(self.raiz)
        self.assertEqual(control.estado, auditar.FALLO)
        self.assertIn("tests/test_uno.py::test_uno", control.detalle)

    def test_una_referencia_que_no_es_una_prueba_da_aviso_y_no_se_ejecuta(self):
        _proyecto(self.raiz, _entrada("`.github/workflows/ci.yml`"))
        _escribir(self.raiz, ".github/workflows/ci.yml", "name: ci\n")
        self.assertEqual(_estado(comprobar.controlar_ejecucion(self.raiz)), auditar.AVISO)

    def test_sin_orden_configurada_para_el_lenguaje_no_se_ejecuta_y_avisa(self):
        _proyecto(self.raiz, _entrada("`web/prueba.test.ts`"))
        _escribir(self.raiz, "web/prueba.test.ts", "test('x', () => {})\n")
        self.assertEqual(_estado(comprobar.controlar_ejecucion(self.raiz)), auditar.AVISO)

    def test_sin_campo_rompe_el_control_de_rotura_avisa(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`"))
        self.assertEqual(_estado(comprobar.controlar_rotura(self.raiz)), auditar.AVISO)

    def test_un_ejecutable_relativo_al_proyecto_se_resuelve_desde_su_carpeta(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`"))
        _escribir(self.raiz, "herramientas/ejecutor.py", EJECUTOR_QUE_MIDE)
        resuelto = comprobar._resolver_ejecutable(self.raiz, ["herramientas/ejecutor.py", "x"])
        self.assertEqual(resuelto, [str(self.raiz / "herramientas" / "ejecutor.py"), "x"])
        self.assertEqual(comprobar._resolver_ejecutable(self.raiz, ["python", "-m"]), ["python", "-m"])

    def test_las_referencias_se_pasan_relativas_a_la_carpeta_configurada(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`"))
        _escribir(self.raiz, "web/eco.py", "import sys\nprint('FAILED ' + sys.argv[1])\nsys.exit(1)\n")
        orden = f"{PYTHON} eco.py {{refs}}"
        codigo, salida = comprobar.ejecutar_pruebas(self.raiz, orden, ["web/pruebas/a.test.ts"], "web")
        self.assertEqual(codigo, 1)
        self.assertIn("FAILED pruebas/a.test.ts", salida)


class PruebasDeRotura(unittest.TestCase):
    ROMPE = "en `app.py` cambiar `return 1` por `return 2`"

    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.raiz = Path(self.carpeta.name)

    def tearDown(self):
        self.carpeta.cleanup()

    def test_si_la_prueba_falla_al_romper_el_arreglo_la_comprobacion_detecta(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`", self.ROMPE))
        self.assertEqual(_estado(comprobar.controlar_rotura(self.raiz)), auditar.OK)

    def test_el_archivo_roto_se_restaura_siempre(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`", self.ROMPE))
        comprobar.controlar_rotura(self.raiz)
        self.assertEqual((self.raiz / "app.py").read_text(encoding="utf-8"), APP)

    def test_restaurar_no_cambia_los_saltos_de_linea(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`", self.ROMPE))
        for contenido in (APP.encode(), APP.replace("\n", "\r\n").encode()):
            (self.raiz / "app.py").write_bytes(contenido)
            comprobar.controlar_rotura(self.raiz)
            self.assertEqual((self.raiz / "app.py").read_bytes(), contenido)

    def test_una_prueba_que_ya_fallaba_no_demuestra_nada(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`", self.ROMPE), "raise SystemExit(1)\n")
        self.assertIn("no_pasa_sin_romper", comprobar.controlar_rotura(self.raiz).detalle)

    def test_si_la_prueba_pasa_aunque_se_rompa_el_arreglo_no_protege_nada(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`", self.ROMPE), EJECUTOR_QUE_SIEMPRE_PASA)
        control = comprobar.controlar_rotura(self.raiz)
        self.assertEqual(control.estado, auditar.FALLO)
        self.assertIn("no_detecta", control.detalle)

    def test_un_rompe_cuyo_texto_ya_no_existe_se_marca_obsoleto(self):
        rompe = "en `app.py` cambiar `return 99` por `return 2`"
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`", rompe))
        self.assertIn("obsoleto", comprobar.controlar_rotura(self.raiz).detalle)

    def test_un_rompe_con_formato_invalido_falla(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`", "en `app.py` cambiar `return 1`"))
        self.assertIn("formato_invalido", comprobar.controlar_rotura(self.raiz).detalle)


# Salidas reales, recortadas, de cada herramienta el 31/12/2026. Todas terminan en 0.
TODO_SALTADO = {
    "pytest": "s    [100%]\n1 skipped in 0.01s\n",
    "playwright": "[1/1] e2e/dos.spec.js:2:6 › saltada\n  1 skipped\n",
    "unittest": "Ran 1 test in 0.000s\n\nOK (skipped=1)\n",
    "node": "ℹ tests 1\nℹ pass 0\nℹ fail 0\nℹ skipped 1\nℹ todo 0\n",
    "node, por hacer": "ℹ tests 1\nℹ pass 0\nℹ fail 0\nℹ skipped 0\nℹ todo 1\n",
    "vitest, con color": " Test Files  \x1b[33m1 skipped\x1b[39m (1)\n      Tests  \x1b[33m1 skipped\x1b[39m (1)\n",
    "ninguna": "Ran 0 tests in 0.000s\n\nOK\n",
}
SALTADA_ALGUNA = {
    "pytest": "1 passed, 1 skipped, 1 xfailed in 0.09s\n",
    "playwright": "  1 skipped\n  3 passed (4.1s)\n",
    "unittest": "Ran 3 tests in 0.000s\n\nOK (skipped=1)\n",
    "node": "ℹ tests 2\nℹ pass 1\nℹ skipped 1\nℹ todo 0\n",
    "vitest": " Test Files  1 passed (1)\n      Tests  1 passed | 1 skipped (2)\n",
}
NINGUNA_SALTADA = {
    "pytest": "4 passed in 0.09s\n",
    "unittest": "Ran 3 tests in 0.000s\n\nOK\n",
    "node": "ℹ tests 2\nℹ pass 2\nℹ skipped 0\nℹ todo 0\n",
    "sin resumen": "",
    "fallo esperado": "1 xfailed in 0.08s\n",
}


class PruebasDeLasSaltadas(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.raiz = Path(carpeta.name)

    def test_distingue_no_haber_probado_nada_de_haber_saltado_alguna(self):
        for casos, esperado in ((TODO_SALTADO, "nada"), (SALTADA_ALGUNA, "una_parte"), (NINGUNA_SALTADA, "todo")):
            for herramienta, salida in casos.items():
                with self.subTest(herramienta=herramienta):
                    self.assertEqual(comprobar.lo_probado(salida), esperado)

    def proyecto_que_dice(self, salidas):
        """Cada archivo de pruebas escribe lo suyo; con varios a la vez, todo junto, como pytest."""
        _proyecto(self.raiz, "".join(_entrada(f"`{prueba}`") for prueba in salidas))
        for prueba, salida in salidas.items():
            _escribir(self.raiz, prueba, salida)
        _escribir(self.raiz, "ejecutor.py", "import sys\nfor uno in sys.argv[1:]:\n    print(open(uno, encoding='utf-8').read())\n")
        return comprobar.controlar_ejecucion(self.raiz)

    def test_una_prueba_saltada_no_cuenta_como_que_pasa(self):
        control = self.proyecto_que_dice({"tests/test_uno.py": "1 skipped in 0.01s"})
        self.assertEqual(control.estado, auditar.FALLO)
        self.assertIn("no han comprobado nada: tests/test_uno.py", control.detalle)

    def test_la_saltada_no_se_esconde_detras_de_las_que_pasan(self):
        control = self.proyecto_que_dice({"tests/test_uno.py": "1 skipped in 0.01s", "tests/test_dos.py": "1 passed in 0.01s"})
        self.assertEqual(control.estado, auditar.FALLO)
        self.assertIn("tests/test_uno.py", control.detalle)
        self.assertNotIn("tests/test_dos.py", control.detalle)

    def test_un_archivo_con_alguna_saltada_avisa_y_no_falla(self):
        control = self.proyecto_que_dice({"tests/test_uno.py": "5 passed, 1 skipped in 0.01s"})
        self.assertEqual(control.estado, auditar.AVISO)
        self.assertIn("tests/test_uno.py", control.detalle)

    def test_la_saltada_sale_aunque_otra_falle(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py`") + _entrada("`tests/test_dos.py`"))
        _escribir(self.raiz, "tests/test_dos.py", "")
        _escribir(self.raiz, "ejecutor.py", "import sys\nif 'tests/test_dos.py' in sys.argv:\n    print('FAILED tests/test_dos.py::a - assert 0\\n1 failed, 1 skipped in 0.1s')\n    sys.exit(1)\nprint('1 skipped in 0.1s')\n")
        control = comprobar.controlar_ejecucion(self.raiz)
        self.assertEqual(control.estado, auditar.FALLO)
        self.assertIn("no pasan: tests/test_dos.py", control.detalle)
        self.assertIn("no han comprobado nada: tests/test_uno.py", control.detalle)

    def test_un_programa_citado_junto_a_su_prueba_no_se_ejecuta_como_prueba(self):
        _proyecto(self.raiz, _entrada("`tests/test_uno.py` y `scripts/lanzar.py`"))
        _escribir(self.raiz, "scripts/lanzar.py", "")
        _escribir(self.raiz, "ejecutor.py", "import sys\nprint('5 passed, 1 skipped in 0.1s')\nsys.exit(5 * (sys.argv[1:] == ['scripts/lanzar.py']))\n")
        control = comprobar.controlar_ejecucion(self.raiz)
        self.assertEqual(control.estado, auditar.AVISO)
        self.assertIn("1 ejecutadas y pasan; 1 no son pruebas", control.detalle)

    def test_se_ejecuta_si_senala_una_prueba_o_tiene_orden_propia(self):
        ordenes = {"py": "a", "navegador.py": "b"}
        for referencia, clave in (
            ("scripts/paginas.py::test_ancho", "py"),
            ("scripts/paginas.navegador.py", "navegador.py"),
            ("tests/test_uno.py", "py"),
            ("scripts/paginas.py", None),
            ("README.md", None),
        ):
            with self.subTest(referencia=referencia):
                self.assertEqual(comprobar._clave_de_la_orden(referencia, ordenes), clave)

    def test_lo_que_escribe_la_aplicacion_no_es_un_resumen(self):
        self.assertEqual(comprobar.lo_probado("importadas: 3 skipped\n4 passed in 0.09s\n"), "todo")

    def test_en_el_registro_la_saltada_no_queda_como_que_pasa(self):
        self.proyecto_que_dice({"tests/test_uno.py": "1 skipped in 0.01s"})
        apuntado = (self.raiz / ".guardrails" / "eventos.jsonl").read_text(encoding="utf-8")
        self.assertIn('"falla"', apuntado)
        self.assertNotIn('"pasa"', apuntado)

    def test_una_prueba_de_javascript_se_reconoce(self):
        for nombre, extension in (("e2e/a.spec.js", "js"), ("a.test.mjs", "js"), ("a.test.jsx", "js"), ("a.test.tsx", "ts"), ("a.js", None)):
            with self.subTest(nombre=nombre):
                self.assertEqual(comprobar._extension(nombre), extension)


class PruebasDelMotivoDeLaRotura(unittest.TestCase):
    ROMPE = PruebasDeRotura.ROMPE

    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.raiz = Path(carpeta.name)

    def romper(self, al_romper, sin_romper="1 passed"):
        ejecutor = f"import sys\nroto = 'return 2' in open('app.py').read()\nprint({{True: {al_romper!r}, False: {sin_romper!r}}}[roto])\nsys.exit(int(roto))\n"
        _proyecto(self.raiz, _entrada("`tests/test_uno.py::test_uno`", self.ROMPE), "# -*- coding: utf-8 -*-\n" + ejecutor)
        return comprobar.controlar_rotura(self.raiz)

    def test_ensena_por_que_ha_fallado(self):
        control = self.romper("FAILED tests/test_uno.py::test_uno - assert 2 == 1")
        self.assertEqual(control.estado, auditar.OK)
        self.assertIn("assert 2 == 1", control.detalle)

    # Si no arranca, la prueba falla con cualquier rotura: no demuestra que vea esta.
    def test_que_no_arranque_no_es_detectar(self):
        for salida in (
            "Error: browserType.launch: Executable doesn't exist at C:/x/chrome.exe",
            "Error: Process from config.webServer was not able to start. Exit code: 1",
            "Error: Timed out waiting 60000ms from config.webServer.",
            "Error: page.goto: net::ERR_CONNECTION_REFUSED at http://127.0.0.1:4173/",
            "ERROR tests/test_uno.py\n!!!! Interrupted: 1 error during collection !!!!",
        ):
            with self.subTest(salida=salida):
                control = self.romper(salida)
                self.assertEqual(control.estado, auditar.FALLO)
                self.assertIn("falla_por_otra_cosa", control.detalle)

    def test_una_prueba_saltada_no_se_puede_romper(self):
        control = self.romper("FAILED x", sin_romper="1 skipped in 0.01s")
        self.assertEqual(control.estado, auditar.FALLO)
        self.assertIn("saltada", control.detalle)


if __name__ == "__main__":
    unittest.main()
