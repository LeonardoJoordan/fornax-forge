"""Espaçamento entre letras, distribuir, guias inteligentes, cores recentes,
textos que não cabem no modelo e campos numéricos limpos (em mm)."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSettings, Qt
from PySide6.QtGui import QColor, QFont, QMouseEvent, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractSpinBox, QApplication, QColorDialog, QFrame, QLabel, QTableWidgetItem

import test_editor_layout_tools as layout
import test_signature_preview as workspace
from core.model_document import normalize_model_document
from core.text_layout import build_document
from core.text_overflow import TextOverflowChecker
from features.editor import smart_guides
from features.editor.canvas_items import DesignerBox, mm_to_px


def find_dicts(value, key):
    if isinstance(value, dict):
        if key in value:
            yield value
        for child in value.values():
            yield from find_dicts(child, key)
    elif isinstance(value, list):
        for child in value:
            yield from find_dicts(child, key)


class LetterSpacingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        layout.EditorLayoutToolsTest.setUpClass()
        cls.app = layout.EditorLayoutToolsTest.app

    def spacing(self, box):
        document = build_document(box, box.get('html', ''))
        cursor = QTextCursor(document)
        cursor.setPosition(1)
        fmt = cursor.charFormat()
        return fmt.fontLetterSpacingType(), fmt.fontLetterSpacing()

    def test_box_property_drives_editor_preview_and_generation(self):
        base = {'html': '<p>Nome</p>', 'w': 300, 'h': 80, 'rich_text_version': 1}
        kind, value = self.spacing({**base, 'letter_spacing': 20})
        self.assertEqual(kind, QFont.SpacingType.PercentageSpacing)
        self.assertAlmostEqual(value, 120)
        # Valores fora do limite são contidos; HTML antigo não decide o espaçamento.
        self.assertAlmostEqual(self.spacing({**base, 'letter_spacing': 900})[1], 300)
        html = '<p><span style="letter-spacing: 40px;">Nome</span></p>'
        self.assertNotEqual(self.spacing({**base, 'html': html})[0], QFont.SpacingType.AbsoluteSpacing)
        wide = build_document({**base, 'letter_spacing': 50}, '<p>Nome completo</p>').idealWidth()
        normal = build_document(base, '<p>Nome completo</p>').idealWidth()
        self.assertGreater(wide, normal)


class ProEditorToolsTest(unittest.TestCase):
    # Reaproveita a montagem do editor sem herdar (e repetir) os testes de layout.
    setUpClass = classmethod(layout.EditorLayoutToolsTest.setUpClass.__func__)
    editor = layout.EditorLayoutToolsTest.editor
    boxes = layout.EditorLayoutToolsTest.boxes
    settle = layout.EditorLayoutToolsTest.settle
    select = layout.EditorLayoutToolsTest.select

    def setUp(self):
        layout.EditorLayoutToolsTest.setUp(self)
        self._snap = copy.deepcopy(smart_guides.CURRENT)
        self.addCleanup(self.restore_snap)

    def restore_snap(self):
        smart_guides.CURRENT.enabled = self._snap.enabled
        smart_guides.CURRENT.kinds = set(self._snap.kinds)
        smart_guides.CURRENT.modes = set(self._snap.modes)

    def test_letter_spacing_control_saves_and_undoes(self):
        w = self.editor()
        box = self.boxes(w)[0]
        self.select(w, box)
        w.editor_texto_panel.spin_ls.setValue(15)
        w.editor_texto_panel.spin_ls.editingFinished.emit()
        self.settle()
        self.assertEqual(box.state.letter_spacing, 15)
        saved = list(find_dicts(w._document_with_active_page(), 'letter_spacing'))
        self.assertEqual([entry['letter_spacing'] for entry in saved], [15])
        w.undo()
        self.settle()
        self.assertFalse(list(find_dicts(w._document_with_active_page(), 'letter_spacing')))

    def test_distribute_makes_equal_gaps_and_keeps_the_ends(self):
        w = self.editor()
        a, b, c = self.boxes(w)[:3]
        for item, x in ((a, 100), (b, 260), (c, 900)):
            item.setPos(x, 300)
        self.select(w, a, b)
        self.assertFalse(w.align_selected('hdistribute'))
        self.select(w, a, b, c)
        ends = (w._item_scene_bounds(a).left(), w._item_scene_bounds(c).right())
        self.assertTrue(w.align_selected('hdistribute'))
        ra, rb, rc = (w._item_scene_bounds(item) for item in (a, b, c))
        self.assertAlmostEqual(rb.left() - ra.right(), rc.left() - rb.right(), delta=0.01)
        self.assertEqual((ra.left(), rc.right()), ends)

    def isolate(self, w, *keep):
        for item in w.scene.items():
            if isinstance(item, DesignerBox) and item not in keep and item.parentItem() is None:
                item.setVisible(False)
        smart_guides.CURRENT.kinds = {'text'}
        smart_guides.CURRENT.enabled = True
        smart_guides.reset(w.scene)

    def test_smart_guides_snap_to_edges_centers_and_equal_spacing(self):
        w = self.editor()
        a, b, moving = self.boxes(w)[:3]
        self.isolate(w, a, b, moving)
        a.setPos(100, 100)
        b.setPos(100 + a.rect().width() + 50, 100)
        self.select(w, moving)
        rect = QRectF(103, 400, moving.rect().width(), moving.rect().height())
        smart_guides.CURRENT.modes = {'edges'}
        smart_guides.reset(w.scene)
        dx, dy = smart_guides.snap(w.scene, [rect], 10)
        self.assertAlmostEqual(dx, -3, delta=0.01)
        self.assertTrue(w.scene._snap_indicators)
        smart_guides.CURRENT.kinds = {'image'}
        smart_guides.reset(w.scene)
        self.assertEqual(smart_guides.snap(w.scene, [rect], 10), (0, 0))
        smart_guides.CURRENT.kinds = {'text'}
        smart_guides.CURRENT.modes = {'spacing'}
        smart_guides.reset(w.scene)
        right = w._item_scene_bounds(b).right()
        row = QRectF(right + 53, 100, moving.rect().width(), 20)
        dx, _dy = smart_guides.snap(w.scene, [row], 10)
        self.assertAlmostEqual(row.left() + dx - right, 50, delta=0.01)
        smart_guides.CURRENT.enabled = False
        smart_guides.reset(w.scene)
        self.assertEqual(smart_guides.snap(w.scene, [row], 10), (0, 0))
        self.assertFalse(w.scene._snap_indicators)

    def test_magnet_button_changes_and_persists_preferences(self):
        w = self.editor()
        self.assertTrue(w.btn_snap.toolTip())
        # O ímã liga/desliga com um clique; a seta abre as opções.
        w.btn_snap.click()
        self.assertFalse(smart_guides.CURRENT.enabled)
        self.assertIn('desativado', w.btn_snap.toolTip())
        w.btn_snap.click()
        self.assertTrue(smart_guides.CURRENT.enabled)
        self.assertIsNotNone(w.btn_snap_options.menu())
        self.assertFalse(w.btn_snap.menu())
        w.snap_controls['spacing'].setChecked(False)
        self.assertNotIn('spacing', smart_guides.CURRENT.modes)
        path = Path(tempfile.mkdtemp()) / 'snap.ini'
        settings = QSettings(str(path), QSettings.Format.IniFormat)
        smart_guides.save_settings(settings)
        smart_guides.CURRENT.modes = set(smart_guides.SNAP_MODES)
        smart_guides.load_settings(QSettings(str(path), QSettings.Format.IniFormat))
        self.assertNotIn('spacing', smart_guides.CURRENT.modes)
        w.snap_controls['spacing'].setChecked(True)

    def test_numeric_fields_are_clean_and_never_in_px(self):
        w = self.editor()
        spins = w.findChildren(QAbstractSpinBox)
        self.assertTrue(spins)
        for spin in spins:
            with self.subTest(spin=spin.objectName() or spin.toolTip()):
                self.assertTrue(spin.property('hiddenSpinButtons'))
                if hasattr(spin, 'suffix'):
                    self.assertNotIn('px', spin.suffix())
        units = {label.text() for frame in w.findChildren(QFrame, 'compact')
                 for label in frame.findChildren(QLabel, 'compactUnit')}
        self.assertNotIn('px', units)
        self.assertTrue({'mm', '%', 'pt'} <= units)

    @staticmethod
    def drag(strip, offsets, modifiers=Qt.KeyboardModifier.NoModifier):
        def send(kind, x, buttons):
            local = QPointF(20, 4)
            glob = QPointF(strip.mapToGlobal(QPoint(20, 4))) + QPointF(x, 0)
            event = QMouseEvent(kind, local, glob, Qt.MouseButton.LeftButton, buttons, modifiers)
            QApplication.sendEvent(strip, event)
        send(QEvent.Type.MouseButtonPress, 0, Qt.MouseButton.LeftButton)
        for x in offsets:
            send(QEvent.Type.MouseMove, x, Qt.MouseButton.LeftButton)
        send(QEvent.Type.MouseButtonRelease, offsets[-1] if offsets else 0, Qt.MouseButton.NoButton)

    def test_dragging_the_strip_scrubs_and_records_one_step(self):
        w = self.editor()
        box = self.boxes(w)[0]
        self.select(w, box)
        spin = w.editor_texto_panel.spin_ls
        strip = spin.value_frame.value_strip
        self.assertEqual(strip.toolTip(), 'Arraste para ajustar')
        # O ícone só identifica o campo; arrastar é na faixa.
        self.assertEqual(spin.value_frame.value_lead.toolTip(), 'Espaçamento entre letras')
        finished = []
        spin.editingFinished.connect(lambda: finished.append(spin.value()))
        start = spin.value()
        self.drag(strip, [4, 8, 12, 16, 20])
        self.settle()
        self.assertEqual(spin.value(), start + 5)
        self.assertEqual(finished, [spin.value()])
        self.assertEqual(box.state.letter_spacing, spin.value())
        # Shift no arraste: 10x mais lento (40 px por passo).
        value = spin.value()
        self.drag(strip, list(range(4, 84, 4)), Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(spin.value(), value + 2)
        # Shift nas setas do teclado multiplica o passo por 10.
        value = spin.value()
        spin.setFocus()
        QTest.keyClick(spin, Qt.Key.Key_Up, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(spin.value(), value + 10)
        QTest.keyClick(spin, Qt.Key.Key_Down)
        self.assertEqual(spin.value(), value + 9)

    def test_rotation_scrubs_half_degree_and_shift_twentieth_with_wrapping(self):
        w = self.editor()
        box = self.boxes(w)[0]
        self.select(w, box)
        spin = w.caixa_texto_panel.spin_rot
        strip = spin.value_frame.value_strip
        spin.setValue(10)
        # Arraste: 0,5° a cada 4 px, em vez de 1° (passo do teclado).
        self.drag(strip, [4, 8, 12, 16, 20])
        self.settle()
        self.assertAlmostEqual(spin.value(), 12.5)
        self.assertAlmostEqual(box.rotation() % 360, 12.5)
        # Shift: passos 10x menores (0,05°), na mesma distância.
        self.drag(strip, [4, 8, 12], Qt.KeyboardModifier.ShiftModifier)
        self.assertAlmostEqual(spin.value(), 12.65)
        # A volta completa não para em 359,99.
        spin.setValue(359.95)
        self.drag(strip, [4], Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(spin.value(), 0.0)
        self.drag(strip, [-4])
        self.assertAlmostEqual(spin.value(), 359.5)
        # O teclado continua de 1° (10° com Shift).
        spin.setValue(20)
        spin.setFocus()
        QTest.keyClick(spin, Qt.Key.Key_Up)
        self.assertAlmostEqual(spin.value(), 21)
        # Rotação e opacidade com a largura dos campos X, Y, L e A.
        widths = {control.value_field.width() for control in
                  (w.spin_pos_x, w.spin_pos_y, w.caixa_texto_panel.spin_w, w.caixa_texto_panel.spin_h,
                   spin, w.caixa_texto_panel.spin_opacity)}
        self.assertEqual(widths, {100})

    def test_strip_dims_the_side_that_reached_the_limit(self):
        w = self.editor()
        spin = w.editor_texto_panel.spin_ls
        strip = spin.value_frame.value_strip
        spin.setValue(spin.maximum())
        self.assertEqual(strip.at_limit(), (False, True))
        spin.setValue(spin.minimum())
        self.assertEqual(strip.at_limit(), (True, False))
        spin.setValue(0)
        self.assertEqual(strip.at_limit(), (False, False))

    def test_text_panel_layout_aligns_value_columns(self):
        w = self.editor()
        self.select(w, self.boxes(w)[0])
        self.settle()
        t = w.editor_texto_panel
        size, alpha = t.spin_size.value_field, t.text_alpha.value_field
        # Tamanho e opacidade formam a mesma coluna, com a mesma largura.
        self.assertEqual(t.font_size_field.maximumWidth(), alpha.maximumWidth())
        self.assertTrue(size.isVisibleTo(t.font_size_field))
        self.assertFalse(t.spin_size.value_frame.value_lead.pixmap().isNull())
        holders = [[line.itemAt(i).widget() for i in range(line.count())] for line in t.text_spacing_rows]
        self.assertEqual(holders, [[t.spin_lh.value_field, t.spin_ps.value_field],
                                   [t.spin_indent.value_field, t.spin_ls.value_field]])
        self.assertEqual(t.spin_indent.decimals(), 1)
        # O divisor da sombra sobe para perto da faixa de arraste da linha acima.
        from features.editor.frontend import SEPARATOR_PULL, PanelColumnLayout
        column = t.text_spacing_row.parent()
        self.assertIsInstance(column, PanelColumnLayout)
        pulls, total = column._pulls()
        self.assertGreaterEqual(total, SEPARATOR_PULL)

    def test_save_shield_uses_text_on_accent_color_in_every_theme(self):
        from core.themes import theme_color, theme_manager
        w = self.editor()
        button = w.btn_save_security
        previous = theme_manager().theme_id
        self.addCleanup(theme_manager().select, previous)
        for theme in ('graphite', 'carbon', 'carbon', 'light', 'rose'):
            with self.subTest(theme=theme):
                theme_manager().select(theme)
                w.refresh_protection_control()
                image = button.icon().pixmap(32, 32).toImage()
                colors = {image.pixelColor(x, y).name() for x in range(image.width())
                          for y in range(image.height()) if image.pixelColor(x, y).alpha() == 255}
                self.assertEqual(colors, {QColor(theme_color('on_accent')).name()})

    def test_paragraph_indent_is_shown_in_mm(self):
        w = self.editor()
        box = self.boxes(w)[0]
        self.select(w, box)
        panel = w.editor_texto_panel
        self.assertEqual(panel.spin_indent.value_frame.value_unit.text(), 'mm')
        panel.spin_indent.setValue(5)
        panel.spin_indent.editingFinished.emit()
        self.settle()
        self.assertAlmostEqual(box.state.indent_px, mm_to_px(5), places=3)
        self.select(w, self.boxes(w)[1])
        self.select(w, box)
        self.assertAlmostEqual(panel.spin_indent.value(), 5, places=2)


class RecentColorsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        layout.EditorLayoutToolsTest.setUpClass()

    def test_recent_colors_are_kept_in_order_without_repeats(self):
        from core import color_dialog
        from core.settings import get_app_settings
        get_app_settings().remove(color_dialog.RECENT_COLORS_KEY)
        self.addCleanup(lambda: get_app_settings().remove(color_dialog.RECENT_COLORS_KEY))
        for name in ('#112233', '#445566', '#112233'):
            color_dialog.remember_color(QColor(name))
        self.assertEqual(color_dialog.recent_colors(), ['#ff112233', '#ff445566'])
        for index in range(30):
            color_dialog.remember_color(QColor(index, 0, 0))
        self.assertEqual(len(color_dialog.recent_colors()), color_dialog.RECENT_COLORS_LIMIT)
        color_dialog._show_recent_colors()
        self.assertEqual(QColorDialog.customColor(0), QColor(29, 0, 0))


class TextOverflowTest(unittest.TestCase):
    setUpClass = classmethod(workspace.SignaturePreviewTest.setUpClass.__func__)
    setUp = workspace.SignaturePreviewTest.setUp
    make_workspace = workspace.SignaturePreviewTest.make_workspace
    dispose_workspace = workspace.SignaturePreviewTest.dispose_workspace

    def document(self):
        return normalize_model_document({
            'name': 'Aviso', 'canvas_size': {'w': 200, 'h': 150}, 'placeholders': ['Nome'],
            'boxes': [{'html': '{Nome}', 'x': 10, 'y': 10, 'w': 150, 'h': 30}],
        })

    def test_checker_flags_only_fields_that_do_not_fit(self):
        checker = TextOverflowChecker(self.document())
        self.assertEqual(checker.overflowing_fields({'Nome': 'Ana'}), set())
        self.assertEqual(checker.overflowing_fields({'Nome': 'Maria ' * 40}), {'Nome'})
        self.assertEqual(checker.overflowing_fields({'Nome': 'X' * 200}), {'Nome'})
        self.assertEqual(checker.overflowing_fields({'Nome': ''}), set())

    def test_data_table_highlights_rows_and_cells(self):
        from features.spreadsheet.table_panel import TablePanel
        panel = TablePanel()
        self.addCleanup(panel.deleteLater)
        panel.table.set_text_overflow({2: {1}})
        self.assertEqual(panel.table.text_overflow, {2: frozenset({1})})
        panel.show()
        panel.show_text_overflow(1)
        self.assertTrue(panel.lbl_text_overflow.isVisible())
        self.assertIn('1', panel.lbl_text_overflow.text())
        panel.show_text_overflow(0)
        self.assertFalse(panel.lbl_text_overflow.isVisible())

    def test_workspace_scans_rows_after_data_changes(self):
        window = self.make_workspace(workspace.PUBLIC_MODE)
        table = window.table_panel.table
        column = next(c for c in range(table.columnCount())
                      if table.horizontalHeaderItem(c).text() == 'Nome')
        table.setItem(0, column, QTableWidgetItem('Maria ' * 40))
        window._schedule_text_overflow()
        QTest.qWait(window.OVERFLOW_SCAN_DELAY_MS + 250)
        self.assertEqual(table.text_overflow, {0: frozenset({column})})
        table.item(0, column).setText('Ana')
        window._schedule_text_overflow()
        QTest.qWait(window.OVERFLOW_SCAN_DELAY_MS + 250)
        self.assertEqual(table.text_overflow, {})


if __name__ == '__main__':
    unittest.main()
