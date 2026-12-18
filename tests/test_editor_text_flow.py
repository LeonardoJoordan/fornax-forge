"""Editor: espaço entre parágrafos e caixa adaptativa (texto corrido)."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

from features.editor.canvas_items import DesignerBox
import test_editor_performance_contracts as contracts
from text_cases import text_document


class EditorTextFlowTest(unittest.TestCase):
    setUpClass = classmethod(contracts.PerformanceContractsTest.setUpClass.__func__)
    setUp = contracts.PerformanceContractsTest.setUp
    editor = contracts.PerformanceContractsTest.editor

    def window_with_boxes(self, count=2):
        w = self.editor('simple', 1)
        # A caixa adaptativa é dos modelos de textos longos.
        document = text_document(count=count)
        document['model_type'] = 'long_text'
        w.load_starter_document(document, lambda _: b'')
        w.show()
        self.app.processEvents()
        boxes = sorted((i for i in w.scene.items() if isinstance(i, DesignerBox)), key=lambda b: b.y())
        return w, boxes

    def select(self, w, box):
        w.scene.clearSelection()
        box.setSelected(True)
        self.app.processEvents()

    def saved_boxes(self, w):
        return {box['layer_id']: box for box in w.get_current_scene_state()['boxes']}

    def test_panel_marks_box_and_settings_survive_reload(self):
        w, (box, other) = self.window_with_boxes()
        panel = w.editor_texto_panel
        self.select(w, box)
        self.assertFalse(panel.spin_flow_top.isEnabled())
        panel.spin_ps.setValue(0.5)
        panel.chk_flow.setChecked(True)
        self.assertTrue(panel.spin_flow_top.isEnabled())
        panel.spin_flow_top.setValue(30)
        panel.spin_flow_bottom.setValue(18.5)
        self.assertEqual(box.state.paragraph_spacing, 0.5)
        self.assertTrue(box.state.flow)

        saved = self.saved_boxes(w)[box.layer_id]
        self.assertEqual(saved['paragraph_spacing'], 0.5)
        self.assertEqual((saved['flow'], saved['flow_margin_top_mm'], saved['flow_margin_bottom_mm']),
                         (True, 30, 18.5))
        self.assertNotIn('flow', self.saved_boxes(w)[other.layer_id])
        self.assertNotIn('paragraph_spacing', self.saved_boxes(w)[other.layer_id])

        state = w.get_current_scene_state()
        w.apply_scene_state(state)
        self.app.processEvents()
        reloaded = next(i for i in w.scene.items()
                        if isinstance(i, DesignerBox) and i.layer_id == box.layer_id)
        self.assertTrue(reloaded.state.flow)
        self.assertEqual(reloaded.state.flow_margin_top_mm, 30)
        self.assertEqual(reloaded.state.paragraph_spacing, 0.5)
        self.select(w, reloaded)
        self.assertTrue(panel.chk_flow.isChecked())
        self.assertEqual(panel.spin_flow_bottom.value(), 18.5)

    def test_only_one_adaptive_box(self):
        w, (first, second) = self.window_with_boxes()
        panel = w.editor_texto_panel
        self.select(w, first)
        panel.chk_flow.setChecked(True)
        self.select(w, second)
        self.assertFalse(panel.chk_flow.isChecked())
        panel.chk_flow.setChecked(True)
        self.assertFalse(first.state.flow)
        self.assertTrue(second.state.flow)

    def test_paragraph_spacing_changes_the_canvas_text(self):
        w, (box, _other) = self.window_with_boxes()
        self.select(w, box)
        box.state.html_content = '<p>um</p><p>dois</p>'
        box.apply_state()
        before = box.text_item.document().size().height()
        w.editor_texto_panel.spin_ps.setValue(1.0)
        self.assertGreater(box.text_item.document().size().height(), before)


    def test_indent_while_editing_keeps_fonts_and_selection(self):
        from PySide6.QtGui import QTextCursor
        w, (box, _other) = self.window_with_boxes()
        self.select(w, box)
        w.canvas_edit.begin(box)
        cursor = box.text_item.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        box.text_item.setTextCursor(cursor)
        w.canvas_edit.format('family', 'DejaVu Serif')
        w.canvas_edit.format('size', 30)
        panel = w.editor_texto_panel
        for spin in (panel.spin_indent, panel.spin_lh, panel.spin_ps):
            with self.subTest(control=spin):
                spin.setValue(spin.value() + 1)
                self.app.processEvents()
                probe = QTextCursor(box.text_item.document())
                probe.setPosition(1)
                fmt = probe.charFormat()
                self.assertEqual(fmt.fontFamilies(), ['DejaVu Serif'])
                self.assertEqual(fmt.fontPointSize(), 30)
                self.assertTrue(box.text_item.textCursor().hasSelection())
        w.canvas_edit.finish()


if __name__ == '__main__':
    unittest.main()
