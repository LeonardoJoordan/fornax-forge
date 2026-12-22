"""Conversão dos modelos de pasta: nome das camadas e cópia da pasta antiga."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QMessageBox

from core.fornax_container import (
    FULL_MODE, PUBLIC_MODE, SIGNATURES_MODE, open_public_fornax, save_protected_fornax,
    save_public_fornax, unlock_fornax,
)
from core.fornax_import import import_legacy_document
from core.layer_names import is_internal_code, keep_file_names, name_from_file
from core.legacy_copy import legacy_copies
from core.legacy_migration import migrate_legacy_model, resume_legacy_migrations
from core.model_document import document_signatures, load_model_document, normalize_model_document
from core.model_library import scan_model_library
from core.paths import get_models_dir
from core.template_manager import slugify_model_name
from features.cli.data_files import model_columns
from features.editor.editor_window import EditorWindow
from features.workspace.main_window import MainWindow

PASSWORD = "senha-de-teste-1"


class LegacyCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(patch("core.paths._data_home", return_value=self.root / "data"))
        self.models = get_models_dir()
        self.models.mkdir(parents=True, exist_ok=True)

    def legacy(self, slug="antigo", *, signatures=True, parent=None):
        folder = (parent or self.models) / slug
        (folder / "assets").mkdir(parents=True)

        def item(name, color, **extra):
            image = QImage(40, 20, QImage.Format.Format_ARGB32)
            image.fill(QColor(color))
            self.assertTrue(image.save(str(folder / "assets" / name)))
            return {"path": f"assets/{name}", "x": 10, "y": 10, "width": 40, "height": 20, **extra}

        document = {
            "name": slug, "canvas_size": {"w": 300, "h": 200}, "placeholders": [], "boxes": [],
            "images": [item("brasao.png", "blue")],
            "signatures": [
                item("rubrica.png", "red", custom_name="Diretor"),
                item("secretaria da escola.png", "green"),
            ] if signatures else [],
        }
        (folder / "template_v3.json").write_text(json.dumps(document), encoding="utf-8")
        return folder

    def migrate(self, folder, mode=PUBLIC_MODE):
        return migrate_legacy_model(
            folder, self.models, mode=mode, password=None if mode == PUBLIC_MODE else PASSWORD,
            public_signatures_acknowledged=mode == PUBLIC_MODE,
        )

    def layer_names(self, document, provider):
        editor = EditorWindow()
        self.addCleanup(editor.deleteLater)
        editor.load_starter_document(document, provider)
        state = editor.get_current_scene_state()
        return {item["signature_id"]: item["custom_name"] for item in state["signatures"]}, \
            [item["custom_name"] for item in state["images"]]


class LayerNamesTest(LegacyCase):
    def test_a_code_is_not_a_name(self):
        code = str(uuid4())
        for text in (code, code.upper(), f"{code} 2", f"{code} (cópia)"):
            self.assertTrue(is_internal_code(text), text)
        for text in ("", None, "Diretor", f"Assinatura {code}", "1234-abcd"):
            self.assertFalse(is_internal_code(text), text)
        self.assertEqual(name_from_file(f"public/assets/{code}.png"), "")
        self.assertEqual(name_from_file("assets/brasão da cidade.png"), "brasão da cidade")
        self.assertEqual(name_from_file(r"C:\imagens\rubrica.png"), "rubrica")

    def test_same_file_twice_gets_two_names(self):
        page = {"images": [{"path": "assets/a.png"}, {"path": "assets/a.png"}],
                "signatures": [{"path": "assets/A.png", "custom_name": "a 2"}]}
        keep_file_names({"pages": [page]})
        self.assertEqual([item["custom_name"] for item in page["images"]], ["a", "a 3"])
        self.assertEqual(page["signatures"][0]["custom_name"], "a 2")

    def test_conversion_keeps_the_file_names_in_every_protection(self):
        for mode in (PUBLIC_MODE, SIGNATURES_MODE, FULL_MODE):
            with self.subTest(mode=mode):
                result = self.migrate(self.legacy(f"antigo-{mode}"), mode)
                opened = (open_public_fornax(result.destination) if mode == PUBLIC_MODE
                          else unlock_fornax(result.destination, PASSWORD))
                document = opened.document()
                self.assertEqual([item["custom_name"] for item in document_signatures(document)],
                                 ["Diretor", "secretaria da escola"])
                self.assertEqual(document["pages"][0]["images"][0]["custom_name"], "brasao")

    def test_importing_an_old_package_keeps_the_file_names(self):
        folder = self.legacy(parent=self.root / "recebido")
        document = load_model_document(folder)
        for mode in (PUBLIC_MODE, SIGNATURES_MODE):
            with self.subTest(mode=mode):
                target = self.models / f"importado-{mode}.fornax"
                import_legacy_document(
                    document, folder, target, mode=mode, public_signatures_acknowledged=True,
                    password=None if mode == PUBLIC_MODE else PASSWORD,
                )
                opened = (open_public_fornax(target) if mode == PUBLIC_MODE
                          else unlock_fornax(target, PASSWORD))
                self.assertEqual(
                    [item["custom_name"] for item in document_signatures(opened.document())],
                    ["Diretor", "secretaria da escola"])

    def test_already_converted_models_show_a_label_instead_of_the_code(self):
        """Com o nome perdido, a tabela de dados e Camadas mostram o mesmo rótulo."""
        folder = self.legacy()
        for saved_code in (False, True):
            with self.subTest(saved_code=saved_code):
                document = load_model_document(folder)
                path = self.root / f"convertido-{saved_code}.fornax"
                page = document["pages"][0]
                if saved_code:  # Salvo depois da conversão: o código virou nome.
                    page["signatures"][1]["custom_name"] = str(uuid4())
                    page["images"][0]["custom_name"] = f"{uuid4()} 2"
                document["protection_preferences"] = {"public_signatures_acknowledged": True}
                save_public_fornax(document, path, source_dir=folder)
                opened = open_public_fornax(path)
                document = opened.document()
                signatures, images = self.layer_names(document, opened.asset)
                columns = {column.signature_id: column.name for column in model_columns(document)
                           if column.kind == "signature"}
                self.assertEqual(signatures, columns)
                self.assertEqual(sorted(columns.values()), ["Assinatura 2", "Diretor"])
                self.assertEqual(images, ["Imagem"])

    def test_names_given_by_the_person_never_change(self):
        document = normalize_model_document({
            "name": "x", "canvas_size": {"w": 100, "h": 100}, "placeholders": [], "boxes": [],
            "images": [{"path": "a.png", "custom_name": "2026-01 (cópia)"}],
        })
        self.assertEqual(document["pages"][0]["images"][0]["custom_name"], "2026-01 (cópia)")


class LegacyCopyTest(LegacyCase):
    def contents(self, folder):
        return {f"{folder.name}/{path.relative_to(folder).as_posix()}": path.read_bytes()
                for path in folder.rglob("*") if path.is_file()}

    def test_public_conversion_keeps_the_whole_folder_in_a_zip(self):
        for signatures in (True, False):
            with self.subTest(signatures=signatures):
                folder = self.legacy(f"antigo-{signatures}", signatures=signatures)
                original = self.contents(folder)
                result = self.migrate(folder)
                self.assertTrue(result.cleanup_complete)
                self.assertFalse(folder.exists())
                self.assertEqual(result.kept_copy.name, f"antigo-{signatures}.fornax.pasta-antiga.zip")
                with zipfile.ZipFile(result.kept_copy) as archive:
                    self.assertEqual({name: archive.read(name) for name in archive.namelist()}, original)
        self.assertEqual({model.kind for model in scan_model_library(self.models)}, {"fornax"})
        self.assertEqual(len(scan_model_library(self.models)), 2)

    def test_protected_conversion_leaves_no_open_copy(self):
        for mode in (SIGNATURES_MODE, FULL_MODE):
            with self.subTest(mode=mode):
                result = self.migrate(self.legacy(f"antigo-{mode}"), mode)
                self.assertIsNone(result.kept_copy)
                self.assertTrue(result.cleanup_complete)
        self.assertEqual([path.suffix for path in self.models.iterdir()
                          if not path.name.startswith(".")], [".fornax", ".fornax"])

    def test_protecting_the_model_later_removes_the_copy(self):
        result = self.migrate(self.legacy())
        opened = open_public_fornax(result.destination)
        document = opened.document()
        save_public_fornax(document, result.destination, asset_provider=opened.asset,
                           model_id=opened.descriptor.model_id)
        self.assertTrue(result.kept_copy.exists())
        document.pop("protection_preferences", None)
        save_protected_fornax(document, result.destination, PASSWORD, mode=SIGNATURES_MODE,
                              asset_provider=opened.asset, model_id=opened.descriptor.model_id)
        self.assertEqual(legacy_copies(result.destination), ())

    def test_a_failed_copy_keeps_the_folder_and_is_retried(self):
        folder = self.legacy()
        original = self.contents(folder)
        with patch("core.legacy_migration.keep_legacy_copy", side_effect=OSError("disco cheio")):
            result = self.migrate(folder)
            self.assertFalse(result.cleanup_complete)
            self.assertEqual(self.contents(folder), original)
            # A pasta pendente não volta a aparecer na biblioteca.
            self.assertEqual([model.kind for model in scan_model_library(self.models)], ["fornax"])
        resume_legacy_migrations(self.models)
        self.assertFalse(folder.exists())
        self.assertEqual(len(legacy_copies(result.destination)), 1)

    def test_an_interrupted_cleanup_does_not_replace_the_copy(self):
        folder = self.legacy()
        original = self.contents(folder)

        def interrupted(source, _inventory):
            (source / "assets" / "brasao.png").unlink()
            raise OSError("interrompido")

        with patch("core.legacy_migration._cleanup_source", side_effect=interrupted):
            result = self.migrate(folder)
        self.assertFalse(result.cleanup_complete)
        resume_legacy_migrations(self.models)
        self.assertFalse(folder.exists())
        (copy,) = legacy_copies(result.destination)
        with zipfile.ZipFile(copy) as archive:
            self.assertEqual({name: archive.read(name) for name in archive.namelist()}, original)

    def test_a_copy_of_another_model_is_never_overwritten(self):
        other = self.models / "antigo.fornax.pasta-antiga.zip"
        other.write_bytes(b"outro")
        result = self.migrate(self.legacy())
        self.assertEqual(other.read_bytes(), b"outro")
        self.assertEqual(result.kept_copy.name, "antigo.fornax.pasta-antiga-2.zip")

    def window(self):
        with patch("features.workspace.main_window.QMessageBox.critical",
                   side_effect=lambda _parent, _title, text: self.fail(text)):
            window = MainWindow()
        window._discard_without_prompt = True
        self.addCleanup(window.close)
        return window

    def test_the_copy_follows_the_model_and_can_be_imported_again(self):
        folder = self.legacy("modelo-antigo")

        def acknowledge(_window, document):
            document["protection_preferences"] = {"public_signatures_acknowledged": True}
            return PUBLIC_MODE, None

        # A janela já converte o modelo selecionado ao abrir.
        with patch.object(MainWindow, "_legacy_migration_credentials", acknowledge):
            window = self.window()
            window._reload_models_from_disk(select_name="modelo-antigo")
            self.assertFalse(folder.exists())
            entry = window._current_library_entry()
            self.assertEqual(entry.path.name, "modelo-antigo.fornax")
            with patch("features.workspace.main_window.dialog_get_text", return_value=("Novo nome", True)):
                window._on_rename_model()
            entry = window._current_library_entry()
            (copy,) = legacy_copies(entry.path)
            self.assertTrue(copy.name.startswith(entry.path.name))
            self.assertFalse(list(self.models.glob("modelo-antigo*.zip")))

            decisions = {"modelo-antigo": {"import": True, "action": "new"}}
            dialog = SimpleNamespace(exec=lambda: True, get_decisions=lambda: decisions)
            with patch("features.workspace.main_window.ImportModelsDialog", lambda *_args: dialog), \
                    patch("features.workspace.main_window.QMessageBox.information", lambda *_args: None):
                window._dispatch_import_path(str(copy))
            again = open_public_fornax(
                self.models / f"{slugify_model_name('modelo-antigo')}.fornax").document()
            self.assertEqual([item["custom_name"] for item in document_signatures(again)],
                             ["Diretor", "secretaria da escola"])

            window._reload_models_from_disk(select_name="Novo nome")
            self.assertEqual(window._current_library_entry().path, entry.path)
            with patch("features.workspace.main_window.QMessageBox.question",
                       lambda *_args: QMessageBox.StandardButton.Yes):
                window._on_remove_model()
            self.assertFalse(entry.path.exists())
            self.assertEqual(legacy_copies(entry.path), ())


if __name__ == "__main__":
    unittest.main()
