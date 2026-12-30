"""La casilla de la CI dice siempre la verdad sobre el último commit del PR, y no se toca nada más."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import casilla_ci  # noqa: E402

URL = "https://github.com/equipo/tienda/pull/7"
VIEJO, NUEVO = "a" * 40, "b" * 40
CASILLA = "CI is green"
CUERPO = "Hola ñ\r\n\r\n- [x] I read the guide\r\n- [ ] CI is green\r\n\r\nFin"
BIEN = {"__typename": "CheckRun", "status": "COMPLETED", "conclusion": "SUCCESS"}
MAL = {**BIEN, "conclusion": "FAILURE"}
EN_MARCHA = {"__typename": "CheckRun", "status": "IN_PROGRESS", "conclusion": ""}
SALTADA = {**BIEN, "conclusion": "SKIPPED"}
ESTADO_BIEN = {"__typename": "StatusContext", "state": "SUCCESS"}
ESTADO_PENDIENTE = {"__typename": "StatusContext", "state": "PENDING"}


class GitHubFalso:
    """Da una respuesta por lectura; la última se repite. Al escribir, cambia el cuerpo de todas."""

    def __init__(self, *lecturas, cuerpo=CUERPO, ejecuciones=()):
        self.ejecuciones = list(ejecuciones)
        self.lecturas = [{"headRefOid": VIEJO, "state": "OPEN", "statusCheckRollup": [], **una} for una in lecturas]
        self.cuerpo = cuerpo
        self.escrituras = []

    def __call__(self, argumentos, entrada=None):
        if argumentos[0] == "pr":
            return json.dumps({"body": self.cuerpo, **self._siguiente()})
        if entrada is None:
            return json.dumps({"workflow_runs": self.ejecuciones})
        self.cuerpo = json.loads(entrada)["body"]
        self.escrituras.append(argumentos)
        return "{}"

    def _siguiente(self):
        if len(self.lecturas) == 1:
            return self.lecturas[0]
        return self.lecturas.pop(0)


class ConGitHub(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.casa = Path(temporal.name)
        self.poner(mock.patch.object(casilla_ci.Path, "home", return_value=self.casa))
        self.dormir = self.poner(mock.patch.object(casilla_ci.time, "sleep"))
        self.permiso = casilla_ci.Permiso(URL, CASILLA, str(self.casa / "repo"), "mejora")

    def poner(self, parche):
        self.addCleanup(parche.stop)
        return parche.start()

    def con(self, *lecturas, **extra):
        github = GitHubFalso(*lecturas, **extra)
        self.poner(mock.patch.object(casilla_ci, "_gh", github))
        return github


class PruebasDelEstadoDeLaCI(unittest.TestCase):
    def test_solo_es_verde_si_todo_ha_terminado_bien_y_algo_se_ha_comprobado(self):
        casos = (
            ([BIEN, BIEN], casilla_ci.VERDE),
            ([BIEN, SALTADA, ESTADO_BIEN], casilla_ci.VERDE),
            ([], casilla_ci.SIN_DATOS),
            (None, casilla_ci.SIN_DATOS),
            ([SALTADA], casilla_ci.SIN_DATOS),
            ([BIEN, EN_MARCHA], casilla_ci.PENDIENTE),
            ([BIEN, ESTADO_PENDIENTE], casilla_ci.PENDIENTE),
            ([MAL, EN_MARCHA], casilla_ci.PENDIENTE),
            ([BIEN, MAL], casilla_ci.ROJA),
            ([BIEN, {**BIEN, "conclusion": "ACTION_REQUIRED"}], casilla_ci.ROJA),
            ([BIEN, {**BIEN, "conclusion": "ALGO_NUEVO"}], casilla_ci.ROJA),
        )
        for comprobaciones, esperado in casos:
            with self.subTest(comprobaciones=comprobaciones):
                self.assertEqual(casilla_ci.estado_de_la_ci(comprobaciones), esperado)


class PruebasDeLaLinea(unittest.TestCase):
    def test_marca_con_el_commit_y_conserva_todo_lo_demas(self):
        self.assertEqual(
            casilla_ci.cuerpo_marcado(CUERPO, CASILLA, VIEJO), CUERPO.replace("[ ] CI is green", "[x] CI is green (`aaaaaaa`)")
        )

    def test_desmarcar_quita_la_marca_y_el_commit(self):
        marcado = casilla_ci.cuerpo_marcado(CUERPO, CASILLA, VIEJO)
        self.assertEqual(casilla_ci.cuerpo_desmarcado(marcado, CASILLA), CUERPO)

    def test_cambia_el_commit_de_una_casilla_ya_marcada(self):
        marcado = casilla_ci.cuerpo_marcado(CUERPO, CASILLA, VIEJO)
        self.assertIn("- [x] CI is green (`bbbbbbb`)\r\n", casilla_ci.cuerpo_marcado(marcado, CASILLA, NUEVO))

    def test_si_la_linea_no_esta_o_esta_repetida_no_hay_cambio(self):
        for cuerpo in ("sin casillas", CUERPO + "\r\n- [ ] CI is green", "- [ ] CI is green, I think"):
            with self.subTest(cuerpo=cuerpo):
                self.assertIsNone(casilla_ci.cuerpo_marcado(cuerpo, CASILLA, VIEJO))

    def test_una_copia_en_un_bloque_de_codigo_no_estorba(self):
        cuerpo = "- [ ] CI is green\n```md\n- [ ] CI is green\n```"
        self.assertEqual(casilla_ci.cuerpo_marcado(cuerpo, CASILLA, VIEJO), cuerpo.replace("[ ] CI is green", "[x] CI is green (`aaaaaaa`)", 1))

    def test_desmarca_aunque_alguien_haya_escrito_en_la_linea_o_la_haya_repetido(self):
        casos = (
            ("- [x] CI is green (`aaaaaaa`), por fin", "- [ ] CI is green, por fin"),
            ("- [x] CI is green (`aaaaaaa`)\n- [x] CI is green (`aaaaaaa`)", "- [ ] CI is green\n- [ ] CI is green"),
        )
        for marcado, esperado in casos:
            with self.subTest(marcado=marcado):
                self.assertEqual(casilla_ci.cuerpo_desmarcado(marcado, CASILLA), esperado)

    def test_reconoce_las_listas_numeradas_y_las_citas(self):
        for inicio in ("1. ", "2) ", "> - ", "* "):
            with self.subTest(inicio=inicio):
                self.assertEqual(casilla_ci.cuerpo_marcado(f"{inicio}[ ] {CASILLA}", CASILLA, VIEJO), f"{inicio}[x] {CASILLA} (`aaaaaaa`)")

    def test_el_texto_de_la_casilla_no_se_interpreta(self):
        cuerpo = r"- [ ] CI (a|b) \1 passes"
        self.assertEqual(casilla_ci.cuerpo_marcado(cuerpo, r"CI (a|b) \1 passes", VIEJO), r"- [x] CI (a|b) \1 passes (`aaaaaaa`)")


class PruebasDeVigilar(ConGitHub):
    def test_espera_a_que_termine_y_la_marca(self):
        github = self.con({"statusCheckRollup": [EN_MARCHA]}, {"statusCheckRollup": [BIEN]})
        casilla_ci.vigilar(self.permiso, VIEJO)
        self.assertIn("- [x] CI is green (`aaaaaaa`)", github.cuerpo)
        self.assertEqual(len(github.escrituras), 1)

    def test_si_falla_se_queda_sin_marcar(self):
        github = self.con({"statusCheckRollup": [MAL]}, cuerpo=CUERPO.replace("[ ] CI", "[x] CI"))
        casilla_ci.vigilar(self.permiso, VIEJO)
        self.assertEqual(github.cuerpo, CUERPO)

    def test_la_ci_verde_del_commit_viejo_no_marca_el_nuevo(self):
        github = self.con(
            {"statusCheckRollup": [BIEN]},
            {"headRefOid": NUEVO, "statusCheckRollup": [EN_MARCHA]},
            {"headRefOid": NUEVO, "statusCheckRollup": [MAL]},
        )
        casilla_ci.vigilar(self.permiso, NUEVO)
        self.assertEqual((github.cuerpo, github.escrituras), (CUERPO, []))

    def test_si_la_subida_tarda_el_verde_del_commit_viejo_tampoco_vale(self):
        viejo_en_verde = {"statusCheckRollup": [BIEN]}
        github = self.con(viejo_en_verde, viejo_en_verde, viejo_en_verde, {"headRefOid": NUEVO, "statusCheckRollup": [MAL]})
        casilla_ci.vigilar(self.permiso, NUEVO)
        self.assertEqual((github.cuerpo, github.escrituras), (CUERPO, []))

    def test_si_aparece_otra_comprobacion_entre_las_dos_miradas_no_se_marca_todavia(self):
        github = self.con({"statusCheckRollup": [BIEN]}, {"statusCheckRollup": [BIEN, EN_MARCHA]}, {"statusCheckRollup": [BIEN, MAL]})
        casilla_ci.vigilar(self.permiso, VIEJO)
        self.assertEqual(github.escrituras, [])

    def test_un_commit_posterior_al_que_espera_tambien_se_atiende(self):
        otro = "c" * 40
        github = self.con({"headRefOid": NUEVO, "statusCheckRollup": [EN_MARCHA]}, {"headRefOid": otro, "statusCheckRollup": [BIEN]})
        casilla_ci.vigilar(self.permiso, NUEVO)
        self.assertIn("(`ccccccc`)", github.cuerpo)

    def test_se_cansa_de_esperar(self):
        github = self.con({"statusCheckRollup": [EN_MARCHA]})
        casilla_ci.vigilar(self.permiso, VIEJO)
        esperado = sum(llamada.args[0] for llamada in self.dormir.call_args_list)
        self.assertLessEqual(esperado, casilla_ci.SEGUNDOS_MAXIMOS)
        self.assertEqual(github.escrituras, [])

    def test_con_el_pr_cerrado_no_toca_nada_y_solo_olvida_si_se_fusiono(self):
        for estado, quedan in (("CLOSED", [self.permiso]), ("MERGED", [])):
            with self.subTest(estado=estado):
                casilla_ci.guardar_permiso(self.permiso)
                github = self.con({"state": estado, "statusCheckRollup": [BIEN]})
                casilla_ci.vigilar(self.permiso, VIEJO)
                self.assertEqual((github.escrituras, casilla_ci.permisos_de(self.permiso.raiz, "mejora")), ([], quedan))

    def test_si_una_comprobacion_llega_tarde_y_falla_la_desmarca(self):
        verde = {"statusCheckRollup": [BIEN]}
        for tardia in (EN_MARCHA, MAL):
            with self.subTest(tardia=tardia["status"]):
                github = self.con(verde, verde, verde, verde, {"statusCheckRollup": [BIEN, tardia]})
                casilla_ci.vigilar(self.permiso, VIEJO)
                self.assertEqual((github.cuerpo, len(github.escrituras)), (CUERPO, 2))

    def test_una_ci_roja_que_se_relanza_y_pasa_se_marca(self):
        github = self.con({"statusCheckRollup": [MAL]}, {"statusCheckRollup": [EN_MARCHA]}, {"statusCheckRollup": [BIEN]})
        casilla_ci.vigilar(self.permiso, VIEJO)
        self.assertIn("[x] CI is green", github.cuerpo)

    def test_no_la_marca_si_hay_ejecuciones_que_aun_no_se_ven_en_el_pr(self):
        for ejecucion in ({"status": "completed", "conclusion": "action_required"}, {"status": "waiting", "conclusion": None}):
            with self.subTest(ejecucion=ejecucion):
                github = self.con({"statusCheckRollup": [ESTADO_BIEN]}, ejecuciones=[{"status": "completed", "conclusion": "success"}, ejecucion])
                casilla_ci.vigilar(self.permiso, VIEJO)
                self.assertEqual(github.escrituras, [])

    def test_no_la_marca_si_llega_otro_commit_justo_antes_de_escribir(self):
        verde = {"statusCheckRollup": [ESTADO_BIEN]}
        github = self.con(verde, verde, {"headRefOid": NUEVO, "statusCheckRollup": [EN_MARCHA]})
        casilla_ci.vigilar(self.permiso, VIEJO)
        self.assertEqual(github.escrituras, [])

    def test_no_la_marca_con_conflictos_porque_la_ci_no_se_lanza(self):
        github = self.con({"statusCheckRollup": [ESTADO_BIEN], "mergeable": "CONFLICTING"})
        casilla_ci.vigilar(self.permiso, VIEJO)
        self.assertEqual(github.escrituras, [])

    def test_lo_que_alguien_guarda_justo_antes_de_escribir_se_conserva(self):
        github = self.con({"statusCheckRollup": [BIEN]})
        original = casilla_ci._faltan_ejecuciones

        def mientras_tanto(*argumentos):
            github.cuerpo = github.cuerpo.replace("Fin", "Fin, editado en la web")
            return original(*argumentos)

        self.poner(mock.patch.object(casilla_ci, "_faltan_ejecuciones", mientras_tanto))
        casilla_ci.vigilar(self.permiso, VIEJO)
        self.assertIn("editado en la web", github.cuerpo)
        self.assertIn("[x] CI is green", github.cuerpo)

    def test_conserva_lo_que_alguien_edito_mientras_tanto(self):
        github = self.con({"statusCheckRollup": [EN_MARCHA]}, {"statusCheckRollup": [BIEN]})
        self.dormir.side_effect = lambda _: setattr(github, "cuerpo", github.cuerpo.replace("Fin", "Fin, editado en la web"))
        casilla_ci.vigilar(self.permiso, VIEJO)
        self.assertIn("editado en la web", github.cuerpo)
        self.assertIn("[x] CI is green", github.cuerpo)

    def test_un_fallo_de_red_a_mitad_no_corta_la_espera(self):
        github = self.con({"statusCheckRollup": [BIEN]})
        fallos = iter([casilla_ci.SinGitHub("sin red")])

        def a_veces(argumentos, entrada=None):
            fallo = next(fallos, None)
            if fallo:
                raise fallo
            return github(argumentos, entrada)

        self.poner(mock.patch.object(casilla_ci, "_gh", a_veces))
        casilla_ci.vigilar(self.permiso, VIEJO)
        self.assertIn("[x] CI is green", github.cuerpo)


class PruebasDeDesmarcarAlSubir(ConGitHub):
    def test_se_desmarca_aunque_el_commit_viejo_este_en_verde(self):
        marcado = casilla_ci.cuerpo_marcado(CUERPO, CASILLA, VIEJO)
        github = self.con({"statusCheckRollup": [BIEN]}, cuerpo=marcado)
        casilla_ci.desmarcar(self.permiso)
        self.assertEqual(github.cuerpo, CUERPO)

    def test_si_ya_estaba_sin_marcar_no_escribe(self):
        github = self.con({})
        casilla_ci.desmarcar(self.permiso)
        self.assertEqual(github.escrituras, [])

    def test_escribe_solo_en_ese_pr(self):
        github = self.con({}, cuerpo=casilla_ci.cuerpo_marcado(CUERPO, CASILLA, VIEJO))
        casilla_ci.desmarcar(self.permiso)
        self.assertEqual(github.escrituras, [["api", "--hostname", "github.com", "-X", "PATCH", "repos/equipo/tienda/pulls/7", "--input", "-"]])


class PruebasDelPermiso(ConGitHub):
    def test_solo_vale_para_ese_repositorio_y_esa_rama(self):
        casilla_ci.guardar_permiso(self.permiso)
        self.assertEqual(casilla_ci.permisos_de(self.permiso.raiz, "mejora"), [self.permiso])
        self.assertEqual(casilla_ci.permisos_de(self.permiso.raiz, "otra"), [])
        self.assertEqual(casilla_ci.permisos_de(str(self.casa / "otro"), "mejora"), [])

    def test_un_permiso_estropeado_o_con_una_url_rara_no_cuenta(self):
        casilla_ci.guardar_permiso(self.permiso)
        carpeta = self.casa / ".claude" / "guardrails" / "entregas"
        (carpeta / "roto.json").write_text("{", encoding="utf-8")
        (carpeta / "raro.json").write_text(json.dumps({**self.permiso._asdict(), "url": "--repo=x"}), encoding="utf-8")
        self.assertEqual(casilla_ci.permisos_de(self.permiso.raiz, "mejora"), [self.permiso])

    def test_no_se_puede_guardar_una_url_que_no_es_de_un_pr(self):
        with self.assertRaises(ValueError):
            casilla_ci.guardar_permiso(self.permiso._replace(url="https://github.com/equipo/tienda/issues/7"))


class PruebasDeAlSubir(ConGitHub):
    def setUp(self):
        super().setUp()
        self.lanzar = self.poner(mock.patch.object(casilla_ci, "vigilar_de_fondo"))

    def test_sin_permiso_no_llama_a_github_ni_lanza_nada(self):
        github = self.con({}, cuerpo=casilla_ci.cuerpo_marcado(CUERPO, CASILLA, VIEJO))
        casilla_ci.al_subir(self.permiso.raiz, "mejora", NUEVO)
        self.assertEqual(github.escrituras, [])
        self.lanzar.assert_not_called()

    def test_en_un_pr_cerrado_desmarca_y_conserva_el_permiso_por_si_se_reabre(self):
        casilla_ci.guardar_permiso(self.permiso)
        github = self.con({"state": "CLOSED"}, cuerpo=casilla_ci.cuerpo_marcado(CUERPO, CASILLA, VIEJO))
        casilla_ci.al_subir(self.permiso.raiz, "mejora", NUEVO)
        self.assertEqual((github.cuerpo, casilla_ci.permisos_de(self.permiso.raiz, "mejora")), (CUERPO, [self.permiso]))

    def test_si_ya_no_encuentra_la_casilla_lo_dice(self):
        casilla_ci.guardar_permiso(self.permiso)
        self.con({}, cuerpo="- [x] La CI va bien")
        with contextlib.redirect_stdout(io.StringIO()) as salida:
            casilla_ci.al_subir(self.permiso.raiz, "mejora", NUEVO)
        self.assertIn("no se ha podido desmarcar", salida.getvalue())

    def test_sin_red_avisa_y_deja_la_vigilancia_en_marcha(self):
        casilla_ci.guardar_permiso(self.permiso)
        self.poner(mock.patch.object(casilla_ci, "_gh", side_effect=casilla_ci.SinGitHub("sin red")))
        with contextlib.redirect_stdout(io.StringIO()) as salida:
            casilla_ci.al_subir(self.permiso.raiz, "mejora", NUEVO)
        self.assertIn("no se ha podido desmarcar", salida.getvalue())
        self.lanzar.assert_called_once_with(self.permiso.raiz, "mejora", NUEVO)


class PruebasDeLaCasillaDeLasPruebas(ConGitHub):
    """Lo que pasó en un PR real: la CI en rojo, su casilla desmarcada y «Las pruebas pasan» todavía marcada."""

    CUERPO = "- [x] Las pruebas pasan\n- [x] La CI está en verde (`aaaaaaa`)\n- [x] He leído el cambio entero"
    SIN_CADUCADAS = "- [ ] Las pruebas pasan\n- [ ] La CI está en verde\n- [x] He leído el cambio entero"

    def setUp(self):
        super().setUp()
        self.lanzar = self.poner(mock.patch.object(casilla_ci, "vigilar_de_fondo"))
        self.permiso = self.permiso._replace(casilla="La CI está en verde", pruebas=("Las pruebas pasan",), commit=VIEJO)

    def test_al_subir_otro_commit_se_desmarca_con_la_de_la_ci_y_la_de_la_persona_no(self):
        casilla_ci.guardar_permiso(self.permiso)
        github = self.con({}, cuerpo=self.CUERPO)
        casilla_ci.al_subir(self.permiso.raiz, "mejora", NUEVO)
        self.assertEqual((github.cuerpo, len(github.escrituras)), (self.SIN_CADUCADAS, 1))

    def test_si_falta_la_de_la_ci_desmarca_la_otra_y_lo_dice(self):
        casilla_ci.guardar_permiso(self.permiso)
        github = self.con({}, cuerpo="- [x] Las pruebas pasan")
        with contextlib.redirect_stdout(io.StringIO()) as salida:
            casilla_ci.al_subir(self.permiso.raiz, "mejora", NUEVO)
        self.assertEqual(github.cuerpo, "- [ ] Las pruebas pasan")
        self.assertIn("La CI está en verde", salida.getvalue())

    def test_si_al_subir_no_habia_red_lo_hace_la_vigilancia(self):
        github = self.con({"headRefOid": NUEVO, "statusCheckRollup": [MAL]}, cuerpo=self.CUERPO)
        casilla_ci.vigilar(self.permiso, NUEVO)
        self.assertEqual(github.cuerpo, self.SIN_CADUCADAS)

    def test_si_la_vigilancia_tampoco_puede_lo_intenta_en_la_siguiente_mirada(self):
        github = self.con({"headRefOid": NUEVO}, cuerpo=self.CUERPO)
        fallos = iter([casilla_ci.SinGitHub("sin red")])

        def a_veces(argumentos, entrada=None):
            fallo = entrada and next(fallos, None)
            if fallo:
                raise fallo
            return github(argumentos, entrada)

        self.poner(mock.patch.object(casilla_ci, "_gh", a_veces))
        casilla_ci.vigilar(self.permiso, NUEVO)
        self.assertEqual(github.cuerpo, self.SIN_CADUCADAS)

    def test_en_el_commit_publicado_sigue_marcada_aunque_falle_la_ci(self):
        github = self.con({"statusCheckRollup": [MAL]}, cuerpo=self.CUERPO)
        casilla_ci.vigilar(self.permiso, VIEJO)
        self.assertIn("- [x] Las pruebas pasan", github.cuerpo)

    def test_si_la_persona_la_vuelve_a_marcar_no_se_la_quita(self):
        github = self.con({"headRefOid": NUEVO}, cuerpo=self.CUERPO)

        def la_persona_marca(_):
            github.cuerpo = github.cuerpo.replace("[ ] Las pruebas", "[x] Las pruebas")

        self.dormir.side_effect = la_persona_marca
        casilla_ci.vigilar(self.permiso, NUEVO)
        self.assertIn("- [x] Las pruebas pasan", github.cuerpo)

    def test_sin_casilla_de_la_ci_la_vigilancia_acaba_al_desmarcarla(self):
        github = self.con({"headRefOid": NUEVO, "statusCheckRollup": [BIEN]}, cuerpo="- [x] Las pruebas pasan")
        casilla_ci.vigilar(self.permiso._replace(casilla=""), NUEVO)
        self.assertEqual(github.cuerpo, "- [ ] Las pruebas pasan")
        self.dormir.assert_not_called()

    def test_el_permiso_se_guarda_entero_y_uno_de_la_version_anterior_sigue_valiendo(self):
        casilla_ci.guardar_permiso(self.permiso)
        self.assertEqual(casilla_ci.permisos_de(self.permiso.raiz, "mejora"), [self.permiso])
        archivo, = (self.casa / ".claude" / "guardrails" / "entregas").glob("*.json")
        antiguo = {campo: valor for campo, valor in self.permiso._asdict().items() if campo not in ("pruebas", "commit")}
        archivo.write_text(json.dumps(antiguo), encoding="utf-8")
        self.assertEqual(casilla_ci.permisos_de(self.permiso.raiz, "mejora"), [self.permiso._replace(pruebas=(), commit="")])


if __name__ == "__main__":
    unittest.main()
