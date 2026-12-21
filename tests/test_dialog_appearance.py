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
from core.template_manager import slugify_model_name
from core.themes import theme_manager
from features.workspace.export_models_dialog import ExportModelsDialog
from features.workspace.import_models_dialog import ImportModelsDialog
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
        box = QMessageBox(QMessageBox.Icon.Question, '', 'Continuar?', standard.Yes | standard.No)
        box.setWindowTitle('Confirmar')
        box.setDefaultButton(standard.No)
        box.show()
        self.app.processEvents()
        self.assertEqual(box.button(standard.Yes).size(), box.button(standard.No).size())
        self.assertEqual(box.findChild(QLabel, 'fornaxMessageTitle').text(), 'Confirmar')
        QTest.keyClick(box, Qt.Key.Key_Return)
        self.assertEqual(box.clickedButton(), box.button(standard.No))

    def test_quick_messages_show_their_own_titles(self):
        # No macOS, o Qt descarta o título; o cabeçalho precisa mostrá-lo mesmo assim.
        seen = []

        def title():
            return self.app.activeModalWidget().findChild(QLabel, 'fornaxMessageTitle').text()

        def inner():
            seen.append(title())
            self.app.activeModalWidget().reject()

        def outer():
            seen.append(title())
            QTimer.singleShot(0, inner)
            QMessageBox.warning(None, 'Aviso', 'Segunda janela')
            seen.append(title())
            box = self.app.activeModalWidget()
            box.button(QMessageBox.StandardButton.No).click()

        QTimer.singleShot(0, outer)
        answer = QMessageBox.question(None, 'Excluir modelo', 'Continuar?')
        self.assertEqual(seen, ['Excluir modelo', 'Aviso', 'Excluir modelo'])
        self.assertEqual(answer, QMessageBox.StandardButton.No)

        for show, name in ((QMessageBox.information, 'Pronto'), (QMessageBox.critical, 'Erro')):
            seen.clear()
            QTimer.singleShot(0, inner)
            show(None, name, 'Mensagem')
            self.assertEqual(seen, [name])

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

    def test_import_compact_layout_preserves_conflict_choices(self):
        models = [('a', 'Certificado', 'Modelo integralmente protegido'),
                  ('b', 'Convite', 'Sem proteção')]
        dialog = ImportModelsDialog(None, models, {slugify_model_name('Certificado')})
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        self.assertFalse(dialog.get_decisions()['a']['import'])
        self.assertTrue(dialog.get_decisions()['b']['import'])
        dialog.resize(600, 420)
        self.app.processEvents()
        self.assertTrue(dialog.table.isColumnHidden(1))
        self.assertEqual(dialog.table.horizontalScrollBar().maximum(), 0)
        dialog.select_all.click()
        dialog.replace_all.click()
        expected = dialog.get_decisions()
        self.assertEqual(expected['a'], {'import': True, 'action': 'replace'})
        self.assertTrue(dialog.summary.property('replacing'))
        dialog.resize(940, 600)
        self.app.processEvents()
        self.assertFalse(dialog.table.isColumnHidden(1))
        self.assertEqual(dialog.get_decisions(), expected)
        dialog.copy_all.click()
        self.assertFalse(dialog.summary.property('replacing'))
        self.assertEqual(dialog.get_decisions()['a']['action'], 'rename')

    def test_export_search_keeps_selections_and_original_keys(self):
        dialog = ExportModelsDialog(models=[('a', 'Certificado'), ('b', 'Convite')])
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        self.assertFalse(dialog.primary.isEnabled())
        dialog.list_widget.setCurrentRow(0)
        QTest.keyClick(dialog.list_widget, Qt.Key.Key_Space)
        self.assertEqual(dialog.get_selected_models(), ['a'])
        dialog.search.setText('conv')
        self.assertTrue(dialog.list_widget.item(0).isHidden())
        self.assertTrue(dialog.primary.isEnabled())
        dialog.list_widget.item(1).setCheckState(Qt.CheckState.Checked)
        self.assertEqual(dialog.get_selected_models(), ['a', 'b'])
        self.assertIn('ZIP', dialog.summary.text())
        dialog.clear_selection.click()
        self.assertFalse(dialog.primary.isEnabled())
