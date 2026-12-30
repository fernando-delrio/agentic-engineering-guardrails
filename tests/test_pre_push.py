"""La plantilla del pre-push de verdad: con git, en un repositorio temporal y contra un remoto desnudo."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RAIZ_DEL_PLUGIN = Path(__file__).resolve().parents[1]
PLANTILLA = RAIZ_DEL_PLUGIN / "skills" / "montar-guardarrailes" / "plantillas" / "pre-push"
TARJETA = RAIZ_DEL_PLUGIN / "scripts" / "tarjeta.py"
INICIO, FIN = "COMPROBACIONES=(", "\n)\n"


def con_comprobaciones(plantilla, comando):
    antes, resto = plantilla.split(INICIO, 1)
    return f'{antes}{INICIO}\n  "{comando}"{FIN}{resto.split(FIN, 1)[1]}'


@unittest.skipUnless(shutil.which("bash"), "hace falta bash")
class PruebasDelPrePush(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name) / "proyecto"
        self.raiz.mkdir()
        remoto = Path(temporal.name) / "remoto.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remoto)], check=True, capture_output=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "prueba@example.com")
        self.git("config", "user.name", "Prueba")
        self.git("config", "core.autocrlf", "false")
        self.git("config", "core.hooksPath", ".githooks")
        self.git("remote", "add", "origin", str(remoto))
        self.instalar("python -c pass")

    def instalar(self, comprobacion):
        ganchos = self.raiz / ".githooks"
        ganchos.mkdir(exist_ok=True)
        contenido = con_comprobaciones(PLANTILLA.read_text(encoding="utf-8"), comprobacion)
        (ganchos / "pre-push").write_bytes(contenido.encode("utf-8"))
        (ganchos / "pre-push").chmod(0o755)
        shutil.copy(TARJETA, ganchos / "tarjeta.py")
        (self.raiz / ".gitignore").write_text(".guardrails/eventos.jsonl\n__pycache__/\n", encoding="utf-8")
        self.confirmar("arnés")

    def git(self, *argumentos):
        orden = ["git", "-C", str(self.raiz), *argumentos]
        return subprocess.run(orden, capture_output=True, encoding="utf-8", errors="replace", check=True)

    def confirmar(self, mensaje):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", mensaje)

    def subir(self, rama):
        orden = ["git", "-C", str(self.raiz), "push", "origin", f"HEAD:{rama}"]
        proceso = subprocess.run(orden, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        return proceso.returncode, proceso.stdout + proceso.stderr

    def test_si_un_python_falla_la_casilla_se_intenta_con_el_otro(self):
        texto = PLANTILLA.read_text(encoding="utf-8")
        funcion = texto.split("cuidar_casilla() {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn('--commit "$2" && return', funcion)
        self.assertIn("no se ha podido poner al día la casilla", funcion)

    def test_en_una_rama_que_no_es_main_enseña_la_tarjeta_y_sube(self):
        codigo, salida = self.subir("rama")

        self.assertEqual(codigo, 0, salida)
        self.assertIn("Antes de subir", salida)
        self.assertIn("Qué cambió", salida)
        self.assertNotIn("pre-push: python -c pass", salida)

    def test_en_main_la_tarjeta_sabe_que_comprobaciones_han_pasado(self):
        codigo, salida = self.subir("main")

        self.assertEqual(codigo, 0, salida)
        self.assertIn("el pre-push ha pasado: python -c pass", salida)

    def test_en_main_los_cambios_sin_commitear_siguen_bloqueando(self):
        (self.raiz / "a_medias.txt").write_text("x\n", encoding="utf-8")

        codigo, salida = self.subir("main")

        self.assertEqual(codigo, 1, salida)
        self.assertIn("hay cambios sin commitear", salida)

    def test_en_main_una_comprobacion_que_falla_sigue_bloqueando(self):
        self.instalar("python -c 'raise SystemExit(1)'")

        codigo, salida = self.subir("main")

        self.assertEqual(codigo, 1, salida)
        self.assertIn("falla", salida)

    def test_la_segunda_subida_cuenta_solo_lo_nuevo(self):
        self.subir("main")
        (self.raiz / "nuevo.py").write_text("x = 1\n", encoding="utf-8")
        self.confirmar("uno más")

        codigo, salida = self.subir("main")

        self.assertEqual(codigo, 0, salida)
        self.assertIn("Qué cambió: 1 archivo,", salida)

    def test_sin_la_tarjeta_sube_igual_y_lo_dice(self):
        (self.raiz / ".githooks" / "tarjeta.py").unlink()
        self.confirmar("sin tarjeta")

        codigo, salida = self.subir("rama")

        self.assertEqual(codigo, 0, salida)
        self.assertIn("no se ha podido enseñar la tarjeta", salida)

    def poner_casilla(self, contenido):
        (self.raiz / ".githooks" / "casilla_ci.py").write_text(contenido, encoding="utf-8")
        self.confirmar("casilla")

    def test_avisa_a_la_casilla_de_la_ci_con_la_rama_y_el_commit(self):
        self.poner_casilla("import sys\nprint('CASILLA', *sys.argv[1:])\n")

        codigo, salida = self.subir("feat/algo")

        self.assertEqual(codigo, 0, salida)
        self.assertRegex(salida, r"CASILLA --al-subir --raiz \S+ --rama feat/algo --commit [0-9a-f]{40}")

    def test_si_la_casilla_falla_o_no_esta_se_sube_igual(self):
        codigo, salida = self.subir("sin-ella")
        self.assertEqual(codigo, 0, salida)
        self.poner_casilla("raise SystemExit(3)\n")

        codigo, salida = self.subir("falla")

        self.assertEqual(codigo, 0, salida)

    def test_una_subida_bloqueada_no_toca_la_casilla(self):
        self.instalar("python -c 'raise SystemExit(1)'")
        self.poner_casilla("print('CASILLA')\n")

        codigo, salida = self.subir("main")

        self.assertEqual(codigo, 1, salida)
        self.assertNotIn("CASILLA", salida)

    def test_borrar_una_rama_no_enseña_nada(self):
        self.subir("rama")

        codigo, salida = self.subir_borrado("rama")

        self.assertEqual(codigo, 0, salida)
        self.assertNotIn("Antes de subir", salida)

    def test_una_referencia_con_espacios_no_se_salta_la_guarda_de_main(self):
        self.instalar("python -c 'raise SystemExit(1)'")
        cabeza = self.git("rev-parse", "HEAD").stdout.strip()
        linea = f"HEAD^{{/un arreglo}} {cabeza} refs/heads/main {'0' * 40}\n"

        proceso = subprocess.run([shutil.which("bash"), ".githooks/pre-push"], cwd=self.raiz, input=linea, capture_output=True,
                                 encoding="utf-8", errors="replace", timeout=120)

        self.assertEqual(proceso.returncode, 1, proceso.stdout + proceso.stderr)
        self.assertIn("falla «", proceso.stdout)

    def subir_borrado(self, rama):
        orden = ["git", "-C", str(self.raiz), "push", "origin", f":{rama}"]
        proceso = subprocess.run(orden, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        return proceso.returncode, proceso.stdout + proceso.stderr


if __name__ == "__main__":
    unittest.main()
