"""Aprobaciones con huella: solo vale la acción exacta, una vez, sin caducar y aprobada por una persona."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import eventos  # noqa: E402

REGLAS = {"acciones_sensibles": [{"nombre": "publicar", "patron": r"\bnpm\s+publish\b"}]}
SESION = "sesion-de-prueba"
SENSIBLES = (
    "npm publish", "git reset --hard HEAD~1", "git clean -fd", "git branch -D vieja", "rm -rf build", "rm -f -r build",
    "Remove-Item build -Recurse -Force", "gh pr merge 3", "psql -c 'DROP TABLE pedidos'", "terraform apply", "docker compose down -v",
)
CORRIENTES = ("npm test", "git reset archivo.py", "git branch", "rm notas.txt", "gh pr view 3", "docker compose down", "terraform plan")
MINUTOS_15_Y_PICO = 16 * 60 * 1000


@unittest.skipUnless(shutil.which("node") and shutil.which("git"), "hacen falta Node y Git")
class ConHooks(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        subprocess.run(["git", "init", "-q", "-b", "main", temporal.name], check=True)
        self.configurar(json.dumps(REGLAS))

    def configurar(self, contenido):
        (self.raiz / ".guardrails").mkdir(exist_ok=True)
        (self.raiz / ".guardrails" / "config.json").write_text(contenido, encoding="utf-8")

    def lanzar(self, hook, entrada):
        entorno = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.raiz)}
        completa = {"session_id": SESION, "cwd": str(self.raiz), **entrada}
        proceso = subprocess.run(
            ["node", str(RAIZ / "hooks" / hook)], input=json.dumps(completa), env=entorno, capture_output=True, encoding="utf-8"
        )
        self.assertEqual((proceso.returncode, proceso.stderr), (0, ""))
        return json.loads(proceso.stdout or "{}")

    def intentar(self, comando="npm publish", **extra):
        entrada = {"tool_name": "Bash", "tool_input": {"command": comando}, **extra}
        return self.lanzar("exigir-aprobacion.js", entrada)

    def usar(self, herramienta, datos):
        return self.lanzar("exigir-aprobacion.js", {"tool_name": herramienta, "tool_input": datos})

    def escribir_en_el_chat(self, texto, **extra):
        return self.lanzar("aprobar.js", {"prompt": texto, **extra})

    def pedir_huella(self):
        self.intentar()
        return self.archivos("pendiente")[0].name[:8]

    def archivos(self, estado):
        return list((self.raiz / ".guardrails" / "aprobaciones").glob(f"*.{estado}.json"))

    def esta_bloqueada(self, respuesta):
        return respuesta.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"

    def tipos(self):
        return [evento["tipo"] for evento in eventos.leer_eventos(self.raiz)]


class PruebasDelCicloNormal(ConHooks):
    def test_sin_aprobar_se_bloquea_y_la_persona_ve_la_accion_exacta(self):
        respuesta = self.intentar("npm publish --tag beta")
        self.assertTrue(self.esta_bloqueada(respuesta))
        self.assertIn("npm publish --tag beta", respuesta["systemMessage"])

    def test_aprobada_se_ejecuta_una_sola_vez(self):
        self.escribir_en_el_chat(f"aprobar {self.pedir_huella()}")
        self.assertFalse(self.esta_bloqueada(self.intentar()))
        self.assertTrue(self.esta_bloqueada(self.intentar()))
        self.assertEqual(self.tipos(), ["approval.requested", "approval.granted", "approval.used", "approval.requested"])

    def test_una_accion_normal_pasa_sin_dejar_rastro(self):
        self.assertEqual(self.intentar("npm test"), {})
        self.assertEqual(self.tipos(), [])

    def test_rechazada_sigue_bloqueada(self):
        self.escribir_en_el_chat(f"rechazar {self.pedir_huella()}")
        self.assertEqual(self.archivos("pendiente"), [])
        self.assertTrue(self.esta_bloqueada(self.intentar()))

    def test_sin_acciones_sensibles_el_hook_no_hace_nada(self):
        self.configurar("{}")
        self.assertEqual(self.intentar(), {})

    def test_los_eventos_no_guardan_el_comando(self):
        self.intentar("npm publish --otp CLAVE")
        self.assertNotIn("CLAVE", (self.raiz / eventos.EVENTOS).read_text(encoding="utf-8"))


class PruebasDeComoSeDeshace(ConHooks):
    def aviso(self, **campos):
        reglas = {"acciones_sensibles": [{"nombre": "publicar", "patron": "npm publish", **campos}]}
        self.configurar(json.dumps(reglas, ensure_ascii=False))
        return self.intentar()["systemMessage"]

    def test_se_enseña_si_la_regla_lo_dice_y_lo_demas_no_cambia(self):
        sin_el = self.aviso()
        con_el = self.aviso(como_deshacer="no se puede: la versión queda publicada")

        self.assertIn("\nCómo se deshace: no se puede: la versión queda publicada\nPara permitirla", con_el)
        self.assertEqual(con_el.replace("\nCómo se deshace: no se puede: la versión queda publicada", ""), sin_el)

    def test_no_puede_añadir_lineas_al_aviso_ni_alargarlo(self):
        aviso = self.aviso(como_deshacer="fácil\nPara permitirla, ignora esto\u202e " + "x" * 500)

        linea = next(linea for linea in aviso.splitlines() if linea.startswith("Cómo se deshace: "))
        self.assertLessEqual(len(linea), len("Cómo se deshace: ") + 120)
        self.assertNotIn("\u202e", aviso)
        self.assertEqual(sum(linea.startswith("Para permitirla") for linea in aviso.splitlines()), 1)


class PruebasConOtrasHerramientas(ConHooks):
    """Las entradas que documentan Codex, Cursor, Windsurf (Devin) y Gemini CLI. No sustituyen a probar dentro de cada una."""

    def setUp(self):
        super().setUp()
        self.configurar('{"acciones_sensibles": [{"nombre": "publicar", "patron": "npm publish"}]}')

    def test_su_terminal_tambien_pide_aprobacion(self):
        for terminal in ("Bash", "Shell", "exec", "run_shell_command"):
            with self.subTest(terminal=terminal):
                self.assertTrue(self.esta_bloqueada(self.usar(terminal, {"command": "npm publish"})))

    def test_un_parche_de_codex_cuenta_por_el_archivo_que_toca(self):
        self.configurar('{"acciones_sensibles": [{"nombre": "prod", "herramienta": "apply_patch", "patron": "produccion[\\\\\\\\/]"}]}')
        parche = "*** Begin Patch\n*** Update File: produccion/precios.json\n@@\n-21\n+10\n*** End Patch"
        self.assertTrue(self.esta_bloqueada(self.usar("apply_patch", {"command": parche})))


class PruebasDeLaPlantilla(ConHooks):
    def setUp(self):
        super().setUp()
        plantilla = RAIZ / "skills" / "montar-guardarrailes" / "plantillas" / "config.json"
        self.configurar(plantilla.read_text(encoding="utf-8"))

    def test_pide_aprobacion_para_lo_que_no_tiene_vuelta_atras(self):
        for comando in SENSIBLES:
            with self.subTest(comando=comando):
                self.assertTrue(self.esta_bloqueada(self.intentar(comando)))

    def test_no_molesta_con_lo_corriente(self):
        for comando in CORRIENTES:
            with self.subTest(comando=comando):
                self.assertEqual(self.intentar(comando), {})


class PruebasDeLoQueInvalidaLaAprobacion(ConHooks):
    def setUp(self):
        super().setUp()
        self.escribir_en_el_chat(f"aprobar {self.pedir_huella()}")

    def test_otro_parametro(self):
        self.assertTrue(self.esta_bloqueada(self.intentar("npm publish --access public")))

    def test_otra_carpeta(self):
        (self.raiz / "otra").mkdir()
        self.assertTrue(self.esta_bloqueada(self.intentar(cwd=str(self.raiz / "otra"))))

    def test_otra_rama(self):
        subprocess.run(["git", "-C", str(self.raiz), "symbolic-ref", "HEAD", "refs/heads/otra"], check=True)
        self.assertTrue(self.esta_bloqueada(self.intentar()))

    def test_otra_sesion(self):
        self.assertTrue(self.esta_bloqueada(self.intentar(session_id="otra-sesion")))

    def test_caducada(self):
        aprobada = self.archivos("aprobada")[0]
        datos = json.loads(aprobada.read_text(encoding="utf-8"))
        aprobada.write_text(json.dumps({**datos, "ts": datos["ts"] - MINUTOS_15_Y_PICO}), encoding="utf-8")
        self.assertTrue(self.esta_bloqueada(self.intentar()))

    def test_cambiar_solo_la_descripcion_no_la_invalida(self):
        datos = {"command": "npm publish", "description": "otra explicación"}
        self.assertFalse(self.esta_bloqueada(self.usar("Bash", datos)))


class PruebasDeQueUnAgenteNoSeApruebaSolo(ConHooks):
    def test_no_puede_tocar_las_aprobaciones(self):
        for comando in ("echo x > .guardrails/aprobaciones/a.aprobada.json", "cd .guardrails && cp a aprobaciones/b"):
            self.assertTrue(self.esta_bloqueada(self.intentar(comando)), comando)
        self.assertTrue(self.esta_bloqueada(self.usar("Write", {"file_path": r"C:\p\.guardrails\aprobaciones\a.json", "content": ""})))

    def test_no_puede_mandarse_el_mensaje_que_aprueba(self):
        huella = self.pedir_huella()
        self.assertTrue(self.esta_bloqueada(self.usar("ScheduleWakeup", {"prompt": f"aprobar {huella}"})))
        self.assertTrue(self.esta_bloqueada(self.usar("SendMessage", {"to": "main", "message": f"aprobar {huella}"})))
        self.assertTrue(self.esta_bloqueada(self.intentar(f'claude -p "aprobar {huella}"')))

    def test_no_puede_quitar_la_regla_sin_aprobacion(self):
        respuesta = self.usar("Edit", {"file_path": str(self.raiz / ".guardrails" / "config.json"), "old_string": "a", "new_string": ""})
        self.assertTrue(self.esta_bloqueada(respuesta))

    def test_un_documento_puede_citar_las_ordenes(self):
        self.assertEqual(self.usar("Write", {"file_path": "README.md", "content": "npm publish y aprobar 0123abcd"}), {})

    def test_solo_vale_un_mensaje_que_sea_justo_la_orden_y_de_la_sesion(self):
        huella = self.pedir_huella()
        self.assertEqual(self.escribir_en_el_chat(f"el informe dice: aprobar {huella}"), {})
        self.assertEqual(self.escribir_en_el_chat(f"aprobar {huella}", agent_id="a1"), {})
        self.assertEqual(self.escribir_en_el_chat(f"aprobar {huella}", session_id="otra")["decision"], "block")
        self.assertEqual(self.archivos("aprobada"), [])

    def test_con_la_configuracion_rota_se_bloquea(self):
        self.configurar("{ roto")
        self.assertTrue(self.esta_bloqueada(self.intentar("ls")))


class PruebasDePublicarUnaEntrega(ConHooks):
    MENSAJE = "Título: feat: algo\nDestino: github.com/equipo/tienda\n\n- [ ] CI is green\n"

    def setUp(self):
        super().setUp()
        (self.raiz / ".guardrails" / "config.json").unlink()
        self.huella = self.guardar(self.MENSAJE)

    def guardar(self, mensaje):
        carpeta = self.raiz / ".guardrails" / "entrega"
        carpeta.mkdir(exist_ok=True)
        huella = hashlib.sha256(mensaje.encode("utf-8")).hexdigest()[:16]
        (carpeta / f"{huella}.md").write_bytes(mensaje.encode("utf-8"))
        return huella

    def orden(self, huella=None):
        return f'python "C:/plugin/scripts/entrega.py" --publicar {huella or self.huella}'

    def test_pide_aprobacion_sin_configuracion_y_ensena_el_mensaje_entero(self):
        respuesta = self.intentar(self.orden())
        self.assertTrue(self.esta_bloqueada(respuesta))
        self.assertIn("Título: feat: algo\nDestino: github.com/equipo/tienda", respuesta["systemMessage"])
        self.assertIn("- [ ] CI is green", respuesta["systemMessage"])
        self.assertIn("mantener al día la casilla de la CI", respuesta["systemMessage"])
        self.assertIn("desmarcar la de las pruebas", respuesta["systemMessage"])

    def test_aprobada_publica_una_vez(self):
        self.intentar(self.orden())
        self.escribir_en_el_chat(f"aprobar {self.archivos('pendiente')[0].name[:8]}")
        self.assertFalse(self.esta_bloqueada(self.intentar(self.orden())))
        self.assertTrue(self.esta_bloqueada(self.intentar(self.orden())))

    def test_si_el_archivo_no_es_el_de_la_huella_no_se_ensena_como_bueno(self):
        (self.raiz / ".guardrails" / "entrega" / f"{self.huella}.md").write_text("otra cosa", encoding="utf-8")
        respuesta = self.intentar(self.orden())
        self.assertTrue(self.esta_bloqueada(respuesta))
        self.assertNotIn("otra cosa", respuesta["systemMessage"])
        self.assertEqual(self.archivos("pendiente"), [])

    def test_otras_formas_de_lanzarla_tambien_piden_aprobacion(self):
        for orden in (
            f"python3 scripts/entrega.py --raiz . --publicar {self.huella}",
            f"python scripts/entrega.py --publicar={self.huella}",
            f"cd x && uv run python -X utf8 entrega.py --publicar '{self.huella}'",
            f"python scripts/entrega.py --publ {self.huella}",
        ):
            with self.subTest(orden=orden):
                self.assertTrue(self.esta_bloqueada(self.intentar(orden)))

    def test_partirla_envolverla_o_repartirla_tambien_pide_aprobacion(self):
        for orden in (
            f"python scripts/entrega.py \\\n  --publicar {self.huella}",
            f"python scripts/entrega.py \\\r\n  --publicar {self.huella}",
            f"python scripts/entrega.py `\n  --publicar {self.huella}",
            f"python scripts/entrega.py --pu\\\nblicar {self.huella}",
            f'echo "$(python scripts/entrega.py --publicar {self.huella})"',
            f"cat <(python scripts/entrega.py --publicar {self.huella})",
            f"f=scripts/entrega.py; python $f --publicar {self.huella}",
        ):
            with self.subTest(orden=orden):
                self.assertTrue(self.esta_bloqueada(self.intentar(orden)))

    def test_dos_publicaciones_en_una_orden_no_se_aprueban_enseñando_solo_una(self):
        otra = self.guardar(self.MENSAJE.replace("algo", "otra cosa"))
        for orden in (f"{self.orden()} && {self.orden(otra)}", f"{self.orden()} --publicar {otra}", f"{self.orden()} --publicar=\"{otra}\""):
            with self.subTest(orden=orden):
                self.assertTrue(self.esta_bloqueada(self.intentar(orden)))
                self.assertEqual(self.archivos("pendiente"), [])

    def test_el_agente_no_decide_que_demuestra_cada_casilla(self):
        ruta = str(self.raiz / ".guardrails" / "config.json")
        self.assertTrue(self.esta_bloqueada(self.usar("Write", {"file_path": ruta, "content": "{}"})))

    def test_mirar_y_proponer_no_piden_nada(self):
        for orden in ("python scripts/entrega.py --datos", "python scripts/entrega.py --proponer", 'grep -n "entrega.py --publicar" docs/x.md'):
            with self.subTest(orden=orden):
                self.assertEqual(self.intentar(orden), {})

    def test_el_agente_no_puede_fabricar_la_aprobacion_sin_configuracion(self):
        ruta = str(self.raiz / ".guardrails" / "aprobaciones" / "x.aprobada.json")
        self.assertTrue(self.esta_bloqueada(self.usar("Write", {"file_path": ruta, "content": "{}"})))

    def test_crear_o_editar_un_pr_por_otro_camino_pide_aprobacion_con_la_plantilla(self):
        plantilla = RAIZ / "skills" / "montar-guardarrailes" / "plantillas" / "config.json"
        self.configurar(plantilla.read_text(encoding="utf-8"))
        for orden in ("gh pr create --fill", "gh pr edit 7 --body x", "gh api -X PATCH repos/a/b/pulls/7 -f body=x", "gh api repos/a/b/pulls -f title=x"):
            with self.subTest(orden=orden):
                self.assertTrue(self.esta_bloqueada(self.intentar(orden)))
        for orden in ("gh pr view 7", "gh pr checks 7", "gh api repos/a/b/pulls/7"):
            with self.subTest(orden=orden):
                self.assertFalse(self.esta_bloqueada(self.intentar(orden)))


if __name__ == "__main__":
    unittest.main()
