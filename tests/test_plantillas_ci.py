"""Las CI que se montan en un proyecto, y la del plugin, cumplen lo que recomiendan."""

import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PLANTILLAS = RAIZ / "skills" / "montar-guardarrailes" / "plantillas"
COMPLETAS = (PLANTILLAS / "ci_node.yml", PLANTILLAS / "ci_python.yml", RAIZ / ".github" / "workflows" / "ci.yml")
TODAS = (*COMPLETAS, PLANTILLAS / "ci_auditoria.yml")
ACCION = re.compile(r"uses:\s*(\S+)(.*)")
FIJADA = re.compile(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}")
TRABAJO = re.compile(r"^  ([\w-]+):$", re.MULTILINE)
NECESITA = re.compile(r"^    needs: \[(.*)\]$", re.MULTILINE)
EXPRESION = re.compile(r"\$\{\{")


def leer(archivo):
    return archivo.read_text(encoding="utf-8")


def trabajos_de(texto):
    return TRABAJO.findall(texto.split("\njobs:\n", 1)[1])


def ordenes_de(texto):
    """Las líneas que ejecuta una terminal: las de «run:» y las de su bloque."""
    margen = None
    for linea in texto.splitlines():
        sangria = len(linea) - len(linea.lstrip())
        if margen is not None and linea.strip() and sangria <= margen:
            margen = None
        if margen is not None:
            yield linea
        if re.match(r"\s*(- )?run:", linea):
            margen = linea.index("run:")
            yield linea


class PruebasDeLasCI(unittest.TestCase):
    def en_cada(self, archivos):
        return [leer(archivo) for archivo in archivos]

    def test_solo_pueden_leer(self):
        for texto in self.en_cada(TODAS):
            self.assertRegex(texto, r"(?m)^permissions:\n  contents: read$")
            self.assertNotIn(": write", texto)
            self.assertNotIn("pull_request_target", texto)

    def test_las_acciones_van_fijadas_por_commit_y_dicen_su_version(self):
        for texto in self.en_cada(TODAS):
            for accion, nota in ACCION.findall(texto):
                self.assertTrue(FIJADA.fullmatch(accion), accion)
                self.assertRegex(nota, r"# v\d+\.\d+\.\d+")

    def test_listo_espera_a_todos_y_corre_aunque_fallen(self):
        for texto in self.en_cada(COMPLETAS):
            otros = [trabajo for trabajo in trabajos_de(texto) if trabajo != "listo"]
            de_listo = texto.split("\n  listo:\n", 1)[1]
            self.assertEqual(sorted(NECESITA.search(de_listo)[1].split(", ")), sorted(otros))
            self.assertIn("if: always()", de_listo)

    def test_ningun_texto_ajeno_entra_en_una_orden(self):
        for texto in self.en_cada(TODAS):
            self.assertEqual([linea for linea in ordenes_de(texto) if EXPRESION.search(linea)], [])

    def test_lo_que_se_descarga_se_comprueba(self):
        for texto in self.en_cada(COMPLETAS):
            self.assertEqual(texto.count("curl "), texto.count("sha256sum -c"))
            self.assertNotRegex(texto, r"\| *(ba)?sh\b")

    def test_las_claves_no_se_ensenan(self):
        for texto in self.en_cada(COMPLETAS):
            self.assertIn("--redact", texto)

    def test_node_instala_lo_que_dice_el_archivo_de_versiones_y_sin_ejecutar_nada(self):
        texto = leer(PLANTILLAS / "ci_node.yml")
        self.assertNotRegex(texto, r"npm (install|i)\b")
        self.assertEqual(texto.count("npm ci"), texto.count("npm ci --ignore-scripts"))

    def test_en_main_no_se_cancela_ninguna_ejecucion(self):
        for texto in self.en_cada(COMPLETAS):
            self.assertIn("cancel-in-progress: ${{ github.event_name == 'pull_request' }}", texto)
            self.assertIn("github.event.pull_request.number || github.sha", texto)

    def test_un_fallo_a_mitad_de_una_tuberia_no_pasa(self):
        for nombre in ("ci_node.yml", "ci_python.yml"):
            self.assertIn("\ndefaults:\n  run:\n    shell: bash\n", leer(PLANTILLAS / nombre))

    def test_ruff_respeta_lo_excluido(self):
        self.assertIn("ruff format --check --force-exclude --", leer(PLANTILLAS / "ci_python.yml"))

    def test_cada_trabajo_tiene_un_limite_de_tiempo(self):
        for texto in self.en_cada(COMPLETAS):
            self.assertEqual(texto.count("timeout-minutes:"), len(trabajos_de(texto)))


    def test_lo_que_no_se_usa_se_mira_con_la_version_fijada_y_solo_avisa(self):
        for nombre, version in (("ci_node.yml", r"knip@\d+\.\d+\.\d+"), ("ci_python.yml", r"vulture==\d+\.\d+")):
            trabajo = leer(PLANTILLAS / nombre).split("\n  sin_uso:\n", 1)[1].split("\n  listo:\n", 1)[0]
            self.assertRegex(trabajo, version)
            # Sin apagar el trabajo: lo que no deja que pare es que «Listo» no lo cuenta.
            self.assertNotIn("continue-on-error", trabajo)
            self.assertIn("informe: ${{ steps.mirar.outputs.informe }}", trabajo)


if __name__ == "__main__":
    unittest.main()
