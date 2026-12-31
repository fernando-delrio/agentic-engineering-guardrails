"""El registro de pruebas: qué se anota cuando un agente ejecuta pruebas, sin guardar nunca el comando."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SOLO_TEXTO = RAIZ / "hooks" / "solo-texto.cjs"
HOOK = RAIZ / "hooks" / "registrar-pruebas.js"
PEDIR_TRAMOS = (
    "const { tramosDe } = require(process.argv[1]);"
    "process.stdout.write(JSON.stringify(tramosDe(process.argv[2])))"
)


def tramos_de(comando):
    orden = ["node", "-e", PEDIR_TRAMOS, str(SOLO_TEXTO), comando]
    proceso = subprocess.run(orden, capture_output=True, encoding="utf-8", check=True)
    return json.loads(proceso.stdout)


def programas(comando):
    return [tramo["programa"] for tramo in tramos_de(comando)]


def separadores(comando):
    return [tramo["despues"] for tramo in tramos_de(comando)]


@unittest.skipUnless(shutil.which("node"), "hace falta Node")
class PruebasDeLosTramos(unittest.TestCase):
    def test_un_solo_programa(self):
        self.assertEqual(tramos_de("pytest -q"), [{"programa": "pytest", "argumentos": "-q", "despues": ""}])

    def test_varios_programas_y_lo_que_los_separa(self):
        comando = "cd app && npm test | tail -5"

        self.assertEqual(programas(comando), ["cd", "npm", "tail"])
        self.assertEqual(separadores(comando), ["&&", "|", ""])

    def test_mencionar_no_es_ejecutar(self):
        self.assertEqual(programas('echo "pytest | tail"'), ["echo"])
        self.assertNotIn("npm", programas("cat > nota.md <<'FIN'\nnpm test\nFIN"))

    def test_las_variables_de_entorno_no_son_el_programa(self):
        self.assertEqual(programas("CI=1 NOMBRE='a b' npm test"), ["npm"])

    def test_redirigir_los_errores_no_parte_el_tramo(self):
        self.assertEqual(programas("pytest -q 2>&1"), ["pytest"])
        self.assertEqual(separadores("pytest -q 2>&1"), [""])

    def test_un_salto_o_un_punto_y_coma_al_final_no_cuentan(self):
        self.assertEqual(separadores("pytest -q\n"), [""])
        self.assertEqual(separadores("pytest -q;"), [""])
        self.assertEqual(separadores("pytest -q\n# listo"), [""])

    def test_lanzarlo_de_fondo_si_cuenta(self):
        self.assertEqual(separadores("pytest -q &"), ["&"])


@unittest.skipUnless(shutil.which("node"), "hace falta Node")
class PruebasDelHook(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.carpeta = Path(temporal.name)

    def lanzar(self, comando, evento="PostToolUse", **campos):
        entrada = {"hook_event_name": evento, "tool_name": "Bash", "session_id": "sesion-de-prueba",
                   "tool_input": {"command": comando, **campos.pop("tool_input", {})}, **campos}
        entorno = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.carpeta)}
        proceso = subprocess.run(["node", str(HOOK)], input=json.dumps(entrada), env=entorno,
                                 capture_output=True, encoding="utf-8")
        self.assertEqual(proceso.returncode, 0, proceso.stderr)
        return proceso

    def fallar(self, comando, error="Exit code 1\nboom", **campos):
        return self.lanzar(comando, "PostToolUseFailure", error=error, **campos)

    def anotado(self):
        ruta = self.carpeta / ".guardrails" / "eventos.jsonl"
        if not ruta.exists():
            return []
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        return [(evento["resultado"], evento["alcance"]) for evento in map(json.loads, lineas)]

    def olvidar(self):
        (self.carpeta / ".guardrails" / "eventos.jsonl").unlink(missing_ok=True)

    def anotado_tras(self, comando, **campos):
        self.olvidar()
        self.lanzar(comando, **campos)
        return self.anotado()

    def test_apunta_que_pasan(self):
        for comando in ["pytest -q", "pytest tests -v", "npm test -- --run", "python -X utf8 -m unittest discover -s tests",
                        "uv run pytest", ".venv/Scripts/python.exe -m pytest", "CI=1 npx vitest run", "go test ./..."]:
            with self.subTest(comando=comando):
                self.assertEqual(self.anotado_tras(comando), [("pasa", "total")])

    def test_las_de_playwright_se_apuntan_como_una_parte(self):
        # Solo prueban la pantalla: en verde no dicen nada de las pruebas unitarias.
        for comando in ["npx playwright test", "pnpm exec playwright test", "yarn playwright test --project=chromium"]:
            with self.subTest(comando=comando):
                self.assertEqual(self.anotado_tras(comando), [("pasa", "parcial")])

    def test_las_ordenes_de_playwright_que_no_prueban_no_se_apuntan(self):
        for comando in ["npx playwright install", "npx playwright show-report", "npx playwright test --list",
                        "npx playwright test --ui"]:
            with self.subTest(comando=comando):
                self.assertEqual(self.anotado_tras(comando), [])

    def test_apunta_que_fallan(self):
        self.fallar("npm test")

        self.assertEqual(self.anotado(), [("falla", "total")])

    def test_no_apunta_si_se_interrumpe_o_va_de_fondo(self):
        self.fallar("npm test", is_interrupt=True)
        self.lanzar("npm test", tool_response={"interrupted": True})
        self.lanzar("npm test", tool_input={"run_in_background": True})

        self.assertEqual(self.anotado(), [])

    def test_no_apunta_si_el_resultado_puede_estar_tapado(self):
        for comando in ["pytest | tail -5", "pytest || true", "pytest; echo listo", "pytest && echo bien",
                        "true || pytest", "pytest &"]:
            with self.subTest(comando=comando):
                self.assertEqual(self.anotado_tras(comando), [])

    def test_no_apunta_lo_que_solo_menciona_las_pruebas(self):
        for comando in ["echo pytest", "grep -r pytest .", "cat > nota.md <<'FIN'\nnpm test\nFIN",
                        "git log --grep 'npm test'", "pip install pytest"]:
            with self.subTest(comando=comando):
                self.assertEqual(self.anotado_tras(comando), [])

    def test_no_apunta_lo_que_no_ejecuta_pruebas(self):
        for comando in ["pytest --collect-only", "pytest --version", "npm test -- --help", "jest --listTests"]:
            with self.subTest(comando=comando):
                self.assertEqual(self.anotado_tras(comando), [])

    def test_distingue_una_parte_de_todas(self):
        for comando in ["pytest tests/test_x.py", "pytest -k login", "pytest tests/x.py::test_a",
                        "python -m unittest tests.test_eventos", "npx vitest run src/a.test.ts", "go test -run TestA"]:
            with self.subTest(comando=comando):
                self.assertEqual(self.anotado_tras(comando), [("pasa", "parcial")])

    def test_lo_que_no_se_sabe_inofensivo_cuenta_como_una_parte(self):
        for comando in ["pytest tests/unit", "pytest --ignore=lentas", "go test ./pkg/a", "jest src/pagos",
                        "cargo test suma", "cd app && npm test"]:
            with self.subTest(comando=comando):
                self.assertEqual(self.anotado_tras(comando), [("pasa", "parcial")])

    def test_entrar_en_la_raiz_del_proyecto_no_es_una_parte(self):
        raiz = self.carpeta.as_posix()

        self.assertEqual(self.anotado_tras(f'cd "{raiz}" && pytest'), [("pasa", "total")])

    def test_opciones_que_no_ejecutan_nada_no_cuentan(self):
        for comando in ["cargo test --no-run", "mvn test -DskipTests", "go test -list .", "pytest --fixtures",
                        "npm test --if-present"]:
            with self.subTest(comando=comando):
                self.assertEqual(self.anotado_tras(comando), [])

    def test_si_pasa_a_fondo_solo_no_se_apunta(self):
        self.lanzar("npm test", tool_response={"backgroundTaskId": "abc"})

        self.assertEqual(self.anotado(), [])

    def test_otras_formas_de_no_probar_nada(self):
        for comando, salida in [("npx vitest run", "No test files found, exiting with code 0"),
                                ("cargo test", "running 0 tests\ntest result: ok"), ("pytest", "===== 5 skipped in 0.1s =====")]:
            with self.subTest(salida=salida):
                anotado = self.anotado_tras(comando, tool_response={"stdout": salida})
                self.assertEqual(anotado, [("sin_pruebas", "total")])

    def test_todo_saltado_no_es_un_pasa_en_ninguna_herramienta(self):
        for comando, salida in [("npx playwright test", "[1/1] a.spec.js:2:6 › uno\n  1 skipped\n"),
                                ("npx vitest run", " Test Files  1 skipped (1)\n      Tests  1 skipped (1)\n"),
                                ("npm test", "ℹ tests 1\nℹ pass 0\nℹ fail 0\nℹ skipped 1\nℹ todo 0\n")]:
            with self.subTest(comando=comando):
                anotado = self.anotado_tras(comando, tool_response={"stdout": salida})
                self.assertEqual([resultado for resultado, _ in anotado], ["sin_pruebas"])

    def test_con_alguna_que_pasa_sigue_siendo_un_pasa(self):
        for comando, salida in [("npx playwright test", "  1 skipped\n  3 passed (4.1s)\n"),
                                ("npx vitest run", "      Tests  1 passed | 1 skipped (2)\n"),
                                ("npm test", "ℹ pass 1\nℹ skipped 1\n"),
                                ("npm test", "la app dice: 2 skipped rows\n12 passing\n")]:
            with self.subTest(comando=comando, salida=salida):
                anotado = self.anotado_tras(comando, tool_response={"stdout": salida})
                self.assertEqual([resultado for resultado, _ in anotado], ["pasa"])

    def test_una_ejecucion_sin_pruebas_no_es_un_pasa(self):
        for salida in ["Ran 0 tests in 0.000s", "no tests ran in 0.01s", "No tests found", "0 examples, 0 failures",
                       "?   ejemplo/x [no test files]"]:
            with self.subTest(salida=salida):
                anotado = self.anotado_tras("pytest", tool_response={"stdout": salida})
                self.assertEqual(anotado, [("sin_pruebas", "total")])

    def test_el_codigo_5_de_python_es_que_no_habia_pruebas(self):
        self.fallar("python -m unittest discover", error="Exit code 5\nNO TESTS RAN")

        self.assertEqual(self.anotado(), [("sin_pruebas", "total")])

    def test_el_codigo_5_de_otro_programa_es_un_fallo(self):
        self.fallar("npm test", error="Exit code 5\nboom")

        self.assertEqual(self.anotado(), [("falla", "total")])

    def test_go_con_paquetes_con_y_sin_pruebas_si_prueba(self):
        anotado = self.anotado_tras("go test ./...", tool_response={"stdout": "ok   x/a  0.1s\n?  x/b [no test files]"})

        self.assertEqual(anotado, [("pasa", "total")])

    def test_el_proyecto_puede_decir_cuales_son_sus_pruebas(self):
        (self.carpeta / ".guardrails").mkdir()
        (self.carpeta / ".guardrails" / "config.json").write_text(r'{"pruebas": ["^make\\s+check\\b"]}', encoding="utf-8")

        self.assertEqual(self.anotado_tras("make check"), [("pasa", "total")])
        self.assertEqual(self.anotado_tras("pytest"), [])

    def test_nunca_guarda_el_comando_ni_la_salida(self):
        self.lanzar("pytest -k clave-secreta", tool_response={"stdout": "token-de-un-cliente"})

        guardado = (self.carpeta / ".guardrails" / "eventos.jsonl").read_text(encoding="utf-8")
        for texto in ["pytest", "clave-secreta", "token-de-un-cliente"]:
            self.assertNotIn(texto, guardado)


if __name__ == "__main__":
    unittest.main()
