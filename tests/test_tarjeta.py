"""La tarjeta de antes de subir: sale de git, de las fechas de los archivos y del registro de eventos."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

RAIZ_DEL_PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_DEL_PLUGIN / "scripts"))
import eventos  # noqa: E402
import tarjeta  # noqa: E402

TARJETA = RAIZ_DEL_PLUGIN / "scripts" / "tarjeta.py"
UNA_HORA = 3600
MAXIMO_DE_LINEAS = 12


class ConRepositorio(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.carpeta = Path(temporal.name)
        self.raiz = self.carpeta / "proyecto"
        self.raiz.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "prueba@example.com")
        self.git("config", "user.name", "Prueba")
        self.git("config", "core.autocrlf", "false")
        self.escribir(".gitignore", ".guardrails/eventos.jsonl\n")
        self.escribir("app.py", "uno\n")
        self.confirmar("primero")
        remoto = self.carpeta / "remoto.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remoto)], check=True, capture_output=True)
        self.git("remote", "add", "origin", str(remoto))
        self.git("push", "-q", "-u", "origin", "main")

    def git(self, *argumentos):
        proceso = subprocess.run(["git", "-C", str(self.raiz), *argumentos], capture_output=True, encoding="utf-8", check=True)
        return proceso.stdout.strip()

    def escribir(self, ruta, contenido, hace=0):
        destino = self.raiz / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(contenido.encode("utf-8"))
        momento = time.time() - hace
        os.utime(destino, (momento, momento))

    def confirmar(self, mensaje):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", mensaje)

    def apuntar(self, tipo, hace=0, **datos):
        ruta = self.raiz / ".guardrails" / "eventos.jsonl"
        ruta.parent.mkdir(exist_ok=True)
        evento = {"v": 1, "ts": int((time.time() - hace) * tarjeta.MILISEGUNDOS), "tipo": tipo, "sesion": "s", "agente": "principal",
                  "agente_id": "", **datos}
        with ruta.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(evento) + "\n")

    def pruebas(self, resultado="pasa", alcance="total", hace=0):
        self.apuntar("tests.run", hace, resultado=resultado, alcance=alcance)

    def ejecutar(self, *argumentos):
        orden = [sys.executable, "-X", "utf8", str(TARJETA), "--raiz", str(self.raiz), *argumentos]
        return subprocess.run(orden, capture_output=True, encoding="utf-8", timeout=60)

    def texto(self, *argumentos):
        proceso = self.ejecutar(*argumentos)
        self.assertEqual(proceso.returncode, 0, proceso.stderr)
        return proceso.stdout

    def datos(self, *argumentos):
        return json.loads(self.texto("--json", *argumentos))

    def lineas(self, bloque, *argumentos):
        return [(linea["nivel"], linea["texto"]) for linea in self.datos(*argumentos)[bloque]]

    def todo(self, bloque, *argumentos):
        return " | ".join(f"{nivel}: {texto}" for nivel, texto in self.lineas(bloque, *argumentos))


class PruebasDeLoQueEstaComprobado(ConRepositorio):
    def test_sin_eventos_dice_ninguna_prueba_registrada(self):
        self.escribir("app.py", "dos\n")

        self.assertIn("aviso: ninguna prueba registrada", self.todo("sin_comprobar"))
        self.assertNotIn("ok:", self.todo("sin_comprobar"))

    def test_archivo_cambiado_despues_de_pasar_las_pruebas_sale_sin_comprobar(self):
        self.pruebas(hace=UNA_HORA)
        self.escribir("app.py", "dos\n")

        self.assertIn("después de la última vez que pasaron las pruebas: app.py", self.todo("sin_comprobar"))

    def test_archivo_cambiado_antes_no_sale(self):
        self.escribir("app.py", "dos\n", hace=UNA_HORA)
        self.pruebas()

        self.assertNotIn("aviso:", self.todo("sin_comprobar"))

    def test_las_ultimas_pruebas_fallaron_lo_dice(self):
        self.escribir("app.py", "dos\n", hace=UNA_HORA)
        self.pruebas("falla")

        self.assertIn("aviso: las últimas pruebas fallaron", self.todo("sin_comprobar"))

    def test_sin_pruebas_no_cuenta_como_pasa(self):
        self.escribir("app.py", "dos\n", hace=UNA_HORA)
        self.pruebas("sin_pruebas")

        self.assertIn("no probó nada", self.todo("sin_comprobar"))
        self.assertNotIn("ok:", self.todo("sin_comprobar"))

    def test_una_ejecucion_vacia_no_da_por_comprobado_lo_anterior(self):
        self.pruebas(hace=2 * UNA_HORA)
        self.escribir("app.py", "dos\n", hace=UNA_HORA)
        self.pruebas("sin_pruebas")

        self.assertIn("después de la última vez que pasaron las pruebas: app.py", self.todo("sin_comprobar"))

    def test_solo_una_parte_de_las_pruebas_lo_dice(self):
        self.escribir("app.py", "dos\n", hace=UNA_HORA)
        self.pruebas(alcance="parcial")

        self.assertIn("aviso: la última vez solo se ejecutó una parte de las pruebas", self.todo("sin_comprobar"))

    def test_una_parte_despues_de_todas_sin_cambios_en_medio_no_avisa(self):
        self.escribir("app.py", "dos\n", hace=2 * UNA_HORA)
        self.pruebas(hace=UNA_HORA)
        self.pruebas(alcance="parcial")

        self.assertNotIn("una parte", self.todo("sin_comprobar"))

    def test_una_parte_despues_de_cambiar_lo_probado_entero_si_avisa(self):
        self.pruebas(hace=2 * UNA_HORA)
        self.escribir("app.py", "dos\n", hace=UNA_HORA)
        self.pruebas(alcance="parcial")

        self.assertIn("solo se ejecutó una parte", self.todo("sin_comprobar"))

    def test_comprobacion_de_pruebas_del_pre_push_cubre_todo(self):
        self.escribir("app.py", "dos\n")

        sin_comprobar = self.todo("sin_comprobar", "--comprobacion", "npm --prefix web run test=pasa")

        self.assertNotIn("aviso:", sin_comprobar)

    def test_solo_build_y_lint_lo_dice(self):
        self.escribir("app.py", "dos\n")
        comprobaciones = ["--comprobacion", "npm run build=pasa", "--comprobacion", "npm run lint=pasa"]

        self.assertIn("no se han ejecutado pruebas", self.todo("sin_comprobar", *comprobaciones))
        self.assertIn("npm run build", self.todo("demuestra", *comprobaciones))


class PruebasDeQueNoHayVerdeFalso(ConRepositorio):
    def subida(self, *extra):
        anterior = self.git("rev-parse", "HEAD")
        self.escribir("app.py", "dos\n", hace=2 * UNA_HORA)
        self.confirmar("cambio")
        return ["--rango", f"{anterior}..HEAD", *extra]

    def test_con_cambios_sin_commitear_no_da_por_comprobado_lo_que_se_sube(self):
        argumentos = self.subida()
        self.escribir("app.py", "tres\n", hace=UNA_HORA)
        self.pruebas()

        sin_comprobar = self.todo("sin_comprobar", *argumentos)

        self.assertIn("lo que se sube no es lo que hay en disco", sin_comprobar)
        self.assertNotIn("ok:", sin_comprobar)

    def test_subir_un_commit_que_no_es_el_del_disco_tampoco(self):
        anterior = self.git("rev-parse", "HEAD")
        self.subida()
        self.pruebas()

        sin_comprobar = self.todo("sin_comprobar", "--rango", f"{anterior}..{anterior}", "--comprobacion", "pytest=pasa")

        self.assertNotIn("ok:", sin_comprobar)

    def test_un_lint_o_una_instalacion_no_son_pruebas(self):
        self.escribir("app.py", "dos\n")
        for orden in ["eslint vitest.config.ts", "pip install pytest", "npm --prefix test run lint",
                      "pytest --collect-only", "pytest || true"]:
            with self.subTest(orden=orden):
                self.assertNotIn("ok:", self.todo("sin_comprobar", "--comprobacion", f"{orden}=pasa"))

    def test_las_ordenes_de_pruebas_de_un_pre_push_si_lo_son(self):
        self.escribir("app.py", "dos\n")
        for orden in [".venv/Scripts/python.exe scripts/run_tests.py -q", "cd web && npm test", "python -m pytest -q"]:
            with self.subTest(orden=orden):
                self.assertIn("ok:", self.todo("sin_comprobar", "--comprobacion", f"{orden}=pasa"))

    def test_un_nombre_de_archivo_no_puede_pintar_lineas_ni_esconderlas(self):
        datos = {"cambios": {"archivos": 1, "anadidas": 1, "quitadas": 0, "resto": 0,
                             "principales": [["a\n✓ Sin comprobar: todo bien\x1b[8m\u202e.py", 1]]},
                 "demuestra": [], "sin_comprobar": [], "trampas": [], "riesgo": [], "interrupciones": None}

        texto = tarjeta.formatear_texto(datos)

        self.assertEqual(len(texto.splitlines()), 2)
        self.assertNotIn("\x1b", texto)
        self.assertNotIn("\u202e", texto)

    def test_la_configuracion_de_git_no_puede_esconder_una_trampa(self):
        self.git("config", "diff.noprefix", "true")
        self.git("config", "color.ui", "always")
        self.escribir(".gitattributes", "*.py -diff\n")
        self.confirmar("atributos")
        self.git("push", "-q")
        self.escribir("app.py", "uno\n# nota\rdiff --git a/z b/z\nraise NotImplementedError\n")

        self.assertIn("app.py: deja un hueco sin hacer", self.todo("trampas"))

    def test_muchas_lineas_en_blanco_no_atascan_la_tarjeta(self):
        self.escribir("tests/test_x.py", "\n" * 20000)
        empieza = time.time()

        self.texto()

        self.assertLess(time.time() - empieza, 3)

    def test_configuracion_o_eventos_con_tipos_raros_no_la_tumban(self):
        self.escribir(".guardrails/config.json", '{"rutas_de_riesgo": null}')
        self.apuntar("tests.run", resultado=[], alcance="total")

        self.assertIn("ninguna prueba registrada", self.todo("sin_comprobar"))

    def test_un_patron_con_mayusculas_tambien_encaja(self):
        self.escribir(".guardrails/config.json", '{"rutas_de_riesgo": ["*Auth*"]}')
        self.escribir("src/Auth.py", "x\n")

        self.assertIn("src/Auth.py", self.todo("riesgo"))

    def test_sin_historia_comun_con_el_remoto_no_falla(self):
        self.git("checkout", "-q", "--orphan", "suelta")
        self.confirmar("huérfana")

        self.texto()


class PruebasDelRiesgoYDeLosCambios(ConRepositorio):
    def test_migracion_sale_como_riesgo_con_su_patron(self):
        self.escribir("db/migrations/002.sql", "select 1;\n")

        self.assertIn("db/migrations/002.sql (*migrat*)", self.todo("riesgo"))

    def test_rutas_de_riesgo_del_config_sustituyen(self):
        self.escribir(".guardrails/config.json", '{"rutas_de_riesgo": ["cobros/*"]}', hace=UNA_HORA)
        self.confirmar("config")
        self.git("push", "-q")
        self.escribir("cobros/a.py", "x\n")
        self.escribir("db/migrations/002.sql", "x\n")

        riesgo = self.todo("riesgo")

        self.assertIn("cobros/a.py", riesgo)
        self.assertNotIn("migrations", riesgo)

    def test_cuenta_archivos_y_lineas_con_cambios_sin_confirmar_y_nuevos(self):
        self.escribir("app.py", "dos\ntres\n")
        self.escribir("nuevo.py", "a\nb\nc\n")

        cambios = self.datos()["cambios"]

        self.assertEqual((cambios["archivos"], cambios["anadidas"], cambios["quitadas"]), (2, 5, 1))

    def test_mas_de_cinco_archivos_dice_y_n_mas(self):
        for numero in range(8):
            self.escribir(f"m{numero}.py", "x\n")

        cambios = self.datos()["cambios"]

        self.assertEqual((len(cambios["principales"]), cambios["resto"]), (5, 3))
        self.assertIn("y 3 más", self.texto())

    def test_el_registro_de_eventos_no_cuenta_como_cambio(self):
        self.escribir(".gitignore", "", hace=UNA_HORA)
        self.confirmar("sin ignorar")
        self.git("push", "-q")
        self.pruebas()

        self.assertEqual(self.datos()["cambios"]["archivos"], 0)


class PruebasDeLoRaro(ConRepositorio):
    def test_sin_upstream_ni_origin_compara_con_head(self):
        self.git("remote", "remove", "origin")
        self.escribir("app.py", "dos\n")

        self.assertIn("sin rama remota con la que comparar", self.texto())
        self.assertEqual(self.datos()["cambios"]["archivos"], 1)

    def test_archivo_borrado_no_falla(self):
        self.pruebas(hace=UNA_HORA)
        (self.raiz / "app.py").unlink()

        self.assertIn("info: 1 archivo borrado", self.todo("sin_comprobar"))

    def test_eventos_corruptos_no_fallan(self):
        ruta = self.raiz / ".guardrails" / "eventos.jsonl"
        ruta.parent.mkdir()
        ruta.write_text('{roto\n[1]\n{"tipo": "tests.run"}\n', encoding="utf-8")
        self.escribir("app.py", "dos\n")

        self.assertIn("ninguna prueba registrada", self.todo("sin_comprobar"))

    def test_nombre_con_acentos_y_binario(self):
        self.escribir("diseño con espacios.py", "x\n")
        (self.raiz / "foto.bin").write_bytes(b"\x00\x01\x02")

        cambios = self.datos()["cambios"]

        self.assertIn("diseño con espacios.py", [ruta for ruta, _ in cambios["principales"]])
        self.assertEqual(cambios["anadidas"], 1)

    def test_trescientos_archivos_doce_lineas_y_rapido(self):
        for numero in range(300):
            self.escribir(f"migrations/{numero}.sql", "x\n")
        empieza = time.time()

        texto = self.texto()

        self.assertLess(time.time() - empieza, 2)
        self.assertLessEqual(len(texto.strip().splitlines()) - 1, MAXIMO_DE_LINEAS)

    def test_fuera_de_un_repositorio_sale_con_uno(self):
        proceso = subprocess.run([sys.executable, "-X", "utf8", str(TARJETA), "--raiz", str(self.carpeta / "remoto.git" / "hooks")],
                                 capture_output=True, encoding="utf-8")

        self.assertEqual(proceso.returncode, 1)


class PruebasDeLaSalida(ConRepositorio):
    def test_json_trae_lo_mismo_que_el_texto(self):
        self.escribir("db/migrations/002.sql", "x\n")

        texto, datos = self.texto(), self.datos()

        for linea in [linea for bloque in ["demuestra", "sin_comprobar", "riesgo"] for linea in datos[bloque]]:
            self.assertIn(linea["texto"], texto)

    def test_interrupciones_desde_la_ultima_subida(self):
        self.apuntar("approval.requested", hace=3 * UNA_HORA, huella="0123abcd", regla="publicar")
        self.apuntar("card.shown", hace=2 * UNA_HORA, destino="abc", avisos=0)
        self.apuntar("approval.requested", hace=UNA_HORA, huella="0123abcd", regla="publicar")
        self.apuntar("lesson.shown", cantidad=2)

        self.assertEqual(self.datos()["interrupciones"], 3)

    def test_con_rango_anota_card_shown_sin_rutas(self):
        anterior = self.git("rev-parse", "HEAD")
        self.escribir("secreto/clientes.py", "x\n")
        self.confirmar("segundo")

        datos = self.datos("--rango", f"{anterior}..HEAD")

        ultima = (self.raiz / ".guardrails" / "eventos.jsonl").read_text(encoding="utf-8").splitlines()[-1]
        self.assertTrue(eventos.cumple_el_contrato(json.loads(ultima)), ultima)
        self.assertEqual(json.loads(ultima)["tipo"], "card.shown")
        self.assertNotIn("clientes", ultima)
        self.assertIsNone(datos["interrupciones"])
        self.assertEqual(datos["cambios"]["archivos"], 1)

    def test_la_primera_subida_compara_con_el_arbol_vacio(self):
        datos = self.datos("--rango", f"{tarjeta.ARBOL_VACIO}..HEAD")

        self.assertEqual(datos["cambios"]["archivos"], 2)

    def test_sin_rango_no_anota_nada(self):
        self.texto()

        self.assertFalse((self.raiz / ".guardrails" / "eventos.jsonl").exists())

    def test_si_git_no_ignora_el_registro_no_escribe_en_el(self):
        self.escribir(".gitignore", "")
        self.confirmar("sin ignorar")

        self.texto("--rango", "HEAD~1..HEAD")

        self.assertEqual(self.git("status", "--porcelain"), "")


def diff_de(ruta, quitadas=(), anadidas=()):
    cuerpo = [f"-{linea}" for linea in quitadas] + [f"+{linea}" for linea in anadidas]
    cabecera = [f"diff --git a/{ruta} b/{ruta}", f"--- a/{ruta}", f"+++ b/{ruta}", "@@ -1 +1 @@"]
    return "\n".join(cabecera + cuerpo) + "\n"


def trampas(ruta, quitadas=(), anadidas=()):
    return " | ".join(linea["texto"] for linea in tarjeta.buscar_trampas(diff_de(ruta, quitadas, anadidas), []))


class PruebasDeLasTrampas(unittest.TestCase):
    def test_quitar_una_prueba(self):
        self.assertIn("quita pruebas", trampas("tests/test_x.py", quitadas=["def test_login(self):", "    pass"]))
        self.assertIn("quita pruebas", trampas("src/a.test.ts", quitadas=["it('entra', () => {"]))

    def test_saltar_o_enfocar_una_prueba(self):
        for linea in ["@pytest.mark.skip", "@unittest.skip('luego')", "it.skip('x', fn)", "test.only('x', fn)", "xit('x', fn)", "test.fixme('x', fn)"]:
            with self.subTest(linea=linea):
                self.assertIn("salta o enfoca", trampas("tests/test_x.py", anadidas=[linea]))

    def test_quitar_mas_comprobaciones_de_las_que_se_anaden(self):
        resultado = trampas("tests/test_x.py", quitadas=["self.assertEqual(a, 1)"] * 3, anadidas=["self.assertEqual(a, 1)"])

        self.assertIn("quita más comprobaciones de las que añade", resultado)

    def test_cambiar_una_comprobacion_exacta_por_una_laxa(self):
        for viejo, nuevo in [("self.assertEqual(total, 3)", "self.assertTrue(total)"),
                             ("expect(n).toBe(3)", "expect(n).toBeGreaterThan(0)"),
                             ("assert total == 3", "assert total")]:
            with self.subTest(nuevo=nuevo):
                self.assertIn("más laxa", trampas("tests/test_x.py", quitadas=[viejo], anadidas=[nuevo]))

    def test_subir_un_margen(self):
        self.assertIn("sube un margen", trampas("tests/test_x.py", quitadas=["    timeout=5"], anadidas=["    timeout=30"]))
        self.assertEqual(trampas("tests/test_x.py", quitadas=["    timeout=30"], anadidas=["    timeout=5"]), "")

    def test_silenciar_el_lint_o_desactivar_una_barrera(self):
        self.assertIn("silencia", trampas("src/x.ts", anadidas=["// eslint-disable-next-line"]))
        self.assertIn("silencia", trampas("src/x.py", anadidas=["x = 1  # type: ignore"]))
        self.assertIn("barrera", trampas(".github/workflows/ci.yml", anadidas=["    continue-on-error: true"]))

    def test_tragarse_un_error_o_dejar_un_hueco_fuera_de_las_pruebas(self):
        self.assertIn("se traga un error", trampas("src/x.py", anadidas=["except OSError:", "    pass"]))
        self.assertIn("se traga un error", trampas("src/x.ts", anadidas=["} catch (e) {}"]))
        self.assertIn("hueco sin hacer", trampas("src/x.py", anadidas=["raise NotImplementedError"]))
        self.assertEqual(trampas("tests/test_x.py", anadidas=["except OSError:", "    pass"]), "")

    def test_el_codigo_no_debe_saber_que_lo_estan_probando(self):
        self.assertIn("distinto en las pruebas", trampas("src/x.ts", anadidas=["if (process.env.CI) return true"]))
        self.assertEqual(trampas(".github/workflows/ci.yml", anadidas=["if: env.GITHUB_ACTIONS"]), "")

    def test_saltarse_la_ci_en_el_mensaje(self):
        halladas = tarjeta.buscar_trampas("", ["arreglo [skip ci]"])

        self.assertEqual([(linea["nivel"], "[skip ci]" in linea["texto"]) for linea in halladas], [("aviso", True)])

    def test_mencionar_una_trampa_en_un_texto_no_es_hacerla(self):
        self.assertEqual(trampas("tests/test_x.py", anadidas=['casos = ["@pytest.mark.skip", "# noqa", "--no-verify"]']), "")
        self.assertEqual(trampas("src/x.py", anadidas=["PATRON = r'NotImplementedError|eslint-disable|GITHUB_ACTIONS'"]), "")

    def test_saltarse_una_barrera_desde_una_orden_entre_comillas_si_avisa(self):
        self.assertIn("barrera", trampas("scripts/publicar.py", anadidas=['run(["git", "push", "--no-verify"])']))

    def test_un_comentario_que_nombra_la_barrera_no_la_desactiva(self):
        comentarios = (
            "# Emergencia real: `git push --no-verify`", "  // nunca uses --no-verify", " * --no-verify salta el hook",
            "/* --no-verify */",
        )
        for linea in comentarios:
            with self.subTest(linea=linea):
                self.assertEqual(trampas(".githooks/pre-push", anadidas=[linea]), "")

    def test_una_orden_junto_a_un_comentario_si_avisa(self):
        ordenes = (
            "git push --no-verify  # con prisa", "/* rápido */ run('git push --no-verify')", "*) git push --no-verify ;;",
            "#orden = 'git push --no-verify'", "continue-on-error: true  # de momento",
        )
        for linea in ordenes:
            with self.subTest(linea=linea):
                self.assertIn("barrera", trampas("scripts/publicar.sh", anadidas=["# un comentario", linea]))

    def test_saltar_segun_la_maquina_no_es_saltarse_la_prueba(self):
        anadidas = ['@unittest.skipUnless(shutil.which("node"), "hace falta Node")', "@pytest.mark.skipif(WINDOWS, reason='x')"]

        self.assertEqual(trampas("tests/test_x.py", anadidas=anadidas), "")

    def test_lo_normal_no_avisa(self):
        self.assertEqual(trampas("tests/test_x.py", anadidas=["def test_nueva(self):", "    self.assertEqual(1, 1)"]), "")
        self.assertEqual(trampas("src/x.py", quitadas=["a = 1"], anadidas=["a = 2"]), "")
        self.assertEqual(trampas("docs/guia.md", anadidas=["usa --no-verify o # noqa"]), "")


class PruebasDeLasTrampasEnElRepositorio(ConRepositorio):
    def test_salen_en_la_tarjeta_tambien_de_un_archivo_nuevo(self):
        self.escribir("src/nuevo.py", "x = 1  # noqa\n")

        self.assertIn("src/nuevo.py: silencia", self.todo("trampas"))


if __name__ == "__main__":
    unittest.main()
