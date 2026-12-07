"""Barra, painel, zoom, menu do botão direito, ordem e alinhamento do editor."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / 'performance'))

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QFrame, QGraphicsItem, QLabel

import test_editor_performance_contracts as contracts
from features.editor.canvas_items import DesignerBox, _document_rect


class EditorLayoutToolsTest(unittest.TestCase):
    setUpClass = classmethod(contracts.PerformanceContractsTest.setUpClass.__func__)
    setUp = contracts.PerformanceContractsTest.setUp
    editor = contracts.PerformanceContractsTest.editor

    def boxes(self, w):
        """Caixas de texto desbloqueadas, de trás para a frente."""
        movable = QGraphicsItem.GraphicsItemFlag.ItemIsMovable
        return sorted((item for item in w.scene.items() if isinstance(item, DesignerBox)
                       and item.isVisible() and item.flags() & movable),
                      key=lambda item: item.zValue())

    def settle(self):
        for _ in range(5):
            self.app.processEvents()

    def select(self, w, *items):
        w.scene.clearSelection()
        for item in items:
            item.setSelected(True)
        self.settle()

    def test_toolbar_shows_model_name_and_footer_holds_selection_and_zoom(self):
        w = self.editor()
        self.assertIsNotNone(w.findChild(QLabel, 'modelTitle'))
        summary = w.findChild(QLabel, 'selectionSummary')
        self.assertEqual(summary.parentWidget().objectName(), 'footer')
        self.assertEqual(summary.text(), 'Nenhum objeto selecionado')
        self.assertIsNotNone(w.findChild(QFrame, 'zoomGroup'))
        box = self.boxes(w)[0]
        self.select(w, box)
        self.assertTrue(summary.text().startswith('Texto'))

    def test_zoom_percent_steps_and_label(self):
        w = self.editor()
        w.set_zoom_percent(100)
        self.assertAlmostEqual(w.zoom_percent(), 100, delta=0.5)
        self.assertEqual(w.zoom_value_button.text(), '100%')
        w.zoom_step(1)
        self.assertAlmostEqual(w.zoom_percent(), 125, delta=0.5)
        w.zoom_step(-1)
        w.zoom_step(-1)
        self.assertAlmostEqual(w.zoom_percent(), 75, delta=0.5)
        self.assertEqual(w.zoom_value_button.text(), '75%')

    def test_inspector_follows_the_selection(self):
        w = self.editor()
        sections = w._inspector_sections
        self.assertTrue(sections['document'].header.isChecked())
        self.select(w, self.boxes(w)[0])
        self.assertFalse(sections['document'].header.isChecked())
        self.assertTrue(sections['text'].header.isChecked())
        self.select(w)
        self.assertTrue(sections['document'].header.isChecked())

    def order(self, w):
        return [getattr(item, 'custom_name', '') for item in self.boxes(w)]

    def test_bring_to_front_and_send_to_back_are_one_undo_step(self):
        w = self.editor()
        original = self.order(w)
        first = self.boxes(w)[0]
        self.select(w, first)
        self.assertTrue(w.arrange_selected(True))
        self.assertEqual(self.order(w)[-1], original[0])
        w.undo()
        self.settle()
        self.assertEqual(self.order(w), original)
        last = self.boxes(w)[-1]
        self.select(w, last)
        self.assertTrue(w.arrange_selected(False))
        self.assertEqual(self.order(w)[0], original[-1])
        self.assertFalse(w.arrange_selected(False), 'Já está atrás de tudo')

    def test_align_single_object_to_the_page(self):
        w = self.editor()
        box = self.boxes(w)[0]
        page = _document_rect(w.scene)
        self.select(w, box)
        for edge, check in (
            ('left', lambda r: self.assertAlmostEqual(r.left(), page.left(), delta=0.01)),
            ('hcenter', lambda r: self.assertAlmostEqual(r.center().x(), page.center().x(), delta=0.01)),
            ('bottom', lambda r: self.assertAlmostEqual(r.bottom(), page.bottom(), delta=0.01)),
        ):
            w.align_selected(edge)
            check(w._item_scene_bounds(box))
        w.undo()
        self.settle()
        restored = next(item for item in self.boxes(w)
                        if getattr(item, 'custom_name', '') == getattr(box, 'custom_name', None))
        self.assertAlmostEqual(w._item_scene_bounds(restored).center().x(), page.center().x(), delta=0.01)

    def test_align_several_objects_to_each_other(self):
        w = self.editor()
        a, b = self.boxes(w)[:2]
        a.setPos(a.pos().x() + 40, a.pos().y())
        self.select(w, a, b)
        left = min(w._item_scene_bounds(a).left(), w._item_scene_bounds(b).left())
        w.align_selected('left')
        self.assertAlmostEqual(w._item_scene_bounds(a).left(), left, delta=0.01)
        self.assertAlmostEqual(w._item_scene_bounds(b).left(), left, delta=0.01)

    def test_floating_bar_offers_alignment_for_the_selection(self):
        w = self.editor()
        a, b = self.boxes(w)[:2]
        page = _document_rect(w.scene)
        self.select(w, a)
        bar = w.object_floating_bar
        key = bar.OBJECT_ALIGN_KEY
        self.assertIn(key, bar.tool_keys())
        self.assertEqual(bar.buttons[key].text(), '')
        self.assertEqual(bar.buttons[key].toolTip(), 'Alinhar na página')
        bar.popup(bar.buttons[key], bar.alignment_menus[key])
        self.settle()
        choices = bar.alignment_choices[key]
        self.assertEqual(list(choices), ['left', 'hcenter', 'right', 'top', 'vcenter', 'bottom', 'hdistribute', 'vdistribute'])
        self.assertTrue(all(choice.text() == '' and choice.toolTip() for choice in choices.values()))
        choices['hcenter'].click()
        self.settle()
        self.assertFalse(bar.alignment_menus[key].isVisible())
        self.assertFalse(choices['hcenter'].isChecked())
        self.assertAlmostEqual(w._item_scene_bounds(a).center().x(), page.center().x(), delta=0.01)
        self.select(w, a, b)
        self.assertEqual(bar.buttons[key].toolTip(), 'Alinhar entre os objetos selecionados')

    def test_table_bar_also_aligns_the_table(self):
        w = self.editor()
        self.assertTrue(w.table_controller.add_table(2, 2))
        self.settle()
        bar = w.table_controller.floating_bar
        self.assertIn(bar.OBJECT_ALIGN_KEY, bar.tool_keys())
        table = w.table_controller.selected()
        page = _document_rect(w.scene)
        bar.popup(bar.buttons[bar.OBJECT_ALIGN_KEY], bar.alignment_menus[bar.OBJECT_ALIGN_KEY])
        self.settle()
        bar.alignment_choices[bar.OBJECT_ALIGN_KEY]['right'].click()
        self.settle()
        self.assertAlmostEqual(w._item_scene_bounds(table).right(), page.right(), delta=0.01)

    def test_context_menu_selects_the_object_under_the_cursor(self):
        w = self.editor()
        box = self.boxes(w)[-1]
        w.scene.clearSelection()
        position = w.view.mapFromScene(w._item_scene_bounds(box).center())
        menu = w.build_canvas_context_menu(position)
        self.addCleanup(menu.deleteLater)
        self.assertTrue(box.isSelected() or any(i.isSelected() for i in w.scene.selectedItems()))
        labels = [action.text() for action in menu.actions() if action.text()]
        for expected in ('Duplicar', 'Excluir', 'Trazer para a frente', 'Enviar para trás', 'Alinhar'):
            self.assertIn(expected, labels)

    def test_context_menu_on_empty_area(self):
        w = self.editor()
        w.scene.clearSelection()
        menu = w.build_canvas_context_menu(QPoint(2, 2))
        self.addCleanup(menu.deleteLater)
        labels = [action.text() for action in menu.actions() if action.text()]
        self.assertIn('Selecionar tudo', labels)
        self.assertNotIn('Excluir', labels)

    def test_layer_rows_show_the_object_type(self):
        w = self.editor()
        w.refresh_layer_list()
        rows = [w.layer_list.itemWidget(w.layer_list.item(i)) for i in range(w.layer_list.count())]
        icons = [getattr(row, '_layer_type_icon', None) for row in rows if row is not None]
        icons = [icon for icon in icons if icon is not None]
        self.assertTrue(icons)
        self.assertIn('Texto', {icon.toolTip() for icon in icons})
        self.assertTrue(all(not icon.pixmap().isNull() for icon in icons))


if __name__ == '__main__':
    unittest.main()
