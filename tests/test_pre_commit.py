"""La plantilla del pre-commit: deja pasar si todo va bien y para a la primera que falla."""

import subprocess
import tempfile
import unittest
from pathlib import Path

PLANTILLA = Path(__file__).resolve().parents[1] / "skills" / "montar-guardarrailes" / "plantillas" / "pre-commit"
INICIO, FIN = "COMPROBACIONES=(", "\n)\n"


class PruebasDelPreCommit(unittest.TestCase):
    def ejecutar(self, *comprobaciones):
        antes, resto = PLANTILLA.read_text(encoding="utf-8").split(INICIO, 1)
        lista = "".join(f'\n  "{una}"' for una in comprobaciones)
        with tempfile.TemporaryDirectory() as temporal:
            subprocess.run(["git", "init", "-q", temporal], check=True, capture_output=True)
            gancho = Path(temporal) / "pre-commit"
            gancho.write_bytes(f"{antes}{INICIO}{lista}{FIN}{resto.split(FIN, 1)[1]}".encode())
            gancho.chmod(0o755)
            # Lo lanza Git, como al hacer un commit: en Windows, «bash» a secas puede ser el de WSL.
            orden = ["git", "-C", temporal, "-c", f"core.hooksPath={temporal}", "hook", "run", "pre-commit"]
            proceso = subprocess.run(orden, capture_output=True, encoding="utf-8", errors="replace")
            return proceso.returncode, proceso.stdout + proceso.stderr

    def test_deja_pasar_si_todo_va_bien(self):
        self.assertEqual(self.ejecutar("true", "true")[0], 0)

    def test_para_en_la_primera_que_falla_y_dice_cual(self):
        codigo, salida = self.ejecutar("true", "exit_con_fallo_inventado", "echo no-debe-salir")
        self.assertEqual(codigo, 1)
        self.assertIn("falla «exit_con_fallo_inventado»", salida)
        self.assertNotIn("no-debe-salir", salida)


if __name__ == "__main__":
    unittest.main()
