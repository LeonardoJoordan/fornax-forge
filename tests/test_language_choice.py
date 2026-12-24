"""Idioma da primeira abertura, escolha do instalador e textos dos exemplos."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from core import i18n
from core.model_document import validate_model_document
from core.resources import PROJECT_ROOT
from core.starter_templates import (blank_model_document, model_from_starter, organogram_from_starter,
                                    starter_catalog)
from core.starter_texts import _plain
from core.initial_library import ensure_initial_library
from core.fornax_container import open_public_fornax
from features.tutorial.first_steps import ARTWORK, artwork


class LanguageCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.settings = QSettings(str(self.folder / "idioma.ini"), QSettings.Format.IniFormat)
        self.addCleanup(self.select, "pt_BR")

    def select(self, locale):
        self.settings.setValue("language/locale", locale)
        self.assertEqual(i18n.initialize_i18n(self.app, self.settings), locale)


class FirstOpeningTest(LanguageCase):
    def test_follows_the_language_of_the_computer(self):
        for languages, expected in ((["pt-Latn-BR", "pt-BR"], "pt_BR"), (["pt-PT"], "pt_BR"),
                                    (["en-GB"], "en_US"), (["es-MX", "en-US"], "es_ES"),
                                    (["es_419"], "es_ES")):
            with self.subTest(languages=languages):
                self.assertEqual(i18n.system_locale(languages), expected)

    def test_other_languages_open_in_english(self):
        for languages in (["fr-FR", "fr"], ["de"], ["ja-JP"], ["C"], []):
            with self.subTest(languages=languages):
                self.assertEqual(i18n.system_locale(languages), "en_US")

    def test_program_choice_then_installer_then_computer(self):
        choice = self.folder / "instalacao.ini"
        with patch.object(i18n, "INSTALLER_CHOICE", choice), patch.object(i18n, "system_locale", lambda: "en_US"):
            self.assertEqual(i18n.preferred_locale(self.settings), "en_US")
            choice.write_text("[instalacao]\nidioma=es_ES\n", encoding="utf-8")
            self.assertEqual(i18n.preferred_locale(self.settings), "es_ES")
            self.settings.setValue("language/locale", "pt_BR")
            self.assertEqual(i18n.preferred_locale(self.settings), "pt_BR")
            self.settings.setValue("language/locale", "xx_XX")
            choice.write_text("[instalacao]\nidioma=klingon\n", encoding="utf-8")
            self.assertEqual(i18n.preferred_locale(self.settings), "en_US")

    def test_installer_offers_the_same_languages_with_english_as_fallback(self):
        installer = (PROJECT_ROOT / "instalador.iss").read_text(encoding="utf-8")
        section = installer.split("\n[Languages]\n")[1].split("\n[")[0]
        names = re.findall(r'^Name: "(\w+)"', section, re.M)
        self.assertEqual(names[0], i18n.FALLBACK_LOCALE)
        self.assertCountEqual(names, [code for code, _name in i18n.SUPPORTED_LANGUAGES])
        self.assertIn('Filename: "{app}\\instalacao.ini"; Section: "instalacao"; Key: "idioma"; String: "{language}"',
                      installer)
        messages = re.findall(r"^(\w\w_\w\w)\.(\w+)=.+$", installer, re.M)
        for name in names:
            self.assertCountEqual({key for _locale, key in messages},
                                  [key for locale, key in messages if locale == name])


class StarterTextsTest(LanguageCase):
    PORTUGUESE = re.compile(r"[ãõ]|\b(?:nome|setor|funcao|data|cargo|convidado|equipe|fundo|linha)\b", re.I)

    def documents(self, locale):
        self.select(locale)
        return {template.id: model_from_starter(template)[0] for template in starter_catalog("model")}

    def test_every_text_layer_and_field_is_translated(self):
        portuguese = self.documents("pt_BR")
        pages = [page for document in portuguese.values()
                 for page in (*document["pages"], *filter(None, [document.get("organogram")]))]
        for locale in ("en_US", "es_ES"):
            table = json.loads((PROJECT_ROOT / "assets" / "templates" / "texts" / f"{locale}.json")
                               .read_text(encoding="utf-8"))
            for page in pages:
                for box in page["boxes"]:
                    for run in re.findall(r">([^<]+)<", box["html"].partition("<body")[2]):
                        text = run.strip()
                        own_name = re.fullmatch(r"(\{\w+\}|[A-Z ÁÉÍ]+|Fornax Corporation|[\w@.]+\.com)?", text)
                        if text and not own_name:
                            self.assertIn(text, table["texts"], locale)
            for document in self.documents(locale).values():
                blob = json.dumps(document, ensure_ascii=False)
                blob = blob.replace("Avenida das Constelações", "")
                self.assertIsNone(self.PORTUGUESE.search(blob) if locale == "en_US" else None)

    def test_translated_documents_are_valid_and_keep_the_drawing(self):
        portuguese = self.documents("pt_BR")
        for locale in ("en_US", "es_ES"):
            for identity, document in self.documents(locale).items():
                with self.subTest(locale=locale, model=identity):
                    validate_model_document(document)
                    original = portuguese[identity]
                    for page, before in zip(document["pages"], original["pages"], strict=True):
                        for kind in ("boxes", "images", "shapes"):
                            self.assertEqual([(i["x"], i["y"], i["object_id"]) for i in page[kind]],
                                             [(i["x"], i["y"], i["object_id"]) for i in before[kind]])
                        for box in page["boxes"]:
                            self.assertEqual(box["id"], _plain(box["html"]))
                    self.assertCountEqual(document["placeholders"],
                                          {name for page in document["pages"] for name in page["field_ids"]})
        # O truque de gênero do português não faz sentido nos outros idiomas.
        self.assertIn("artigo", portuguese["internship-certificate"]["placeholders"])
        self.assertNotIn("artigo", self.documents("en_US")["internship-certificate"]["placeholders"])

    def test_organogram_blocks_and_connections_are_translated(self):
        base = blank_model_document("cards")
        base.pop("model_type", None)
        for locale, title, leader in (("pt_BR", "SETORES E EQUIPES", "Responsável geral"),
                                      ("en_US", "DEPARTMENTS AND TEAMS", "General leader"),
                                      ("es_ES", "SECTORES Y EQUIPOS", "Responsable general")):
            self.select(locale)
            template = next(item for item in starter_catalog("organogram") if item.id == "sectors-teams")
            board = organogram_from_starter(base, template)["organogram"]
            self.assertEqual(board["boxes"][0]["id"], title)
            self.assertEqual(board["groups"][0]["name"], leader)
            self.assertEqual(len(board["connections"]), 6)

    def test_first_model_of_the_library_follows_the_language(self):
        for locale, name, file_name in (
                ("pt_BR", "Cartão de aniversário de pessoal", "cartao_de_aniversario_de_pessoal"),
                ("en_US", "Personnel birthday card", "personnel_birthday_card")):
            self.select(locale)
            library = self.folder / locale / "models"
            library.mkdir(parents=True)
            self.assertTrue(ensure_initial_library(library))
            opened = open_public_fornax(library / f"{file_name}.fornax")
            self.assertEqual(opened.document()["name"], name)

    def test_tutorial_invitation_has_one_drawing_for_each_language(self):
        seen = set()
        for locale in ("pt_BR", "en_US", "es_ES"):
            self.select(locale)
            picture = QImage(str(artwork()))
            self.assertEqual(picture.size(), QImage(str(ARTWORK)).size())
            seen.add(artwork())
        self.assertEqual(len(seen), 3)


if __name__ == "__main__":
    unittest.main()
