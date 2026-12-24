"""O assistente de IA trabalha com a tabela aberta como a pessoa: vê e usa tudo."""

import json
import unittest

from core.column_summary import summarize_columns
from features.workspace.live_control import LongTask

import test_ai_control
from test_ai_control import Base

PEOPLE = [{"nome": "Maria Aparecida Figueiredo", "cargo": "Coordenadora"}, {"nome": "Caio", "cargo": "Zelador"},
          {"nome": "", "cargo": "Analista"}]


class ColumnSummaryTest(unittest.TestCase):
    def test_summary_shows_sizes_kinds_and_empty_rows(self):
        rows = [(1, {"nome": "Ana Souza", "nota": "9,5", "data": "10/12/2026"}),
                (2, {"nome": "Bia", "nota": "7", "data": "1/2/2026"}), (3, {"nome": "", "nota": "10", "data": ""})]
        name, grade, date = summarize_columns(["nome", "nota", "data"], rows)
        self.assertEqual((name["preenchidas"], name["vazias"], name["linhas_vazias"]), (2, 1, [3]))
        self.assertEqual((name["maior"], name["menor"]), ({"linha": 1, "letras": 9}, {"linha": 2, "letras": 3}))
        self.assertEqual([column["tipo"] for column in (name, grade, date)], ["texto", "numero", "data"])


class OpenTableTest(Base):
    window = test_ai_control.LiveControlTest.window

    def ask(self, window, **request):
        reply = window.live_control.handle_line(json.dumps(request).encode())
        if isinstance(reply, LongTask):
            reply = {"ok": True, **reply.result()}
        return reply

    def filled_window(self):
        window = self.window()
        window._discard_without_prompt = True
        self.assertTrue(self.ask(window, acao="planilha_definir", linhas=PEOPLE)["ok"])
        return window

    def test_the_assistant_reads_the_table_and_the_log(self):
        # A opção que escondia a tabela da IA foi retirada: uma preferência antiga não vale mais.
        self.settings.setValue("privacy/hide_table_from_assistants", True)
        window = self.filled_window()
        reply = self.ask(window, acao="planilha_ler")
        self.assertEqual([row["nome"] for row in reply["linhas"]], [row["nome"] for row in PEOPLE])
        window.log_panel.append("Gerado: Caio.png")
        self.assertIn("Gerado: Caio.png", " ".join(self.ask(window, acao="estado", mensagens=50)["mensagens"]))
        summary = {column["coluna"]: column for column in self.ask(window, acao="planilha_resumo")["resumo"]}
        self.assertEqual((summary["nome"]["preenchidas"], summary["nome"]["linhas_vazias"]), (2, [3]))

    def test_worst_cases_and_row_preview_of_the_open_table(self):
        window = self.filled_window()
        output = self.root / "piores.png"
        reply = self.ask(window, acao="previa", piores=3, saida=str(output))
        self.assertEqual({case["linha"] for case in reply["casos"]}, {1, 2, 3})
        self.assertTrue(output.is_file())
        first, second = (self.ask(window, acao="previa", linha=row, lado_max=600) for row in (1, 2))
        self.assertNotEqual(first["png_base64"], second["png_base64"])
        self.assertEqual(self.ask(window, acao="previa", linha=99)["erro"]["codigo"], "invalid_value")
        self.assertEqual(self.ask(window, acao="previa", piores=0)["erro"]["codigo"], "invalid_value")
        # Nada além do arquivo pedido foi para o disco.
        self.assertFalse([path for path in self.root.rglob("*.png") if path not in (output, self.logo)])


if __name__ == "__main__":
    unittest.main()
