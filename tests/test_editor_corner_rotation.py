"""Girar pelo canto: área fora dos cantos, Shift de 15° em 15°, Magnetismo,
Esc, desfazer, seleção múltipla e campo de rotação girando o conjunto."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import copy
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication

import test_editor_layout_tools as layout
from features.editor import smart_guides
from features.editor.canvas_items import RectangleItem
from features.editor.rotation_drag import (
    ZONE_ALONG_PX, ZONE_OUTSIDE_PX, format_angle, resolve_angle, scene_center,
)
from features.editor.canvas_items import _get_dynamic_snap_distance


class AngleRulesTest(unittest.TestCase):
    def test_free_shift_and_magnet(self):
        self.assertAlmostEqual(resolve_angle(37.237), 37.24)
        self.assertAlmostEqual(resolve_angle(-10), 350)
        self.assertEqual(resolve_angle(37, shift=True), 30)
        self.assertEqual(resolve_angle(38, shift=True), 45)
        self.assertEqual(resolve_angle(-10, shift=True), 345)
        # Magnetismo: gruda perto dos ângulos retos; longe deles, giro livre.
        self.assertEqual(resolve_angle(91.5, magnet=True), 90)
        self.assertEqual(resolve_angle(358.5, magnet=True), 0)
        self.assertAlmostEqual(resolve_angle(93, magnet=True), 93)
        self.assertAlmostEqual(resolve_angle(91.5), 91.5)

    def test_label_text_is_short(self):
        for value, decimals in ((45, None), (37.5, '5'), (12.25, '25')):
            text = format_angle(value)
            self.assertTrue(text.endswith('°'))
            if decimals is None:
                self.assertEqual(text, '45°')
            else:
                self.assertTrue(text[:-1].endswith(decimals), text)


class CornerRotationTest(unittest.TestCase):
    setUpClass = classmethod(layout.EditorLayoutToolsTest.setUpClass.__func__)
    editor = layout.EditorLayoutToolsTest.editor
    boxes = layout.EditorLayoutToolsTest.boxes
    settle = layout.EditorLayoutToolsTest.settle
    select = layout.EditorLayoutToolsTest.select

    def setUp(self):
        layout.EditorLayoutToolsTest.setUp(self)
        snap = copy.deepcopy(smart_guides.CURRENT)
        self.addCleanup(lambda: setattr(smart_guides.CURRENT, 'enabled', snap.enabled))
        smart_guides.CURRENT.enabled = False

    def window(self):
        w = self.editor()
        w.resize(1400, 900)
        w.show()
        self.settle()
        return w

    def focus(self, w, item, zoom=1.5):
        """Aproxima o objeto: num raio maior, um pixel muda pouco o ângulo."""
        w.view.resetTransform()
        w.view.scale(zoom, zoom)
        w.view.centerOn(scene_center(item))
        w._refresh_rotation_zones()
        self.settle()

    # --- Mouse no viewport, como numa pessoa usando o programa ---

    def send(self, w, kind, scene_point, *, buttons=Qt.MouseButton.NoButton,
             button=Qt.MouseButton.NoButton, modifiers=Qt.KeyboardModifier.NoModifier):
        viewport = w.view.viewport()
        position = QPointF(w.view.mapFromScene(scene_point))
        QApplication.sendEvent(viewport, QMouseEvent(
            kind, position, QPointF(viewport.mapToGlobal(position.toPoint())),
            button, buttons, modifiers))
        self.app.processEvents()

    def drag(self, w, start, points, modifiers=Qt.KeyboardModifier.NoModifier, release=True):
        left = Qt.MouseButton.LeftButton
        self.send(w, QEvent.Type.MouseMove, start)
        self.send(w, QEvent.Type.MouseButtonPress, start, buttons=left, button=left, modifiers=modifiers)
        for point in points:
            self.send(w, QEvent.Type.MouseMove, point, buttons=left, modifiers=modifiers)
        if release:
            self.send(w, QEvent.Type.MouseButtonRelease, points[-1] if points else start,
                      button=left, modifiers=modifiers)

    def outside_corner(self, w, item, corner=(1, 1), pixels=None):
        """Ponto fora do canto, na diagonal do objeto.

        Canto de baixo: a barra flutuante fica acima do objeto e pode cobrir
        os cantos de cima, conforme o tamanho da janela.
        """
        rect = item.rect()
        local = QPointF(rect.right() if corner[0] > 0 else rect.left(),
                        rect.bottom() if corner[1] > 0 else rect.top())
        point = item.mapToScene(local)
        center = scene_center(item)
        vector = point - center
        length = math.hypot(vector.x(), vector.y())
        zoom = w.view.transform().m11()
        if pixels is None:
            # Logo depois da alça verde, que tem tamanho fixo no documento.
            handle = max(8.0, min(25.0, _get_dynamic_snap_distance(w.scene))) / 2 * zoom
            pixels = (handle + 8) * math.sqrt(2)
        step = pixels / zoom
        return point + vector * (step / length)

    def arc(self, pivot, start, degrees, steps=6):
        vector = start - pivot
        # Depois do clique, o mouse pode se afastar: o giro segue o ângulo.
        vector *= 4
        points = []
        for index in range(1, steps + 1):
            a = math.radians(degrees * index / steps)
            points.append(pivot + QPointF(vector.x() * math.cos(a) - vector.y() * math.sin(a),
                                          vector.x() * math.sin(a) + vector.y() * math.cos(a)))
        return points

    def test_dragging_outside_a_corner_rotates_around_the_center(self):
        w = self.window()
        box = self.boxes(w)[0]
        self.select(w, box)
        self.focus(w, box)
        self.assertTrue(all(zone.isVisible() for zone in box.rotation_zones))
        center = scene_center(box)
        start = self.outside_corner(w, box)
        # Passar o mouse ali mostra a seta curva.
        self.send(w, QEvent.Type.MouseMove, start)
        self.assertEqual(QApplication.overrideCursor().shape(), Qt.CursorShape.BitmapCursor)
        # Fora da área, o cursor volta ao normal.
        self.send(w, QEvent.Type.MouseMove, center)
        self.assertIsNone(QApplication.overrideCursor())
        before = len(w.history._undo_stack), w.history._current_index
        self.drag(w, start, self.arc(center, start, 30), release=False)
        # Durante o giro, o campo e a etiqueta ao lado do cursor acompanham.
        self.assertAlmostEqual(box.rotation(), 30, delta=0.5)
        self.assertAlmostEqual(w.caixa_texto_panel.spin_rot.value(), round(box.rotation(), 2))
        self.assertTrue(w._rotation_label.isVisible())
        self.assertIn('°', w._rotation_label.text())
        self.assertEqual(QApplication.overrideCursor().shape(), Qt.CursorShape.BitmapCursor)
        left = Qt.MouseButton.LeftButton
        self.send(w, QEvent.Type.MouseButtonRelease, self.arc(center, start, 30)[-1], button=left)
        self.assertIsNone(QApplication.overrideCursor())
        self.assertFalse(w._rotation_label.isVisible())
        # Giro livre: duas casas, como o campo; o centro não sai do lugar.
        self.assertEqual(round(box.rotation(), 2), box.rotation())
        moved = scene_center(box) - center
        self.assertLess(math.hypot(moved.x(), moved.y()), 0.01)
        # Um único passo no desfazer.
        self.assertEqual(w.history._current_index, before[1] + 1)
        layer = box.layer_id
        w.undo()
        restored = next(item for item in self.boxes(w) if item.layer_id == layer)
        self.assertAlmostEqual(restored.rotation() % 360, 0)

    def test_cursor_follows_the_corner_and_the_rotation_of_the_object(self):
        w = self.window()
        box = self.boxes(w)[0]
        self.select(w, box)
        self.focus(w, box)
        self.assertGreater(box.rect().width(), box.rect().height() * 2)  # caixa larga
        shown = []
        w._set_rotation_cursor = shown.append
        corners = {(-1, -1): -135, (1, -1): -45, (1, 1): 45, (-1, 1): 135}
        for rotation in (0, 45, 200):
            box.setRotation(rotation)
            self.settle()
            for zone in box.rotation_zones:
                expected = corners[zone.x_dir, zone.y_dir] + rotation
                self.assertAlmostEqual((zone.direction() - expected + 180) % 360, 180, msg=(rotation, expected))
        box.setRotation(45)
        self.settle()
        start = self.outside_corner(w, box)
        self.send(w, QEvent.Type.MouseMove, start)
        self.assertAlmostEqual(shown[-1], 90)
        # Durante o giro, a seta vira junto com o objeto, também nos passos do Shift.
        center = scene_center(box)
        self.drag(w, start, self.arc(center, start, 32), Qt.KeyboardModifier.ShiftModifier)
        self.assertAlmostEqual(box.rotation(), 75)
        self.assertAlmostEqual(shown[-1], 120)

    def test_selection_frame_cursor_uses_the_corners_of_the_frame(self):
        w = self.window()
        first, second = self.boxes(w)[:2]
        first.setRotation(30)
        self.select(w, first, second)
        self.assertEqual(sorted(round(zone.direction()) for zone in w._selection_frame.rotation_zones),
                         [-135, -45, 45, 135])

    def test_shift_snaps_to_fifteen_degrees_and_magnet_to_right_angles(self):
        w = self.window()
        box = self.boxes(w)[0]
        self.select(w, box)
        self.focus(w, box)
        center = scene_center(box)
        start = self.outside_corner(w, box)
        self.drag(w, start, self.arc(center, start, 37), Qt.KeyboardModifier.ShiftModifier)
        self.assertAlmostEqual(box.rotation(), 30)
        smart_guides.CURRENT.enabled = True
        start = self.outside_corner(w, box)
        self.drag(w, start, self.arc(center, start, 61))
        self.assertAlmostEqual(box.rotation(), 90)
        smart_guides.CURRENT.enabled = False
        start = self.outside_corner(w, box)
        self.drag(w, start, self.arc(center, start, 4))
        self.assertAlmostEqual(box.rotation(), 94, delta=0.5)

    def test_escape_cancels_the_rotation_without_history(self):
        w = self.window()
        box = self.boxes(w)[0]
        self.select(w, box)
        self.focus(w, box)
        w.caixa_texto_panel.spin_rot.setValue(12)
        w.save_snapshot()
        index = w.history._current_index
        center = scene_center(box)
        start = self.outside_corner(w, box)
        self.drag(w, start, self.arc(center, start, 50), release=False)
        self.assertAlmostEqual(box.rotation(), 62, delta=0.5)
        w.view.setFocus()
        QApplication.sendEvent(w.view, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape,
                                                 Qt.KeyboardModifier.NoModifier))
        self.app.processEvents()
        self.send(w, QEvent.Type.MouseButtonRelease, start, button=Qt.MouseButton.LeftButton)
        self.assertAlmostEqual(box.rotation(), 12)
        self.assertAlmostEqual(w.caixa_texto_panel.spin_rot.value(), 12)
        self.assertIsNone(w._rotation_session)
        self.assertIsNone(QApplication.overrideCursor())
        self.assertEqual(w.history._current_index, index)

    def test_hover_cursor_never_outlives_the_editor_focus(self):
        w = self.window()
        box = self.boxes(w)[0]
        self.select(w, box)
        self.focus(w, box)
        self.send(w, QEvent.Type.MouseMove, self.outside_corner(w, box))
        self.assertIsNotNone(QApplication.overrideCursor())
        # Um diálogo aberto por atalho tira o foco: o cursor volta ao normal.
        w._finish_canvas_pointer_interaction(leave_pan=True)
        self.assertIsNone(QApplication.overrideCursor())
        self.send(w, QEvent.Type.MouseMove, self.outside_corner(w, box))
        QApplication.sendEvent(w.view.viewport(), QEvent(QEvent.Type.Leave))
        self.assertIsNone(QApplication.overrideCursor())

    def test_the_green_handle_still_resizes(self):
        w = self.window()
        box = self.boxes(w)[0]
        self.select(w, box)
        self.focus(w, box)
        handle = box.resize_handles['bottom_right']
        corner = box.mapToScene(box.rect().bottomRight())
        step = 30 / w.view.transform().m11()
        # Em cima da alça verde é redimensionar, não girar (a área de giro
        # começa onde a alça termina).
        self.drag(w, corner, [corner + QPointF(step, 0)], release=False)
        self.assertTrue(handle._is_resizing)
        self.assertIsNone(w._rotation_session)
        self.send(w, QEvent.Type.MouseButtonRelease, corner + QPointF(step, 0),
                  button=Qt.MouseButton.LeftButton)
        self.assertAlmostEqual(box.rotation(), 0)

    def test_selection_rotates_together_around_its_center(self):
        w = self.window()
        first, second = self.boxes(w)[:2]
        self.select(w, first, second)
        frame = w._selection_frame
        self.assertTrue(frame.isVisible())
        self.assertFalse(any(zone.isVisible() for zone in first.rotation_zones))
        pivot = frame.rect().center()
        centers = {item: scene_center(item) for item in (first, second)}
        corner = frame.rect().bottomRight()
        start = corner + QPointF(12, 12) / w.view.transform().m11()
        self.drag(w, start, self.arc(pivot, start, 90, steps=9), Qt.KeyboardModifier.ShiftModifier)
        for item, center in centers.items():
            self.assertAlmostEqual(item.rotation() % 360, 90)
            vector = center - pivot
            expected = pivot + QPointF(-vector.y(), vector.x())
            moved = scene_center(item) - expected
            self.assertLess(math.hypot(moved.x(), moved.y()), 0.05)

    def test_field_rotates_a_loose_selection_as_a_set(self):
        w = self.window()
        first, second = self.boxes(w)[:2]
        self.select(w, first, second)
        centers = {item: scene_center(item) for item in (first, second)}
        spin = w.caixa_texto_panel.spin_rot
        leader = w._rotation_leader([first, second])
        other = second if leader is first else first
        other.setRotation(5)
        spin.setValue(10)
        self.assertAlmostEqual(leader.rotation(), 10)
        self.assertAlmostEqual(other.rotation(), 15)
        # Ajustes seguidos usam o mesmo centro: voltar a 0 devolve tudo ao lugar.
        for value in (20, 33.5, 0):
            spin.setValue(value)
        self.assertAlmostEqual(leader.rotation() % 360, 0)
        self.assertAlmostEqual(other.rotation(), 5)
        for item, center in centers.items():
            moved = scene_center(item) - center
            self.assertLess(math.hypot(moved.x(), moved.y()), 0.01)

    def test_zone_keeps_its_size_on_screen_and_skips_lines_and_background(self):
        w = self.window()
        box = self.boxes(w)[0]
        self.select(w, box)
        self.focus(w, box)
        zone = box.rotation_zones[0]
        for factor in (1.0, 2.5, 0.2):
            w._apply_zoom(factor)
            self.settle()
            zoom = w.view.transform().m11()
            handle = max(8.0, min(25.0, _get_dynamic_snap_distance(w.scene))) * zoom
            # Além da alça, a área tem sempre os mesmos pixels na tela.
            size = zone.boundingRect().width() * zoom - handle
            self.assertAlmostEqual(size, ZONE_OUTSIDE_PX + ZONE_ALONG_PX, places=3)
        background = next(item for item in w.scene.items() if getattr(item, 'is_document_background', False))
        self.assertFalse(any(zone.isVisible() for zone in getattr(background, 'rotation_zones', ())))

    def test_every_kind_of_object_offers_the_zone_except_text_being_edited(self):
        from features.editor.canvas_items import DesignerBox, ImageItem, SignatureItem
        from features.editor.table_item import TableItem
        w = self.editor('mixed', 10)
        movable = DesignerBox.GraphicsItemFlag.ItemIsMovable
        kinds = {}
        for item in w.scene.items():
            if (isinstance(item, (DesignerBox, ImageItem, SignatureItem, TableItem))
                    and item.isVisible() and item.flags() & movable
                    and item.parentItem() is None
                    and getattr(item, 'shape_type', '') != 'line'
                    and not getattr(item, 'is_document_background', False)):
                kinds.setdefault(type(item).__name__, item)
        w.table_controller.add_table()
        kinds['TableItem'] = next(item for item in w.scene.items() if isinstance(item, TableItem))
        self.assertTrue({'DesignerBox', 'RectangleItem', 'ImageItem', 'SignatureItem', 'TableItem'} <= set(kinds), kinds)
        for item in kinds.values():
            self.select(w, item)
            self.assertTrue(all(zone.isVisible() for zone in item.rotation_zones), type(item).__name__)
        box = kinds['DesignerBox']
        self.select(w, box)
        w.canvas_edit.begin(box)
        self.settle()
        self.assertFalse(any(zone.isVisible() for zone in box.rotation_zones))
        w.canvas_edit.finish()

    def draw_line(self, w, start, end, modifiers=Qt.KeyboardModifier.ShiftModifier):
        before = {id(item) for item in w.scene.items()}
        w.shape_drawing.activate('line')
        self.drag(w, start, [(start + end) / 2, end], modifiers)
        return next(item for item in w.scene.items() if id(item) not in before
                    and getattr(item, 'shape_type', '') == 'line')

    def test_shift_on_lines_snaps_to_fifteen_degrees(self):
        w = self.window()
        self.focus(w, self.boxes(w)[0], zoom=1.0)
        origin = w.view.mapToScene(w.view.viewport().rect().center())
        # Desenhar com Shift: ~17° vira 15°.
        line = self.draw_line(w, origin, origin + QPointF(300, 92))
        self.assertAlmostEqual(line.rotation() % 360, 15, delta=0.01)
        # Linha não tem área de giro: gira pelas pontas.
        self.select(w, line)
        self.assertTrue(any(handle.isVisible() for handle in line.resize_handles.values()))
        self.assertFalse(any(zone.isVisible() for zone in line.rotation_zones))
        # Ponta da linha com Shift: ~22° vira 15°, ~40° vira 45°.
        for wanted, expected in ((-22, 345), (40, 45)):
            handle = line.resize_handles['right']
            anchor = line.mapToScene(QPointF(0, line.rect().height() / 2))
            length = line.rect().width()
            target = anchor + QPointF(length * math.cos(math.radians(wanted)),
                                      length * math.sin(math.radians(wanted)))
            begin = handle.scenePos()
            self.drag(w, begin, [begin + (target - begin) * 0.5, target], Qt.KeyboardModifier.ShiftModifier)
            self.assertAlmostEqual(line.rotation() % 360, expected, delta=0.01)

if __name__ == '__main__':
    unittest.main()
