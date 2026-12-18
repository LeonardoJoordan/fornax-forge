"""Tamanho de fonte em pt de verdade (formato 7) sem mudar o texto impresso.

Até o formato 6, as caixas de texto eram desenhadas a 96 por polegada num
canvas de 300: "38" saía com 12,16 pt. Ao abrir um modelo antigo, os tamanhos
são convertidos na memória (core/text_units.py). Estes testes comparam, pixel
a pixel, o desenho antigo (emulado num processo à parte, text_points_cases.py)
com o novo.
"""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

import core.text_layout as text_layout
from core.fornax_container import (
    FULL_MODE, PUBLIC_DOCUMENT_PATH, inspect_fornax, open_public_fornax, save_protected_fornax,
    save_public_fornax, unlock_fornax,
)
from core.fornax_session import FornaxSessionManager
from core.model_document import (
    CURRENT_SCHEMA_VERSION, UnsupportedSchemaError, normalize_model_document, persistent_model_document,
)
from core.text_units import DEFAULT_FONT_SIZE, ORIGINAL_COPY_SUFFIX, format_size, scale_html_points
from core.ui_font import install_ui_font
from test_text_fidelity import editor_text_image
from text_points_cases import (
    box, cases, editor_box_pair, legacy_document, legacy_pipeline, render_pages,
)

HERE = Path(__file__).resolve().parent


def same(image, path):
    stored = QImage(str(path))
    return (not stored.isNull() and stored.convertToFormat(QImage.Format.Format_ARGB32)
            == image.convertToFormat(QImage.Format.Format_ARGB32))


class TextPointsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        install_ui_font(cls.app)
        cls.legacy_folder = TemporaryDirectory()
        environment = {**os.environ, "QT_QPA_PLATFORM": "offscreen",
                       "PYTHONPATH": os.pathsep.join([str(HERE.parent), str(HERE)])}
        subprocess.run([sys.executable, str(HERE / "text_points_cases.py"), cls.legacy_folder.name],
                       check=True, env=environment, cwd=str(HERE.parent), timeout=600,
                       stdout=subprocess.DEVNULL)
        cls.legacy = Path(cls.legacy_folder.name)

    @classmethod
    def tearDownClass(cls):
        cls.legacy_folder.cleanup()

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_old_documents_convert_in_memory_without_touching_the_source(self):
        source = legacy_document()
        before = deepcopy(source)
        document = normalize_model_document(source)
        self.assertEqual(source, before)
        self.assertEqual(document["schema_version"], CURRENT_SCHEMA_VERSION)
        first = document["pages"][0]["boxes"][0]
        self.assertEqual(first["font_size"], 12.16)
        self.assertIn("font-size:16.64pt", first["html"])
        raw = '<p style="margin-top:12px; margin: 10px 0 6px 20px">x</p>'
        self.assertEqual(scale_html_points(raw), '<p style="margin-top:3.84px; margin: 3.2px 0 1.92px 6.4px">x</p>')
        # Normalizar de novo, salvar ou reabrir nunca converte duas vezes.
        self.assertEqual(normalize_model_document(document), document)
        self.assertEqual(normalize_model_document(persistent_model_document(document)), document)

    def test_box_without_size_used_sixteen_in_the_old_scale(self):
        document = legacy_document()
        del document["pages"][0]["boxes"][2]["font_size"]
        converted = normalize_model_document(document)["pages"][0]["boxes"][2]
        self.assertEqual(converted["font_size"], 5.12)

    def test_converted_text_and_bundled_examples_are_identical_pixel_by_pixel(self):
        """Inclui o texto corrido em várias folhas e o organograma."""
        checked = 0
        for name, _old, new, values, provider in cases():
            for index, image in enumerate(render_pages(new, values, provider)):
                with self.subTest(case=name, page=index + 1):
                    self.assertTrue(same(image, self.legacy / f"{name}-{index}.png"))
                checked += 1
            self.assertFalse((self.legacy / f"{name}-{index + 1}.png").exists(), name)
        self.assertGreaterEqual(checked, 6)

    def test_paragraph_margins_in_hand_written_html_stay_within_half_a_qt_pixel(self):
        """Margens em px diferentes de zero: o Qt só guarda inteiros.

        A 300 por polegada, cada px do Qt vale 3,125 pixels do canvas; uma
        margem antiga de 12 vira 3,84 e o Qt usa 4 (12,5 em vez de 12). Só
        acontece em HTML escrito à mão ou colado em versões antigas: o editor
        grava 0, e o espaço entre parágrafos é calculado com decimais.
        """
        html = ('<p>Padrão</p><h2>Título</h2><p style="margin-top:12px; margin-bottom:7px">Explícito</p>'
                '<p style="margin: 10px 0 6px 0">Abreviado</p><p>Fim</p>')
        old = {"font_size": 38, "html": html, "w": 1000, "rich_text_version": 1, "font_family": "Inter 18pt"}
        new = normalize_model_document(self.single_box(old))["pages"][0]["boxes"][0]

        def tops(data):
            doc = text_layout.build_document(data, data["html"])
            doc.size()
            block, result = doc.begin(), []
            while block.isValid():
                result.append(block.layout().position().y())
                block = block.next()
            return result

        with legacy_pipeline():
            expected = tops(old)
        actual = tops(new)
        self.assertEqual(len(actual), len(expected))
        for index, (before, after) in enumerate(zip(expected, actual)):
            # Até meio px do Qt por margem, acumulado bloco a bloco.
            self.assertLessEqual(abs(after - before), 1.57 * 2 * index, index)

    def single_box(self, data):
        document = legacy_document()
        page = document["pages"][0]
        page["boxes"] = [box("text:1", 40, data["html"], font_size=data["font_size"], w=data["w"])]
        page["layer_order"] = ["text:1"]
        return document

    def test_editor_draws_the_converted_text_like_before(self):
        self.assertTrue(same(editor_text_image(editor_box_pair()[1], 1200, 900), self.legacy / "editor.png"))

    def test_newer_formats_are_refused(self):
        document = normalize_model_document(legacy_document())
        document["schema_version"] = CURRENT_SCHEMA_VERSION + 1
        with self.assertRaises(UnsupportedSchemaError):
            normalize_model_document(document)

    def test_saved_with_version_is_in_the_file_but_not_in_the_document(self):
        from core.version import APP_VERSION
        path = self.root / "modelo.fornax"
        save_public_fornax(legacy_document(), path)
        with zipfile.ZipFile(path) as package:
            stored = json.loads(package.read(PUBLIC_DOCUMENT_PATH))
        self.assertEqual(stored["saved_with_version"], APP_VERSION)
        self.assertEqual(stored["schema_version"], CURRENT_SCHEMA_VERSION)
        opened = open_public_fornax(path)
        self.assertNotIn("saved_with_version", opened.document())
        self.assertEqual(opened.document(), persistent_model_document(legacy_document()))

    def old_package(self, path, *, password=None):
        """Grava um .fornax como as versões anteriores (formato 4, escala antiga)."""
        with patch("core.model_document.upgrade_text_points"), \
                patch("core.model_document.CURRENT_SCHEMA_VERSION", 4):
            if password:
                save_protected_fornax(legacy_document(), path, password, mode=FULL_MODE)
            else:
                save_public_fornax(legacy_document(), path)
        return path.read_bytes()

    def test_first_save_keeps_the_original_once(self):
        for protected in (False, True):
            with self.subTest(protected=protected):
                path = self.root / ("protegido.fornax" if protected else "publico.fornax")
                original = self.old_package(path, password="senha-de-teste" if protected else None)
                sessions = FornaxSessionManager()
                self.addCleanup(sessions.close)
                if protected:
                    sessions.unlock(path, "senha-de-teste")
                    self.assertEqual(unlock_fornax(path, "senha-de-teste").source_schema_version, 4)
                else:
                    sessions.select(path)
                    self.assertEqual(open_public_fornax(path).source_schema_version, 4)
                copy = path.with_name(path.name + ORIGINAL_COPY_SUFFIX)
                document = sessions.document(path)
                self.assertEqual(document["pages"][0]["boxes"][0]["font_size"], 12.16)
                sessions.save(document, path=path)
                self.assertEqual(copy.read_bytes(), original)
                self.assertEqual(inspect_fornax(path).model_id, inspect_fornax(copy).model_id)
                document["name"] = "Outro nome"
                sessions.save(document, path=path)
                self.assertEqual(copy.read_bytes(), original)
                sessions.close()

    def test_raising_protection_never_leaves_an_open_copy_beside_the_model(self):
        """A mesma regra do .bak: nada aberto ou com a senha antiga ao lado."""
        path = self.root / "sobe.fornax"
        copy = path.with_name(path.name + ORIGINAL_COPY_SUFFIX)
        self.old_package(path)
        # Proteger na primeira gravação: a cópia aberta não é criada.
        save_protected_fornax(normalize_model_document(legacy_document()), path, "senha-de-teste",
                              mode=FULL_MODE, original_schema_version=4)
        self.assertFalse(copy.exists())
        # Uma cópia aberta existente some quando a proteção aumenta.
        other = self.root / "depois.fornax"
        other_copy = other.with_name(other.name + ORIGINAL_COPY_SUFFIX)
        self.old_package(other)
        save_public_fornax(normalize_model_document(legacy_document()), other, original_schema_version=4)
        self.assertTrue(other_copy.exists())
        save_protected_fornax(normalize_model_document(legacy_document()), other, "senha-de-teste",
                              mode=FULL_MODE)
        self.assertFalse(other_copy.exists())

    def test_password_change_removes_a_copy_with_the_old_password(self):
        from core.fornax_container import reencrypt_fornax
        path = self.root / "senha.fornax"
        self.old_package(path, password="senha-antiga")
        sessions = FornaxSessionManager()
        self.addCleanup(sessions.close)
        sessions.unlock(path, "senha-antiga")
        sessions.save(sessions.document(path), path=path)
        copy = path.with_name(path.name + ORIGINAL_COPY_SUFFIX)
        self.assertTrue(copy.exists())
        sessions.close()
        reencrypt_fornax(path, "senha-antiga", path, "senha-nova")
        self.assertFalse(copy.exists())

    def test_current_files_do_not_get_a_copy(self):
        path = self.root / "atual.fornax"
        save_public_fornax(normalize_model_document(legacy_document()), path)
        sessions = FornaxSessionManager()
        self.addCleanup(sessions.close)
        sessions.select(path)
        sessions.save(sessions.document(path), path=path)
        self.assertFalse(path.with_name(path.name + ORIGINAL_COPY_SUFFIX).exists())

    def test_command_line_save_keeps_the_original(self):
        from features.cli.models import load_model
        from features.cli.saving import save_document
        path = self.root / "linha.fornax"
        original = self.old_package(path)
        model = load_model(str(path))
        self.addCleanup(model.close)
        self.assertEqual(model.source_schema_version, 4)
        save_document(model.document, path, model=model)
        self.assertEqual(path.with_name(path.name + ORIGINAL_COPY_SUFFIX).read_bytes(), original)

    def test_new_text_boxes_use_twelve_points(self):
        from core.text_state import TextState
        from core.starter_templates import blank_model_document
        from core.model_types import LONG_TEXT
        self.assertEqual(TextState().font_size, DEFAULT_FONT_SIZE)
        self.assertEqual(DEFAULT_FONT_SIZE, 12.0)
        blank = blank_model_document(LONG_TEXT)
        self.assertEqual(blank["schema_version"], CURRENT_SCHEMA_VERSION)
        self.assertEqual(blank["pages"][0]["boxes"][0]["font_size"], 12.0)

    def test_size_field_steps_half_points_and_keeps_typed_decimals(self):
        from core.custom_widgets import FontSizeSpinBox
        spin = FontSizeSpinBox()
        spin.setValue(12)
        self.assertEqual(spin.text(), "12")
        spin.stepBy(1)
        self.assertEqual(spin.value(), 12.5)
        spin.lineEdit().setText("12,16")
        spin.interpretText()
        self.assertEqual(spin.value(), 12.16)
        self.assertEqual(spin.textFromValue(12.16).replace(",", "."), "12.16")
        self.assertEqual(format_size(12.16), "12,16")
        self.assertEqual(format_size(12.0), "12")


if __name__ == "__main__":
    unittest.main()
