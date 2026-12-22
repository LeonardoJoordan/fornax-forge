"""Botão "Conferir" da janela principal e as ações demoradas do controle do programa aberto."""

import json
import time
import unittest
from unittest.mock import patch

from PySide6.QtCore import QSize
from PySide6.QtNetwork import QLocalSocket

from core.dialog_buttons import install_dialog_button_style
from core.i18n import tr

import test_ai_control
from test_ai_control import Base
from qt_waiting import wait_until

LONG = "Maria Aparecida dos Santos Albuquerque Figueiredo de Mendonça e Vasconcelos da Silva Pereira Lima " * 2


class CheckWindowTest(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        install_dialog_button_style(cls.app)  # como o programa faz ao iniciar

    def window(self, rows=()):
        window = test_ai_control.LiveControlTest.window(self)
        window._discard_without_prompt = True
        if rows:
            window.live_control.handle({"acao": "planilha_definir", "linhas": list(rows)})
        window.resize(1300, 850)
        window.show()
        self.app.processEvents()
        return window

    def checked(self, window):
        window.btn_check_data.click()
        dialog = window._check_dialog
        self.assertTrue(wait_until(lambda: dialog.report is not None, 20000))
        return dialog


class CheckDialogTest(CheckWindowTest):
    def test_button_lists_the_problems_and_goes_to_each_row(self):
        window = self.window([{"nome": "Ana", "cargo": "Analista"}, {"nome": LONG, "cargo": "Diretora"},
                              {"nome": "", "cargo": "Chefe"}, {"nome": LONG + "Filha", "cargo": "Diretora"}])
        self.assertFalse(window.btn_check_data.icon().isNull() and not window.btn_check_data.text())
        dialog = self.checked(window)
        codes = [problem.code for problem in dialog.report.problems]
        self.assertEqual(dialog.problems.count(), len(codes))
        self.assertIn("texto_nao_cabe", codes)
        self.assertTrue(dialog.problems.isVisible())
        self.assertFalse(dialog.progress.isVisible())
        table = window.table_panel.table
        item = dialog.problems.item(codes.index("texto_nao_cabe"))
        visited = []
        for _click in range(3):
            dialog._last_visit = 0  # os cliques de verdade têm intervalo
            dialog.problems.itemClicked.emit(item)
            visited.append(table.currentRow())
        self.assertEqual(visited, [1, 3, 1])
        self.assertEqual(table.horizontalHeaderItem(table.currentColumn()).text(), "nome")
        # Nenhum nome da tabela aparece na lista: a mensagem é a mesma que a IA recebe.
        self.assertNotIn("Maria", " ".join(dialog.problems.item(row).text() for row in range(len(codes))))

    def test_fix_and_check_again(self):
        window = self.window([{"nome": LONG, "cargo": "Diretora"}])
        dialog = self.checked(window)
        self.assertFalse(dialog.report.approved)
        window.live_control.handle({"acao": "planilha_definir", "linhas": [{"nome": "Ana", "cargo": "Diretora", "data": "10/12"}]})
        dialog.btn_again.click()
        self.assertTrue(wait_until(lambda: dialog.report is not None, 20000))
        self.assertTrue(dialog.report.approved, [problem.message for problem in dialog.report.problems])
        self.assertEqual(dialog.lbl_verdict.text(), tr("Tudo certo: nenhum erro encontrado."))
        self.assertGreaterEqual(dialog.btn_again.height(), 28)

    def test_blank_table_checks_only_the_model(self):
        dialog = self.checked(self.window())
        self.assertIn(tr("A tabela está vazia: conferi só o modelo."), dialog.lbl_hint.text())

    def test_many_rows_do_not_freeze_the_window(self):
        window = self.window([{"nome": f"Pessoa {number} da Silva", "cargo": f"Cargo {number}"}
                              for number in range(400)])
        window.btn_check_data.click()
        dialog = window._check_dialog
        longest, moments = 0.0, set()
        while dialog.report is None:
            start = time.monotonic()
            self.app.processEvents()
            longest = max(longest, time.monotonic() - start)
            moments.add(dialog.progress.value())
        self.assertGreater(len(moments), 2)
        self.assertLess(longest, 1.0)
        self.assertEqual(dialog.report.row_count, 400)

    def test_closes_with_another_model_and_when_dismissed_midway(self):
        window = self.window([{"nome": f"Pessoa {number}"} for number in range(50)])
        self.checked(window)
        combo = window.preview_panel.cbo_models
        combo.addItem("Outro modelo")
        with patch.object(window, "_ask_discard_long_text", lambda *_args: True, create=True):
            window._check_dialog.workspace.preview_panel.cbo_models.currentIndexChanged.emit(combo.count() - 1)
        from shiboken6 import isValid
        self.assertTrue(wait_until(lambda: not isValid(window._check_dialog) or not window._check_dialog.isVisible()))
        window.open_check_dialog()
        window._check_dialog.close()  # no meio da conferência
        self.app.processEvents()
        window.open_check_dialog()
        self.assertTrue(wait_until(lambda: window._check_dialog.report is not None, 20000))

    def test_an_unexpected_failure_is_told_and_not_raised(self):
        window = self.window([{"nome": "Ana"}])
        with patch.object(window, "create_model_check", side_effect=RuntimeError("modelo estranho")):
            window.btn_check_data.click()
        dialog = window._check_dialog
        self.assertEqual(dialog.lbl_verdict.text(), tr("Não foi possível conferir este modelo."))
        self.assertTrue(dialog.btn_again.isEnabled())

    def test_button_waits_during_the_generation_and_fits_narrow_windows(self):
        window = self.window([{"nome": "Ana"}])
        window._lock_output_buttons()
        self.assertFalse(window.btn_check_data.isEnabled())
        window._update_model_controls()
        self.assertTrue(window.btn_check_data.isEnabled())
        for size in (QSize(1400, 850), QSize(1000, 700)):
            window.resize(size)
            self.app.processEvents()
            check, generate = window.btn_check_data.geometry(), window.btn_generate_cards.geometry()
            self.assertFalse(check.intersects(generate), size)
            self.assertGreaterEqual(check.width(), window.btn_check_data.minimumSizeHint().width())
            self.assertGreaterEqual(generate.width(), window.btn_generate_cards.minimumSizeHint().width())


class LongTaskTest(CheckWindowTest):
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
