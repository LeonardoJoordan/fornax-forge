"""Linha de comando e motor de geração compartilhado com a interface."""

import contextlib
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from core.organogram import BLOCK_DESTINATION_KEY, DISABLED_ROW_KEY
from features.cli import app as cli
from features.cli.data_files import DataFileError, load_records, model_columns
from features.generator.job import (
    CONFIRM_GENERATION_ITEMS, MAX_COPIES_PER_ROW, MAX_GENERATION_ITEMS, DataRecord,
    GenerationProblem, check_item_count, expand_records, parse_copies,
)

ROOT = Path(__file__).resolve().parents[1]
BIRTHDAY = ROOT / "assets" / "templates" / "models" / "birthday-personnel.fornax"
ORGANOGRAM = ROOT / "assets" / "templates" / "models" / "corporate-organogram.fornax"


def run_cli(*argv):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = cli.main(["--json", "--silencioso", *map(str, argv)])
    return code, json.loads(output.getvalue())


class ExpandRecordsTest(unittest.TestCase):
    def test_copies_follow_spreadsheet_rules(self):
        self.assertEqual(parse_copies(None), 1)
        self.assertEqual(parse_copies(""), 1)
        self.assertEqual(parse_copies(" 3 "), 3)
        self.assertEqual(parse_copies("-2"), 0)
        self.assertEqual(parse_copies("abc"), 1)
        self.assertEqual(parse_copies("1000000000"), MAX_COPIES_PER_ROW)

    def test_batch_size_limits(self):
        check_item_count(CONFIRM_GENERATION_ITEMS)
        with self.assertRaises(GenerationProblem) as confirm:
            check_item_count(CONFIRM_GENERATION_ITEMS + 1)
        self.assertTrue(confirm.exception.needs_confirmation)
        with self.assertRaises(GenerationProblem) as refused:
            check_item_count(MAX_GENERATION_ITEMS + 1)
        self.assertEqual(refused.exception.code, "too_many_items")
        self.assertFalse(refused.exception.needs_confirmation)

    def test_spreadsheet_clamps_copies_on_entry(self):
        from PySide6.QtWidgets import QTableWidgetItem
        from features.spreadsheet.table_panel import RichTableWidget
        QApplication.instance() or QApplication([])
        table = RichTableWidget(2, 2)
        self.addCleanup(table.deleteLater)
        table.setHorizontalHeaderItem(0, QTableWidgetItem("Cópias"))
        table.setHorizontalHeaderItem(1, QTableWidgetItem("nome"))
        limited = []
        table.quantityLimited.connect(lambda row, value: limited.append((row, value)))
        table.setItem(0, 0, QTableWidgetItem("5"))
        table.setItem(1, 0, QTableWidgetItem("90000"))
        table.setItem(1, 1, QTableWidgetItem("90000"))  # outra coluna não é limitada
        self.assertEqual(table.item(0, 0).text(), "5")
        self.assertEqual(table.item(1, 0).text(), str(MAX_COPIES_PER_ROW))
        self.assertEqual(table.item(1, 1).text(), "90000")
        self.assertEqual(limited, [(1, "90000")])

    def test_cards_repeat_copies_and_keep_sources(self):
        records = [
            DataRecord({"nome": "Ana"}, {"nome": ""}, copies=2),
            DataRecord({"nome": "Zé"}, {"nome": "<b>Zé</b>"}, copies=0),
            DataRecord({"nome": "Bia"}, {"nome": "<i>Bia</i>"}, copies=1,
                       signature_visibility={"sig": False}),
        ]
        plain, rich, sources = expand_records(records, "cartao", organogram=False)
        self.assertEqual([row["nome"] for row in plain], ["Ana", "Ana", "Bia"])
        self.assertEqual(sources, [0, 0, 2])
        # Rico vazio usa o texto simples, como na planilha.
        self.assertEqual(rich[0]["nome"], "Ana")
        self.assertEqual(rich[2]["nome"], "<i>Bia</i>")
        self.assertEqual(plain[0]["modelo"], "cartao")
        self.assertEqual(plain[2]["__signature_visibility__"], {"sig": False})
        self.assertIsNot(plain[0], plain[1])

    def test_organogram_keeps_one_position_per_record(self):
        records = [DataRecord({"nome": "Ana"}, {}, copies=3, block="Diretoria"),
                   DataRecord({"nome": "Zé"}, {}, copies=0, block="")]
        plain, _rich, sources = expand_records(records, "quadro", organogram=True)
        self.assertEqual(len(plain), 2)
        self.assertEqual(sources, [0, 1])
        self.assertEqual(plain[0][BLOCK_DESTINATION_KEY], "Diretoria")
        self.assertTrue(plain[1][DISABLED_ROW_KEY])


class DataFilesTest(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.root = Path(self.temporary.name)
        from core.fornax_container import open_public_fornax
        self.document = open_public_fornax(BIRTHDAY).document()
        self.document["placeholders"] = ["nome", "cargo"]

    def tearDown(self):
        self.temporary.cleanup()

    def write(self, name, content, encoding="utf-8"):
        path = self.root / name
        path.write_text(content, encoding=encoding)
        return path

    def test_excel_style_csv_with_semicolons_and_windows_encoding(self):
        path = self.write("dados.csv", "Nome;Cargo;Cópias;Extra\nJoão & Maria;<b>Chefe</b>;2;x\n",
                          encoding="cp1252")
        loaded = load_records(path, self.document)
        record = loaded.records[0]
        self.assertEqual(record.values_plain, {"nome": "João & Maria", "cargo": "<b>Chefe</b>"})
        # Texto vindo de arquivo é sempre literal: nada vira formatação.
        self.assertEqual(record.values_rich["cargo"], "<span>&lt;b&gt;Chefe&lt;/b&gt;</span>")
        self.assertEqual(record.values_rich["nome"], "<span>João &amp; Maria</span>")
        self.assertEqual(record.copies, 2)
        self.assertTrue(any("Extra" in warning for warning in loaded.warnings))

    def test_copies_above_row_limit_are_reported(self):
        path = self.write("muitas.csv", "nome,Cópias\nAna,50000\n")
        loaded = load_records(path, self.document)
        self.assertEqual(loaded.records[0].copies, MAX_COPIES_PER_ROW)
        self.assertTrue(any("50000" in warning for warning in loaded.warnings))

    def test_copies_column_only_in_cards(self):
        from core.model_types import LONG_TEXT, ORGANOGRAM
        path = self.write("copias.csv", "nome,Cópias\nAna,3\n")
        for kind in (LONG_TEXT, ORGANOGRAM):
            with self.subTest(kind=kind):
                document = {**self.document, "model_type": kind}
                with patch("features.cli.data_files.model_type", return_value=kind):
                    self.assertNotIn("copies", [c.kind for c in model_columns(document)])
                    loaded = load_records(path, document)
                self.assertEqual(loaded.records[0].copies, 1)
                self.assertTrue(any("Cópias" in warning for warning in loaded.warnings))

    def test_missing_fields_are_reported_and_json_is_accepted(self):
        path = self.write("dados.json", json.dumps({"linhas": [{"nome": "Ana", "Cópias": 1}]}))
        loaded = load_records(path, self.document)
        self.assertEqual(loaded.records[0].values_plain, {"nome": "Ana"})
        self.assertTrue(any("cargo" in warning for warning in loaded.warnings))

    def test_signature_columns_require_boolean_values(self):
        document = self.document
        signatures = [{"signature_id": "sig-1", "custom_name": "Diretor", "path": "a.png"}]
        patcher = patch("features.cli.data_files.document_signatures", return_value=signatures)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.assertEqual([column.kind for column in model_columns(document)],
                         ["copies", "signature", "text", "text"])
        ok = self.write("ok.csv", "nome,Diretor\nAna,FALSE\nBia,\n")
        records = load_records(ok, document).records
        self.assertEqual(records[0].signature_visibility, {"sig-1": False})
        self.assertEqual(records[1].signature_visibility, {"sig-1": False})
        self.assertEqual(load_records(self.write("none.csv", "nome\nAna\n"), document)
                         .records[0].signature_visibility, {"sig-1": True})
        with self.assertRaises(DataFileError):
            load_records(self.write("bad.csv", "nome,Diretor\nAna,talvez\n"), document)


class CommandLineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        patcher = patch("core.settings.get_app_settings", return_value=self.settings)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.data = self.root / "dados.csv"
        self.data.write_text("nome;cargo;data;Cópias\nAna;Analista;12 de março;2\n", encoding="utf-8")

    def tearDown(self):
        self.temporary.cleanup()

    def test_inspect_describes_columns_layers_and_output(self):
        code, result = run_cli("inspecionar", BIRTHDAY)
        self.assertEqual(code, 0)
        self.assertTrue(result["ok"])
        self.assertEqual([c["name"] for c in result["colunas_de_dados"]], ["Cópias", "cargo", "nome", "data"])
        self.assertEqual(result["tamanho_mm"], [148.0, 105.0])
        layers = result["paginas"][0]["camadas"]
        self.assertIn("nome", {field for layer in layers for field in layer.get("campos", [])})

    def test_generate_png_cards_from_csv(self):
        code, result = run_cli("gerar", BIRTHDAY, "--dados", self.data, "--saida", self.root / "out",
                               "--formato", "png", "--padrao", "{nome} - {cargo}")
        self.assertEqual(code, 0, result)
        names = sorted(Path(path).name for path in result["arquivos"])
        self.assertEqual(names, ["Ana - Analista.png", "Ana - Analista_01.png"])
        self.assertFalse(QImage(result["arquivos"][0]).isNull())

    def test_refusal_while_planning_returns_the_error_instead_of_waiting(self):
        from PySide6.QtCore import QEventLoop
        # Pouca memória livre: a geração é recusada antes de começar.
        with (patch("core.performance.available_memory_bytes", return_value=1024**2),
              patch.object(QEventLoop, "exec", side_effect=AssertionError("Esperou um sinal que já passou"))):
            code, result = run_cli("gerar", BIRTHDAY, "--dados", self.data, "--saida", self.root / "out",
                                   "--formato", "png")
        self.assertNotEqual(code, 0)
        self.assertFalse(result["ok"])
        self.assertIn("Falta memória livre", json.dumps(result, ensure_ascii=False))

    def test_generation_threads_finish_before_the_command_returns(self):
        # Com imposição, o gerenciador avisa o fim antes de as threads saírem
        # de run(); o processo fechava com elas rodando (código 134).
        from features.generator import job
        original, started = job.prepare_generation, []

        def recording(request, **kwargs):
            result = original(request, **kwargs)
            started.append(result.worker)
            return result

        layout = dict(layout_mode="auto", enabled=True, paper=[210, 297], auto_orientation=True,
                      target_size_mm=[148, 105], margin_enabled=False, margin_value=3, crop_marks=False,
                      positioned=False, offset_mm=[0, 0], overlap_mm=0, dpi=300)
        import time
        from features.generator import workers
        slow = {}
        for name in ("PageRenderWorker", "DirectRenderWorker"):
            cls = getattr(workers, name)

            def run(self, _original=cls.run):
                _original(self)
                time.sleep(0.3)  # sai de run() depois de avisar o fim do último item
            slow[name] = patch.object(cls, "run", run)
        with (patch.object(job, "prepare_generation", side_effect=recording),
              patch.object(job, "stored_tiling_settings", return_value=layout),
              slow["PageRenderWorker"], slow["DirectRenderWorker"]):
            code, result = run_cli("gerar", BIRTHDAY, "--dados", self.data, "--saida", self.root / "out",
                                   "--formato", "png")
        self.assertEqual(code, 0, result)
        image = QImage(result["arquivos"][0])
        self.assertEqual(sorted((image.width(), image.height())), [2480, 3508])
        manager = started[0]
        threads = [*manager.workers, getattr(manager, "assembler_worker", None)]
        self.assertTrue(threads)
        self.assertFalse([thread for thread in threads if thread is not None and thread.isRunning()])

    def test_dry_run_and_item_limit_do_not_create_files(self):
        code, result = run_cli("gerar", BIRTHDAY, "--dados", self.data, "--saida", self.root / "out",
                               "--simular")
        self.assertEqual((code, result["itens"]), (0, 2))
        code, result = run_cli("gerar", BIRTHDAY, "--dados", self.data, "--saida", self.root / "out",
                               "--max-itens", "1")
        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertEqual(result["erro"]["codigo"], "too_many_items")
        self.assertFalse((self.root / "out").exists())

    def test_preview_writes_png_for_a_data_row(self):
        target = self.root / "previa.png"
        code, result = run_cli("previa", BIRTHDAY, "--dados", self.data, "--saida", target,
                               "--lado-max", "400")
        self.assertEqual(code, 0, result)
        image = QImage(str(target))
        self.assertEqual(max(image.width(), image.height()), 400)

    def test_organogram_requires_image_folder_with_cli_hint(self):
        data = self.root / "org.csv"
        data.write_text("Bloco,nome\ndiretor_geral,Ana\n", encoding="utf-8")
        code, result = run_cli("gerar", ORGANOGRAM, "--dados", data, "--saida", self.root / "out")
        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertEqual(result["erro"]["codigo"], "dynamic_image_dir_missing")
        self.assertIn("--pasta-imagens", result["erro"]["mensagem"])

    def test_fully_protected_model_needs_password_from_environment(self):
        from core.fornax_container import FULL_MODE, open_public_fornax, save_protected_fornax
        opened = open_public_fornax(BIRTHDAY)
        protected = self.root / "protegido.fornax"
        save_protected_fornax(opened.document(), protected, "senha-de-teste-1", mode=FULL_MODE,
                              asset_provider=opened.asset)
        code, result = run_cli("inspecionar", protected)
        self.assertEqual((code, result["erro"]["codigo"]), (cli.EXIT_PASSWORD, "password_required"))
        with patch.dict(os.environ, {"FORNAX_TESTE_SENHA": "senha-de-teste-1"}):
            code, result = run_cli("inspecionar", protected, "--senha-env", "FORNAX_TESTE_SENHA")
        self.assertEqual(code, 0, result)
        self.assertTrue(result["modelo"]["desbloqueado"])

    def test_command_catalog_and_main_dispatch(self):
        code, result = run_cli("comandos")
        self.assertEqual(code, 0)
        # "mcp" é o servidor de protocolo, não um comando de resposta única.
        self.assertEqual({c["comando"] for c in result["comandos"]}, set(cli.COMMANDS) - {"mcp"})
        self.assertIn("adicionar_texto", result["operacoes_de_edicao"])
        self.assertTrue(cli.is_cli_invocation(["main.py", "gerar"]))
        self.assertTrue(cli.is_cli_invocation(["main.py", "--json", "listar"]))
        # A ajuda abria a janela do programa.
        self.assertTrue(cli.is_cli_invocation(["main.py", "--help"]))
        self.assertTrue(cli.is_cli_invocation(["main.py", "-h"]))
        self.assertFalse(cli.is_cli_invocation(["main.py"]))
        self.assertFalse(cli.is_cli_invocation(["main.py", "modelo.fornax"]))


if __name__ == "__main__":
    unittest.main()
