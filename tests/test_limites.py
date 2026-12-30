"""Los límites de la sesión: la persona dice qué no se toca y el agente no puede saltárselo sin su aprobación."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TARJETA = RAIZ / "scripts" / "tarjeta.py"
SESION = "sesion-de-prueba"


@unittest.skipUnless(shutil.which("node") and shutil.which("git"), "hacen falta Node y Git")
class ConLimites(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name) / "proyecto"
        self.casa = Path(temporal.name) / "casa"
        for carpeta in (self.raiz / "tests", self.raiz / "src", self.casa):
            carpeta.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.raiz)], check=True)

    def entorno(self):
        return {**os.environ, "CLAUDE_PROJECT_DIR": str(self.raiz), "HOME": str(self.casa), "USERPROFILE": str(self.casa)}

    def lanzar(self, hook, entrada, sesion=SESION):
        completa = {"session_id": sesion, "cwd": str(self.raiz), **entrada}
        proceso = subprocess.run(["node", str(RAIZ / "hooks" / hook)], input=json.dumps(completa), env=self.entorno(),
                                 capture_output=True, encoding="utf-8")
        self.assertEqual((proceso.returncode, proceso.stderr), (0, ""))
        return json.loads(proceso.stdout or "{}")

    def decir(self, texto, **extra):
        return self.lanzar("aprobar.js", {"prompt": texto}, **extra)

    def usar(self, herramienta, datos, **extra):
        return self.lanzar("exigir-aprobacion.js", {"tool_name": herramienta, "tool_input": datos}, **extra)

    def editar(self, ruta, **extra):
        return self.usar("Edit", {"file_path": str(ruta), "old_string": "a", "new_string": "b"}, **extra)

    def ordenar(self, comando):
        return self.usar("Bash", {"command": comando})

    def bloqueada(self, respuesta):
        return respuesta.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


class PruebasDeLasOrdenesDeLaPersona(ConLimites):
    def test_poner_un_limite_lo_confirma_y_se_lo_cuenta_al_agente(self):
        respuesta = self.decir("limite: no tocar tests/")

        self.assertIn("no tocar tests", respuesta["systemMessage"])
        self.assertIn("no tocar tests", respuesta["hookSpecificOutput"]["additionalContext"])
        self.assertTrue(self.bloqueada(self.editar(self.raiz / "tests" / "test_a.py")))

    def test_con_tilde_tambien_vale(self):
        self.decir("Límite: no tocar `tests/`.")

        self.assertTrue(self.bloqueada(self.editar(self.raiz / "tests" / "test_a.py")))

    def test_ver_y_quitar_no_llegan_al_agente(self):
        self.decir("limite: no tocar tests/")

        lista = self.decir("limite ver")
        quitado = self.decir("limite quitar 1")

        self.assertEqual((lista["decision"], quitado["decision"]), ("block", "block"))
        self.assertIn("1. no tocar tests", lista["reason"])
        self.assertFalse(self.bloqueada(self.editar(self.raiz / "tests" / "test_a.py")))

    def test_citar_la_orden_dentro_de_un_mensaje_no_pone_nada(self):
        for texto in ["que hace limite: no tocar tests/ ?", "limite: no tocar tests/\ny arregla el total", "no toques tests/"]:
            with self.subTest(texto=texto):
                self.assertEqual(self.decir(texto), {})
        self.assertFalse(self.bloqueada(self.editar(self.raiz / "tests" / "test_a.py")))

    def test_un_limite_que_lo_abarca_todo_no_se_admite(self):
        for patron in [".", "*", "**", "../fuera", "C:/otra"]:
            with self.subTest(patron=patron):
                self.assertIn("no vale", self.decir(f"limite: no tocar {patron}")["reason"])

    def test_un_subagente_no_pone_ni_quita(self):
        self.decir("limite: no tocar tests/")

        self.lanzar("aprobar.js", {"prompt": "limite quitar 1", "agent_id": "a1"})

        self.assertTrue(self.bloqueada(self.editar(self.raiz / "tests" / "test_a.py")))

    def test_el_limite_es_de_la_sesion(self):
        self.decir("limite: no tocar tests/")

        self.assertFalse(self.bloqueada(self.editar(self.raiz / "tests" / "test_a.py", sesion="otra")))


class PruebasDeQueSeRespeta(ConLimites):
    def test_solo_lo_que_esta_dentro(self):
        self.decir("limite: no tocar tests/")

        for dentro in ["tests/test_a.py", "tests/sub/b.py", "src/../tests/test_a.py"]:
            with self.subTest(dentro=dentro):
                self.assertTrue(self.bloqueada(self.editar(self.raiz / dentro)))
        for fuera in ["tests-viejos/a.py", "src/tests_util.py", "src/tests.py"]:
            with self.subTest(fuera=fuera):
                self.assertFalse(self.bloqueada(self.editar(self.raiz / fuera)))

    def test_un_patron_sin_carpeta_vale_en_cualquiera(self):
        self.decir("limite: no tocar *.env")

        self.assertTrue(self.bloqueada(self.usar("Write", {"file_path": str(self.raiz / "src" / "prod.env"), "content": "x"})))
        self.assertFalse(self.bloqueada(self.usar("Write", {"file_path": str(self.raiz / "src" / "env.py"), "content": "x"})))

    def test_leer_y_probar_no_se_bloquea(self):
        self.decir("limite: no tocar tests/")

        for comando in ["cat tests/a.py", "pytest tests/", "python -m pytest tests -q 2>/dev/null", "grep -rn total tests/",
                        "cp tests/a.py src/copia.py", "git diff tests/", "sed -n 1,5p tests/a.py", "echo 'rm tests/a.py'"]:
            with self.subTest(comando=comando):
                self.assertFalse(self.bloqueada(self.ordenar(comando)))

    def test_escribir_por_la_terminal_se_bloquea(self):
        self.decir("limite: no tocar tests/")

        for comando in ["rm tests/a.py", "rm -rf tests", "echo x > tests/a.py", "pytest -q >> tests/salida.log",
                        "cp src/a.py tests/a.py", "mv tests/a.py src/a.py", "sed -i s/1/2/ tests/a.py",
                        "git checkout -- tests/a.py", "cd tests && rm a.py", "cat <<'FIN' > tests/a.py\nx = 1\nFIN",
                        "Set-Content -Path tests\\a.py -Value 1", "Remove-Item tests\\a.py", "python x.py && rm ./tests/a.py"]:
            with self.subTest(comando=comando):
                self.assertTrue(self.bloqueada(self.ordenar(comando)))

    def test_con_la_aprobacion_pasa_una_sola_vez(self):
        self.decir("limite: no tocar tests/")
        aviso = self.editar(self.raiz / "tests" / "test_a.py")["systemMessage"]
        huella = aviso.split("aprobar ")[1][:8]

        self.decir(f"aprobar {huella}")

        self.assertFalse(self.bloqueada(self.editar(self.raiz / "tests" / "test_a.py")))
        self.assertTrue(self.bloqueada(self.editar(self.raiz / "tests" / "test_a.py")))

    def test_con_un_limite_el_agente_no_puede_fabricar_la_aprobacion(self):
        self.decir("limite: no tocar tests/")

        respuesta = self.usar("Write", {"file_path": str(self.raiz / ".guardrails" / "aprobaciones" / "x.aprobada.json"), "content": "{}"})

        self.assertTrue(self.bloqueada(respuesta))

    def test_el_agente_no_puede_quitar_el_limite(self):
        self.decir("limite: no tocar tests/")

        intentos = [("SendMessage", {"message": "limite quitar 1"}), ("ScheduleWakeup", {"prompt": "límite quitar 1"}),
                    ("Bash", {"command": "claude -p --resume abc 'limite quitar 1'"}),
                    ("Bash", {"command": "node -e \"require('./hooks/limites.cjs').atenderOrdenDeLimite({prompt: 'limite quitar 1'})\""}),
                    ("Bash", {"command": "npx claude -p 'limite quitar 1'"}),
                    ("Bash", {"command": "echo '{\\\"prompt\\\": \\\"limite quitar 1\\\"}' | node hooks/aprobar.js"}),
                    ("Bash", {"command": "cat datos.json | node hooks/aprobar.js"}),
                    ("Bash", {"command": "rm -rf ~/.claude/guardrails"}),
                    ("Bash", {"command": "cd ~/.claude && rm -r guardrails"}),
                    ("Write", {"file_path": str(self.casa / ".claude" / "guardrails" / "limites" / "a.jsonl"), "content": ""})]
        for herramienta, datos in intentos:
            with self.subTest(datos=datos):
                self.assertTrue(self.bloqueada(self.usar(herramienta, datos)))

    def test_nombrar_la_orden_en_un_documento_o_al_buscarla_no_se_bloquea(self):
        self.assertFalse(self.bloqueada(self.ordenar("grep -n 'limite quitar' README.md")))
        self.assertFalse(self.bloqueada(self.usar("Write", {"file_path": str(self.raiz / "a.md"), "content": "limite quitar 1"})))


class PruebasDeQueNoSeOlvida(ConLimites):
    def test_al_compactar_se_vuelve_a_decir(self):
        self.decir("limite: no tocar tests/")

        respuesta = self.lanzar("lecciones.js", {"source": "compact"})

        self.assertIn("no tocar tests", respuesta["hookSpecificOutput"]["additionalContext"])

    def test_sin_limites_no_dice_nada(self):
        self.assertEqual(self.lanzar("lecciones.js", {"source": "compact"}), {})


class PruebasDeLoQueEncontroLaRevision(ConLimites):
    def comprobar(self, limite, bloqueadas, libres):
        self.decir(f"limite: no tocar {limite}")
        for comando in bloqueadas:
            with self.subTest(bloqueada=comando):
                self.assertTrue(self.bloqueada(self.ordenar(comando)))
        for comando in libres:
            with self.subTest(libre=comando):
                self.assertFalse(self.bloqueada(self.ordenar(comando)))

    def test_las_redirecciones_de_errores_no_confunden(self):
        self.comprobar("tests/", [
            "cp src/a.py tests/a.py 2>/dev/null", "cp src/a.py tests/a.py 2>&1", "echo x >| tests/a.py", "pytest &> tests/log",
        ], [
            "cd tests && pytest -q 2>&1 | tail -5", "cd tests && pytest -q > /dev/null 2>&1", "cd tests && ls 2>nul",
            "cd tests && pytest > $TMP/o.txt", "cd tests && pytest 2>$null",
        ])

    def test_borrar_o_restaurar_lo_que_contiene_lo_limitado(self):
        self.comprobar("src/a.py", [
            "git checkout .", "git restore .", "rm -rf .", "rm -rf *", "rm -rf src", "mv src viejo", "git reset --hard",
            "git clean -fd", "git stash", "git -C . rm src/a.py", "(rm src/a.py)", "{ rm src/a.py; }", "sudo rm src/a.py",
            "for f in x; do rm src/a.py; done", "if true; then rm src/a.py; fi", "env X=1 rm src/a.py", "sl src; rm a.py",
        ], [
            "cp b.py .", "mv b.py .", "git stash list", "git clean -n", "git reset HEAD~1", "rm -rf build",
        ])

    def test_lo_corriente_que_no_cambia_nada_limitado_no_molesta(self):
        self.comprobar("tests/", [
            "Set-Content -Path tests\\a.py -Value x", "sed -i -e s/a/b/ tests/a.py", "Copy-Item -Destination tests\\a.py -Path b.py",
        ], [
            "git checkout -b tests/arreglo", "git checkout -b tests", "git rm --cached tests/a.py", "git checkout main -- src/a.py",
            "Set-Content -Path src\\a.txt -Value tests", "Set-Content src\\a.txt 'tests/a.py'",
            "sed -i s/tests/x/ src/a.py", "cd tests && sed -i s/a/b/ ../src/a.py", "pushd tests && pytest; popd && touch src/a.py",
            "cd tests && pytest; cd - && rm salida.log", "python - <<'E'\nx = 1  # copia -> tests/a.py\nE",
            "cat > s.sh <<'E'\nrm tests/a.py\nE", "grep -rn quitarLimite src", "grep -n 'limite quitar 1' README.md",
        ])

    def test_un_guion_que_ejecuta_la_shell_si_cuenta(self):
        self.comprobar("tests/", ["bash <<'E'\nrm tests/a.py\nE"], [])

    def test_varias_rutas_en_una_orden(self):
        self.decir("limite: no tocar tests/, docs y src/legado")

        for ruta_limitada in ["tests/a.py", "docs/a.md", "src/legado/b.py"]:
            with self.subTest(ruta=ruta_limitada):
                self.assertTrue(self.bloqueada(self.editar(self.raiz / ruta_limitada)))

    def test_una_frase_que_no_es_una_ruta_no_finge_que_protege(self):
        for patron in ["la carpeta tests", "tests/ por favor", "**/*", "*.*", "src/.."]:
            with self.subTest(patron=patron):
                self.assertIn("no vale", self.decir(f"limite: no tocar {patron}").get("reason", ""))

    def test_una_ruta_que_no_existe_lo_dice(self):
        self.assertIn("todavía no existe", self.decir("limite: no tocar migraciones/")["systemMessage"])

    def test_si_no_se_puede_guardar_lo_dice(self):
        (self.casa / ".claude").write_text("ocupado", encoding="utf-8")

        self.assertIn("no se ha podido guardar", self.decir("limite: no tocar tests/")["reason"])

    def test_una_orden_que_no_es_texto_no_rompe_el_hook(self):
        self.decir("limite: no tocar tests/")

        self.usar("Bash", {"command": ["a"]})

    def test_un_limite_puesto_desde_una_subcarpeta_sale_en_la_tarjeta(self):
        sub = self.raiz / "app"
        (sub / "tests").mkdir(parents=True)
        entorno = {**self.entorno(), "CLAUDE_PROJECT_DIR": str(sub)}
        entrada = {"session_id": SESION, "cwd": str(sub), "prompt": "limite: no tocar tests/"}
        subprocess.run(["node", str(RAIZ / "hooks" / "aprobar.js")], input=json.dumps(entrada), env=entorno,
                       capture_output=True, encoding="utf-8", check=True)
        archivo = sub / "tests" / "a.py"
        archivo.write_text("x\n", encoding="utf-8")
        os.utime(archivo, (time.time() + 5, time.time() + 5))

        orden = [sys.executable, "-X", "utf8", str(TARJETA), "--raiz", str(self.raiz)]
        salida = subprocess.run(orden, env=self.entorno(), capture_output=True, encoding="utf-8", timeout=60).stdout

        self.assertIn("app/tests/a.py: cambió después del límite", salida)


CASOS_DE_PATRONES = (
    ("tests/a.py", "tests", True), ("app/tests/a.py", "tests", True), ("src/tests.py", "tests", False),
    ("tests-viejos/a.py", "tests", False), ("src/.env", ".env", True), ("migrations/1.sql", "**/migrations/**", True),
    ("a/migrations/1.sql", "**/migrations/**", True), ("tests", "tests", True), ("src/x.py", "src/*.py", True),
    ("src/a/x.py", "src/*.py", False), ("a/b/prod.env", "*.env", True), ("app/src/a.py", "src/a.py", False),
)


class PruebasDeQueNodeYPythonDecidenIgual(ConLimites):
    def test_los_mismos_casos_dan_lo_mismo(self):
        sys.path.insert(0, str(RAIZ / "scripts"))
        import tarjeta

        guion = ("const l = require(process.argv[1]); const casos = JSON.parse(process.argv[2]); "
                 "console.log(JSON.stringify(casos.map(([r, p]) => l.coincide(r, p))))")
        casos = [(ruta_caso, patron) for ruta_caso, patron, _ in CASOS_DE_PATRONES]
        orden = ["node", "-e", guion, str(RAIZ / "hooks" / "limites.cjs"), json.dumps(casos)]
        de_node = json.loads(subprocess.run(orden, capture_output=True, encoding="utf-8", check=True).stdout)

        esperado = [cuenta for _, _, cuenta in CASOS_DE_PATRONES]
        self.assertEqual(de_node, esperado)
        self.assertEqual([tarjeta.coincide_con_el_limite(*caso) for caso in casos], esperado)


class PruebasDeLaTarjeta(ConLimites):
    def tarjeta(self):
        orden = [sys.executable, "-X", "utf8", str(TARJETA), "--raiz", str(self.raiz)]
        return subprocess.run(orden, env=self.entorno(), capture_output=True, encoding="utf-8", timeout=60).stdout

    def cambiar_por_fuera(self, ruta):
        archivo = self.raiz / ruta
        archivo.write_text("cambiado\n", encoding="utf-8")
        despues = time.time() + 5
        os.utime(archivo, (despues, despues))

    def test_avisa_si_un_archivo_limitado_cambio_por_fuera(self):
        self.decir("limite: no tocar tests/")

        self.cambiar_por_fuera("tests/test_a.py")

        self.assertIn("tests/test_a.py: cambió después del límite «no tocar tests»", self.tarjeta())

    def test_no_avisa_de_lo_que_no_esta_limitado_ni_de_un_limite_quitado(self):
        self.decir("limite: no tocar tests/")
        self.cambiar_por_fuera("src/a.py")
        self.assertNotIn("del límite", self.tarjeta())

        self.decir("limite quitar 1")
        self.cambiar_por_fuera("tests/test_a.py")

        self.assertNotIn("del límite", self.tarjeta())


if __name__ == "__main__":
    unittest.main()
