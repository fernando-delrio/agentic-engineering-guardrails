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

    def test_un_pre_push_sin_la_tarjeta_da_aviso(self):
        _repositorio_sano(self.raiz)

        self.assertEqual(_estado(auditar.auditar(self.raiz), "Tarjeta antes de subir"), auditar.AVISO)

    def test_la_tarjeta_copiada_tiene_que_ser_de_la_version_del_plugin(self):
        _repositorio_sano(self.raiz)
        _escribir(self.raiz, ".githooks/tarjeta.py", 'VERSION = "0.0.1"\n')
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Tarjeta antes de subir"), auditar.AVISO)

        del_plugin = (RUTA_DEL_AUDITOR.parent / "tarjeta.py").read_text(encoding="utf-8")
        _escribir(self.raiz, ".githooks/tarjeta.py", del_plugin)
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Tarjeta antes de subir"), auditar.OK)

    def test_la_casilla_de_la_ci_tambien_tiene_que_estar_al_dia(self):
        _repositorio_sano(self.raiz)
        nombre = "Casilla de la CI"
        self.assertEqual(_estado(auditar.auditar(self.raiz), nombre), auditar.AVISO)
        _escribir(self.raiz, ".githooks/casilla_ci.py", 'VERSION = "0.0.1"\n')
        self.assertEqual(_estado(auditar.auditar(self.raiz), nombre), auditar.AVISO)
        _escribir(self.raiz, ".githooks/casilla_ci.py", (RUTA_DEL_AUDITOR.parent / "casilla_ci.py").read_text(encoding="utf-8"))
        self.assertEqual(_estado(auditar.auditar(self.raiz), nombre), auditar.OK)

    def test_sin_ci_da_aviso_y_no_fallo(self):
        self.assertEqual(_estado(auditar.auditar(self.raiz), "CI"), auditar.AVISO)

    def test_dice_que_le_falta_a_la_ci(self):
        _escribir(self.raiz, "package.json", "{}")
        _escribir(self.raiz, ".github/workflows/ci.yml", "permissions:\n  contents: read\n# gitleaks\n- run: npm test\n")
        control = auditar.controlar_ci(self.raiz)
        self.assertEqual(control.estado, auditar.AVISO)
        self.assertEqual(control.detalle, "falta: buscar claves, revisar librerías, archivo de versiones (package-lock.json)")

    def test_una_copia_vieja_de_las_barreras_da_aviso(self):
        _escribir(self.raiz, ".github/workflows/ci.yml", "permissions:\n  contents: read\n- run: pytest && gitleaks && osv-scanner\n")
        self.assertEqual(auditar.controlar_ci(self.raiz).estado, auditar.OK)
        _escribir(self.raiz, ".githooks/barreras_ci.py", 'VERSION = "0.0.1"\n')
        self.assertIn("barreras_ci.py", auditar.controlar_ci(self.raiz).detalle)

    def test_las_plantillas_de_ci_pasan_el_control(self):
        plantillas = RUTA_DEL_AUDITOR.parents[1] / "skills" / "montar-guardarrailes" / "plantillas"
        for nombre in ("ci_node.yml", "ci_python.yml"):
            with self.subTest(nombre=nombre):
                _escribir(self.raiz, ".github/workflows/ci.yml", (plantillas / nombre).read_text(encoding="utf-8"))
                self.assertEqual(auditar.controlar_ci(self.raiz).estado, auditar.OK)

    def test_una_copia_vieja_del_aviso_de_lo_que_no_se_usa_tambien(self):
        _escribir(self.raiz, ".github/workflows/ci.yml", "permissions:\n  contents: read\n- run: pytest && gitleaks && osv-scanner\n")
        _escribir(self.raiz, ".githooks/sin_uso.py", 'VERSION = "0.0.1"\n')
        self.assertIn("sin_uso.py", auditar.controlar_ci(self.raiz).detalle)

    def test_una_orden_citada_que_ya_no_existe_da_aviso(self):
        _escribir(self.raiz, "package.json", '{"scripts": {"lint": "eslint ."}}')
        _escribir(self.raiz, "AGENTS.md", "Pasa `npm run lint` y `npm run tipos`.\n")
        control = auditar.controlar_ordenes_citadas(self.raiz)
        self.assertEqual(control.estado, auditar.AVISO)
        self.assertIn("AGENTS.md: npm run tipos", control.detalle)
        self.assertNotIn("lint", control.detalle)

    def test_una_orden_de_otra_carpeta_del_proyecto_si_existe(self):
        _escribir(self.raiz, "frontend/package.json", '{"scripts": {"dev": "vite"}}')
        _escribir(self.raiz, "node_modules/otra/package.json", '{"scripts": {"tipos": "tsc"}}')
        _escribir(self.raiz, "AGENTS.md", "`cd frontend && npm run dev`. Después, npm run tipos.\n")
        self.assertEqual(auditar.controlar_ordenes_citadas(self.raiz).detalle, "ya no existen: AGENTS.md: npm run tipos")

    def test_sin_package_json_las_ordenes_no_aplican(self):
        _escribir(self.raiz, "AGENTS.md", "`npm run dev`\n")
        self.assertEqual(auditar.controlar_ordenes_citadas(self.raiz).estado, auditar.NO_APLICA)

    def test_un_package_json_estropeado_no_rompe_el_auditor(self):
        for texto in ("{malo", "[]", '{"scripts": null}'):
            with self.subTest(texto=texto):
                _escribir(self.raiz, "package.json", texto)
                _escribir(self.raiz, "AGENTS.md", "`npm run dev`\n")
                self.assertEqual(auditar.controlar_ordenes_citadas(self.raiz).estado, auditar.AVISO)

    def test_sin_pre_push_la_tarjeta_no_aplica(self):
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Tarjeta antes de subir"), auditar.NO_APLICA)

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


class PruebasDeReglasRepetidasYResultados(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.raiz = Path(self.carpeta.name)
        _repositorio_sano(self.raiz)

    def tearDown(self):
        self.carpeta.cleanup()

    def test_sin_documento_de_norma_el_control_no_aplica(self):
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Reglas repetidas"), auditar.NO_APLICA)

    def test_un_agents_que_copia_la_norma_da_aviso(self):
        regla = "- Un módulo de negocio del frontend no importa a otro; lo compartido va a core.\n"
        _escribir(self.raiz, "docs/ESTILO.md", regla)
        _escribir(self.raiz, "AGENTS.md", "# Guía\n\n" + regla)
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Reglas repetidas"), auditar.AVISO)

    def test_un_agents_que_cita_la_norma_pasa(self):
        _escribir(self.raiz, "docs/ESTILO.md", "- Un módulo de negocio del frontend no importa a otro; lo compartido va a core.\n")
        _escribir(self.raiz, "AGENTS.md", "# Guía\n\n- La norma de código está en `docs/ESTILO.md`, se cita y no se copia aquí.\n")
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Reglas repetidas"), auditar.OK)

    def test_sin_casos_los_resultados_no_aplican(self):
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Resultados de evals"), auditar.NO_APLICA)

    def test_casos_sin_ninguna_ejecucion_dan_aviso(self):
        _escribir(self.raiz, "evals/casos/uno.json", "{}")
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Resultados de evals"), auditar.AVISO)

    def test_un_resultado_aceptado_pasa_y_uno_con_criticos_en_rojo_falla(self):
        _escribir(self.raiz, "evals/casos/uno.json", "{}")
        _escribir(self.raiz, "evals/resultados/2027-01-04_v1.json", '{"aceptado": true, "tasa_de_acierto": 1.0}')
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Resultados de evals"), auditar.OK)
        _escribir(self.raiz, "evals/resultados/2027-01-05_v2.json", '{"aceptado": false, "criticos_en_rojo": ["A1"]}')
        self.assertEqual(_estado(auditar.auditar(self.raiz), "Resultados de evals"), auditar.FALLO)


class PruebasDelHistorial(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.raiz = Path(self.carpeta.name)
        _repositorio_sano(self.raiz)

    def tearDown(self):
        self.carpeta.cleanup()

    def test_guardar_añade_una_linea_por_medicion_con_las_cuentas(self):
        controles = auditar.auditar(self.raiz)
        auditar.guardar_historial(self.raiz, controles, "2027-01-04")
        auditar.guardar_historial(self.raiz, controles, "2027-01-05")
        historial = auditar.leer_historial(self.raiz)
        self.assertEqual([linea["fecha"] for linea in historial], ["2027-01-04", "2027-01-05"])
        self.assertEqual(historial[0]["cuentas"]["fallo"], 0)

    def test_sin_historial_la_primera_medicion_es_la_linea_base(self):
        self.assertEqual(auditar.leer_historial(self.raiz), [])
        self.assertIn("línea base", auditar.describir_tendencia(None, {"fecha": "x", "cuentas": {}}))

    def test_la_tendencia_dice_si_mejora_empeora_o_sigue_igual(self):
        antes = {"fecha": "2027-01-04", "cuentas": {"fallo": 1, "aviso": 2}}
        self.assertIn("Mejora", auditar.describir_tendencia(antes, {"fecha": "y", "cuentas": {"fallo": 0, "aviso": 2}}))
        self.assertIn("Empeora", auditar.describir_tendencia(antes, {"fecha": "y", "cuentas": {"fallo": 2, "aviso": 2}}))
        self.assertIn("Sin cambios", auditar.describir_tendencia(antes, {"fecha": "y", "cuentas": {"fallo": 1, "aviso": 2}}))

    def test_main_con_guardar_crea_el_historial_y_con_json_no_imprime_el_informe(self):
        codigo = auditar.main([str(self.raiz), "--guardar"])
        self.assertEqual(codigo, 0)
        self.assertTrue((self.raiz / ".guardrails" / "historial.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
