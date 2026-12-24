"""Tipos de modelo: cartões, textos longos e organogramas, cada um com suas ferramentas."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QDialog, QPushButton

from core.model_document import (ModelValidationError, add_blank_back_page, normalize_model_document,
                                 persistent_model_document)
from core.model_types import (CARDS, LONG_TEXT, ORGANOGRAM, MODEL_TYPES, TYPE_KEY, model_type,
                              with_model_type)
from core.starter_templates import blank_model_document, starter_catalog
from features.editor.editor_window import EditorWindow
from features.editor.starter_dialog import StarterDialog
from features.generator.renderer import renderers_for_document
from tests.test_organogram import card_document


def flow_document(declared=None):
    document = blank_model_document(LONG_TEXT)
    if declared is None:
        document.pop(TYPE_KEY)
    else:
        document[TYPE_KEY] = declared
    return document


class ModelTypeDocumentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_models_without_type_are_classified_by_structure(self):
        self.assertEqual(model_type(card_document()), CARDS)
        self.assertEqual(model_type(flow_document()), LONG_TEXT)
        from core.organogram import add_organogram
        self.assertEqual(model_type(add_organogram(card_document())), ORGANOGRAM)
        # Um organograma sem o quadro continua organograma.
        self.assertEqual(model_type(with_model_type(card_document(), ORGANOGRAM)), ORGANOGRAM)

    def test_declared_type_must_match_the_structure(self):
        with self.assertRaisesRegex(ModelValidationError, "textos longos"):
            normalize_model_document(flow_document(declared=CARDS))
        with self.assertRaisesRegex(ModelValidationError, "verso"):
            add_blank_back_page(with_model_type(card_document(), LONG_TEXT))
        with self.assertRaises(ModelValidationError):
            normalize_model_document({**card_document(), TYPE_KEY: "outro"})
        back = add_blank_back_page(with_model_type(card_document(), CARDS))
        self.assertEqual(len(back["pages"]), 2)

    def test_blank_documents_carry_their_type_and_survive_saving(self):
        sizes = {CARDS: (148.0, 105.0), LONG_TEXT: (210.0, 297.0), ORGANOGRAM: (90.0, 130.0)}
        for kind in MODEL_TYPES:
            with self.subTest(kind=kind):
                document = blank_model_document(kind)
                self.assertEqual(persistent_model_document(document)[TYPE_KEY], kind)
                self.assertEqual((document["target_w_mm"], document["target_h_mm"]), sizes[kind])
        long_text = blank_model_document(LONG_TEXT)
        boxes = long_text["pages"][0]["boxes"]
        self.assertEqual([bool(box.get("flow")) for box in boxes], [True])
        # Só o campo fixo do texto longo: os outros, quem cria é a pessoa.
        self.assertEqual(long_text["placeholders"], ["texto_longo"])
        self.assertIsNotNone(blank_model_document(ORGANOGRAM)["organogram"])

    def test_catalog_entries_have_a_type(self):
        kinds = {template.id: template.model_type for template in starter_catalog("model")}
        self.assertEqual(kinds["praise-reference"], LONG_TEXT)
        self.assertEqual(kinds["corporate-organogram"], ORGANOGRAM)
        self.assertEqual(sum(kind == CARDS for kind in kinds.values()), 4)
        self.assertTrue(all(t.model_type is None for t in starter_catalog("organogram")))

    def test_text_flow_is_rendered_only_in_long_text_models(self):
        renderer, = renderers_for_document(blank_model_document(LONG_TEXT))
        self.assertTrue(renderer.tpl.get("__flow_enabled"))
        renderer, = renderers_for_document(blank_model_document(CARDS))
        self.assertFalse(renderer.tpl.get("__flow_enabled"))


class StarterTypePageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def dialog(self, **options):
        dialog = StarterDialog("model", **options)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_new_model_starts_with_three_types_and_each_opens_its_gallery(self):
        dialog = self.dialog()
        self.assertIs(dialog.pages.currentWidget(), dialog.type_page)
        self.assertEqual(list(dialog.type_buttons), list(MODEL_TYPES))
        ok = dialog.buttons.button(dialog.buttons.StandardButton.Ok)
        self.assertTrue(ok.isHidden())
        dialog.accept()  # Na página dos tipos, "Usar modelo" não existe.
        self.assertNotEqual(dialog.result(), QDialog.DialogCode.Accepted)
        expected = {CARDS: 4, LONG_TEXT: 1, ORGANOGRAM: 1}
        for kind in MODEL_TYPES:
            with self.subTest(kind=kind):
                dialog.type_buttons[kind].click()
                self.assertIsNot(dialog.pages.currentWidget(), dialog.type_page)
                self.assertEqual(dialog.gallery.count(), expected[kind] + 1)
                self.assertFalse(dialog.back_button.isHidden())
                dialog.back_button.click()
                self.assertIs(dialog.pages.currentWidget(), dialog.type_page)

    def test_blank_and_examples_return_documents_of_the_chosen_type(self):
        for kind, row in ((LONG_TEXT, 0), (LONG_TEXT, 1), (ORGANOGRAM, 0), (ORGANOGRAM, 1), (CARDS, 2)):
            with self.subTest(kind=kind, row=row):
                dialog = self.dialog()
                dialog.choose_model_type(kind)
                dialog.gallery.setCurrentRow(row)
                dialog.accept()
                self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
                document, _provider = dialog.take_result()
                self.assertEqual(document[TYPE_KEY], kind)
                self.assertEqual(model_type(document), kind)

    def test_given_type_skips_the_type_page(self):
        dialog = self.dialog(model_type=LONG_TEXT)
        self.assertIsNot(dialog.pages.currentWidget(), dialog.type_page)
        self.assertTrue(dialog.back_button.isHidden())
        with self.assertRaises(ValueError):
            StarterDialog("model", model_type="outro")


class EditorPerTypeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.enterContext(patch("core.paths._data_home", return_value=Path(temporary.name)))

    def editor(self, kind):
        window = EditorWindow()
        window.load_starter_document(blank_model_document(kind))
        window.show()
        self.app.processEvents()

        def cleanup():
            window._last_saved_state = window.get_current_scene_state()
            window._last_saved_document_state = window._capture_document_history_state()
            window.close()
            self.app.processEvents()
        self.addCleanup(cleanup)
        return window

    def add_page_button(self, window):
        buttons = [button for button in window.findChildren(QPushButton) if button.objectName() == "pageAdd"]
        return buttons[0] if buttons else None

    def test_each_type_shows_only_its_own_tools(self):
        panel_flow = lambda window: [not widget.isHidden() for widget in window.editor_texto_panel.flow_widgets]
        cards = self.editor(CARDS)
        self.assertFalse(any(panel_flow(cards)))
        self.assertEqual(self.add_page_button(cards).toolTip(), "Adicionar página")
        long_text = self.editor(LONG_TEXT)
        self.assertTrue(all(panel_flow(long_text)))
        self.assertIsNone(self.add_page_button(long_text))
        organogram = self.editor(ORGANOGRAM)
        self.assertFalse(any(panel_flow(organogram)))
        self.assertIsNone(self.add_page_button(organogram))  # O quadro já existe.

    def test_locked_operations_are_ignored_outside_their_type(self):
        long_text = self.editor(LONG_TEXT)
        long_text.add_model_page()
        self.assertEqual(len(long_text._model_document["pages"]), 1)
        long_text.add_model_organogram(show_chooser=False)
        self.assertIsNone(long_text._model_document.get("organogram"))
        cards = self.editor(CARDS)
        cards.add_model_page()
        self.assertEqual(len(cards._model_document["pages"]), 2)

    def test_flow_box_pasted_into_a_card_model_stops_being_adaptive(self):
        cards = self.editor(CARDS)
        state = cards.get_current_scene_state()
        box = dict(blank_model_document(LONG_TEXT)["pages"][0]["boxes"][0])
        state["boxes"] = [*state.get("boxes", []), box]
        state["layer_order"] = [*state.get("layer_order", []), box["object_id"]]
        cards.apply_scene_state(state, is_undo_redo=False)
        cards.save_snapshot()
        document = cards._document_with_active_page()
        self.assertFalse(any(item.get("flow") for item in document["pages"][0]["boxes"]))
        self.assertEqual(model_type(normalize_model_document(document)), CARDS)

    def test_old_model_keeps_its_type_while_editing(self):
        window = EditorWindow()
        window._load_document_into_scene(flow_document())
        self.addCleanup(window.close)
        self.assertEqual(window._model_document[TYPE_KEY], LONG_TEXT)
        self.assertEqual(window.model_kind(), LONG_TEXT)


if __name__ == "__main__":
    unittest.main()
