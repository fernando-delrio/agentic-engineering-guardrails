"""Lo que deja de usarse por un cambio: solo lo nuevo, y nunca «nada» si no se ha podido mirar."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import barreras_ci  # noqa: E402
import sin_uso  # noqa: E402

# Hace de knip: da por no usado todo archivo de src/ que nadie nombra en src/app.js (ni en tests/, sin --production).
KNIP_DE_MENTIRA = """
import json, sys
from pathlib import Path
if Path("ROTO").exists():
    sys.exit("knip: configuracion rota")
donde = [Path("src/app.js")] + ([] if "--production" in sys.argv else list(Path("tests").glob("*.js")))
usado = "".join(uno.read_text(encoding="utf-8") for uno in donde if uno.exists())
sueltos = [uno.as_posix() for uno in sorted(Path("src").glob("*.js")) if uno.name != "app.js" and uno.stem not in usado]
print(json.dumps({"issues": [{"file": uno, "files": [{"name": uno}], "exports": [], "types": []} for uno in sueltos]}))
sys.exit(int(bool(sueltos)))
"""


def _escribir(raiz, archivos):
    for ruta, texto in archivos.items():
        destino = raiz / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")


class PruebasDelCambio(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name) / "proyecto"
        self.herramienta = Path(temporal.name) / "knip.py"
        self.herramienta.write_text(KNIP_DE_MENTIRA, encoding="utf-8")
        self.raiz.mkdir()
        self.git("init", "-q", "-b", "main")
        inicio = {"package.json": "{}", "knip.json": "{}", "src/app.js": "viva", "src/viva.js": "1", "src/antigua.js": "contenido viejo"}
        self.base = self.guardar(inicio)

    def git(self, *argumentos):
        quien = ("-c", "user.name=Prueba", "-c", "user.email=prueba@example.com", "-c", "commit.gpgsign=false")
        return subprocess.run(["git", "-C", str(self.raiz), *quien, *argumentos], check=True, capture_output=True, text=True).stdout.strip()

    def guardar(self, archivos):
        _escribir(self.raiz, archivos)
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "cambio")
        return self.git("rev-parse", "HEAD")

    def mirar(self, base=None):
        return sin_uso.informe_del_cambio(self.raiz, base or self.base, sin_uso.Herramienta("knip", (sys.executable, str(self.herramienta))))

    def nombres(self, informe):
        return [uno["archivo"] for uno in informe["nuevos"]]

    def test_solo_cuenta_lo_que_trae_el_cambio(self):
        self.guardar({"src/suelta.js": "1"})
        informe = self.mirar()
        self.assertTrue(informe["mirado"])
        self.assertEqual(self.nombres(informe), ["src/suelta.js"])

    def test_quitar_la_unica_llamada_tambien_cuenta(self):
        self.guardar({"src/app.js": "nada"})
        self.assertEqual(self.nombres(self.mirar()), ["src/viva.js"])

    def test_si_no_hay_nada_nuevo_lo_dice_habiendo_mirado(self):
        self.guardar({"README.md": "hola"})
        informe = self.mirar()
        self.assertEqual((informe["mirado"], informe["nuevos"]), (True, []))

    def test_cambiar_de_nombre_un_archivo_que_ya_sobraba_no_es_nuevo(self):
        self.git("mv", "src/antigua.js", "src/renombrada.js")
        self.guardar({})
        self.assertEqual(self.nombres(self.mirar()), [])

    def test_distingue_lo_que_solo_usan_las_pruebas(self):
        self.guardar({"src/envio.js": "1", "src/suelta.js": "1", "tests/envio.test.js": "envio"})
        self.assertEqual({uno["archivo"]: uno["solo_pruebas"] for uno in self.mirar()["nuevos"]}, {"src/envio.js": True, "src/suelta.js": False})

    def test_si_la_herramienta_falla_no_dice_que_no_hay_nada(self):
        self.guardar({"ROTO": "1"})
        informe = self.mirar()
        self.assertFalse(informe["mirado"])
        self.assertIn("knip", informe["motivo"])

    def test_si_falla_en_la_rama_de_destino_tampoco(self):
        rota = self.guardar({"ROTO": "1"})
        (self.raiz / "ROTO").unlink()
        self.guardar({"src/suelta.js": "1"})
        self.assertFalse(self.mirar(rota)["mirado"])

    def test_si_la_herramienta_no_existe_no_se_rompe(self):
        informe = sin_uso.informe_del_cambio(self.raiz, self.base, sin_uso.Herramienta("knip", ("no-existe-esta-orden",)))
        self.assertFalse(informe["mirado"])

    def test_sin_base_no_ensena_todo_el_proyecto_como_nuevo(self):
        informe = self.mirar(barreras_ci.DESDE_EL_PRINCIPIO)
        self.assertEqual((informe["mirado"], informe["nuevos"]), (False, []))
        self.assertIn("no hay una versión anterior", informe["motivo"])

    def test_sin_las_librerias_instaladas_no_mira(self):
        self.guardar({"package.json": '{"dependencies": {"express": "5"}}'})
        self.assertIn("librerías", self.mirar()["motivo"])

    def test_sin_configurar_avisa_de_que_puede_equivocarse(self):
        (self.raiz / "knip.json").unlink()
        self.guardar({"src/suelta.js": "1"})
        self.assertIn("knip.json", self.mirar()["nota"])

    def test_no_deja_copias_ni_cambia_nada(self):
        self.guardar({"src/suelta.js": "1"})
        self.mirar()
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_la_salida_es_una_sola_linea_aunque_el_nombre_traiga_saltos(self):
        informe = sin_uso.informe_con([sin_uso.Hallazgo("archivo", "src/a\nmalo=1.js", "")])
        self.assertEqual(len(sin_uso.linea_de_salida(informe).splitlines()), 1)

    def test_muchos_hallazgos_se_recortan_y_se_dice_cuantos_son(self):
        muchos = [sin_uso.Hallazgo("archivo", f"src/{numero}.js", "") for numero in range(sin_uso.MAX_HALLAZGOS + 5)]
        informe = sin_uso.informe_con(muchos)
        self.assertEqual((len(informe["nuevos"]), informe["total"]), (sin_uso.MAX_HALLAZGOS, sin_uso.MAX_HALLAZGOS + 5))

    @unittest.skipIf(os.name == "nt", "crear enlaces en Windows pide permisos; la CI usa Linux")
    def test_la_rama_de_destino_se_mira_con_las_librerias_puestas(self):
        (self.raiz / "node_modules").mkdir()
        _escribir(self.raiz, {".gitignore": "node_modules\n", "node_modules/una.txt": "1"})
        with sin_uso.copia_de(self.raiz, self.base) as copia:
            self.assertTrue((copia / "node_modules" / "una.txt").exists())
        self.assertTrue((self.raiz / "node_modules" / "una.txt").exists())


class PruebasDeLeer(unittest.TestCase):
    def test_knip_archivos_y_exportaciones(self):
        salida = json.dumps(
            {"issues": [{"file": "src/dos.js", "files": [], "exports": [{"name": "sola", "line": 1}], "types": [{"name": "Uno", "line": 2}]}]}
        )
        hallados = sin_uso.leer_knip(subprocess.CompletedProcess([], 1, salida, ""))
        self.assertEqual(hallados, [("exportación", "src/dos.js", "sola"), ("tipo", "src/dos.js", "Uno")])

    def test_knip_sin_json_es_un_fallo(self):
        for codigo, salida in ((2, ""), (1, "ERROR"), (0, "")):
            with self.subTest(codigo=codigo), self.assertRaises(sin_uso.NoSeHaPodidoMirar):
                sin_uso.leer_knip(subprocess.CompletedProcess([], codigo, salida, "ERROR"))

    def test_vulture_lee_funciones_y_metodos_y_deja_las_variables_al_lint(self):
        salida = "m.py:1: unused function 'nadie' (60% confidence)\nm.py:6: unused method 'met' (60% confidence)\nm.py:7: unused variable 'x' (60% confidence)\n"
        hallados = sin_uso.leer_vulture(subprocess.CompletedProcess([], 3, salida, ""))
        self.assertEqual(hallados, [("función", "m.py", "nadie"), ("método", "m.py", "met")])

    # vulture salta el archivo que no entiende y termina igual que si lo hubiera mirado todo.
    def test_vulture_con_un_archivo_que_no_entiende_es_un_fallo(self):
        proceso = subprocess.CompletedProcess([], 3, "m.py:1: unused function 'nadie' (60% confidence)\n", 'roto.py:1: invalid syntax at "def ("\n')
        with self.assertRaises(sin_uso.NoSeHaPodidoMirar):
            sin_uso.leer_vulture(proceso)

    def test_vulture_con_un_aviso_de_python_no_es_un_fallo(self):
        aviso = "m.py:3: SyntaxWarning: invalid escape sequence '\\d'\n"
        self.assertEqual(sin_uso.leer_vulture(subprocess.CompletedProcess([], 0, "", aviso)), [])

    def test_las_pruebas_de_python_no_cuentan_como_codigo(self):
        rutas = ["app/uno.py", "tests/test_uno.py", "app/test_dos.py", "conftest.py", "app/dos_test.py", "app/contests.py"]
        self.assertEqual([ruta for ruta in rutas if not sin_uso.es_prueba(ruta)], ["app/uno.py", "app/contests.py"])


if __name__ == "__main__":
    unittest.main()
