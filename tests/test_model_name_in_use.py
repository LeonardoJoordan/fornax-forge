"""Salvar com um nome que já existe: pergunta outro, sem prender a pessoa."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from core.fornax_container import PUBLIC_MODE
from core.model_types import CARDS
from core.paths import get_models_dir
from core.starter_templates import blank_model_document
from features.editor import editor_window as editor_module


class NameInUseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.enterContext(patch("core.paths._data_home", return_value=Path(temporary.name)))
        self.used = get_models_dir() / "convite.fornax"
        self.used.parent.mkdir(parents=True, exist_ok=True)
        self.used.write_bytes(b"o modelo de outra pessoa")
        self.warnings, self.asked, self.answers = [], [], []

        def ask(_parent, _title, _label, text=""):
            self.asked.append(text)
            return self.answers.pop(0)
        self.enterContext(patch.object(editor_module, "dialog_get_text", ask))
        self.enterContext(patch.object(editor_module.QMessageBox, "warning",
                                       lambda _parent, _title, text: self.warnings.append(text)))
        self.editor = editor_module.EditorWindow()
        self.addCleanup(self.close_editor)
        self.enterContext(patch.object(self.editor, "_choose_fornax_protection",
                                       lambda _signatures: (PUBLIC_MODE, False)))
        self.editor.load_starter_document(blank_model_document(CARDS))

    def close_editor(self):
        self.editor._last_saved_state = self.editor.get_current_scene_state()
        self.editor._last_saved_document_state = self.editor._capture_document_history_state()
        self.editor.close()
        self.app.processEvents()

    def saved(self):
        return sorted(path.name for path in get_models_dir().glob("*.fornax"))

    def test_asks_for_another_name_and_saves(self):
        self.answers = [("Convite", True), (" convite ", True), ("Convite novo", True)]
        self.editor.export_to_json(skip_close_dialog=True)
        self.assertEqual(self.asked, ["", "Convite", "convite"])
        self.assertEqual(self.warnings, ["Já existe um modelo com esse nome."] * 2)
        self.assertEqual(self.saved(), ["convite.fornax", "convite_novo.fornax"])
        self.assertEqual(self.used.read_bytes(), b"o modelo de outra pessoa")

    def test_giving_up_keeps_the_question_for_the_next_time(self):
        self.answers = [("Convite", True), ("", False)]
        self.editor.export_to_json(skip_close_dialog=True)
        self.assertEqual(self.saved(), ["convite.fornax"])
        self.assertFalse(self.editor._current_model_name)
        self.answers = [("Outro", True)]
        self.editor.export_to_json(skip_close_dialog=True)
        self.assertEqual(self.saved(), ["convite.fornax", "outro.fornax"])

    def test_name_taken_while_the_editor_was_open(self):
        """O nome ficou livre na pergunta e foi usado antes da gravação."""
        self.answers = [("Festa", True), ("Festa 2", True)]
        protection = self.editor._choose_fornax_protection

        def taken_meanwhile(signatures):
            (get_models_dir() / "festa.fornax").write_bytes(b"chegou antes")
            return protection(signatures)
        with patch.object(self.editor, "_choose_fornax_protection", taken_meanwhile):
            self.editor.export_to_json(skip_close_dialog=True)
        self.assertEqual(len(self.warnings), 1)
        self.editor.export_to_json(skip_close_dialog=True)
        self.assertEqual(self.saved(), ["convite.fornax", "festa.fornax", "festa_2.fornax"])


if __name__ == "__main__":
    unittest.main()
