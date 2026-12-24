"""Ctrl+1 e Ctrl+2 enquanto se escreve na folha e nas células; alças da foto recortada."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from core.starter_templates import TEMPLATES_DIR
from core.table_model import cell_at, plain_cell_text
from features.editor import properties
from features.editor.editor_window import EditorWindow


class WritingShortcutsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.editor = EditorWindow()
        self.addCleanup(self.close_editor)
        self.editor.show()
        self.app.processEvents()
        self.warnings = []
        self.enterContext(patch.object(properties.QMessageBox, "warning",
                                       lambda _parent, title, text: self.warnings.append(text)))

    def close_editor(self):
        self.editor.canvas_edit.finish()
        self.editor.table_edit.finish()
        self.editor._last_saved_state = self.editor.get_current_scene_state()
        self.editor._last_saved_document_state = self.editor._capture_document_history_state()
        self.editor.close()
        self.app.processEvents()

    def press(self, key):
        QTest.keyClick(self.editor.view.viewport(), key, Qt.KeyboardModifier.ControlModifier)
        self.app.processEvents()

    @staticmethod
    def select(item, text):
        cursor = item.textCursor()
        start = cursor.document().toPlainText().index(text)
        cursor.setPosition(start)
        cursor.setPosition(start + len(text), QTextCursor.MoveMode.KeepAnchor)
        item.setTextCursor(cursor)

    def write_on_the_page(self, text):
        self.editor.btn_add.click()
        self.app.processEvents()
        box = self.editor.scene.selectedItems()[0]
        self.editor.canvas_edit.begin(box)
        cursor = box.text_item.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(text)
        box.text_item.setTextCursor(cursor)
        self.app.processEvents()
        return box.text_item

    def test_word_and_excerpt_on_the_page(self):
        item = self.write_on_the_page("Certificamos que nome, com nota {nota}, concluiu.")
        self.select(item, "nome")
        self.press(Qt.Key.Key_1)
        self.assertIn("que {nome}, com", item.toPlainText())
        self.select(item, ", com nota {nota}")
        self.press(Qt.Key.Key_2)
        self.assertEqual(item.toPlainText(), "Certificamos que {nome}|, com nota {nota}|, concluiu.")
        self.assertEqual(self.warnings, [])

    def test_formatting_inside_the_excerpt_is_kept(self):
        item = self.write_on_the_page("Olá, {nome} querido")
        self.select(item, "{nome}")
        cursor = item.textCursor()
        look = cursor.charFormat()
        look.setFontWeight(700)
        cursor.mergeCharFormat(look)
        self.select(item, ", {nome}")
        self.press(Qt.Key.Key_2)
        self.select(item, "{nome}")
        self.assertEqual(item.textCursor().charFormat().fontWeight(), 700)

    def test_wrong_selection_is_explained_and_changes_nothing(self):
        item = self.write_on_the_page("sem campo nenhum")
        self.press(Qt.Key.Key_1)
        self.select(item, "sem campo")
        self.press(Qt.Key.Key_1)
        self.press(Qt.Key.Key_2)
        self.assertEqual(len(self.warnings), 3)
        self.assertEqual(item.toPlainText(), "sem campo nenhum")

    def test_inside_a_table_cell(self):
        controller = self.editor.table_controller
        controller.add_table(2, 2)
        self.app.processEvents()
        item = self.editor.scene.selectedItems()[0]
        self.editor.table_edit.begin(item, (0, 0))
        text = self.editor.table_edit.text
        text.textCursor().insertText("Aluno nome, nota {nota}")
        self.select(text, "nome")
        self.press(Qt.Key.Key_1)
        self.select(text, ", nota {nota}")
        self.press(Qt.Key.Key_2)
        self.editor.table_edit.finish()
        written = plain_cell_text(cell_at(item.to_data(), 0, 0)["html"])
        self.assertEqual(written.strip(), "Aluno {nome}|, nota {nota}|")

    def test_cropped_photo_leaves_no_handles_behind(self):
        photo = self.editor.add_image_file(str(TEMPLATES_DIR / "tutorial" / "digital" / "foto-formandos.jpg"))
        circle = self.editor.shape_drawing.add_shape("ellipse", QPointF(100, 100), QPointF(700, 700))
        self.editor.create_mask(photo, circle)
        self.editor.finish_mask_edit(True)
        self.app.processEvents()
        self.editor.scene.clearSelection()
        photo.setSelected(True)
        self.assertTrue(any(handle.isVisible() for handle in circle.resize_handles.values()))
        self.editor.scene.clearSelection()
        self.app.processEvents()
        self.assertFalse(any(handle.isVisible() for handle in circle.resize_handles.values()))


if __name__ == "__main__":
    unittest.main()
