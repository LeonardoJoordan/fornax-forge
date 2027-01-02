"""Conduz uma fase do tutorial nos testes, com a janela principal de verdade."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
import unittest
from unittest.mock import patch

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox
from shiboken6 import isValid

from core.paths import get_models_dir
from core.ui_font import install_ui_font
from features.tutorial import base, catalog, phase as phase_module
from features.workspace import main_window as workspace_module
from qt_waiting import wait_until

PASSWORD = "senha-teste"


class PhaseCase(unittest.TestCase):
    """Uma janela principal isolada e a ajuda para andar pelos passos."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        install_ui_font(cls.app)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(patch("core.paths._data_home", return_value=self.root / "data"))
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.enterContext(patch("features.workspace.main_window.get_app_settings", return_value=settings))
        self.enterContext(patch("core.settings.get_app_settings", return_value=settings))
        self.enterContext(patch.object(base, "PRAISE_MS", 10))
        self.enterContext(patch.object(base, "TICK_MS", 15))
        self.enterContext(patch.object(phase_module, "SETTLE_TICKS", 2))
        from core.initial_library import ensure_initial_library
        ensure_initial_library(get_models_dir())
        self.window = workspace_module.MainWindow()
        self.window.resize(1366, 740)
        self.window.show()
        self.output = self.root / "saida"
        self.output.mkdir()
        self.window.txt_output_path.setText(str(self.output))
        self.app.processEvents()
        self.addCleanup(self.close_everything)
        self.errors, self._target, self._pressed = [], None, (None, 0.0)

    def close_everything(self):
        tutorial = getattr(self.window, "_active_tutorial", None)
        if tutorial is not None:
            editor = tutorial.editor
            tutorial.finish()
            if editor is not None and isValid(editor):
                editor._last_saved_state = editor.get_current_scene_state()
                editor._last_saved_document_state = editor._capture_document_history_state()
                editor.close()
        self.window._discard_without_prompt = True
        self.window.close()
        QApplication.clipboard().clear()
        self.app.processEvents()

    # --- andar ---------------------------------------------------------------

    @property
    def bubble(self):
        return self.tutorial.coach.bubble

    def start(self, phase, until="ready", milliseconds=30000):
        """Começa a fase e a leva, só com a ajuda do balão, até ``until``."""
        entry = next(entry for entry in catalog.phases() if entry.id == phase)
        self.tutorial = base.start_tutorial(self.window, entry.load())
        self.go_on(until, milliseconds)
        return self.tutorial

    def go_on(self, until, milliseconds=30000):
        self._target, self._deadline = until, monotonic() + milliseconds / 1000
        self._press()
        # O relógio também anda dentro das janelas que esperam resposta.
        reached = wait_until(lambda: bool(self.errors) or self.tutorial._finished or self.at(until), milliseconds)
        self._target = None
        if self.errors:
            raise self.errors[0]
        self.assertTrue(reached and not self.tutorial._finished,
                        f"esperava {until!r}, parou em {self.tutorial.stage!r}")

    def at(self, stage):
        return (self.tutorial.stage == stage and not self.tutorial._praising
                and self.tutorial.coach is not None and isValid(self.tutorial.coach))

    def wait_stage(self, stage, milliseconds=6000):
        self.assertTrue(wait_until(lambda: self.at(stage), milliseconds),
                        f"esperava {stage!r}, está em {self.tutorial.stage!r}")

    def _press(self):
        """Uma vez por batida: responde a janela aberta ou clica no balão."""
        if self._target is None or self.tutorial._finished or self.at(self._target):
            return
        QTimer.singleShot(20, self._press)
        try:
            if monotonic() > self._deadline:
                raise AssertionError(f"esperava {self._target!r}, parou em {self.tutorial.stage!r}")
            self._press_once()
        except BaseException as error:
            self.errors.append(error)
            self._target = None
            self._close_windows()

    def _close_windows(self):
        """Com uma janela aberta, o teste esperaria a resposta dela para sempre, sem acusar o erro."""
        modal = QApplication.activeModalWidget()
        if modal is not None:
            QTimer.singleShot(20, self._close_windows)
            modal.reject()

    def _press_once(self):
        tutorial, modal = self.tutorial, QApplication.activeModalWidget()
        host = tutorial.coach.host if tutorial.coach is not None and isValid(tutorial.coach) else None
        if modal is not None and modal is not host:
            if isinstance(modal, QInputDialog):
                if modal.findChild(QLineEdit).echoMode() != QLineEdit.EchoMode.Normal:
                    modal.setTextValue(PASSWORD)
                if modal.textValue():
                    modal.accept()
            elif isinstance(modal, QMessageBox):
                next(button for button in modal.buttons()
                     if modal.buttonRole(button) == QMessageBox.ButtonRole.AcceptRole).click()
            return
        if host is None or tutorial._praising:
            return
        bubble = tutorial.coach.bubble
        # Um clique por estado: gerar, por exemplo, demora a mudar de passo.
        state = (tutorial.stage, tuple(getattr(tutorial, "_flags", ())), tutorial._hidden is None,
                 bubble.title.text(), bubble.next_button.isVisible())
        if state == self._pressed[0] and monotonic() - self._pressed[1] < 2:
            return
        self._pressed = (state, monotonic())
        # Na tela de boas-vindas, a ajuda é o botão "Agora não".
        if bubble.help_button.isVisible() and tutorial.stage != "welcome":
            bubble.help_button.click()
        elif bubble.next_button.isVisible():
            bubble.next_button.click()

    # --- conferir ------------------------------------------------------------

    def made(self, suffix):
        return sorted(self.output.rglob(f"*{suffix}"))

    def saved_document(self):
        return self.window.cached_model_document
