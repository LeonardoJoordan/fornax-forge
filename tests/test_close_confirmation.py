"""Fechar o programa: perguntas que evitam perder dados e editor solto da memória."""
import gc
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox, QTableWidgetItem
from shiboken6 import isValid

from core.paths import get_models_dir
from core.ui_font import install_ui_font
from features.workspace import main_window as workspace_module

DATA = "features.workspace.main_window.ask_close_with_data"
AFTER_EDITOR = "features.workspace.main_window.ask_close_after_editor"


class CloseConfirmationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        install_ui_font(cls.app)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.enterContext(patch("core.paths._data_home", return_value=root / "data"))
        settings = QSettings(str(root / "settings.ini"), QSettings.Format.IniFormat)
        self.enterContext(patch("features.workspace.main_window.get_app_settings", return_value=settings))
        self.enterContext(patch("core.settings.get_app_settings", return_value=settings))
        from core.initial_library import ensure_initial_library
        ensure_initial_library(get_models_dir())
        self.window = workspace_module.MainWindow()
        self.window.show()
        self.app.processEvents()

        def close():
            self.window._discard_without_prompt = True
            self.window.close()
            self.app.processEvents()
        self.addCleanup(close)

    def text_column(self):
        table = self.window.table_panel.table
        return next(column for column in range(table.columnCount())
                    if not workspace_module.is_quantity_header(table.horizontalHeaderItem(column).text())
                    and not workspace_module.is_signature_header(table.horizontalHeaderItem(column)))

    def fill(self, text="Ana"):
        self.window.table_panel.table.setItem(0, self.text_column(), QTableWidgetItem(text))

    def open_and_close_editor(self):
        self.window._open_model_dialog()
        editor = self.window.editor_window
        self.app.processEvents()
        self.assertFalse(self.window.isVisible())
        self.assertTrue(editor.close())
        return editor

    def wait_guard_timer(self):
        for _ in range(50):
            self.app.processEvents()
            if self.window._close_guard_timer.isActive():
                return
        self.fail("o prazo da confirmação não começou")

    def test_empty_table_closes_without_asking(self):
        # A coluna de cópias já vem com 1 e não conta como dado preenchido.
        with patch(DATA) as data, patch(AFTER_EDITOR) as after_editor:
            self.assertTrue(self.window.close())
        data.assert_not_called()
        after_editor.assert_not_called()

    def test_filled_table_asks_and_staying_keeps_everything(self):
        self.fill()
        with patch(DATA, return_value=False) as ask:
            self.assertFalse(self.window.close())
        ask.assert_called_once()
        self.assertTrue(self.window.isVisible())
        self.assertEqual(self.window.table_panel.table.item(0, self.text_column()).text(), "Ana")
        # Ficar no programa não pode ter encerrado nada.
        self.assertTrue(self.window._session_maintenance_timer.isActive())
        self.assertIsNotNone(self.window.live_control.server)
        with patch(DATA, return_value=True):
            self.assertTrue(self.window.close())

    def test_only_spaces_are_not_data(self):
        self.fill("   ")
        self.assertFalse(self.window._table_has_data())

    def test_second_click_on_the_editor_close_button_does_not_close_the_program(self):
        self.open_and_close_editor()
        self.assertTrue(self.window.isVisible())
        # O 2º clique chega antes de a janela voltar a processar eventos.
        with patch(AFTER_EDITOR, return_value=False) as ask:
            self.assertFalse(self.window.close())
            self.wait_guard_timer()
            self.assertFalse(self.window.close())
        self.assertEqual(ask.call_count, 2)
        self.assertTrue(self.window.isVisible())

    def test_confirmation_ends_after_the_deadline(self):
        self.assertEqual(self.window.CLOSE_GUARD_MS, 10_000)
        self.open_and_close_editor()
        self.wait_guard_timer()
        self.assertEqual(self.window._close_guard_timer.interval(), 10_000)
        self.window._close_guard_timer.timeout.emit()
        with patch(AFTER_EDITOR) as ask:
            self.assertTrue(self.window.close())
        ask.assert_not_called()

    def test_data_question_wins_and_only_one_question_is_asked(self):
        self.open_and_close_editor()
        self.fill()
        with patch(DATA, return_value=True) as data, patch(AFTER_EDITOR) as after_editor:
            self.assertTrue(self.window.close())
        data.assert_called_once()
        after_editor.assert_not_called()

    def test_closing_again_while_the_question_is_open_does_not_stack(self):
        self.fill()

        def ask(parent):
            parent.close()
            return False
        with patch(DATA, side_effect=ask) as question:
            self.assertFalse(self.window.close())
        question.assert_called_once()
        self.assertTrue(self.window.isVisible())

    def test_real_questions_default_to_staying(self):
        for ask in (workspace_module.ask_close_with_data, workspace_module.ask_close_after_editor):
            for accept in (False, True):
                seen = []

                def answer():
                    box = self.app.activeModalWidget()
                    self.assertIsInstance(box, QMessageBox)
                    destructive = [button for button in box.buttons()
                                   if box.buttonRole(button) == QMessageBox.ButtonRole.DestructiveRole]
                    seen.append(box.defaultButton() not in destructive
                                and box.escapeButton() is box.defaultButton())
                    (destructive[0] if accept else box.defaultButton()).click()
                QTimer.singleShot(0, answer)
                with self.subTest(ask=ask.__name__, accept=accept):
                    self.assertEqual(ask(self.window), accept)
                    self.assertEqual(seen, [True])


class ClosedEditorMemoryTest(CloseConfirmationTest):
    """O editor fechado sai da memória; antes, ficava até encerrar o programa."""

    # Herda só a preparação: os testes da classe acima não se repetem aqui.
    for _name in [name for name in dir(CloseConfirmationTest) if name.startswith("test_")]:
        locals()[_name] = None
    del _name

    def drain(self):
        for _ in range(20):
            self.app.processEvents()

    def test_closed_editor_is_destroyed_and_widgets_do_not_accumulate(self):
        editor = self.open_and_close_editor()
        self.drain()
        self.assertFalse(isValid(editor))
        self.assertIsNone(self.window.editor_window)
        del editor
        baseline = len(self.app.allWidgets())
        for _ in range(3):
            self.open_and_close_editor()
            self.drain()
        # Antes, cada abertura deixava mais de mil controles vivos.
        self.assertLess(len(self.app.allWidgets()) - baseline, 60)

    def test_leftovers_are_collected_in_the_interface_thread(self):
        with patch.object(workspace_module.gc, "collect", wraps=gc.collect) as collect:
            self.open_and_close_editor()
            self.drain()
        collect.assert_called()

    def test_program_keeps_working_after_the_editor_is_destroyed(self):
        self.open_and_close_editor()
        self.drain()
        handle = self.window.live_control.handle
        self.assertFalse(handle({"acao": "estado"})["editor_aberto"])
        self.window.handle_external_files([])
        self.window._open_model_dialog()
        self.assertTrue(isValid(self.window.editor_window) and self.window.editor_window.isVisible())
        self.window.editor_window.close()

    def test_tutorial_releases_the_editor_closed_halfway(self):
        from features.tutorial.first_steps import FirstStepsTutorial
        self.window._open_model_dialog()
        tutorial = FirstStepsTutorial(self.window)
        self.window._active_tutorial = tutorial
        tutorial._new_editor_opened()
        self.drain()
        self.assertIsNotNone(tutorial.coach)
        self.window.editor_window.close()
        self.assertIsNone(self.window._active_tutorial)
        self.assertIsNone(tutorial.editor)
        self.drain()

    def test_tutorial_continues_in_the_workspace_after_saving(self):
        from features.tutorial.first_steps import FirstStepsTutorial
        self.window._open_model_dialog()
        tutorial = FirstStepsTutorial(self.window)
        self.window._active_tutorial = tutorial
        tutorial._new_editor_opened()
        self.drain()
        tutorial._model_saved, tutorial.step = True, 19
        self.window.editor_window.close()
        self.drain()
        tutorial._after_save_message()
        self.assertEqual(tutorial.step, 20)
        self.assertIs(tutorial.coach.host, self.window)
        tutorial.finish()


if __name__ == "__main__":
    unittest.main()
