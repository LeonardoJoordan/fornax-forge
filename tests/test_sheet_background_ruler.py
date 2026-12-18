"""Régua "Fundo das folhas" na lista de camadas dos textos longos."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtWidgets import QApplication

from core.model_document import replace_model_page
from core.model_types import CARDS
from core.starter_templates import blank_model_document, model_from_starter, starter_catalog
from core.text_flow import SHEET_BACKGROUND_KEY
from features.editor.editor_window import EditorWindow, _SHEET_RULER_ROLE


class SheetRulerEditorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.enterContext(patch("core.paths._data_home", return_value=Path(temporary.name)))

    def editor(self, document=None, provider=None):
        if document is None:
            template = next(entry for entry in starter_catalog("model") if entry.id == "praise-reference")
            document, provider = model_from_starter(template)
        window = EditorWindow()
        window.load_starter_document(document, provider)
        window.show()
        self.app.processEvents()

        def cleanup():
            window._last_saved_state = window.get_current_scene_state()
            window._last_saved_document_state = window._capture_document_history_state()
            window.close()
            self.app.processEvents()
        self.addCleanup(cleanup)
        return window

    @staticmethod
    def rows(window):
        """Nomes de cima para baixo, com a régua como '|'."""
        names = []
        for index in range(window.layer_list.count()):
            row = window.layer_list.item(index)
            item = row.data(Qt.ItemDataRole.UserRole)
            if row.data(_SHEET_RULER_ROLE):
                names.append("|")
            elif item is not None:
                names.append(window._generate_layer_name(item.layer_id, item))
        return names

    def drag(self, window, source, destination):
        window.layer_list.setCurrentRow(source)
        window.layer_list.model().moveRows(QModelIndex(), source, 1, QModelIndex(), destination)
        self.app.processEvents()

    def ruler(self, window):
        return self.rows(window).index("|")

    def test_ruler_starts_where_the_background_is_and_moves_by_dragging(self):
        window = self.editor()
        rows = self.rows(window)
        self.assertEqual(rows[-2:], ["|", "Plano de fundo"])
        self.assertEqual(window.get_current_scene_state()[SHEET_BACKGROUND_KEY], "")

        self.drag(window, self.ruler(window), rows.index("filete"))
        self.assertEqual(self.rows(window)[-6:],
                         ["|", "filete", "descricao", "empresa", "fornax corporation", "Plano de fundo"])
        state = window.get_current_scene_state()
        self.assertEqual(state[SHEET_BACKGROUND_KEY], "shape:4")
        saved = replace_model_page(window._model_document, state)
        self.assertEqual(saved[SHEET_BACKGROUND_KEY], "shape:4")

        window.undo()
        self.app.processEvents()
        self.assertEqual(self.rows(window)[-2:], ["|", "Plano de fundo"])
        window.redo()
        self.app.processEvents()
        self.assertEqual(self.rows(window)[self.ruler(window) + 1], "filete")

        # Reabrir o modelo gravado traz a régua no mesmo lugar.
        reopened = self.editor(saved, window._fornax_asset_provider)
        self.assertEqual(self.rows(reopened)[self.ruler(reopened) + 1], "filete")

    def test_flow_box_always_stays_above_the_ruler(self):
        window = self.editor()
        self.drag(window, self.ruler(window), self.rows(window).index("filete"))
        # A caixa arrastada para o fundo volta para cima da régua.
        self.drag(window, self.rows(window).index("corpo"), window.layer_list.count())
        rows = self.rows(window)
        self.assertEqual(rows.index("corpo") + 1, rows.index("|"))
        # A régua arrastada para cima da caixa para logo abaixo dela.
        self.drag(window, self.ruler(window), 0)
        rows = self.rows(window)
        self.assertEqual(rows.index("corpo") + 1, rows.index("|"))
        self.assertEqual(window.get_current_scene_state()[SHEET_BACKGROUND_KEY], "shape:4")
        fresh = self.editor()
        self.drag(fresh, self.ruler(fresh), 0)
        rows = self.rows(fresh)
        self.assertEqual(rows.index("corpo") + 1, rows.index("|"))
        self.assertEqual(fresh.get_current_scene_state()[SHEET_BACKGROUND_KEY], "text:5")

    def test_bring_to_front_and_send_back_stay_on_their_side(self):
        window = self.editor()
        self.drag(window, self.ruler(window), self.rows(window).index("filete"))
        item = next(row.data(Qt.ItemDataRole.UserRole) for row in
                    (window.layer_list.item(i) for i in range(window.layer_list.count()))
                    if row.data(Qt.ItemDataRole.UserRole) is not None
                    and window._generate_layer_name(row.data(Qt.ItemDataRole.UserRole).layer_id,
                                                    row.data(Qt.ItemDataRole.UserRole)) == "fornax corporation")
        window.scene.clearSelection()
        item.setSelected(True)
        window.arrange_selected(True)
        rows = self.rows(window)
        self.assertEqual(rows[rows.index("|") + 1], "fornax corporation")
        window.scene.clearSelection()
        title = next(i for i in window.scene.items()
                     if getattr(i, "layer_id", None) is not None
                     and window._generate_layer_name(i.layer_id, i) == "titulo")
        title.setSelected(True)
        window.arrange_selected(False)
        rows = self.rows(window)
        self.assertEqual(rows[rows.index("|") - 1], "titulo")

    def test_only_long_text_models_have_the_ruler(self):
        window = self.editor(blank_model_document(CARDS))
        self.assertNotIn("|", self.rows(window))
        self.assertNotIn(SHEET_BACKGROUND_KEY, window.get_current_scene_state())


if __name__ == "__main__":
    unittest.main()
