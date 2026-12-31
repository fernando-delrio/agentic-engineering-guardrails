"""Pruebas de sin_lanzar.py: qué pruebas de un proyecto no lanza nada antes de publicar."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import auditar  # noqa: E402
import comprobar  # noqa: E402
import sin_lanzar  # noqa: E402

PRUEBA = "import pytest\n\n\ndef test_algo():\n    assert True\n"
CI = "on:\n  push:\n  pull_request:\njobs:\n  tests:\n    runs-on: ubuntu-latest\n    steps:\n"
NOMBRE = "Pruebas que nadie lanza"


class ConProyecto(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)

    def escribir(self, relativa, contenido=""):
        ruta = self.raiz / relativa
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(contenido, encoding="utf-8")

    def con_pruebas(self, *archivos):
        for archivo in archivos:
            self.escribir(archivo, PRUEBA)

    def con_pasos(self, *pasos, cabecera=CI):
        self.escribir(".github/workflows/ci.yml", cabecera + "".join(f"      - {paso}\n" for paso in pasos))

    def con_paquete(self, carpeta="", **guiones):
        self.escribir(f"{carpeta}package.json", json.dumps({"scripts": {k.replace("_", ":"): v for k, v in guiones.items()}}))

    def mirar(self):
        return sin_lanzar.mirar(self.raiz)

    def sin_lanzar(self):
        return self.mirar().sin_lanzar


class PruebasDePython(ConProyecto):
    def test_la_que_queda_fuera_de_la_carpeta_configurada(self):
        self.con_pruebas("backend/tests/test_uno.py", "scripts/navegador_paginas.py")
        self.escribir("pytest.ini", "[pytest]\ntestpaths = backend/tests\naddopts = -ra\n")
        self.con_pasos("run: python -m pytest -q")
        self.assertEqual(self.sin_lanzar(), ["scripts/navegador_paginas.py"])

    def test_lo_que_abarca_cada_orden(self):
        self.con_pruebas("tests/test_uno.py", "otras/test_dos.py", "otras/paginas.py")
        casos = {
            "pytest": ["otras/paginas.py"],
            "pytest tests": ["otras/paginas.py", "otras/test_dos.py"],
            "pytest -p no:cacheprovider tests/ -q": ["otras/paginas.py", "otras/test_dos.py"],
            "python -X utf8 -m pytest otras/paginas.py": ["otras/test_dos.py", "tests/test_uno.py"],
            "uv run pytest": ["otras/paginas.py"],
            "python -m unittest discover -s tests -v": ["otras/paginas.py", "otras/test_dos.py"],
            "python -m unittest discover -s otras -p '*.py'": ["tests/test_uno.py"],
            "python -m unittest tests.test_uno": ["otras/paginas.py", "otras/test_dos.py"],
            "cd otras && pytest": ["otras/paginas.py", "tests/test_uno.py"],
            "python otras/paginas.py && pytest": [],
        }
        for orden, esperado in casos.items():
            with self.subTest(orden=orden):
                self.con_pasos(f"run: {orden}")
                self.assertEqual(self.sin_lanzar(), esperado)

    def test_ordenes_que_nombran_pytest_sin_lanzarlo(self):
        self.con_pruebas("tests/test_uno.py")
        for orden in ("pip install pytest", "echo pytest", "# pytest", "python -m pip install -r a.txt pytest"):
            with self.subTest(orden=orden):
                self.con_pasos(f"run: |\n          {orden}")
                self.assertEqual(self.sin_lanzar(), ["tests/test_uno.py"])

    def test_configuracion_en_pyproject(self):
        self.con_pruebas("tests/test_uno.py", "e2e/test_dos.py", "tests/check_tres.py")
        self.escribir("pyproject.toml", '[tool.pytest.ini_options]\ntestpaths = [\n  "tests",\n]\npython_files = ["check_*.py", "test_*.py"]\n')
        self.con_pasos("run: pytest")
        self.assertEqual(self.sin_lanzar(), ["e2e/test_dos.py"])

    def test_una_clase_testclient_o_una_funcion_del_producto_no_son_pruebas(self):
        self.escribir("tests/panel_client.py", "import pytest\n\nclass TestClient:\n    pass\n")
        self.escribir("app/correo.py", "def test_connection():\n    pass\n")
        self.con_pasos("run: pytest")
        self.assertEqual(self.mirar().total, 0)

    def test_con_filtro_no_se_puede_saber(self):
        self.con_pruebas("tests/test_uno.py")
        for orden in ("pytest -k rapidas", "pytest -m 'not lentas'", "pytest --ignore=tests/x", "pytest tests/test_uno.py::test_a"):
            with self.subTest(orden=orden):
                self.con_pasos(f"run: {orden}")
                self.assertEqual((self.sin_lanzar(), self.mirar().dudosas), ([], ["tests/test_uno.py"]))

    def test_un_programa_propio_que_lanza_pytest(self):
        self.con_pruebas("tests/test_uno.py", "scripts/paginas.py")
        self.escribir("pytest.ini", "[pytest]\ntestpaths = tests\n")
        self.escribir("scripts/lanzar.py", 'import sys\norden = [sys.executable, "-m", "pytest", *sys.argv[1:]]\n')
        self.escribir("scripts/navegador.py", 'PRUEBAS = ("scripts/paginas.py",)\norden = ["-m", "pytest", *PRUEBAS]\n')
        for orden, esperado in {
            '"$PYTHON" scripts/lanzar.py -q': ["scripts/paginas.py"],
            "python -m scripts.navegador": ["tests/test_uno.py"],
            "python scripts/no_existe.py": ["scripts/paginas.py", "tests/test_uno.py"],
        }.items():
            with self.subTest(orden=orden):
                self.con_pasos(f"run: {orden}")
                self.assertEqual(self.sin_lanzar(), esperado)


class PruebasDeJavascript(ConProyecto):
    def test_lo_que_abarca_cada_herramienta(self):
        self.con_pruebas("tests/uno.test.js", "e2e/dos.spec.ts")
        casos = {
            'node --test "tests/*.test.js"': ["e2e/dos.spec.ts"],
            "node --test tests/": ["e2e/dos.spec.ts"],
            "npx vitest run": [],
            "npx vitest run tests": ["e2e/dos.spec.ts"],
            "npx jest --ci": [],
            "npx playwright test e2e --shard=1/2": ["tests/uno.test.js"],
            "npx playwright install --with-deps": ["e2e/dos.spec.ts", "tests/uno.test.js"],
            "npx prettier --check vitest.config.ts": ["e2e/dos.spec.ts", "tests/uno.test.js"],
        }
        for orden, esperado in casos.items():
            with self.subTest(orden=orden):
                self.con_pasos(f"run: {orden}")
                self.assertEqual(self.sin_lanzar(), esperado)

    def test_configuraciones(self):
        self.con_pruebas("src/a/uno.test.tsx", "src/b.spec.ts", "navegador/tres.spec.js", "src/viejas/c.test.ts")
        self.escribir(
            "vitest.config.ts",
            "export default { test: { coverage: { include: ['src/**'] },\n include: ['src/**/*.test.{ts,tsx}'], exclude: ['src/viejas/**'] } }",
        )
        self.escribir("playwright.config.js", "export default { testDir: './navegador' }")
        self.con_pasos("run: npx vitest run", "run: npx playwright test")
        self.assertEqual(self.sin_lanzar(), ["src/b.spec.ts", "src/viejas/c.test.ts"])

    def test_sigue_los_guiones_de_npm_hasta_el_final(self):
        self.con_pruebas("web/src/uno.test.ts", "otra/dos.test.ts")
        self.con_paquete("web/", test="npm run test:run", test_run="vitest run")
        for orden in ("npm --prefix web test", "npm --prefix web run test:run", "npm run test --prefix web", "cd web && npm test", "npm.cmd --prefix=web run test"):
            with self.subTest(orden=orden):
                self.con_pasos(f"run: {orden}")
                self.assertEqual(self.sin_lanzar(), ["otra/dos.test.ts"])

    def test_la_carpeta_del_paso_y_la_del_trabajo(self):
        self.con_pruebas("web/uno.test.ts", "dos.test.ts")
        self.con_paquete("web/", test="vitest run")
        self.con_pasos("name: Pruebas\n        run: npm test\n        working-directory: web")
        self.assertEqual(self.sin_lanzar(), ["dos.test.ts"])
        trabajo = CI.replace("    steps:", "    defaults:\n      run:\n        working-directory: ./web\n    steps:")
        self.con_pasos("run: npm test", cabecera=trabajo)
        self.assertEqual(self.sin_lanzar(), ["dos.test.ts"])

    def test_dos_guiones_que_se_llaman_entre_si_no_lo_cuelgan(self):
        self.con_pruebas("uno.test.ts")
        self.con_paquete(test="npm run otra", otra="npm test")
        self.con_pasos("run: npm test")
        self.assertEqual(self.sin_lanzar(), ["uno.test.ts"])


class PruebasDeLoQueCuentaComoSolo(ConProyecto):
    def setUp(self):
        super().setUp()
        self.con_pruebas("tests/test_uno.py")

    def test_solo_cuentan_los_flujos_que_saltan_al_subir(self):
        for cuando, esperado in {
            "on: [push]\n": [],
            "on: pull_request\n": [],
            "on:\n  workflow_call:\n": [],
            "on:\n  schedule:\n    - cron: '0 0 * * 1'\n": ["tests/test_uno.py"],
            "on:\n  workflow_dispatch:\n": ["tests/test_uno.py"],
            "on: workflow_dispatch\n# push\n": ["tests/test_uno.py"],
        }.items():
            with self.subTest(cuando=cuando):
                self.con_pasos("run: pytest", cabecera=cuando + CI.split("pull_request:\n")[1])
                self.assertEqual(self.sin_lanzar(), esperado)

    def test_lo_que_no_para_la_subida_no_cuenta(self):
        for paso in (
            "run: pytest || true",
            "run: pytest || echo da igual",
            "run: pytest\n        continue-on-error: true",
            "continue-on-error: true\n        run: pytest",
        ):
            with self.subTest(paso=paso):
                self.con_pasos(paso)
                self.assertEqual(self.sin_lanzar(), ["tests/test_uno.py"])
        self.con_pasos("run: pytest", cabecera=CI.replace("    steps:", "    continue-on-error: true\n    steps:"))
        self.assertEqual(self.sin_lanzar(), ["tests/test_uno.py"])

    def test_el_paso_de_al_lado_no_contagia(self):
        self.con_pasos("run: pytest", "run: npm audit\n        continue-on-error: true")
        self.assertEqual(self.sin_lanzar(), [])

    def test_ordenes_de_varias_lineas(self):
        for paso in ("run: |\n          set -e\n          pytest -q \\\n            tests", "run: >-\n          pytest\n          tests", "run: pytest || { echo mal; exit 1; }"):
            with self.subTest(paso=paso):
                self.con_pasos(paso)
                self.assertEqual(self.sin_lanzar(), [])

    def test_solo_en_el_pre_push_se_dice(self):
        self.escribir(".githooks/pre-push", '#!/bin/sh\nif ! "$PYTHON" -m pytest -q; then\n  exit 1\nfi\n')
        self.assertEqual((self.sin_lanzar(), self.mirar().solo_antes_de_subir), ([], ["tests/test_uno.py"]))
        self.con_pasos("run: pytest")
        self.assertEqual(self.mirar().solo_antes_de_subir, [])

    def test_un_guion_de_consola_se_sigue(self):
        self.escribir("herramientas/probar.sh", "#!/bin/sh\npytest tests\n")
        for orden in ("sh herramientas/probar.sh", "./herramientas/probar.sh"):
            with self.subTest(orden=orden):
                self.con_pasos(f"run: {orden}")
                self.assertEqual(self.sin_lanzar(), [])

    def test_si_no_entiende_la_orden_lo_dice(self):
        for orden in ("make test", "npx turbo run test", "tox -q", "npm run no-existe", "pnpm -r test"):
            with self.subTest(orden=orden):
                self.con_pasos(f"run: {orden}")
                mirado = self.mirar()
                self.assertEqual((mirado.sin_lanzar, mirado.dudosas, mirado.no_entendidas), ([], ["tests/test_uno.py"], [orden]))

    def test_un_programa_de_pruebas_que_no_se_sabe_leer_es_una_duda(self):
        self.escribir("scripts/test-por-partes.ts", "const archivos = buscar()\nlanzar('bun', archivos)\n")
        self.escribir("scripts/compilar.ts", "compilar()\n")
        self.con_paquete(test="bun run scripts/test-por-partes.ts")
        for orden in ("bun run scripts/test-por-partes.ts", "npm test", "bun --config=/dev/null --no-install run scripts/test-por-partes.ts"):
            with self.subTest(orden=orden):
                self.con_pasos(f"run: {orden}")
                self.assertEqual((self.sin_lanzar(), self.mirar().dudosas), ([], ["tests/test_uno.py"]))
        self.con_pasos("run: bun run scripts/compilar.ts")
        self.assertEqual(self.sin_lanzar(), ["tests/test_uno.py"])

    def test_una_lista_en_una_variable_es_una_duda(self):
        for orden in ("pytest $lista", 'node --test "$pruebas"', "pytest ${{ matrix.carpeta }}"):
            with self.subTest(orden=orden):
                self.con_pasos(f"run: {orden}")
                self.assertEqual((self.sin_lanzar(), self.mirar().no_entendidas), ([], [orden]))

    def test_una_variable_en_una_opcion_o_los_argumentos_del_gancho_no_estorban(self):
        for orden in ("pytest --junitxml=$SALIDA tests", "pytest --junitxml $SALIDA tests", 'pytest "$@"', "pytest --shard-id=${{ matrix.parte }}"):
            with self.subTest(orden=orden):
                self.con_pasos(f"run: {orden}")
                self.assertEqual((self.sin_lanzar(), self.mirar().dudosas), ([], []))

    def test_no_mira_lo_que_git_ignora(self):
        subprocess.run(["git", "init", "-q"], cwd=self.raiz, check=True)
        self.con_pruebas("salida/test_copia.py")
        self.escribir(".gitignore", "salida/\n")
        self.assertEqual(self.sin_lanzar(), ["tests/test_uno.py"])


class PruebasDelInforme(ConProyecto):
    def control(self):
        return next(control for control in auditar.auditar(self.raiz) if control.nombre == NOMBRE)

    def test_sin_pruebas_no_aplica(self):
        self.assertEqual(self.control().estado, auditar.NO_APLICA)

    def test_avisa_con_cinco_como_mucho_y_el_total(self):
        self.con_pruebas(*(f"e2e/test_{letra}.py" for letra in "abcdefg"))
        control = self.control()
        self.assertEqual(control.estado, auditar.AVISO)
        self.assertIn("e2e/test_e.py y 2 más", control.detalle)
        self.assertNotIn("test_f", control.detalle)

    def test_todas_lanzadas_es_ok(self):
        self.con_pruebas("tests/test_uno.py")
        self.con_pasos("run: pytest")
        self.assertEqual(self.control().estado, auditar.OK)

    def test_lo_dudoso_avisa_y_ensena_la_orden(self):
        self.con_pruebas("tests/test_uno.py")
        self.con_pasos("run: make test")
        control = self.control()
        self.assertEqual(control.estado, auditar.AVISO)
        self.assertIn("no se ha podido saber", control.detalle)
        self.assertIn("make test", control.detalle)

    def test_ensena_tres_ordenes_sin_entender_como_mucho(self):
        self.con_pruebas("tests/test_uno.py")
        self.con_pasos(*(f"run: make test-{letra}" for letra in "abcde"))
        self.assertIn("make test-c» y 2 más", self.control().detalle)
        self.assertNotIn("make test-d", self.control().detalle)

    def test_una_excepcion_necesita_motivo(self):
        self.con_pruebas("e2e/test_uno.py", "e2e/test_dos.py")
        for excepciones, estado in (
            ({"e2e": "necesita Chrome y PostgreSQL"}, auditar.OK),
            ({"e2e/": "necesita Chrome y PostgreSQL"}, auditar.OK),
            ({"e2e/test_uno.py": "necesita Chrome y PostgreSQL"}, auditar.AVISO),
            ({"e": "necesita Chrome y PostgreSQL"}, auditar.AVISO),
            ({"e2e": ""}, auditar.AVISO),
            (["e2e"], auditar.AVISO),
        ):
            with self.subTest(excepciones=excepciones):
                self.escribir(".guardrails/config.json", json.dumps({"solo_a_mano": excepciones}))
                self.assertEqual(self.control().estado, estado)
        self.escribir(".guardrails/config.json", json.dumps({"solo_a_mano": {"e2e": "necesita Chrome y PostgreSQL"}}))
        self.assertIn("2 a mano, con su motivo", self.control().detalle)

    def test_una_configuracion_rota_no_tumba_el_auditor(self):
        self.con_pruebas("e2e/test_uno.py")
        self.escribir(".guardrails/config.json", "{")
        self.escribir("package.json", "{")
        self.con_pasos("run: npm test")
        self.assertEqual(self.control().estado, auditar.AVISO)

    def test_el_auditor_copiado_solo_no_se_rompe(self):
        self.escribir("auditar_arnes.py", (Path(auditar.__file__)).read_text(encoding="utf-8"))
        self.con_pruebas("e2e/test_uno.py")
        proceso = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", "auditar_arnes.py", "."], cwd=self.raiz, capture_output=True, text=True, encoding="utf-8"
        )
        self.assertIn(f"[N/A  ] {NOMBRE}", proceso.stdout, proceso.stderr)

    def test_comprobar_dice_que_la_citada_no_protege_sola(self):
        self.con_pruebas("e2e/test_uno.py")
        self.escribir("ERRORES_APRENDIDOS.md", "# E\n\n## 31/12/2026 — uno\n\n**Comprobación:** `e2e/test_uno.py::test_algo`\n")
        self.escribir("ejecutor.py")
        self.escribir(".guardrails/config.json", json.dumps({"ejecutar": {"py": f'"{Path(sys.executable).as_posix()}" ejecutor.py {{refs}}'}}))
        self.con_pasos("run: echo hola")
        control = comprobar.controlar_ejecucion(self.raiz)
        self.assertEqual(control.estado, auditar.AVISO)
        self.assertIn("nadie las lanza antes de publicar: e2e/test_uno.py", control.detalle)
        self.con_pasos("run: pytest")
        self.assertEqual(comprobar.controlar_ejecucion(self.raiz).estado, auditar.OK)


if __name__ == "__main__":
    unittest.main()
