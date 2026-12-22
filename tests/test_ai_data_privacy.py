"""Modo sem dados pessoais: nenhum valor da tabela chega ao assistente de IA."""

import base64
import json
import os
import unittest
from unittest.mock import patch

from PySide6.QtGui import QColor, QImage

from core.data_privacy import (
    ENVIRONMENT_KEY, SETTING_KEY, mask_html, mask_row, mask_text, set_table_hidden, summarize_columns, table_hidden,
)
from features.workspace.live_control import LongTask

import test_ai_control
from test_ai_control import BIRTHDAY, Base, run_cli

PEOPLE = [{"nome": "Maria Aparecida Figueiredo", "cargo": "Coordenadora"}, {"nome": "Caio", "cargo": "Zelador"},
          {"nome": "", "cargo": "Analista"}]
SECRETS = ("Maria", "Aparecida", "Figueiredo", "Coordenadora", "Caio", "Zelador")


class MaskTest(unittest.TestCase):
    def test_letters_and_digits_change_but_the_size_stays(self):
        self.assertEqual(mask_text("Maria D'Ávila 12/03"), "Xxxxx X'Xxxxx 00/00")
        self.assertEqual(mask_text(None), "")

    def test_formatting_survives_and_entities_do_not_leak(self):
        self.assertEqual(mask_html("<b>Ana</b> &amp; Bia"), "<b>Xxx</b> &amp; Xxx")
        self.assertEqual(mask_html('<span style="color:#aa0000">São</span>'), '<span style="color:#aa0000">Xxx</span>')

    def test_row_keeps_internal_keys_and_drops_photos(self):
        row = {"nome": "Ana", "foto": "ana.png", "__bloco": "Direção", "modelo": "cracha"}
        self.assertEqual(mask_row(row, {"foto"}),
                         {"nome": "Xxx", "foto": "", "__bloco": "Direção", "modelo": "cracha"})

    def test_summary_describes_without_showing(self):
        rows = [(1, {"nome": "Ana Souza", "nota": "9,5", "data": "10/12/2026"}),
                (2, {"nome": "Bia", "nota": "7", "data": "1/2/2026"}), (3, {"nome": "", "nota": "10", "data": ""})]
        name, grade, date = summarize_columns(["nome", "nota", "data"], rows)
        self.assertEqual((name["preenchidas"], name["vazias"], name["linhas_vazias"]), (2, 1, [3]))
        self.assertEqual((name["maior"], name["menor"]), ({"linha": 1, "letras": 9}, {"linha": 2, "letras": 3}))
        self.assertEqual([column["tipo"] for column in (name, grade, date)], ["texto", "numero", "data"])
        self.assertNotIn("Ana", json.dumps([name, grade, date]))


class SwitchTest(Base):
    def test_person_or_request_can_hide_but_a_request_cannot_show(self):
        self.assertFalse(table_hidden(self.settings))
        self.assertTrue(table_hidden(self.settings, requested=True))
        set_table_hidden(self.settings, True)
        self.assertTrue(table_hidden(self.settings, requested=False))
        set_table_hidden(self.settings, False)
        for value, hidden in (("1", True), ("sim", True), ("0", False), ("não", False), ("", False)):
            with patch.dict(os.environ, {ENVIRONMENT_KEY: value}):
                self.assertEqual(table_hidden(self.settings), hidden, value)


class HiddenCommandsTest(Base):
    def assertNoSecrets(self, reply):
        text = json.dumps(reply, ensure_ascii=False)
        for secret in SECRETS:
            self.assertNotIn(secret, text)

    def setUp(self):
        super().setUp()
        self.settings.setValue(SETTING_KEY, True)
        self.rows = json.dumps(PEOPLE)

    def test_check_preview_and_worst_cases(self):
        code, report = run_cli("conferir", BIRTHDAY, "--dados", self.rows)
        self.assertEqual((code, report["dados_escondidos"]), (0, True), report)
        self.assertNoSecrets(report)
        # Com as mesmas letras trocadas, a prévia escondida de dois nomes do mesmo desenho é igual.
        images = []
        for name in ("Caio", "Beto"):
            output = self.root / f"{len(images)}.png"
            code, reply = run_cli("previa", BIRTHDAY, "--saida", output, "--dados",
                                  json.dumps([{"nome": name, "cargo": "Diretor"}]))
            self.assertEqual(code, 0, reply)
            images.append(QImage(str(output)))
        self.assertEqual(images[0], images[1])
        self.settings.setValue(SETTING_KEY, False)
        run_cli("previa", BIRTHDAY, "--saida", self.root / "aberta.png", "--dados",
                json.dumps([{"nome": "Caio", "cargo": "Diretor"}]))
        self.assertNotEqual(QImage(str(self.root / "aberta.png")), images[0])

    def test_generation_makes_the_real_files_and_hides_their_names(self):
        output = self.root / "saida"
        output.mkdir()
        code, reply = run_cli("gerar", BIRTHDAY, "--dados", json.dumps(PEOPLE[:2]), "--saida", output,
                              "--formato", "png", "--padrao", "{nome}")
        self.assertEqual(code, 0, reply)
        self.assertNoSecrets(reply)
        self.assertEqual((reply["arquivos"], reply["quantidade_de_arquivos"]), ([], 2))
        names = " ".join(path.name for path in output.rglob("*.png"))
        self.assertIn("Caio", names)
        self.assertIn("Aparecida", names)

    def test_option_hides_without_the_preference(self):
        self.settings.setValue(SETTING_KEY, False)
        _code, reply = run_cli("--ocultar-dados", "conferir", BIRTHDAY, "--dados", self.rows)
        self.assertTrue(reply["dados_escondidos"])
        _code, reply = run_cli("conferir", BIRTHDAY, "--dados", self.rows)
        self.assertNotIn("dados_escondidos", reply)


class HiddenLiveTest(Base):
    window = test_ai_control.LiveControlTest.window

    def ask(self, window, **request):
        reply = window.live_control.handle_line(json.dumps(request).encode())
        if isinstance(reply, LongTask):
            reply = {"ok": True, **reply.result()}
        return reply

    def test_the_open_program_answers_without_values(self):
        window = self.window()
        window._discard_without_prompt = True
        self.assertTrue(self.ask(window, acao="planilha_definir", linhas=PEOPLE)["ok"])
        self.assertIn("Caio", json.dumps(self.ask(window, acao="planilha_ler")))
        window._hide_table_action.setChecked(True)
        self.assertTrue(self.settings.value(SETTING_KEY, type=bool))
        window.log_panel.append("Gerado: Caio.png")
        for action in ("planilha_ler", "planilha_resumo", "estado", "conferir"):
            reply = self.ask(window, acao=action, mensagens=50)
            with self.subTest(acao=action):
                self.assertTrue(reply["ok"], reply)
                text = json.dumps(reply, ensure_ascii=False)
                for secret in SECRETS:
                    self.assertNotIn(secret, text)
        reply = self.ask(window, acao="planilha_ler")
        self.assertEqual((reply["dados_escondidos"], reply["total"]), (True, 3))
        window._hide_table_action.setChecked(False)
        self.assertIn("Caio", json.dumps(self.ask(window, acao="planilha_ler")))

    def test_the_screenshot_covers_table_preview_and_log(self):
        window = self.window()
        window._discard_without_prompt = True
        window.resize(1300, 850)
        window.show()
        self.app.processEvents()

        def shot(name):
            self.ask(window, acao="planilha_definir", linhas=[{"nome": name, "cargo": "Diretor"}])
            window.log_panel.append(f"Gerado: {name}.png")
            self.app.processEvents()
            reply = self.ask(window, acao="captura", ocultar_dados=True)
            return QImage.fromData(base64.b64decode(reply["png_base64"]))

        first, second = shot("Caio"), shot("Maria Aparecida Figueiredo")
        table = window.table_panel
        center = table.mapTo(window, table.rect().center())
        scale = first.width() / window.width()
        corner = QColor(first.pixel(round((center.x() - table.width() / 3) * scale),
                                    round((center.y() - table.height() / 3) * scale)))
        self.assertEqual(corner.name(), "#30343c")
        self.assertEqual(first, second)

    def test_worst_cases_and_row_preview_of_the_open_table(self):
        window = self.window()
        window._discard_without_prompt = True
        self.ask(window, acao="planilha_definir", linhas=PEOPLE)
        output = self.root / "piores.png"
        reply = self.ask(window, acao="previa", piores=3, saida=str(output))
        self.assertEqual({case["linha"] for case in reply["casos"]}, {1, 2, 3})
        self.assertTrue(output.is_file())
        shown = self.ask(window, acao="previa", linha=2, lado_max=600)
        hidden = self.ask(window, acao="previa", linha=2, lado_max=600, ocultar_dados=True)
        self.assertNotEqual(shown["png_base64"], hidden["png_base64"])
        self.assertEqual(self.ask(window, acao="previa", linha=99)["erro"]["codigo"], "invalid_value")
        self.assertEqual(self.ask(window, acao="previa", piores=0)["erro"]["codigo"], "invalid_value")
        # Nada além do arquivo pedido foi para o disco.
        self.assertFalse([path for path in self.root.rglob("*.png") if path not in (output, self.logo)])


if __name__ == "__main__":
    unittest.main()
