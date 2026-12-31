"""Botões com 30, campos com 34, prévia com 26 e nada abaixo de 22."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QEvent, QPoint, QSettings, Qt
from PySide6.QtGui import QFocusEvent
from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QApplication, QComboBox,
                               QLineEdit, QPushButton)

from core import support
from core.backlight import TOGGLE_STRENGTH
from core.control_sizes import BUTTON, COMPACT, EDITOR_FIELD, FIELD, PREVIEW
from core.dialog_buttons import install_dialog_button_style
from core.ui_font import install_ui_font
from features.preview.preview_panel import PreviewPanel
from features.support.support_dialog import SupportDialog
from features.workspace.main_window import MainWindow
from features.workspace.theme_dialogs import ThemeDialog
import test_editor_performance_contracts as contracts


def top(widget, window):
    return widget.mapTo(window, QPoint(0, 0)).y()


class ControlSizesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        install_ui_font(cls.app)
        install_dialog_button_style(cls.app)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(patch('core.paths._data_home', return_value=self.root / 'data'))
        self.enterContext(patch.object(MainWindow, '_ensure_starter_pack', lambda self: None))
        self.enterContext(patch.object(MainWindow, '_reload_models_from_disk', lambda self, **kwargs: None))

    def window(self, width=1366, height=700):
        settings = QSettings(str(self.root / 'settings.ini'), QSettings.Format.IniFormat)
        with patch('features.workspace.main_window.get_app_settings', return_value=settings):
            window = MainWindow()
        def dispose():
            window._discard_without_prompt = True
            window.close()
            window.deleteLater()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.addCleanup(dispose)
        window.resize(width, height)
        window.show()
        self.app.processEvents()
        return window

    def assert_heights(self, height, *widgets):
        for widget in widgets:
            self.assertEqual(widget.height(), height, widget.objectName() or widget)

    def test_main_window_uses_the_same_heights_everywhere(self):
        window = self.window()
        preview = window.preview_panel
        # O estilo é reaplicado ao trocar de tema: as medidas têm de resistir.
        from core.themes import theme_manager
        previous = theme_manager().theme_id
        self.addCleanup(theme_manager().select, previous)
        for theme in (previous, 'light', 'graphite'):
            with self.subTest(theme=theme):
                theme_manager().select(theme)
                self.app.processEvents()
                self.assert_heights(BUTTON, window.btn_config_model, window._model_actions_button,
                                    window.btn_sel_out, window.btn_generate_cards)
                self.assert_heights(FIELD, preview.cbo_models, window.txt_output_path,
                                    window.cbo_export_format, window.cbo_presets_main,
                                    window.table_panel.spin_add_rows)
                self.assert_heights(PREVIEW, *preview.view_buttons, preview.btn_previous,
                                    preview.btn_next, preview.spin_navigation)

    def test_generate_lines_up_with_the_model_buttons(self):
        window = self.window()
        edit, dots, generate = window.btn_config_model, window._model_actions_button, window.btn_generate_cards
        left = lambda widget: widget.mapTo(window, QPoint(0, 0)).x()
        self.assertEqual(left(generate), left(edit))
        self.assertEqual(left(generate) + generate.width(), left(dots) + dots.width())

    def test_sheet_button_is_off_until_there_is_a_sheet_to_show(self):
        preview = PreviewPanel()  # Sem a janela, que responde à troca com o modelo aberto.
        self.addCleanup(preview.deleteLater)
        self.assertEqual([button.text() for button in preview.view_buttons],
                         ['Frente', 'Verso', 'Item', 'Impressão'])
        self.assertEqual(len({button.width() for button in preview.view_buttons}), 1)
        asked = []
        preview.modeChanged.connect(asked.append)
        preview.set_navigation('sheet', 0, 3, sheet_available=False)
        self.assertFalse(preview.btn_print.isEnabled())
        self.assertTrue(preview.btn_item.isChecked())
        preview.set_navigation('item', 0, 3, sheet_available=True)
        self.assertEqual(asked, [])  # Só o clique da pessoa pede a troca.
        preview.btn_print.click()
        self.assertEqual(asked, ['sheet'])
        self.assertFalse(preview.btn_item.isChecked())
        preview.btn_item.click()
        self.assertEqual(asked, ['sheet', 'item'])

    def test_preview_buttons_glow_like_toggles_and_lists_keep_their_size_with_the_keyboard(self):
        window = self.window()
        for button in window.preview_panel.view_buttons:
            self.assertEqual(button.graphicsEffect().strength(), TOGGLE_STRENGTH)
        combo = window.preview_panel.cbo_models
        QApplication.sendEvent(combo, QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.TabFocusReason))
        self.app.processEvents()
        self.assertTrue(combo.property('keyboardFocus'))
        self.assert_heights(FIELD, combo)

    def test_dialog_buttons_do_not_shrink(self):
        window = self.window()
        for dialog in (SupportDialog(window, kind=support.ERROR), ThemeDialog(window)):
            with self.subTest(dialog=type(dialog).__name__):
                dialog.show()
                self.app.processEvents()
                buttons = [b for b in dialog.findChildren(QPushButton) if b.isVisible()]
                self.assertTrue(buttons)
                self.assert_heights(BUTTON, *buttons)
                self.assert_heights(FIELD, *(c for c in dialog.findChildren(QComboBox) if c.isVisible()))
                dialog.hide()


class EditorSizesTest(unittest.TestCase):
    setUpClass = classmethod(contracts.PerformanceContractsTest.setUpClass.__func__)
    setUp = contracts.PerformanceContractsTest.setUp
    editor = contracts.PerformanceContractsTest.editor

    def test_editor_fields_share_one_height_and_nothing_is_below_the_minimum(self):
        window = self.editor('mixed', 12)
        window.resize(1366, 700)
        window.show()
        for item in list(window.scene.items()):
            if not item.flags() & item.GraphicsItemFlag.ItemIsSelectable:
                continue
            window.scene.clearSelection()
            item.setSelected(True)
            self.app.processEvents()
            for field in window.findChildren(QAbstractSpinBox) + window.findChildren(QComboBox):
                holder = field.parentWidget()
                if field.isVisible():
                    shown = holder if holder.objectName() == 'compact' else field
                    self.assertEqual(shown.height(), EDITOR_FIELD, field.objectName() or field)
            for button in window.findChildren(QPushButton):
                if button.isVisible():
                    self.assertGreaterEqual(button.height(), COMPACT, button.text() or button.toolTip())


if __name__ == '__main__':
    unittest.main()
