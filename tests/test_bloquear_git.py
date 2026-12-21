"""Regresión del hook bloquear-git: cada forma conocida de esquivarlo es un caso en casos_bloquear_git.json."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
HOOK = RAIZ / "hooks" / "bloquear-git.js"
CASOS = json.loads((RAIZ / "tests" / "casos_bloquear_git.json").read_text(encoding="utf-8"))
BLOQUEADO, PERMITIDO = 2, 0


def _codigo_del_hook(comando, carpeta):
    entrada = json.dumps({"tool_name": "Bash", "tool_input": {"command": comando}})
    entorno = {**os.environ, "CLAUDE_PROJECT_DIR": carpeta}
    return subprocess.run(["node", str(HOOK)], input=entrada, env=entorno, capture_output=True, encoding="utf-8").returncode


@unittest.skipUnless(shutil.which("node"), "hace falta Node")
class BloquearGit(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.carpeta = temporal.name

    def _comprobar(self, comandos, esperado):
        for comando in comandos:
            with self.subTest(comando=comando):
                self.assertEqual(_codigo_del_hook(comando, self.carpeta), esperado)

    def test_bloquea_cada_forma_conocida(self):
        self._comprobar(CASOS["bloquear"], BLOQUEADO)

    def test_deja_pasar_las_ordenes_de_lectura(self):
        self._comprobar(CASOS["permitir"], PERMITIDO)


if __name__ == "__main__":
    unittest.main()
