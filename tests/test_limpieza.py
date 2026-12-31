"""La limpieza del mes: tres listas, lo más antiguo primero, y sin cambiar nada."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import limpieza  # noqa: E402
import sin_uso  # noqa: E402


class PruebasDeLaLimpieza(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.git("init", "-q", "-b", "main")
        self.guardar("2023-01-01", rutas={"package.json": "{}", "knip.json": "{}"})

    def git(self, *argumentos, fecha="2026-12-01T10:00:00"):
        quien = ("-c", "user.name=Prueba", "-c", "user.email=prueba@example.com", "-c", "commit.gpgsign=false")
        entorno = {**limpieza.os.environ, "GIT_AUTHOR_DATE": fecha, "GIT_COMMITTER_DATE": fecha}
        return subprocess.run(["git", "-C", str(self.raiz), *quien, *argumentos], check=True, capture_output=True, text=True, env=entorno).stdout

    def guardar(self, fecha, **archivos):
        for ruta, texto in archivos.pop("rutas").items():
            destino = self.raiz / ruta
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(texto, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "cambio", fecha=f"{fecha}T10:00:00")

    def informe(self, hallazgos=None, fallo=""):
        def mirar(*_, **__):
            if fallo:
                raise sin_uso.NoSeHaPodidoMirar(fallo)
            return hallazgos or []

        with (
            mock.patch.object(limpieza, "herramientas_de", return_value=[sin_uso.Herramienta("knip", ("knip",))]),
            mock.patch.object(sin_uso, "mirar_carpeta", mirar),
        ):
            return limpieza.escribir_informe(self.raiz)

    def test_el_codigo_sin_uso_sale_con_su_fecha_y_lo_mas_antiguo_primero(self):
        self.guardar("2026-05-02", rutas={"src/nuevo.js": "1"})
        self.guardar("2025-03-01", rutas={"src/viejo.js": "1"})
        texto = self.informe([sin_uso.Hallazgo("archivo", "src/nuevo.js", ""), sin_uso.Hallazgo("archivo", "src/viejo.js", "")])
        self.assertLess(texto.index("2025-03-01  archivo src/viejo.js"), texto.index("2026-05-02  archivo src/nuevo.js"))

    def test_la_fecha_es_la_del_ultimo_cambio(self):
        self.guardar("2025-03-01", rutas={"src/uno.js": "1"})
        self.guardar("2026-06-01", rutas={"src/uno.js": "2"})
        self.assertIn("2026-06-01  archivo src/uno.js", self.informe([sin_uso.Hallazgo("archivo", "src/uno.js", "")]))

    def test_si_no_se_ha_podido_mirar_lo_dice(self):
        self.guardar("2026-01-01", rutas={"src/uno.js": "1"})
        texto = self.informe(fallo="knip ha terminado con error")
        self.assertIn("no se ha podido mirar", texto)
        self.assertNotIn("nada", texto.split("Excepciones")[0])

    def test_las_excepciones_salen_con_su_fecha_y_si_llevan_motivo(self):
        self.guardar("2024-02-01", rutas={"src/a.js": "// eslint-disable-next-line no-console\nconsole.log(1)\n"})
        self.guardar("2025-02-01", rutas={"b.py": "import x  # noqa: E402 -- hay que tocar antes la ruta\n"})
        texto = self.informe()
        self.assertIn("2024-02-01  src/a.js:1  eslint-disable-next-line  SIN MOTIVO", texto)
        self.assertIn("2025-02-01  b.py:1  noqa", texto)
        self.assertNotIn("b.py:1  noqa  SIN MOTIVO", texto)
        self.assertLess(texto.index("src/a.js:1"), texto.index("b.py:1"))

    # Nombrar una excepción no es usarla: el mismo error que tuvo el hook de git en la 0.11.
    def test_nombrar_una_excepcion_en_un_documento_o_en_un_texto_no_cuenta(self):
        self.guardar("2025-01-01", rutas={"NORMA.md": "// eslint-disable-next-line x\n", "c.py": 'REGLA = "eslint-disable"\n'})
        self.assertIn("Excepciones a las normas: ninguna", self.informe())

    def test_las_repetidas_en_un_archivo_salen_en_una_linea_con_la_fecha_mas_antigua(self):
        self.guardar("2024-02-01", rutas={"a.py": "import a  # noqa\n"})
        self.guardar("2025-02-01", rutas={"a.py": "import a  # noqa\nimport b  # noqa\nimport c  # noqa -- la ruta va antes\n"})
        texto = self.informe()
        self.assertIn("2024-02-01  a.py:1  noqa  SIN MOTIVO  (2 veces)", texto)
        self.assertIn("2025-02-01  a.py:3  noqa\n", texto)
        self.assertIn("Excepciones a las normas: 3 en 2 líneas", texto)

    def test_las_ordenes_que_ya_no_existen_salen(self):
        self.guardar("2025-01-01", rutas={"package.json": '{"scripts": {}}', "AGENTS.md": "`npm run tipos`\n"})
        self.assertIn("AGENTS.md: npm run tipos", self.informe())

    def test_no_cambia_nada(self):
        self.guardar("2025-01-01", rutas={"src/uno.js": "1"})
        self.informe([sin_uso.Hallazgo("archivo", "src/uno.js", "")])
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_una_lista_larga_se_recorta_y_dice_cuantos_quedan(self):
        muchos = [sin_uso.Hallazgo("archivo", f"src/{numero}.js", "") for numero in range(limpieza.MAX_POR_LISTA + 3)]
        self.assertIn("… y 3 más", self.informe(muchos))


class PruebasDeLasHerramientas(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)

    def test_sin_instalar_no_descarga_nada_por_su_cuenta(self):
        (self.raiz / "package.json").write_text("{}", encoding="utf-8")
        with mock.patch.object(limpieza.shutil, "which", return_value=None):
            (knip,) = limpieza.herramientas_de(self.raiz, limpieza.SOLO_INSTALADAS)
        self.assertEqual(knip.orden, ())

    def test_con_permiso_usa_la_version_fijada(self):
        (self.raiz / "package.json").write_text("{}", encoding="utf-8")
        with mock.patch.object(limpieza.shutil, "which", return_value=None):
            (knip,) = limpieza.herramientas_de(self.raiz, limpieza.PUEDE_DESCARGAR)
        self.assertEqual(knip.orden, ("npx", "--yes", f"knip@{sin_uso.VERSION_DE_KNIP}"))

    def test_las_plantillas_usan_las_mismas_versiones(self):
        plantillas = RAIZ / "skills" / "montar-guardarrailes" / "plantillas"
        self.assertIn(f"knip@{sin_uso.VERSION_DE_KNIP}", (plantillas / "ci_node.yml").read_text(encoding="utf-8"))
        self.assertIn(f"vulture=={sin_uso.VERSION_DE_VULTURE}", (plantillas / "ci_python.yml").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
