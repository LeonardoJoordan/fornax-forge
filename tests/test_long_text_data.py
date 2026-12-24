"""Tabela de dados dos textos longos: uma linha, área grande e aviso de descarte."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from core.fornax_container import save_public_fornax
from core.paths import get_models_dir
from core.starter_templates import model_from_starter, starter_catalog
from core.ui_font import install_ui_font
from features.workspace.live_control import LiveControlError

LONG = "Referência"
CARDS = "Cartão de aniversário de pessoal"
BOARD = "Organograma"


def save_starter(identity, name, kind):
    template = next(item for item in starter_catalog("model") if item.id == identity)
    document, provider = model_from_starter(template)
    document["name"], document["model_type"] = name, kind
    save_public_fornax(document, get_models_dir() / f"{identity}.fornax", asset_provider=provider)


class LongTextDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        install_ui_font(cls.app)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.enterContext(patch("core.paths._data_home", return_value=root / "data"))
        settings = QSettings(str(root / "settings.ini"), QSettings.Format.IniFormat)
        self.enterContext(patch("features.workspace.main_window.get_app_settings", return_value=settings))
        self.enterContext(patch("core.settings.get_app_settings", return_value=settings))
        from core.initial_library import ensure_initial_library
        ensure_initial_library(get_models_dir())
        save_starter("praise-reference", LONG, "long_text")
        save_starter("corporate-organogram", BOARD, "organogram")
        from features.workspace.main_window import MainWindow
        self.window = MainWindow()

        def close():
            self.window._discard_without_prompt = True
            self.window.close()
            self.app.processEvents()
        self.addCleanup(close)

    def select(self, name):
        combo = self.window.preview_panel.cbo_models
        combo.setCurrentIndex(combo.findText(name))
        self.app.processEvents()

    def headers(self):
        table = self.window.table_panel.table
        return [table.horizontalHeaderItem(column).text() for column in range(table.columnCount())]

    def type_text(self, text):
        editor = self.window.table_panel.long_text_area.editor("texto_longo")
        editor.setPlainText(text)
        self.app.processEvents()
        return editor

    def cell(self, name):
        table = self.window.table_panel.table
        item = table.item(0, self.headers().index(name))
        return item.text() if item else ""

    def test_copies_column_exists_only_in_cards(self):
        self.select(CARDS)
        self.assertEqual(self.headers()[0], "Cópias")
        self.select(LONG)
        self.assertNotIn("Cópias", self.headers())
        self.select(BOARD)
        self.assertNotIn("Cópias", self.headers())

    def test_long_text_has_one_row_and_a_large_area_for_the_adaptive_field(self):
        self.select(LONG)
        panel = self.window.table_panel
        table = panel.table
        self.assertTrue(table.single_row)
        self.assertEqual(self.headers(), ["data", "texto_longo"])  # Campo adaptativo por último.
        self.assertFalse(table.isColumnHidden(0))
        self.assertTrue(table.isColumnHidden(1))
        self.assertFalse(panel.long_text_area.isHidden())
        self.assertTrue(panel.btn_add_rows.isHidden())
        self.assertFalse(panel.btn_clear_data.isHidden())
        self.type_text("Primeiro parágrafo.\nSegundo parágrafo.")
        self.assertEqual(self.cell("texto_longo"), "Primeiro parágrafo.\nSegundo parágrafo.")
        table._add_rows(3)
        table._duplicate_selected_rows()
        self.assertEqual(table.rowCount(), 1)
        rows, _rich = self.window._scrape_table_data()
        self.assertEqual(rows[0]["texto_longo"], "Primeiro parágrafo.\nSegundo parágrafo.")
        # Ao voltar para os cartões, a tabela de sempre.
        self.window._discard_without_prompt = True
        self.select(CARDS)
        self.assertFalse(table.single_row)
        self.assertTrue(panel.long_text_area.isHidden())
        self.assertFalse(panel.btn_add_rows.isHidden())

    def test_clear_asks_and_empties_row_and_area(self):
        self.select(LONG)
        editor = self.type_text("Texto")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            self.window.table_panel.btn_clear_data.click()
        self.assertEqual(self.cell("texto_longo"), "Texto")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.window.table_panel.btn_clear_data.click()
        self.assertEqual(self.cell("texto_longo"), "")
        self.assertEqual(editor.toPlainText(), "")
        self.assertEqual(self.window.table_panel.table.rowCount(), 1)

    def test_switching_with_text_not_generated_asks_before_discarding(self):
        self.select(LONG)
        self.type_text("Texto importante")
        combo = self.window.preview_panel.cbo_models
        with patch("features.workspace.main_window.ask_discard_long_text", return_value=False) as ask:
            self.select(CARDS)
        ask.assert_called_once()
        self.assertEqual(combo.currentText(), LONG)
        self.assertEqual(self.cell("texto_longo"), "Texto importante")
        # Depois de gerado, trocar não pergunta.
        self.window._generated_data_signature = self.window._data_signature()
        with patch("features.workspace.main_window.ask_discard_long_text") as ask:
            self.select(CARDS)
        ask.assert_not_called()
        self.assertEqual(combo.currentText(), CARDS)

    def test_closing_with_text_not_generated_can_be_cancelled(self):
        self.select(LONG)
        self.type_text("Texto")
        with patch("features.workspace.main_window.ask_discard_long_text", return_value=False):
            self.assertFalse(self.window.close())
        self.assertEqual(self.cell("texto_longo"), "Texto")

    def test_live_control_fills_the_single_row_and_respects_the_warning(self):
        self.select(LONG)
        handle = self.window.live_control.handle
        with self.assertRaises(LiveControlError) as refused:
            handle({"acao": "planilha_definir", "linhas": [{"texto_longo": "a"}, {"texto_longo": "b"}]})
        self.assertEqual(refused.exception.code, "single_row")
        handle({"acao": "planilha_definir", "linhas": [{"data": "10 de dezembro", "texto_longo": "Um\nDois"}]})
        self.assertEqual(self.window.table_panel.long_text_area.editor("texto_longo").toPlainText(), "Um\nDois")
        state = handle({"acao": "estado"})
        self.assertEqual(state["tipo_de_modelo"], "textos-longos")
        self.assertTrue(state["texto_nao_gerado"])
        with self.assertRaises(LiveControlError) as refused:
            handle({"acao": "selecionar_modelo", "nome": CARDS})
        self.assertEqual(refused.exception.code, "unsaved_text")
        with patch("features.workspace.main_window.ask_discard_long_text") as ask:
            handle({"acao": "selecionar_modelo", "nome": CARDS, "descartar": True})
        ask.assert_not_called()
        self.assertEqual(self.window.preview_panel.cbo_models.currentText(), CARDS)


if __name__ == "__main__":
    unittest.main()
