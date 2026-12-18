"""Guias puxadas da régua e guias movidas grudam como os objetos (Magnetismo)."""
import copy
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QTransform
from PySide6.QtWidgets import QApplication

from features.editor import smart_guides
from features.editor.canvas_items import Guideline
from features.editor.editor_window import EditorWindow
from test_organogram import card_document


class GuideSnappingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.enterContext(patch("core.paths._data_home", return_value=Path(temporary.name)))
        # Preferências isoladas: o editor lê o Magnetismo delas ao abrir.
        self.enterContext(patch.dict(os.environ, {"FORNAX_SETTINGS_DIR": temporary.name}))
        saved = copy.deepcopy(smart_guides.CURRENT)
        self.addCleanup(self.restore_snap, saved)
        self.window = EditorWindow()
        smart_guides.CURRENT.enabled = True
        smart_guides.CURRENT.kinds = set(smart_guides.SNAP_KINDS)
        smart_guides.CURRENT.modes = set(smart_guides.SNAP_MODES)
        # Página de 590 x 826; caixas de texto em x 25–565, y 200–290 e 300–390.
        self.window._load_document_into_scene(card_document())
        self.addCleanup(self.close_editor)
        self.window.resize(1400, 1100)
        self.window.show()
        self.app.processEvents()
        self.window.view.setTransform(QTransform())
        self.window.view.centerOn(295, 413)
        self.app.processEvents()

    @staticmethod
    def restore_snap(saved):
        smart_guides.CURRENT.enabled = saved.enabled
        smart_guides.CURRENT.kinds = set(saved.kinds)
        smart_guides.CURRENT.modes = set(saved.modes)

    def close_editor(self):
        w = self.window
        w._last_saved_state = w.get_current_scene_state()
        w._last_saved_document_state = w._capture_document_history_state()
        w.close()

    def guides(self):
        return [item for item in self.window.scene.items() if isinstance(item, Guideline)]

    def mouse(self, widget, kind, scene_point):
        view = self.window.view
        global_point = QPointF(view.viewport().mapToGlobal(view.mapFromScene(scene_point)))
        buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
        return QMouseEvent(kind, QPointF(widget.mapFromGlobal(global_point.toPoint())), global_point,
                           Qt.MouseButton.LeftButton, buttons, Qt.KeyboardModifier.NoModifier)

    def drag_from_ruler(self, vertical, scene_point, *, release=True):
        rulers = self.window.ruler_workspace
        ruler = rulers.left if vertical else rulers.top
        ruler.mousePressEvent(self.mouse(ruler, QEvent.Type.MouseButtonPress, QPointF(-50, -50)))
        ruler.mouseMoveEvent(self.mouse(ruler, QEvent.Type.MouseMove, scene_point))
        if release:
            ruler.mouseReleaseEvent(self.mouse(ruler, QEvent.Type.MouseButtonRelease, scene_point))
        return ruler

    def test_new_guide_snaps_while_dragging_from_ruler(self):
        ruler = self.drag_from_ruler(True, QPointF(28, 500), release=False)
        # A prévia já aparece na borda da caixa de texto, com a marca do ímã.
        expected = self.window.view.mapFromScene(QPointF(25, 0)).x()
        self.assertEqual(ruler.preview.geometry().x(), expected)
        self.assertTrue(self.window.scene._snap_indicators)
        ruler.mouseReleaseEvent(self.mouse(ruler, QEvent.Type.MouseButtonRelease, QPointF(28, 500)))
        self.assertEqual([guide.x() for guide in self.guides()], [25])
        self.assertFalse(self.window.scene._snap_indicators)

        self.drag_from_ruler(False, QPointF(100, 203))
        self.drag_from_ruler(False, QPointF(100, 410))  # centro da página: 413
        self.assertEqual(sorted(guide.y() for guide in self.guides() if not guide.is_vertical), [200, 413])

    def test_ruler_guide_follows_magnetism_button(self):
        smart_guides.CURRENT.enabled = False
        self.drag_from_ruler(True, QPointF(28, 500))
        (guide,) = self.guides()
        # Sem ímã, a guia fica onde o mouse soltou (com o arredondamento da tela).
        self.assertAlmostEqual(guide.x(), 28, delta=1.5)

    def test_selected_objects_still_attract_new_guides(self):
        box = next(item for item in self.window.scene.items() if smart_guides.item_kind(item) == 'text')
        box.setSelected(True)
        self.drag_from_ruler(True, QPointF(568, 500))
        self.assertEqual([guide.x() for guide in self.guides()], [565])

    def test_moving_existing_guide_snaps_to_objects_and_other_guides(self):
        w = self.window
        w.add_guide(True, 150)
        w.add_guide(True, 400)
        guide = next(guide for guide in self.guides() if guide.x() == 400)
        guide._snap_targets = smart_guides.guide_targets(w.scene, True, exclude=guide)
        guide._is_mouse_dragging = True
        guide.setPos(562, 0)
        self.assertEqual(guide.x(), 565)
        guide.setPos(153, 0)
        self.assertEqual(guide.x(), 150)
        guide.setPos(240, 0)
        self.assertEqual(guide.x(), 240)
        guide._is_mouse_dragging = False
        guide.setPos(562, 0)
        self.assertEqual(guide.x(), 562)


if __name__ == "__main__":
    unittest.main()
