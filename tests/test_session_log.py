"""Registro de início, fim e queda de cada sessão do programa."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core import session_log
from core.version import APP_VERSION

ROOT = Path(__file__).resolve().parents[1]


class SessionLogTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.logs = Path(temporary.name)
        self.enterContext(patch("core.session_log.get_logs_dir", return_value=self.logs))
        self.enterContext(patch("core.diagnostic_logs.get_logs_dir", return_value=self.logs))
        self.addCleanup(session_log.end_session)

    def sessions(self):
        return (self.logs / session_log.SESSIONS_LOG).read_text(encoding="utf-8")

    def test_normal_session_leaves_start_and_end(self):
        session_log.start_session()
        self.assertTrue((self.logs / session_log.OPEN_MARKER).exists())
        session_log.note_session("Janela principal fechada.")
        session_log.end_session()
        self.assertFalse((self.logs / session_log.OPEN_MARKER).exists())
        self.assertIn(f"Início: versão {APP_VERSION}", self.sessions())
        self.assertIn("Janela principal fechada.", self.sessions())
        self.assertIn("Fim: o programa encerrou normalmente.", self.sessions())
        session_log.start_session()
        self.assertNotIn("sem registro de fechamento", self.sessions())

    def test_real_native_crash_is_recorded_and_noticed_next_time(self):
        code = ("import sys; from pathlib import Path; from unittest.mock import patch\n"
                "logs = Path(sys.argv[1])\n"
                "patch('core.session_log.get_logs_dir', return_value=logs).start()\n"
                "patch('core.diagnostic_logs.get_logs_dir', return_value=logs).start()\n"
                "from core.session_log import start_session\n"
                "import faulthandler\n"
                "def funcao_que_derruba(): faulthandler._sigsegv()\n"
                "start_session(); funcao_que_derruba()\n")
        result = subprocess.run([sys.executable, "-c", code, str(self.logs)], cwd=ROOT,
                                capture_output=True, timeout=60)
        self.assertNotEqual(result.returncode, 0)
        native = (self.logs / session_log.NATIVE_LOG).read_text(encoding="utf-8", errors="replace")
        self.assertIn(APP_VERSION, native)
        self.assertIn("funcao_que_derruba", native)
        self.assertNotIn("Fim:", self.sessions())
        session_log.start_session()
        self.assertIn("terminou sem registro de fechamento", self.sessions())

    def test_large_native_log_is_rotated(self):
        path = self.logs / session_log.NATIVE_LOG
        path.write_bytes(b"x" * (session_log.MAX_NATIVE_BYTES + 1))
        session_log.start_session()
        self.assertTrue(path.with_name(f"{session_log.NATIVE_LOG}.1").exists())
        self.assertLess(path.stat().st_size, 1000)

    def test_unwritable_folder_never_prevents_the_program_from_opening(self):
        with (patch("core.session_log.get_logs_dir", side_effect=PermissionError),
              patch("core.diagnostic_logs.get_logs_dir", side_effect=PermissionError)):
            session_log.start_session()
            session_log.note_session("Janela principal fechada.")
            session_log.end_session()


if __name__ == "__main__":
    unittest.main()
