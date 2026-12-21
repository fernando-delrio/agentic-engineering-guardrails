"""Pruebas del auditor: cada control con un repositorio mínimo hecho en una carpeta temporal."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

RUTA_DEL_AUDITOR = Path(__file__).resolve().parents[1] / "scripts" / "auditar.py"
ESPECIFICACION = importlib.util.spec_from_file_location("auditar", RUTA_DEL_AUDITOR)
auditar = importlib.util.module_from_spec(ESPECIFICACION)
ESPECIFICACION.loader.exec_module(auditar)

SETTINGS_COMPLETO = (
    '{"permissions": {"deny": ["Read(./.env)", "Bash(git add *)", '
    '"Bash(git commit *)", "Bash(git push *)"]}}'
)


def _escribir(raiz, nombre, texto):
    ruta = raiz / nombre
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


def _repositorio_sano(raiz):
    _escribir(raiz, "AGENTS.md", "# Guía\n\nLee `docs/uno.md`.\n")
    _escribir(raiz, "CLAUDE.md", "@AGENTS.md\n")
    _escribir(raiz, "MEMORY.md", "# Estado\n")
    _escribir(raiz, "docs/uno.md", "uno\n")
    _escribir(raiz, ".claude/settings.json", SETTINGS_COMPLETO)
    _escribir(raiz, ".githooks/pre-push", "#!/bin/sh\n")


def _estado(controles, nombre):
    return next(control.estado for control in controles if control.nombre == nombre)


class PruebasDelAuditor(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.raiz = Path(self.carpeta.name)

    def tearDown(self):
        self.carpeta.cleanup()

    def test_un_repositorio_sano_no_tiene_fallos(self):
        _repositorio_sano(self.raiz)
        controles = auditar.auditar(self.raiz)
        self.assertEqual([c.nombre for c in controles if c.estado == auditar.FALLO], [])

    def test_sin_permisos_de_git_falla(self):
        _repositorio_sano(self.raiz)
        _escribir(self.raiz, ".claude/settings.json", '{"permissions": {"deny": []}}')
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Permisos del agente"), auditar.FALLO)

    def test_una_memoria_demasiado_larga_falla(self):
        _repositorio_sano(self.raiz)
        _escribir(self.raiz, "MEMORY.md", "línea\n" * (auditar.MAX_LINEAS_DE_MEMORIA + 1))
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Memoria del proyecto"), auditar.FALLO)

    def test_una_ruta_citada_que_no_existe_falla(self):
        _repositorio_sano(self.raiz)
        _escribir(self.raiz, "AGENTS.md", "Lee `docs/no-existe.md`.\n")
        controles = auditar.auditar(self.raiz)
        self.assertEqual(_estado(controles, "Rutas que citan AGENTS.md y CLAUDE.md"), auditar.FALLO)

    def test_un_enlace_roto_del_mapa_de_specs_falla(self):
        _repositorio_sano(self.raiz)
        _escribir(self.raiz, "specs/MAPA.md", "| [001](001-a/spec.md) |\n")
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Mapa de specs"), auditar.FALLO)


class PruebasDeFallosConComprobacion(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.raiz = Path(self.carpeta.name)
        _repositorio_sano(self.raiz)
        _escribir(self.raiz, "tests/test_uno.py", "def test_uno(): pass\n")

    def tearDown(self):
        self.carpeta.cleanup()

    def _estado_con(self, registro):
        _escribir(self.raiz, "ERRORES_APRENDIDOS.md", "# Errores\n\n" + registro)
        return _estado(auditar.auditar(self.raiz), "Fallos con comprobación")

    def test_una_entrada_con_prueba_real_cuenta_como_comprobada(self):
        registro = "## 01/01/2027 — Fallo\n\n**Comprobación:** `tests/test_uno.py::test_uno`\n"
        self.assertEqual(self._estado_con(registro), auditar.OK)

    def test_una_entrada_sin_el_campo_falla(self):
        self.assertEqual(self._estado_con("## 01/01/2027 — Fallo\n\nSolo texto.\n"), auditar.FALLO)

    def test_una_prueba_citada_que_no_existe_falla(self):
        registro = "## 01/01/2027 — Fallo\n\n**Comprobación:** `tests/test_fantasma.py`\n"
        self.assertEqual(self._estado_con(registro), auditar.FALLO)

    def test_una_prueba_citada_con_un_nombre_que_ya_no_existe_falla(self):
        registro = "## 01/01/2027 — Fallo\n\n**Comprobación:** `tests/test_uno.py::test_renombrada`\n"
        self.assertEqual(self._estado_con(registro), auditar.FALLO)

    def test_no_automatizable_exige_un_motivo(self):
        sin_motivo = "## 01/01/2027 — Fallo\n\n**Comprobación:** no automatizable\n"
        self.assertEqual(self._estado_con(sin_motivo), auditar.FALLO)

    def test_no_automatizable_con_motivo_es_valido(self):
        registro = "## 01/01/2027 — Fallo\n\n**Comprobación:** no automatizable — depende del PC\n"
        self.assertEqual(self._estado_con(registro), auditar.OK)

    def test_el_ejemplo_dentro_de_un_bloque_de_codigo_no_cuenta_como_entrada(self):
        plantilla = "```markdown\n## DD/MM/AAAA — Ejemplo\n\n**Comprobación:** `no/existe.py`\n```\n"
        self.assertEqual(self._estado_con(plantilla), auditar.OK)

    def test_lo_que_no_parece_una_ruta_se_ignora_junto_a_la_prueba_real(self):
        registro = (
            "## 01/01/2027 — Fallo\n\n"
            "**Comprobación:** `tests/test_uno.py` y la opción `--no-locale` con `NOMBRE_DE_CONSTANTE`\n"
        )
        self.assertEqual(self._estado_con(registro), auditar.OK)

    def test_una_entrada_pendiente_es_un_aviso_y_no_un_fallo(self):
        registro = "## 01/01/2027 — Fallo\n\n**Comprobación:** pendiente\n"
        self.assertEqual(self._estado_con(registro), auditar.AVISO)


if __name__ == "__main__":
    unittest.main()
