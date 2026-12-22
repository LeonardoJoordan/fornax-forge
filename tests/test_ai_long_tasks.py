"""Ações demoradas do controle do programa aberto: conferir e a prévia dos piores casos."""

import json
import time
import unittest

from PySide6.QtNetwork import QLocalSocket
from PySide6.QtWidgets import QAbstractButton

import test_ai_control
from test_ai_control import Base
from qt_waiting import wait_until


class LongTaskTest(Base):
    def window(self, rows=()):
        window = test_ai_control.LiveControlTest.window(self)
        window._discard_without_prompt = True
        if rows:
            window.live_control.handle({"acao": "planilha_definir", "linhas": list(rows)})
        window.show()
        self.app.processEvents()
        return window

    def test_the_check_is_only_for_the_assistant(self):
        """Decisão do usuário: a janela fica como sempre foi, sem botão de conferir."""
        window = self.window()
        self.assertFalse([button for button in window.findChildren(QAbstractButton) if "onferir" in button.text()])
        self.assertIn("conferir", window.live_control.actions())

    def test_blank_table_checks_only_the_model(self):
        report = self.window().live_control.handle({"acao": "conferir"}).result()
        self.assertEqual(report["resumo"]["linhas_conferidas"], 0)

    def test_many_rows_do_not_freeze_the_window(self):
        self.window([{"nome": f"Pessoa {number} da Silva", "cargo": f"Cargo {number}"} for number in range(400)])
        socket = QLocalSocket()
        self.addCleanup(socket.abort)
        socket.connectToServer(str(self.root / "canal"))
        self.assertTrue(socket.waitForConnected(2000))
        socket.write(b'{"acao": "conferir"}\n')
        received, longest, limit = bytearray(), 0.0, time.monotonic() + 30
        while b"\n" not in received:
            start = time.monotonic()
            self.app.processEvents()
            longest = max(longest, time.monotonic() - start)
            received.extend(bytes(socket.readAll()))
            self.assertLess(time.monotonic(), limit)
        self.assertEqual(json.loads(bytes(received))["resumo"]["linhas_conferidas"], 400)
        self.assertLess(longest, 1.0)
    def test_replies_keep_the_order_and_the_window_keeps_working(self):
        """A conferência roda em fatias; o pedido seguinte espera a vez."""
        window = self.window([{"nome": f"Pessoa {number}"} for number in range(120)])
        socket = QLocalSocket()
        self.addCleanup(socket.abort)
        socket.connectToServer(str(self.root / "canal"))
        self.assertTrue(socket.waitForConnected(2000))
        socket.write(b"".join(json.dumps(request).encode() + b"\n" for request in (
            {"acao": "conferir", "id": 1}, {"acao": "modelos"}, {"acao": "previa", "piores": 2, "lado_max": 400})))
        received = bytearray()

        def complete():
            received.extend(bytes(socket.readAll()))
            return received.count(b"\n") == 3

        self.assertTrue(wait_until(complete, 20000))
        check, models, preview = map(json.loads, bytes(received).splitlines())
        self.assertEqual(check["resumo"]["linhas_conferidas"], 120)
        self.assertIn("modelos", models)
        self.assertEqual(len(preview["casos"]), 2)
        self.assertTrue(preview["png_base64"])

    def test_a_client_that_leaves_does_not_stop_the_others(self):
        window = self.window([{"nome": f"Pessoa {number}"} for number in range(120)])
        first, second = QLocalSocket(), QLocalSocket()
        for socket in (first, second):
            self.addCleanup(socket.abort)
            socket.connectToServer(str(self.root / "canal"))
            self.assertTrue(socket.waitForConnected(2000))
        first.write(b'{"acao": "conferir"}\n')
        first.flush()
        self.assertTrue(wait_until(lambda: window.live_control._tasks, 5000))
        second.write(b'{"acao": "conferir"}\n')
        first.abort()
        received = bytearray()
        self.assertTrue(wait_until(lambda: received.extend(bytes(second.readAll())) or b"\n" in received, 20000))
        self.assertTrue(json.loads(bytes(received))["ok"])
        self.assertTrue(wait_until(lambda: not window.live_control._tasks))


if __name__ == "__main__":
    unittest.main()
