"""Diálogos do Grafite mantêm os campos, as ações e os detalhes do Qt."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QDialogButtonBox, QInputDialog, QLabel, QLineEdit, QMessageBox,
    QTabWidget, QTreeWidget,
)

from core.dialog_buttons import get_text, install_dialog_button_style
from core.themes import theme_manager
from features.workspace.model_info_dialog import ModelInfoDialog


class DialogAppearanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        install_dialog_button_style(cls.app)

    def setUp(self):
        self.addCleanup(theme_manager().select, theme_manager().theme_id)
        theme_manager().select('graphite')

    def test_password_stays_masked_and_enter_confirms(self):
        seen = []

        def type_password():
            dialog = self.app.activeModalWidget()
            if not isinstance(dialog, QInputDialog):
                return
            field = dialog.findChild(QLineEdit)
            seen.append((field.echoMode(), dialog.findChild(QLabel, 'dialogTitle').text()))
            QTest.keyClicks(field, 'Exemplo123')
            QTest.keyClick(field, Qt.Key.Key_Return)

        QTimer.singleShot(0, type_password)
        result = get_text(None, 'Proteção', 'Senha', QLineEdit.EchoMode.Password)
        self.assertEqual(seen, [(QLineEdit.EchoMode.Password, 'Proteção')])
        self.assertEqual(result, ('Exemplo123', True))

    def test_confirmation_respects_default_button(self):
        standard = QMessageBox.StandardButton
        box = QMessageBox(QMessageBox.Icon.Question, 'Confirmar', 'Continuar?', standard.Yes | standard.No)
        box.setDefaultButton(standard.No)
        box.show()
        self.app.processEvents()
        self.assertEqual(box.button(standard.Yes).size(), box.button(standard.No).size())
        self.assertEqual(box.findChild(QLabel, 'fornaxMessageTitle').text(), 'Confirmar')
        QTest.keyClick(box, Qt.Key.Key_Return)
        self.assertEqual(box.clickedButton(), box.button(standard.No))

    def test_long_error_keeps_details(self):
        text = 'Falha ao abrir\n' + 'Exemplo ' * 150
        box = QMessageBox(QMessageBox.Icon.Critical, 'Erro', text)
        self.addCleanup(box.close)
        box.show()
        self.app.processEvents()
        self.assertEqual(box.text(), 'Falha ao abrir')
        self.assertEqual(box.detailedText(), text)
        details = next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.ButtonRole.ActionRole)
        details.click()
        self.assertTrue(box.isVisible())

    def test_model_info_tabs_keep_contents_across_theme_changes(self):
        dialog = ModelInfoDialog({'name': 'Original'}, {'name': 'Atualizado'})
        self.addCleanup(dialog.close)
        dialog.show()
        tabs = dialog.findChild(QTabWidget)
        tabs.setCurrentIndex(1)
        for theme in ('light', 'graphite'):
            theme_manager().select(theme)
            self.app.processEvents()
            self.assertEqual(tabs.currentIndex(), 1)
            self.assertIn('Atualizado', [label.text() for label in tabs.currentWidget().findChildren(QLabel)])
            self.assertEqual(len(tabs.currentWidget().findChildren(QTreeWidget)), 2)
            self.assertTrue(dialog.findChild(QDialogButtonBox).isVisible())
