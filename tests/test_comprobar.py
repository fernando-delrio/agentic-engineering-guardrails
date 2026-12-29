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


if __name__ == "__main__":
    unittest.main()
