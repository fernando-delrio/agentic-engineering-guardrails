"""El mensaje del PR: cada casilla con su prueba, el texto exacto que se aprueba y nada que no deba salir."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_tarjeta  # noqa: E402

import casilla_ci  # noqa: E402
import entrega  # noqa: E402

PLANTILLA = """## What and why

## Not tested

## Checklist

- [ ] I read [CONTRIBUTING.md](https://example.com)
- [ ] Tests added or updated, and `npm test` passes
- [ ] All tests pass
- [ ] CI is green
"""
BORRADOR = "Título: feat: algo\n\n" + PLANTILLA
URL = "https://github.com/equipo/tienda/pull/7"


class GitHubFalso:
    def __init__(self, abiertos=()):
        self.abiertos = list(abiertos)
        self.escrituras = []

    def __call__(self, argumentos, entrada=None, segundos=None):
        if argumentos[:2] == ["repo", "view"]:
            return self._repositorio(argumentos[2])
        if argumentos[:2] == ["pr", "list"]:
            return json.dumps(self.abiertos)
        self.escrituras.append((argumentos, json.loads(entrada)))
        return json.dumps({"html_url": URL})

    def _repositorio(self, nombre):
        padre = {"github.com/ana/tienda": {"name": "tienda", "owner": {"login": "equipo"}}}.get(nombre)
        return json.dumps({"nameWithOwner": nombre.split("/", 1)[1], "parent": padre, "defaultBranchRef": {"name": "main"}})


class ConEntrega(test_tarjeta.ConRepositorio):
    def setUp(self):
        super().setUp()
        self.casa = self.carpeta / "casa"
        self.poner(mock.patch.object(casilla_ci.Path, "home", return_value=self.casa))
        self.vigilar = self.poner(mock.patch.object(casilla_ci, "vigilar_de_fondo"))
        self.poner(mock.patch.object(entrega, "_url_de_origin", return_value="https://github.com/ana/tienda.git"))
        self.github = self.con_github()
        self.git("checkout", "-q", "-b", "feat/algo")
        self.escribir(".github/PULL_REQUEST_TEMPLATE.md", PLANTILLA, hace=600)
        self.escribir("app.py", "dos\n", hace=600)
        self.confirmar("feat: algo")
        self.git("push", "-q", "-u", "origin", "feat/algo")

    def poner(self, parche):
        self.addCleanup(parche.stop)
        return parche.start()

    def con_github(self, **extra):
        github = GitHubFalso(**extra)
        self.poner(mock.patch.object(casilla_ci, "_gh", github))
        return github

    def pruebas(self, resultado="pasa", hace=60, alcance="total"):
        self.apuntar("tests.run", hace=hace, resultado=resultado, alcance=alcance)

    def borrador(self, texto=BORRADOR):
        ruta = entrega.ruta_del_borrador(self.raiz, "feat/algo")
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(texto, encoding="utf-8")

    def proponer(self, texto=BORRADOR):
        self.borrador(texto)
        return entrega.proponer(self.raiz)

    def cuerpo(self, propuesta):
        return entrega.leer_propuesta(self.raiz, propuesta.huella).cuerpo


class PruebasDeQuienDemuestraCadaCasilla(unittest.TestCase):
    def test_solo_se_reconoce_lo_que_no_deja_dudas(self):
        casos = {
            "CI is green": "ci",
            "The CI passes": "ci",
            "CI en verde": "ci",
            "La CI está en verde": "ci",
            "All tests pass": "pruebas",
            "`npm test` passes": "pruebas",
            "Las pruebas pasan": "pruebas",
            "Tests added or updated, and `npm test` passes": "persona",
            "CI is green and I tested it by hand": "persona",
            "`npx prettier --check` passes on the files I changed": "persona",
            "I read CONTRIBUTING.md": "persona",
            "Tests do not pass yet": "persona",
            "CI is not green": "persona",
            "Integration tests pass": "persona",
        }
        for texto, esperado in casos.items():
            with self.subTest(texto=texto):
                self.assertEqual(entrega.quien_demuestra(texto, []), esperado)

    def test_el_proyecto_puede_decirlo(self):
        propias = [{"contiene": "added or updated", "demuestra": "pruebas"}, {"contiene": "x", "demuestra": "inventado"}, "roto"]
        self.assertEqual(entrega.quien_demuestra("Tests added or updated, and `npm test` passes", propias), "pruebas")
        self.assertEqual(entrega.quien_demuestra("x", propias), "persona")


class PruebasDeLasCasillas(ConEntrega):
    def test_marca_las_pruebas_si_pasaron_todas_y_nada_ha_cambiado(self):
        self.pruebas()
        cuerpo = self.cuerpo(self.proponer())
        self.assertIn("- [x] All tests pass", cuerpo)
        self.assertIn("- [ ] CI is green", cuerpo)
        self.assertIn("- [ ] Tests added or updated", cuerpo)

    def test_no_marca_las_pruebas_sin_prueba(self):
        casos = {
            "sin registro": lambda: None,
            "fallaron": lambda: self.pruebas("falla"),
            "solo una parte": lambda: self.pruebas(alcance="parcial"),
            "se editó después": lambda: self.pruebas(hace=1200),
            "pasaron y luego fallaron": lambda: (self.pruebas(hace=90), self.pruebas("falla", hace=30)),
            "hay cambios sin commitear": lambda: (self.pruebas(), self.escribir("otro.py", "x\n", hace=600)),
        }
        for nombre, preparar in casos.items():
            with self.subTest(caso=nombre):
                (self.raiz / ".guardrails" / "eventos.jsonl").unlink(missing_ok=True)
                preparar()
                mensaje = BORRADOR.replace("[ ] All", "[x] All")
                self.assertIn("- [ ] All tests pass", self.cuerpo(self.proponer(mensaje)))

    def test_la_de_la_ci_nunca_sale_marcada_aunque_lo_diga_el_borrador(self):
        cuerpo = self.cuerpo(self.proponer(BORRADOR.replace("[ ] CI is green", "[x] CI is green (`abc1234`)")))
        self.assertIn("- [ ] CI is green\n", cuerpo)

    def test_las_de_persona_marcadas_se_respetan_y_se_avisan(self):
        propuesta = self.proponer(BORRADOR.replace("[ ] I read", "[x] I read"))
        self.assertIn("- [x] I read", self.cuerpo(propuesta))
        self.assertIn("I read [CONTRIBUTING.md](https://example.com)", propuesta.sin_prueba)

    def test_no_toca_las_casillas_de_un_bloque_de_codigo(self):
        texto = BORRADOR + "\n```md\n- [x] CI is green\n```\n"
        self.assertIn("```md\n- [x] CI is green\n```", self.cuerpo(self.proponer(texto)))


    def test_lo_que_github_no_pinta_como_codigo_no_esconde_casillas(self):
        for texto in ("```npm test``` pasa\n", "~~~\n```\n~~~\n", "```\n~~~\n```\n"):
            with self.subTest(texto=texto):
                propuesta = self.proponer(BORRADOR.replace("## Checklist\n", "## Checklist\n" + texto).replace("[ ] CI", "[x] CI"))
                self.assertIn("- [ ] CI is green", self.cuerpo(propuesta))

    def test_una_marca_rara_dentro_de_un_bloque_de_codigo_vale(self):
        self.assertIn("- - [x] ejemplo", self.cuerpo(self.proponer(BORRADOR + "```md\n- - [x] ejemplo\n```\n")))

    def test_las_listas_numeradas_y_las_citas_tambien_son_casillas(self):
        propuesta = self.proponer(BORRADOR + "1. [x] CI is green\n> - [x] Probado en el móvil\n")
        self.assertIn("1. [ ] CI is green", self.cuerpo(propuesta))
        self.assertIn("Probado en el móvil", propuesta.sin_prueba)

    def test_lo_marcado_sin_prueba_va_en_el_texto_que_se_aprueba(self):
        propuesta = self.proponer(BORRADOR.replace("[ ] I read", "[x] I read"))
        cabecera = entrega.ruta_de_la_propuesta(self.raiz, propuesta.huella).read_text(encoding="utf-8").split("\n\n")[0]
        self.assertIn("Marcado sin prueba: I read", cabecera)


class PruebasDeLoQueNoSePropone(ConEntrega):
    def rechaza(self, texto, motivo):
        with self.assertRaises(SystemExit) as caso:
            self.proponer(texto)
        self.assertIn(motivo, str(caso.exception))

    def test_sin_titulo(self):
        self.rechaza(PLANTILLA, "Título")

    def test_sin_el_apartado_de_lo_que_no_se_ha_probado(self):
        self.rechaza(BORRADOR.replace("## Not tested", "## Otra cosa"), "sin probar")

    def test_con_rutas_personales_o_claves(self):
        for dato in (r"C:\Users\ana\x", "/home/ana/x", "/Users/ana/x", "ghp_" + "a" * 36, "sk_live_" + "a" * 24, "-----BEGIN RSA PRIVATE KEY-----"):
            with self.subTest(dato=dato):
                self.rechaza(BORRADOR + dato, "no debe salir")

    def test_con_caracteres_que_la_persona_no_veria(self):
        self.rechaza(BORRADOR + "hola\u202eadios", "invisibles")

    def test_con_una_marca_que_no_se_sabe_leer(self):
        self.rechaza(BORRADOR + "- - [x] CI is green\n", "casilla")

    def test_sin_borrador(self):
        with self.assertRaises(SystemExit):
            entrega.proponer(self.raiz)


class PruebasDeLosDatos(ConEntrega):
    def test_da_la_plantilla_el_destino_y_lo_que_no_esta_comprobado(self):
        datos = entrega.reunir_datos(self.raiz)
        self.assertEqual((datos["destino"], datos["base"], datos["rama"]), ("github.com/equipo/tienda", "main", "ana:feat/algo"))
        self.assertEqual((datos["texto"], datos["pr"]), (PLANTILLA, None))
        self.assertIn("ninguna prueba registrada", " ".join(datos["sin_comprobar"]))
        self.assertEqual([una["demuestra"] for una in datos["casillas"]], ["persona", "persona", "pruebas", "ci"])

    def test_cuenta_todo_lo_de_la_rama_aunque_ya_este_subido(self):
        self.assertIn("app.py", entrega.reunir_datos(self.raiz)["archivos"])

    def test_con_un_pr_abierto_parte_de_su_texto(self):
        self.con_github(abiertos=[{"url": URL, "title": "viejo", "body": "ya\r\nescrito", "headRepositoryOwner": {"login": "ana"}}])
        datos = entrega.reunir_datos(self.raiz)
        self.assertEqual((datos["pr"], datos["texto"], datos["titulo"]), (URL, "ya\nescrito", "viejo"))

    def test_un_pr_de_otra_persona_con_la_misma_rama_no_es_el_suyo(self):
        self.con_github(abiertos=[{"url": URL, "title": "t", "body": "b", "headRepositoryOwner": {"login": "luis"}}])
        self.assertIsNone(entrega.reunir_datos(self.raiz)["pr"])

    def test_el_riesgo_lo_manda_el_archivo_mas_delicado(self):
        casos = (
            (["README.md", "docs/a.png"], "bajo", 0),
            (["README.md", "src/total.py"], "medio", 0),
            (["README.md", "src/auth/acceso.py"], "alto", 4),
            (["src/pagos/cobro.py"], "alto", 4),
            (["requirements.txt"], "alto", 4),
        )
        for rutas, nivel, preguntas in casos:
            with self.subTest(rutas=rutas):
                riesgo = entrega.riesgo_de(self.raiz, rutas)
                self.assertEqual((riesgo["nivel"], len(riesgo["preguntas"])), (nivel, preguntas))

    def test_un_equipo_puede_pedir_preguntas_tambien_en_riesgo_medio_y_nunca_quitar_las_del_alto(self):
        casos = (("medio", 2, 4), ("alto", 0, 4), ("bajo", 2, 4), ("nunca", 0, 4), (["medio"], 0, 4))
        for desde, en_medio, en_alto in casos:
            with self.subTest(desde=desde):
                self.escribir(".guardrails/config.json", json.dumps({"entrega": {"preguntar_desde": desde}}))
                cuantas = [len(entrega.riesgo_de(self.raiz, [ruta])["preguntas"]) for ruta in ("src/total.py", "src/auth/acceso.py")]
                self.assertEqual(cuantas, [en_medio, en_alto])


class PruebasDePublicar(ConEntrega):
    def test_crea_el_pr_con_el_texto_exacto_y_vigila_la_casilla(self):
        propuesta = self.proponer()
        entrega.publicar(self.raiz, propuesta.huella)
        (argumentos, datos), = self.github.escrituras
        self.assertEqual(argumentos, ["api", "--hostname", "github.com", "-X", "POST", "repos/equipo/tienda/pulls", "--input", "-"])
        self.assertEqual((datos["title"], datos["head"], datos["base"]), ("feat: algo", "ana:feat/algo", "main"))
        self.assertEqual(datos["body"], self.cuerpo(propuesta))
        self.assertEqual([uno.casilla for uno in casilla_ci.permisos_de(str(self.raiz), "feat/algo")], ["CI is green"])
        self.vigilar.assert_called_once()

    def test_actualiza_el_que_ya_existe(self):
        github = self.con_github(abiertos=[{"url": URL, "title": "t", "body": "b", "headRepositoryOwner": {"login": "ana"}}])
        entrega.publicar(self.raiz, self.proponer().huella)
        self.assertEqual(github.escrituras[0][0][3:6], ["-X", "PATCH", "repos/equipo/tienda/pulls/7"])

    def test_si_alguien_ha_editado_el_pr_desde_la_propuesta_no_lo_pisa(self):
        abierto = {"url": URL, "title": "t", "body": "b", "headRepositoryOwner": {"login": "ana"}}
        github = self.con_github(abiertos=[abierto])
        huella = self.proponer().huella
        github.abiertos = [{**abierto, "body": "editado"}]
        self.no_publica(github, huella, "ha cambiado")

    def test_cambiar_el_titulo_o_desmarcar_las_pruebas_tambien_es_editarlo(self):
        abierto = {"url": URL, "title": "t", "body": "- [x] All tests pass", "headRepositoryOwner": {"login": "ana"}}
        for cambio in ({"title": "otro"}, {"body": "- [ ] All tests pass"}):
            with self.subTest(cambio=cambio):
                github = self.con_github(abiertos=[abierto])
                huella = self.proponer().huella
                github.abiertos = [{**abierto, **cambio}]
                self.no_publica(github, huella, "ha cambiado")

    def test_que_la_ci_marque_su_casilla_no_cuenta_como_una_edicion(self):
        abierto = {"url": URL, "title": "t", "body": "- [ ] CI is green", "headRepositoryOwner": {"login": "ana"}}
        github = self.con_github(abiertos=[abierto])
        huella = self.proponer().huella
        github.abiertos = [{**abierto, "body": "- [x] CI is green (`abc1234`)"}]
        entrega.publicar(self.raiz, huella)
        self.assertEqual(len(github.escrituras), 1)

    def no_publica(self, github, huella, motivo):
        with self.assertRaises(SystemExit) as caso:
            entrega.publicar(self.raiz, huella)
        self.assertIn(motivo, str(caso.exception))
        self.assertEqual(github.escrituras, [])

    def test_si_cambia_una_letra_no_se_publica(self):
        huella = self.proponer().huella
        archivo = entrega.ruta_de_la_propuesta(self.raiz, huella)
        archivo.write_text(archivo.read_text(encoding="utf-8") + "x", encoding="utf-8")
        self.no_publica(self.github, huella, "no coincide")

    def test_si_hay_un_commit_nuevo_hay_que_volver_a_proponer(self):
        huella = self.proponer().huella
        self.escribir("app.py", "tres\n")
        self.confirmar("más")
        self.no_publica(self.github, huella, "commit")

    def test_si_la_rama_no_esta_subida_lo_dice(self):
        self.escribir("app.py", "tres\n")
        self.confirmar("más")
        self.no_publica(self.github, self.proponer().huella, "subir la rama")

    def test_una_huella_con_forma_rara_no_abre_otro_archivo(self):
        self.no_publica(self.github, "../../config", "huella")

    def test_el_permiso_incluye_las_casillas_de_las_pruebas_y_el_commit_en_que_pasaron(self):
        entrega.publicar(self.raiz, self.proponer().huella)
        permiso, = casilla_ci.permisos_de(str(self.raiz), "feat/algo")
        self.assertEqual((permiso.pruebas, permiso.commit), (("All tests pass",), self.git("rev-parse", "HEAD").strip()))

    def test_avisa_si_la_copia_del_proyecto_es_de_otra_version_porque_no_desmarcaria_nada(self):
        self.assertEqual(entrega.aviso_de_la_copia(self.raiz), "")
        self.escribir(".githooks/casilla_ci.py", 'VERSION = "0.17.1"\n')
        self.assertIn(".githooks/casilla_ci.py", entrega.aviso_de_la_copia(self.raiz))
        self.escribir(".githooks/casilla_ci.py", f'VERSION = "{casilla_ci.VERSION}"\n')
        self.assertEqual(entrega.aviso_de_la_copia(self.raiz), "")

    def test_sin_casilla_de_la_ci_se_cuida_la_de_las_pruebas_y_no_se_vigila(self):
        entrega.publicar(self.raiz, self.proponer(BORRADOR.replace("- [ ] CI is green\n", "")).huella)
        permiso, = casilla_ci.permisos_de(str(self.raiz), "feat/algo")
        self.assertEqual((permiso.casilla, permiso.pruebas), ("", ("All tests pass",)))
        self.vigilar.assert_not_called()

    def test_sin_casillas_que_cuidar_no_se_guarda_permiso(self):
        sin_ninguna = "\n".join(linea for linea in BORRADOR.split("\n") if "CI is green" not in linea and "All tests pass" not in linea)
        entrega.publicar(self.raiz, self.proponer(sin_ninguna).huella)
        self.assertEqual(casilla_ci.permisos_de(str(self.raiz), "feat/algo"), [])
        self.vigilar.assert_not_called()

    def test_lo_que_guarda_no_ensucia_el_repositorio(self):
        self.proponer()
        self.assertEqual(self.git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
