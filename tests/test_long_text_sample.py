"""Texto longo: o campo fixo e o texto de exemplo que aparece só no editor."""
import contextlib
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from core.long_text_field import (FIELD, MARKER, OTHER_HTML_KEY, field_html, holds_only_field, restore_own_text,
                                  sample_paragraphs, use_field)
from core.model_document import ModelValidationError, normalize_model_document, persistent_model_document
from core.model_types import CARDS, LONG_TEXT
from core.starter_templates import blank_model_document
from features.editor.canvas_items import DesignerBox, ImageItem
from features.editor.editor_window import EditorWindow

OWN = '<p>Declaramos que <span style="font-weight:700;">{nome}</span> participou da {atividade}.</p>'


def box_with(html, fields=("nome", "atividade"), **extra):
    """Um modelo de texto longo como os feitos antes do campo fixo."""
    document = blank_model_document(LONG_TEXT)
    document["pages"][0]["boxes"][0].update(html=html, rich_text_version=1, **extra)
    document["pages"][0]["field_ids"] = list(fields)
    document["placeholders"] = list(fields)
    return document


class FieldTest(unittest.TestCase):
    def test_own_text_is_kept_and_comes_back(self):
        box = {"html": OWN, "rich_text_version": 1, "id": "x"}
        self.assertTrue(use_field(box))
        self.assertTrue(holds_only_field(box["html"]))
        self.assertEqual((box["id"], box[OTHER_HTML_KEY]), (FIELD, OWN))
        self.assertFalse(use_field(box))  # marcar de novo não troca o que está guardado
        self.assertTrue(restore_own_text(box))
        self.assertEqual(box["html"], OWN)

    def test_the_field_takes_the_letter_of_the_first_word(self):
        html = field_html('<p><span style="font-size:14pt; color:#123456;"><b>Olá</b></span> mundo</p>')
        self.assertIn("14pt", html)
        self.assertIn("#123456", html)
        self.assertIn("font-weight:700", html)
        self.assertTrue(holds_only_field(html))

    def test_box_born_as_long_text_becomes_an_ordinary_phrase(self):
        box = {"html": field_html(), "rich_text_version": 1, "id": FIELD}
        self.assertTrue(restore_own_text(box))
        self.assertNotIn("{", box["html"])
        self.assertIn("Escreva aqui", box["html"])

    def test_sample_has_three_paragraphs_and_no_field(self):
        paragraphs = sample_paragraphs()
        self.assertEqual(len(paragraphs), 3)
        self.assertFalse(any(sign in text for text in paragraphs for sign in "{}|"))

    def test_older_models_use_the_field_without_losing_their_text(self):
        document = normalize_model_document(box_with(OWN))
        page = document["pages"][0]
        self.assertTrue(holds_only_field(page["boxes"][0]["html"]))
        self.assertEqual(page["boxes"][0][OTHER_HTML_KEY], OWN)
        # O que estava escrito é ignorado: os campos dali saem da tabela.
        self.assertEqual(document["placeholders"], [FIELD])
        self.assertEqual(normalize_model_document(document)["pages"], document["pages"])

    def test_field_used_elsewhere_stays_in_the_table(self):
        source = box_with(OWN)
        first = source["pages"][0]["boxes"][0]
        title = {**first, "object_id": "text:2", "layer_id": 2, "flow": False, "html": "<p>A {nome}</p>"}
        source["pages"][0]["boxes"].append(title)
        source["pages"][0]["layer_order"].append("text:2")
        document = normalize_model_document(source)
        self.assertEqual(set(document["placeholders"]), {FIELD, "nome"})

    def test_kept_text_is_validated_like_any_other(self):
        source = box_with(field_html(), **{OTHER_HTML_KEY: '<img src="http://exemplo/x.png">'})
        with self.assertRaises(ModelValidationError):
            normalize_model_document(source)


class EditorSampleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(patch("core.paths._data_home", return_value=self.root))

    def editor(self, document=None):
        window = EditorWindow()
        window.load_starter_document(document or blank_model_document(LONG_TEXT))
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
    def boxes(window):
        return [item for item in window.scene.items() if isinstance(item, DesignerBox)]

    def flow_box(self, window):
        return next(box for box in self.boxes(window) if box.state.flow)

    def select(self, window, item):
        window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()

    def saved(self, window):
        return persistent_model_document(window._document_with_active_page())

    def test_sample_is_shown_but_never_saved(self):
        window = self.editor()
        box = self.flow_box(window)
        self.assertIn(sample_paragraphs()[0], box.text_item.toPlainText())
        document = self.saved(window)
        self.assertNotIn("exemplo", json.dumps(document, ensure_ascii=False))
        self.assertEqual(document["placeholders"], [FIELD])
        # A lista de campos do editor mostra só os que a pessoa cria.
        shown = [window.lst_placeholders.item(row) for row in range(window.lst_placeholders.count())]
        self.assertEqual([item.text() for item in shown if not item.isHidden()], [])

    def test_only_whole_lines_that_fit_are_drawn(self):
        window = self.editor()
        box = self.flow_box(window)
        self.assertLessEqual(box.text_item.sample_bottom, box.rect().height() + 1)
        # Uma caixa mais alta repete o exemplo até o pé; o começo fica no lugar.
        top, start = box.scenePos(), box.text_item.pos().y()
        box.setRect(0, 0, box.rect().width(), box.rect().height() * 2)
        box.apply_state()
        self.assertGreater(box.text_item.sample_repeats, 1)
        self.assertGreater(box.text_item.sample_bottom, box.rect().height() * 0.9)
        self.assertEqual(box.scenePos(), top)
        self.assertEqual(box.text_item.pos().y(), start)

    def test_own_text_returns_when_the_option_is_cleared(self):
        window = self.editor(box_with(OWN, flow=False))
        box = self.boxes(window)[0]
        self.select(window, box)
        window.update_text_flow(True)
        self.assertEqual(self.saved(window)["placeholders"], [FIELD])
        # Também depois de salvar e abrir de novo.
        again = self.editor(self.saved(window))
        box = self.flow_box(again)
        self.assertNotIn("Declaramos", box.text_item.toPlainText())
        self.select(again, box)
        again.update_text_flow(False)
        self.assertEqual(box.text_item.toPlainText(), "Declaramos que {nome} participou da {atividade}.")
        self.assertEqual(set(self.saved(again)["placeholders"]), {"nome", "atividade"})
        again.undo()
        self.assertTrue(self.flow_box(again))

    def test_formatting_changes_the_sample_and_is_saved_in_the_field(self):
        window = self.editor()
        box = self.flow_box(window)
        self.select(window, box)
        self.assertTrue(window.canvas_edit.format("bold", True))
        self.assertIn("font-weight:700", box.state.html_content.replace(" ", ""))
        self.assertTrue(holds_only_field(box.state.html_content))
        self.assertIn(sample_paragraphs()[0], box.text_item.toPlainText())

    def test_double_click_explains_instead_of_editing(self):
        window = self.editor()
        box = self.flow_box(window)
        window.canvas_edit.begin(box)
        self.assertIsNone(window.canvas_edit.box)
        self.select(window, box)
        panel = window.editor_texto_panel
        self.assertIn("exemplo", panel.edit_hint.text())
        # O texto longo começa sempre no topo da caixa.
        self.assertFalse(any(button.isEnabled() for button in panel.alignment_buttons[4:]))

    def test_a_copy_becomes_an_ordinary_box(self):
        window = self.editor()
        self.select(window, self.flow_box(window))
        window.duplicate_selected()
        self.assertEqual(sorted(box.state.flow for box in self.boxes(window)), [False, True])
        self.select(window, self.flow_box(window))
        window.copy_selected_items()
        window.paste_copied_items()
        self.assertEqual([box.state.flow for box in self.boxes(window)].count(True), 1)
        self.assertEqual(self.saved(window)["placeholders"], [FIELD])

    def test_marking_another_box_gives_the_first_one_back(self):
        document = blank_model_document(LONG_TEXT)
        first = document["pages"][0]["boxes"][0]
        document["pages"][0]["boxes"].append(
            {**first, "object_id": "text:2", "layer_id": 2, "flow": False, "html": OWN, "y": 2000})
        document["pages"][0]["layer_order"].append("text:2")
        window = self.editor(document)
        other = next(box for box in self.boxes(window) if not box.state.flow)
        self.select(window, other)
        window.update_text_flow(True)
        self.assertEqual([box.state.flow for box in self.boxes(window)].count(True), 1)
        self.assertTrue(other.state.flow)

    def test_low_resolution_notice(self):
        path = self.root / "foto.png"
        image = QImage(600, 400, QImage.Format.Format_RGB32)
        image.fill(0x336699)
        self.assertTrue(image.save(str(path)))
        window = self.editor(blank_model_document(CARDS))
        item = window.add_image_file(str(path), center=QPointF(500, 500))
        self.assertIsInstance(item, ImageItem)
        self.select(window, item)
        self.assertTrue(window.low_resolution_notice.isHidden())
        item.resize_custom(600 * 1.9, 400 * 1.9)   # 158 pontos por polegada
        window.update_position_ui()
        self.assertTrue(window.low_resolution_notice.isHidden())
        item.resize_custom(600 * 2.2, 400 * 2.2)   # 136
        window.update_position_ui()
        self.assertFalse(window.low_resolution_notice.isHidden())


class CommandLineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def run_cli(self, *argv):
        from features.cli import app as cli
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = cli.main(["--json", "--silencioso", *map(str, argv)])
        return code, json.loads(output.getvalue())

    def edit(self, model, *operations):
        path = model.parent / "ops.json"
        path.write_text(json.dumps(list(operations)), encoding="utf-8")
        return self.run_cli("editar", model, "--ops", path)

    def fields(self, model):
        code, described = self.run_cli("inspecionar", model)
        self.assertEqual(code, 0, described)
        return json.dumps(described, ensure_ascii=False)

    def test_marking_and_clearing_keep_the_text(self):
        with TemporaryDirectory() as folder:
            model = Path(folder) / "aviso.fornax"
            code, result = self.run_cli("criar", "Aviso", "--tipo", "textos-longos", "--saida", model)
            self.assertEqual(code, 0, result)
            text = {"op": "adicionar_texto", "texto": "Aviso a {nome}", "x_mm": 25, "y_mm": 40,
                    "largura_mm": 160, "nome": "aviso"}
            self.assertEqual(self.edit(model, text)[0], 0)
            self.assertIn('"nome"', self.fields(model))
            code, result = self.edit(model, {"op": "alterar", "alvo": "aviso", "texto_corrido": True})
            self.assertEqual(code, 0, result)
            self.assertIn(FIELD, self.fields(model))
            self.assertNotIn("Aviso a {nome}", self.fields(model))
            # O texto do documento vem dos dados: escrever na caixa é um engano.
            code, result = self.edit(model, {"op": "alterar", "alvo": "aviso", "texto": "Outro"})
            self.assertNotEqual(code, 0)
            self.assertIn(MARKER, json.dumps(result, ensure_ascii=False))
            code, result = self.edit(model, {"op": "alterar", "alvo": "aviso", "texto_corrido": False})
            self.assertEqual(code, 0, result)
            self.assertIn("Aviso a {nome}", self.fields(model))


if __name__ == "__main__":
    unittest.main()
