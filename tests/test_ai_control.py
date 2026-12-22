"""Controle por IA: edição de modelos, comandos novos, servidor MCP e programa aberto."""

import contextlib
import io
import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from core.fornax_container import (
    FULL_MODE, PUBLIC_MODE, SIGNATURES_MODE, inspect_fornax, open_public_fornax, save_protected_fornax,
)
from core.ui_font import install_ui_font
from features.cli import app as cli
from features.cli.editing import EditError, apply_operations
from features.cli.mcp_server import McpServer

ROOT = Path(__file__).resolve().parents[1]
BIRTHDAY = ROOT / "assets" / "templates" / "models" / "birthday-personnel.fornax"


def run_cli(*argv, stdin=None):
    output = io.StringIO()
    with contextlib.redirect_stdout(output), patch("sys.stdin", io.StringIO(stdin or "")):
        code = cli.main(["--json", "--silencioso", *map(str, argv)])
    return code, json.loads(output.getvalue())


def birthday_document():
    return open_public_fornax(BIRTHDAY).document()


def layer(document, object_id, page=0):
    page_data = document["pages"][page]
    for collection in ("boxes", "images", "shapes", "tables", "signatures"):
        for item in page_data.get(collection, []):
            if item.get("object_id") == object_id:
                return item
    return None


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        install_ui_font(cls.app)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(patch("core.paths._data_home", return_value=self.root / "data"))
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.enterContext(patch("core.settings.get_app_settings", return_value=self.settings))
        self.logo = self.root / "logo.png"
        image = QImage(300, 150, QImage.Format.Format_RGB32)
        image.fill(QColor("#3366aa"))
        image.save(str(self.logo))


class EditingOperationsTest(Base):
    def test_layers_are_created_in_mm_with_fields_and_order(self):
        document, report, files = apply_operations(birthday_document(), [
            {"op": "adicionar_texto", "texto": "Setor: {setor}", "x_mm": 10, "y_mm": 20,
             "largura_mm": 50, "tamanho": 20, "negrito": True, "cor": "#ff0000", "nome": "Setor"},
            {"op": "adicionar_forma", "forma": "elipse", "x_mm": 5, "y_mm": 5, "largura_mm": 20,
             "altura_mm": 20, "campo_imagem": "foto", "contorno": {"cor": "#000000", "espessura_mm": 0.5}},
            {"op": "adicionar_imagem", "arquivo": str(self.logo), "x_mm": 1, "y_mm": 2, "largura_mm": 30},
        ])
        text_id, shape_id, image_id = (entry["criado"] for entry in report)
        scale = document["canvas_size"]["w"] / document["target_w_mm"]
        text = layer(document, text_id)
        self.assertAlmostEqual(text["x"], 10 * scale, places=1)
        self.assertAlmostEqual(text["w"], 50 * scale, places=1)
        self.assertIn("font-weight:700", text["html"])
        self.assertIn("#ff0000", text["html"])
        self.assertEqual(text["custom_name"], "Setor")
        self.assertIn("setor", document["placeholders"])
        shape = layer(document, shape_id)
        self.assertEqual((shape["shape_type"], shape["dynamic_image_field"]), ("ellipse", "foto"))
        self.assertTrue(shape["outline_enabled"])
        image = layer(document, image_id)
        self.assertAlmostEqual(image["width"] / image["height"], 2.0, places=2)  # manteve a proporção
        self.assertEqual(files, [str(self.logo.resolve())])
        self.assertEqual(document["pages"][0]["layer_order"][-3:], [text_id, shape_id, image_id])
        z_values = [layer(document, object_id)["z_value"] for object_id in (text_id, shape_id, image_id)]
        self.assertEqual(z_values, sorted(z_values))

    def test_change_remove_duplicate_and_reorder(self):
        document, report, _ = apply_operations(birthday_document(), [
            {"op": "alterar", "alvo": "text:3", "texto": "Olá, {nome}!", "opacidade": 50,
             "sombra": {"angulo_luz": 90, "distancia_mm": 1}},
            {"op": "duplicar", "alvo": "text:3", "dy_mm": 10},
            {"op": "ordem", "alvo": "text:3", "para": "tras"},
            {"op": "remover", "alvo": "image:142"},
        ])
        changed = layer(document, "text:3")
        self.assertEqual(changed["opacity"], 0.5)
        self.assertEqual(changed["shadow"]["angle"], 90)  # luz de cima: sombra para baixo
        self.assertIn("Olá, {nome}!", changed["html"])
        copy_id = report[1]["criado"]
        self.assertEqual(layer(document, copy_id)["html"], changed["html"])
        order = document["pages"][0]["layer_order"]
        self.assertEqual(order[1], "text:3")  # logo acima do fundo
        self.assertIsNone(layer(document, "image:142"))
        self.assertNotIn("image:142", order)

    def test_document_output_back_page_and_guides(self):
        guides = len(birthday_document()["pages"][0]["guidelines"])
        document, _report, _ = apply_operations(birthday_document(), [
            {"op": "documento", "nome": "Novo", "largura_mm": 100, "altura_mm": 70, "cor_fundo": "#fff2cc"},
            {"op": "saida", "formato": "pdf-agrupado", "padrao_nome": "{nome}"},
            {"op": "verso", "acao": "adicionar"},
            {"op": "adicionar_texto", "pagina": "verso", "texto": "Verso"},
            {"op": "guia", "orientacao": "vertical", "posicao_mm": 50},
        ])
        self.assertEqual((document["name"], document["target_w_mm"], document["target_h_mm"]), ("Novo", 100, 70))
        background = next(shape for shape in document["pages"][0]["shapes"] if shape.get("is_document_background"))
        self.assertEqual(background["width"], document["canvas_size"]["w"])
        self.assertEqual(background["fill_color"], "#fff2cc")
        self.assertEqual((document["last_export_mode"], document["output_suffix"]), ("pdf_grouped", "{nome}"))
        self.assertEqual([page["page_id"] for page in document["pages"]], ["front", "back"])
        self.assertTrue(document["pages"][1]["boxes"])
        self.assertEqual(len(document["pages"][0]["guidelines"]), guides + 1)

    def test_errors_are_reported_and_nothing_is_partial(self):
        original = birthday_document()
        cases = [
            ([{"op": "alterar", "alvo": "nao-existe", "x_mm": 1}], "target_not_found"),
            ([{"op": "alterar", "alvo": "text:3", "cor": "vermelho"}], "invalid_value"),
            ([{"op": "alterar", "alvo": "shape:151", "texto": "x"}], "invalid_value"),
            ([{"op": "campos_internos", "alvo": "text:3", "campos": {"object_id": "x"}}], "invalid_value"),
            ([{"op": "adicionar_texto", "pagina": "verso", "texto": "x"}], "invalid_page"),
            ([{"op": "explodir"}], "invalid_operation"),
            ([], "invalid_operations"),
        ]
        for operations, code in cases:
            with self.subTest(code=code, operations=operations):
                with self.assertRaises(EditError) as raised:
                    apply_operations(original, operations)
                self.assertEqual(raised.exception.code, code)
        with self.assertRaises(EditError) as raised:
            apply_operations(original, [{"op": "alterar", "alvo": "text:3", "x_mm": 1},
                                        {"op": "alterar", "alvo": "text:3", "cor": "x"}])
        self.assertEqual(raised.exception.index, 1)
        self.assertEqual(original, birthday_document())


class AuthoringCommandsTest(Base):
    def test_create_edit_preview_and_generate_from_the_library(self):
        ops = self.root / "ops.json"
        ops.write_text(json.dumps([
            {"op": "adicionar_texto", "texto": "{nome}", "x_mm": 10, "y_mm": 30, "largura_mm": 80},
            {"op": "adicionar_imagem", "arquivo": "logo.png", "x_mm": 5, "y_mm": 5, "largura_mm": 20},
            {"op": "saida", "formato": "png", "padrao_nome": "{nome}"},
        ]), encoding="utf-8")
        code, result = run_cli("criar", "Crachá de teste", "--largura-mm", 90, "--altura-mm", 55,
                               "--ops", ops, "--previa", self.root / "previa.png", "--lado-max", 300)
        self.assertEqual(code, 0, result)
        path = Path(result["arquivo"])
        self.assertEqual(path.name, "cracha_de_teste.fornax")
        self.assertEqual(result["modelo"]["tamanho_mm"], [90.0, 55.0])
        self.assertFalse(QImage(result["previa"]["arquivo"]).isNull())
        model_id = inspect_fornax(path).model_id

        code, result = run_cli("editar", "Crachá de teste", "--ops",
                               '[{"op": "alterar", "alvo": "text:1", "tamanho": 30}]')
        self.assertEqual(code, 0, result)
        self.assertEqual(inspect_fornax(path).model_id, model_id)  # mesma identidade

        code, result = run_cli("desfazer", "Crachá de teste")
        self.assertEqual(code, 0, result)
        sizes = lambda: [l.get("tamanho_fonte") for l in run_cli("inspecionar", path)[1]["paginas"][0]["camadas"]
                         if l["id"] == "text:1"]
        self.assertNotEqual(sizes(), [30])
        run_cli("desfazer", "Crachá de teste")  # repetir refaz
        self.assertEqual(sizes(), [30])
        self.assertEqual(inspect_fornax(path).model_id, model_id)

        code, result = run_cli("editar", "Crachá de teste", "--simular", "--ops",
                               '[{"op": "remover", "alvo": "text:1"}]')
        self.assertTrue(result["simulacao"])
        self.assertTrue(any(l["id"] == "text:1" for l in
                            run_cli("inspecionar", path)[1]["paginas"][0]["camadas"]))

        data = self.root / "dados.csv"
        data.write_text("nome\nAna\nBia\n", encoding="utf-8")
        code, result = run_cli("gerar", "Crachá de teste", "--dados", data, "--saida", self.root / "out")
        self.assertEqual(code, 0, result)
        self.assertEqual(sorted(Path(f).name for f in result["arquivos"]), ["Ana.png", "Bia.png"])

        code, result = run_cli("criar", "Crachá de teste")
        self.assertEqual(result["erro"]["codigo"], "output_exists")

    def test_create_from_example_and_copy(self):
        code, result = run_cli("exemplos")
        self.assertIn("personnel", {item["id"] for item in result["exemplos"]})
        code, result = run_cli("criar", "Aniversário", "--exemplo", "personnel")
        self.assertEqual(code, 0, result)
        self.assertIn("nome", {c["name"] for c in result["modelo"]["colunas_de_dados"]})
        original = Path(result["arquivo"])
        code, result = run_cli("criar", "Cópia", "--base", "Aniversário", "--saida", self.root / "c.fornax")
        self.assertEqual(code, 0, result)
        self.assertEqual(open_public_fornax(self.root / "c.fornax").document()["name"], "Cópia")
        self.assertNotEqual(inspect_fornax(self.root / "c.fornax").model_id, inspect_fornax(original).model_id)

    def test_protected_model_keeps_protection_and_identity(self):
        protected = self.root / "protegido.fornax"
        opened = open_public_fornax(BIRTHDAY)
        save_protected_fornax(opened.document(), protected, "senha-de-teste-1", mode=FULL_MODE,
                              asset_provider=opened.asset)
        before = inspect_fornax(protected)
        ops = '[{"op": "documento", "cor_fundo": "#eeeeee"}]'
        code, result = run_cli("editar", protected, "--ops", ops)
        self.assertEqual((code, result["erro"]["codigo"]), (cli.EXIT_PASSWORD, "password_required"))
        code, result = run_cli("editar", protected, "--senha-stdin", "--ops", ops, stdin="senha-de-teste-1\n")
        self.assertEqual(code, 0, result)
        after = inspect_fornax(protected)
        self.assertEqual((after.mode, after.model_id), (FULL_MODE, before.model_id))
        self.assertNotEqual(after.revision_id, before.revision_id)

    def test_signature_protected_model_without_password_is_not_overwritten(self):
        from core.model_document import normalize_model_document
        document = normalize_model_document({
            "name": "Assinado", "canvas_size": {"w": 1000, "h": 1000},
            "boxes": [{"x": 150, "y": 150, "w": 600, "h": 160, "html": "<p>{nome}</p>",
                       "rich_text_version": 1, "layer_id": 1}],
            "signatures": [{"path": str(self.logo), "x": 800, "y": 800, "width": 50, "height": 50,
                            "signature_id": "director", "layer_id": 2}],
        })
        protected = self.root / "assinado.fornax"
        save_protected_fornax(document, protected, "senha-de-teste-1", mode=SIGNATURES_MODE)
        code, result = run_cli("editar", protected, "--ops", '[{"op": "documento", "nome": "X"}]')
        self.assertEqual((code, result["erro"]["codigo"]), (cli.EXIT_PASSWORD, "password_required"))
        self.assertEqual(inspect_fornax(protected).mode, SIGNATURES_MODE)

    def test_raw_document_round_trip_import_and_delete(self):
        code, result = run_cli("documento", BIRTHDAY, "--saida", self.root / "doc.json",
                               "--imagens", self.root / "img")
        self.assertEqual(code, 0, result)
        self.assertTrue(result["imagens_extraidas"])
        document = json.loads((self.root / "doc.json").read_text(encoding="utf-8"))
        document["name"] = "Via JSON"
        (self.root / "doc.json").write_text(json.dumps(document), encoding="utf-8")
        target = self.root / "via-json.fornax"
        code, result = run_cli("aplicar", BIRTHDAY, "--documento", self.root / "doc.json", "--saida", target)
        self.assertEqual(code, 0, result)
        self.assertEqual(open_public_fornax(target).document()["name"], "Via JSON")

        code, result = run_cli("importar", target, "--nome", "Importado")
        self.assertEqual(code, 0, result)
        self.assertNotEqual(inspect_fornax(result["arquivo"]).model_id, inspect_fornax(target).model_id)
        code, result = run_cli("excluir", "Importado")
        self.assertEqual(code, cli.EXIT_NEEDS_CONFIRMATION)
        code, result = run_cli("excluir", "Importado", "--confirmar")
        self.assertEqual(code, 0, result)
        self.assertFalse(Path(result["excluido"]).exists())

    def test_catalogs(self):
        code, result = run_cli("fontes", "--filtro", "inter")
        self.assertIn("Inter 18pt", result["fontes"])
        code, result = run_cli("operacoes")
        self.assertIn("adicionar_texto", result["operacoes"])
        code, result = run_cli("comandos")
        self.assertEqual({c["comando"] for c in result["comandos"]}, set(cli.COMMANDS) - {"mcp"})
        self.assertTrue(cli.is_cli_invocation(["main.py", "mcp"]))

    def test_cli_model_opens_in_the_editor(self):
        from features.editor.editor_window import EditorWindow
        from core.fornax_session import FornaxSessionManager
        code, result = run_cli("criar", "Para o editor", "--ops",
                               '[{"op": "adicionar_texto", "texto": "{nome}", "nome": "Nome"}]')
        path = Path(result["arquivo"])
        sessions = FornaxSessionManager()
        self.addCleanup(sessions.close)
        status = sessions.select(path)
        window = EditorWindow()
        window.load_from_fornax(sessions.document(), path=path, mode=PUBLIC_MODE,
                                model_id=status.descriptor.model_id, asset_provider=sessions.asset,
                                session_manager=sessions)
        state = window.get_current_scene_state()
        self.assertEqual([box["custom_name"] for box in state["boxes"]], ["Nome"])
        window._autosave_timer.stop()
        window._last_saved_state = state
        window._last_saved_document_state = window._capture_document_history_state()
        window.close()
        self.app.processEvents()


class McpServerTest(Base):
    def call(self, server, method, params=None, request_id=1):
        return server.handle({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}})

    def test_handshake_tools_and_calls(self):
        server = McpServer()
        init = self.call(server, "initialize", {"protocolVersion": "2025-06-18"})["result"]
        self.assertEqual(init["serverInfo"]["name"], "fornax-forge")
        self.assertIsNone(server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        tools = {tool["name"]: tool for tool in self.call(server, "tools/list")["result"]["tools"]}
        self.assertIn("fornax_editar", tools)
        self.assertNotIn("senha_stdin", tools["fornax_editar"]["inputSchema"]["properties"])
        self.assertEqual(tools["fornax_editar"]["inputSchema"]["required"], ["modelo", "ops"])

        result = self.call(server, "tools/call", {"name": "fornax_previa", "arguments": {
            "modelo": str(BIRTHDAY), "saida": str(self.root / "p.png"), "lado_max": 200}})["result"]
        self.assertFalse(result["isError"])
        self.assertEqual([item["type"] for item in result["content"]], ["text", "image"])

        result = self.call(server, "tools/call", {"name": "fornax_editar", "arguments": {
            "modelo": str(BIRTHDAY), "ops": [{"op": "remover", "alvo": "text:3"}], "simular": True}})["result"]
        self.assertFalse(result["isError"], result)
        self.assertTrue(result["structuredContent"]["simulacao"])

        for arguments in ({"modelo": "x", "inexistente": 1}, {"modelo": "x", "ops": "-"}):
            result = self.call(server, "tools/call", {"name": "fornax_editar", "arguments": arguments})["result"]
            self.assertTrue(result["isError"])
        self.assertEqual(self.call(server, "nada")["error"]["code"], -32601)

    def test_data_goes_straight_in_the_call_and_images_come_back(self):
        server = McpServer()
        schema = {tool["name"]: tool["inputSchema"]["properties"]
                  for tool in self.call(server, "tools/list")["result"]["tools"]}
        self.assertEqual(schema["fornax_conferir"]["dados"]["type"], ["array", "object", "string"])
        self.assertEqual(schema["fornax_comparar"]["cantos"]["minItems"], 8)

        def tool(name, **arguments):
            result = self.call(server, "tools/call", {"name": name, "arguments": arguments})["result"]
            return result["structuredContent"], [part["type"] for part in result["content"]]

        rows = [{"nome": "Ana", "cargo": "Analista"}, {"nome": "", "cargo": "Diretora"}]
        report, _kinds = tool("fornax_conferir", modelo=str(BIRTHDAY), dados=rows)
        self.assertEqual(report["resumo"]["linhas_conferidas"], 2, report)
        reply, kinds = tool("fornax_previa", modelo=str(BIRTHDAY), dados=rows, piores=2,
                            saida=str(self.root / "piores.png"))
        self.assertEqual((reply["ok"], kinds), (True, ["text", "image"]), reply)
        photo = self.root / "foto.png"
        tool("fornax_previa", modelo=str(BIRTHDAY), dados=rows, saida=str(photo))
        # A área começa fora da folha: o sinal de menos não pode virar uma opção.
        reply, kinds = tool("fornax_comparar", modelo=str(BIRTHDAY), referencia=str(photo), dados=rows,
                            saida=str(self.root / "comparacao.png"), area_mm=[-5, 0, 60, 40],
                            cantos=[0, 0, 100, 0, 100, 100, 0, 100])
        self.assertEqual((reply["ok"], kinds), (True, ["text", "image"]), reply)
        self.assertEqual(reply["area_mm"][:2], [0, 0])

    def test_server_started_with_hidden_data_hides_every_answer(self):
        with patch.dict(os.environ), patch("features.cli.mcp_server.main", return_value=0) as started:
            self.assertEqual(cli.main(["--ocultar-dados", "mcp"]), 0)
            started.assert_called_once()
            result = self.call(McpServer(), "tools/call", {"name": "fornax_conferir", "arguments": {
                "modelo": str(BIRTHDAY), "dados": [{"nome": "Ana"}]}})["result"]["structuredContent"]
            self.assertTrue(result["dados_escondidos"])

    def test_stdio_loop_keeps_stdout_for_protocol(self):
        server = McpServer()
        incoming = io.StringIO(json.dumps({"jsonrpc": "2.0", "id": 7, "method": "ping"}) + "\n")
        outgoing = io.StringIO()
        server.serve(incoming, outgoing)
        self.assertEqual(json.loads(outgoing.getvalue()), {"jsonrpc": "2.0", "id": 7, "result": {}})

    def test_stdio_is_utf8_even_with_a_legacy_code_page(self):
        # No Windows, com stdio redirecionado, o Python usa cp1252; PYTHONIOENCODING
        # reproduz isso em qualquer sistema. Clientes MCP e automações falam UTF-8.
        import subprocess
        import sys
        model = self.root / "Coração.fornax"
        model.write_bytes(BIRTHDAY.read_bytes())
        env = {**os.environ, "PYTHONIOENCODING": "cp1252", "QT_QPA_PLATFORM": "offscreen"}
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": "fornax_inspecionar", "arguments": {"modelo": str(model)}}}
        process = subprocess.run([sys.executable, "main.py", "mcp"], cwd=ROOT, env=env, timeout=120,
                                 input=(json.dumps(request, ensure_ascii=False) + "\n").encode("utf-8"),
                                 capture_output=True)
        reply = json.loads(process.stdout.decode("utf-8"))["result"]
        self.assertFalse(reply["isError"], reply)
        self.assertEqual(Path(reply["structuredContent"]["modelo"]["caminho"]), model)

        process = subprocess.run([sys.executable, "main.py", "--json", "exemplos"], cwd=ROOT, env=env,
                                 timeout=120, capture_output=True)
        titles = [item["titulo"] for item in json.loads(process.stdout.decode("utf-8"))["exemplos"]]
        self.assertTrue(any("ã" in title for title in titles), titles)


class LiveControlTest(Base):
    def window(self):
        from features.workspace.main_window import MainWindow
        self.enterContext(patch("features.workspace.main_window.get_app_settings", return_value=self.settings))
        self.enterContext(patch("features.workspace.live_control.server_names",
                                return_value=[str(self.root / "canal")]))
        window = MainWindow()
        self.addCleanup(window.close)
        return window

    def test_live_control_starts_without_a_menu_even_with_legacy_opt_out(self):
        self.settings.setValue("ai/live_control", False)
        window = self.window()
        self.assertTrue(window.live_control.active)
        self.assertFalse(hasattr(window, "live_control_action"))
        settings_menu = next(a.menu() for a in window.menuBar().actions() if a.text() == "Configurações")
        self.assertNotIn("Permitir controle por IA", [a.text() for a in settings_menu.actions()])
        window.close()
        self.assertFalse(window.live_control.active)

    def test_unavailable_channel_does_not_prevent_startup(self):
        # Uma função, e não o MagicMock padrão: ele derruba o PySide quando está
        # numa classe do Qt e um sinal é ligado a um método dela.
        with patch("features.workspace.live_control.LiveControlServer.start", lambda _server: False):
            window = self.window()
        self.assertFalse(window.live_control.active)
        self.assertGreater(window.preview_panel.cbo_models.count(), 0)

    def test_actions_drive_the_sheet_in_memory(self):
        window = self.window()
        handle = window.live_control.handle
        state = handle({"acao": "estado"})
        self.assertEqual(state["modelo_ativo"], "Cartão de aniversário de pessoal")
        self.assertEqual(state["planilha"]["colunas"][0], "Cópias")
        handle({"acao": "planilha_definir", "linhas": [{"nome": "Ana", "cargo": "Analista", "cópias": 2},
                                                       {"nome": "Bia"}]})
        rows = handle({"acao": "planilha_ler"})["linhas"]
        self.assertEqual([(row["nome"], row["Cópias"]) for row in rows], [("Ana", "2"), ("Bia", "1")])
        self.assertEqual(len(window._scrape_table_data()[0]), 3)
        reply = window.live_control.handle_line(b'{"acao": "planilha_definir", "linhas": [{"xyz": 1}]}')
        self.assertEqual(reply["erro"]["codigo"], "unknown_columns")
        self.assertEqual(handle({"acao": "planilha_limpar"})["linhas"], 1)
        self.assertEqual(window.live_control.handle_line(b'{"acao": "voar"}')["erro"]["codigo"], "unknown_action")

        reply = window.live_control.handle_line(b'{"acao": "gerar"}')
        self.assertIn(reply["erro"]["codigo"], {"output_missing", "empty_data"})
        self.assertTrue(handle({"acao": "captura"})["png_base64"])
        self.assertEqual(handle({"acao": "formato", "formato": "pdf"})["formato"], "pdf_item")

    def test_generation_and_reload_after_external_edit(self):
        window = self.window()
        handle = window.live_control.handle
        handle({"acao": "planilha_definir", "linhas": [{"nome": "Ana"}]})
        output = self.root / "saida"
        output.mkdir()
        handle({"acao": "pasta_saida", "pasta": str(output)})
        handle({"acao": "formato", "formato": "png"})
        self.assertTrue(handle({"acao": "gerar"})["iniciado"])
        deadline = time.monotonic() + 60
        while not window.live_control.handle({"acao": "estado"})["ultima_pasta_gerada"] or \
                window.live_control.handle({"acao": "estado"})["gerando"]:
            self.app.processEvents()
            self.assertLess(time.monotonic(), deadline)
        folder = Path(handle({"acao": "estado"})["ultima_pasta_gerada"])
        self.assertTrue(any(folder.glob("*.png")))

        path = Path(handle({"acao": "estado"})["arquivo_modelo"])
        code, result = run_cli("editar", path, "--ops", '[{"op": "adicionar_texto", "texto": "{turma}"}]')
        self.assertEqual(code, 0, result)
        handle({"acao": "recarregar"})
        self.assertIn("turma", handle({"acao": "estado"})["planilha"]["colunas"])

    def test_socket_transport_round_trip(self):
        """Cliente em outro processo, como a CLI ou o servidor MCP fariam."""
        import subprocess
        import sys
        window = self.window()
        address = str(self.root / "canal")
        script = (
            "import json, sys\n"
            "from unittest.mock import patch\n"
            "from PySide6.QtCore import QCoreApplication\n"
            "app = QCoreApplication([])\n"
            "from features.workspace import live_control as lc\n"
            "with patch.object(lc, 'server_names', return_value=[sys.argv[1]]):\n"
            "    print(json.dumps(lc.send_request({'acao': 'modelos'})))\n"
        )
        self.assertTrue(window.live_control.active)
        client = subprocess.Popen([sys.executable, "-c", script, address], cwd=ROOT,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 30
        while client.poll() is None and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        output, errors = client.communicate(timeout=5)
        reply = json.loads(output.strip().splitlines()[-1]) if output.strip() else {"erro": errors}
        self.assertTrue(reply.get("ok"), reply)
        self.assertIn("Cartão de aniversário de pessoal", reply["modelos"])


if __name__ == "__main__":
    unittest.main()
