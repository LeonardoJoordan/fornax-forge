"""Só um FORNAX aberto por vez, mesmo quando o primeiro está ocupado."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
import uuid

from PySide6.QtWidgets import QApplication

from core.app_instance import ApplicationInstance, Start

SECOND = '''
import json, sys
from PySide6.QtCore import QCoreApplication
from core import app_instance
name, paths, timeout = sys.argv[1], json.loads(sys.argv[2]), int(sys.argv[3])
app_instance._server_name = lambda: name
app = QCoreApplication([])
print(app_instance.ApplicationInstance().start(paths, timeout).value)
'''


class ApplicationInstanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.name = f'fornax-teste-{uuid.uuid4().hex[:12]}'
        self.enterContext(patch('core.app_instance._server_name', return_value=self.name))
        self.first = self.instance()
        self.assertIs(self.first.start([]), Start.PRIMARY)
        self.received = []
        self.first.filesReceived.connect(self.received.append)

    def instance(self):
        instance = ApplicationInstance()
        self.addCleanup(instance.close)
        return instance

    def second_program(self, paths='[]', timeout_ms=8000):
        # Em outro processo: numa thread, a espera do Qt segura o Python inteiro.
        process = subprocess.Popen(
            [sys.executable, '-c', SECOND, self.name, paths, str(timeout_ms)],
            cwd=Path(__file__).resolve().parent.parent, stdout=subprocess.PIPE, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        return process

    def attend(self, condition, seconds=10):
        limit = time.monotonic() + seconds
        while not condition() and time.monotonic() < limit:
            self.app.processEvents()
            time.sleep(.005)

    def test_second_start_delivers_the_files_to_the_open_program(self):
        process = self.second_program('["C:/modelos/a.fornax"]')
        self.attend(lambda: process.poll() is not None and self.received)
        self.assertEqual(process.stdout.read().strip(), Start.FORWARDED.value)
        self.assertEqual(self.received, [['C:/modelos/a.fornax']])

    def test_second_start_waits_for_a_busy_program(self):
        process = self.second_program()
        time.sleep(2.5)  # sem atender: mais do que o antigo limite de 1 segundo
        self.attend(lambda: process.poll() is not None and self.received)
        self.assertEqual(process.stdout.read().strip(), Start.FORWARDED.value)
        self.assertEqual(self.received, [[]])

    def test_busy_program_never_lets_a_second_one_open(self):
        # No Windows, esgotar as conexões do servidor abria um segundo programa.
        with patch.object(ApplicationInstance, 'forward_to_running', return_value=False), \
                patch('core.app_instance.QLocalSocket.waitForConnected', return_value=False), \
                patch('core.app_instance.sys.platform', 'win32'), \
                patch('core.app_instance._claim_mutex', return_value=None):
            second = self.instance()
            self.assertIs(second.start([], 300), Start.BUSY)
        self.assertIsNone(second.server)

    @unittest.skipUnless(os.name == 'nt', 'A trava é do Windows.')
    def test_windows_lock_has_one_owner_and_is_free_after_closing(self):
        from core.app_instance import _claim_mutex, _release_mutex
        self.assertTrue(self.first._mutex)
        self.assertIsNone(_claim_mutex())
        self.first.close()
        handle = _claim_mutex()
        self.assertTrue(handle)
        _release_mutex(handle)

    def test_closed_program_gives_way_to_the_next(self):
        self.first.close()
        self.assertIs(self.instance().start([], 300), Start.PRIMARY)


if __name__ == '__main__':
    unittest.main()
