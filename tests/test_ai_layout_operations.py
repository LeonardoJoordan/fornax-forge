"""Operações para IA: posição relativa, alinhamento, tabelas e blocos do organograma."""

import json
import unittest

from core.board_borders import bordered_group_bounds
from core.model_types import CARDS, ORGANOGRAM, with_model_type
from core.organogram import add_organogram, group_rect
from core.table_model import cell_at, plain_cell_text, table_size
from features.cli.authoring import blank_document
from features.cli.edit_layout import item_rect
from features.cli.editing import OPERATION_HELP, OPERATION_KEYS, OPERATIONS, EditError, apply_operations

from test_ai_control import Base, layer, run_cli

MM = 300 / 25.4


def card(*operations, width=210, height=297):
    document = blank_document("Teste", width, height, "#ffffff")
    with_model_type(document, CARDS)
    return apply_operations(document, list(operations)) if operations else document


def named(document, name, page=None):
    pages = document["pages"] if page is None else [document[page]]
    for data in pages:
        for collection in ("boxes", "images", "shapes", "tables"):
            for item in data.get(collection, []):
                if item.get("custom_name") == name:
                    return collection, item
    raise AssertionError(f"camada {name} não existe")


def rect(document, name, page=None, *, by_text=False):
    collection, item = named(document, name, page)
    bounds = item_rect(item, collection, by_text=by_text)
    return [round(value / MM, 1) for value in (bounds.left(), bounds.top(), bounds.right(), bounds.bottom())]


def shape(name, x, y, width, height, **more):
    return {"op": "adicionar_forma", "forma": "retangulo", "nome": name, "x_mm": x, "y_mm": y,
            "largura_mm": width, "altura_mm": height, "cor": "#335588", **more}


class PositionTest(Base):
    def test_every_operation_is_described_and_has_its_keys(self):
        self.assertEqual(set(OPERATIONS), set(OPERATION_HELP))
        self.assertEqual(set(OPERATIONS), set(OPERATION_KEYS))
        _code, catalog = run_cli("operacoes")
        for example in catalog["exemplos"]:
            self.assertFalse(set(example) - {"op"} - set(OPERATION_KEYS[example["op"]]), example)

    def test_layers_are_placed_relative_to_others(self):
        document, _report, _files = card(
            shape("A", 20, 30, 40, 10), shape("B", 0, 0, 10, 10), shape("C", 0, 0, 20, 4), shape("D", 0, 0, 6, 6),
            {"op": "posicionar", "alvo": "B", "abaixo_de": "A", "distancia_mm": 5, "alinhar": "direita"},
            {"op": "posicionar", "alvo": "C", "a_direita_de": "A", "distancia_mm": 2, "alinhar": "meio"},
            {"op": "alterar", "alvo": "D", "acima_de": "A", "distancia_mm": 1, "a_esquerda_de": "C"},
            shape("E", None, None, 10, 10, centralizar_em="pagina", mover_y_mm=20),
        )
        self.assertEqual(rect(document, "B"), [50, 45, 60, 55])
        self.assertEqual(rect(document, "C"), [62, 33, 82, 37])
        self.assertEqual(rect(document, "D"), [55, 23, 61, 29])
        self.assertEqual(rect(document, "E"), [100, 163.5, 110, 173.5])

    def test_relative_position_uses_the_letters_when_asked(self):
        text = {"op": "adicionar_texto", "texto": "Título", "x_mm": 20, "y_mm": 20, "largura_mm": 100,
                "altura_mm": 60, "tamanho": 20, "nome": "Título"}
        document, _report, _files = card(
            text, shape("Pela caixa", 0, 0, 10, 2, abaixo_de="Título", distancia_mm=1),
            shape("Pelas letras", 0, 0, 10, 2, abaixo_de="Título", distancia_mm=1, pelo_texto=True))
        self.assertEqual(rect(document, "Pela caixa")[1], 81)
        letters = rect(document, "Título", by_text=True)
        self.assertLess(letters[3], 35)
        self.assertAlmostEqual(rect(document, "Pelas letras")[1], letters[3] + 1, delta=.11)

    def test_align_and_distribute_follow_the_editor_rules(self):
        shapes = [shape("A", 10, 10, 10, 10), shape("B", 60, 40, 20, 5), shape("C", 150, 20, 30, 20)]
        document, _report, _files = card(*shapes, {"op": "alinhar", "alvos": ["A", "B", "C"], "para": "base"})
        self.assertEqual({rect(document, name)[3] for name in "ABC"}, {45})
        # Um objeto só se alinha à página, com o recuo pedido.
        document, _report, _files = card(*shapes, {"op": "alinhar", "alvo": "C", "para": ["direita", "topo"],
                                                   "margem_mm": 8})
        self.assertEqual(rect(document, "C"), [172, 8, 202, 28])
        # Sem medida, os das pontas ficam onde estão.
        document, report, _files = card(*shapes, {"op": "distribuir", "alvos": ["C", "A", "B"],
                                                  "direcao": "horizontal"})
        self.assertEqual([rect(document, name)[0] for name in "ABC"], [10, 75, 150])
        self.assertEqual(report[-1]["espaco_mm"], 55)
        document, _report, _files = card(*shapes, {"op": "distribuir", "alvos": ["A", "B"],
                                                   "direcao": "vertical", "espaco_mm": 3})
        self.assertEqual([rect(document, name)[1] for name in "AB"], [10, 23])

    def test_groups_move_together_and_rotation_counts(self):
        document = card(shape("A", 10, 10, 10, 10), shape("B", 30, 10, 10, 10), shape("C", 50, 50, 40, 10,
                                                                                    rotacao=90))[0]
        for name in "AB":
            named(document, name)[1]["group_id"] = "grupo"
        document["pages"][0]["groups"] = document["pages"][0].get("groups") or []
        document, _report, _files = apply_operations(document, [
            {"op": "posicionar", "alvo": "A", "abaixo_de": "C", "distancia_mm": 5}])
        self.assertEqual(rect(document, "C"), [65, 35, 75, 75])
        self.assertEqual((rect(document, "A")[1], rect(document, "B")[1]), (80, 80))
        self.assertEqual((rect(document, "A")[0], rect(document, "B")[0]), (10, 30))

    def test_duplicate_takes_a_name_and_a_relative_position(self):
        document, report, _files = card(
            shape("A", 20, 20, 30, 10),
            {"op": "duplicar", "alvo": "A", "nome": "Cópia", "abaixo_de": "A", "distancia_mm": 4,
             "alinhar": "esquerda"})
        self.assertEqual(rect(document, "Cópia"), [20, 34, 50, 44])
        self.assertTrue(report[-1]["criado"])

    def test_mistakes_are_explained(self):
        base = [shape("A", 10, 10, 10, 10), shape("B", 30, 10, 10, 10)]
        for operation, code in (
            ({"op": "posicionar", "alvo": "A"}, "invalid_value"),
            ({"op": "posicionar", "alvo": "A", "abaixo_de": "A"}, "invalid_target"),
            ({"op": "posicionar", "alvo": "A", "distancia_mm": 3}, "invalid_value"),
            ({"op": "posicionar", "alvo": "A", "abaixo_de": "Z"}, "target_not_found"),
            ({"op": "alinhar", "alvos": ["A", "B"]}, "invalid_value"),
            ({"op": "alinhar", "alvos": ["A", "B"], "para": "cima"}, "invalid_value"),
            ({"op": "distribuir", "alvos": ["A", "B"], "direcao": "horizontal"}, "invalid_target"),
        ):
            with self.subTest(operation=operation), self.assertRaises(EditError) as caught:
                card(*base, operation)
            self.assertEqual(caught.exception.code, code)
        _document, report, _files = card(*base, {"op": "alterar", "alvo": "A", "abaixo": "B", "x_mm": 1})
        self.assertEqual(report[-1]["chaves_ignoradas"], ["abaixo"])


class TableOperationsTest(Base):
    ROWS = [["Disciplina", "Nota"], ["Português", "{portugues}"], ["Matemática & Lógica", "{matematica}"]]

    def text(self, document, name, row, column):
        return plain_cell_text(cell_at(named(document, name)[1], row, column)["html"]).strip()

    def test_table_from_data_with_header_fields_and_size(self):
        document, report, _files = card({
            "op": "adicionar_tabela", "nome": "Notas", "dados": self.ROWS, "x_mm": 20, "y_mm": 30,
            "larguras_colunas_mm": [80, 30], "cabecalho": True, "zebra": "#eef2f7",
            "borda": {"cor": "#1f3a5f", "espessura_mm": .3},
            "celulas": [{"linha": 2, "ate_linha": 3, "coluna": 2, "alinhamento": "centro", "negrito": True}]})
        table = named(document, "Notas")[1]
        width, height = (value / MM for value in table_size(table))
        self.assertAlmostEqual(width, 110, delta=.1)
        self.assertGreater(height, 12)
        self.assertEqual(self.text(document, "Notas", 2, 0), "Matemática & Lógica")
        self.assertEqual({"portugues", "matematica"} & set(document["placeholders"]), {"portugues", "matematica"})
        self.assertEqual(report[-1]["criado"], table["object_id"])

    def test_without_position_the_table_is_centered_below(self):
        document, _report, _files = card(
            shape("Faixa", 10, 10, 50, 10),
            {"op": "adicionar_tabela", "nome": "T", "linhas": 2, "colunas": 3, "largura_mm": 100,
             "abaixo_de": "Faixa", "distancia_mm": 7})
        left, top, right, _bottom = rect(document, "T")
        self.assertEqual((left, top, right), (55, 27, 155))

    def test_rows_columns_merge_and_split(self):
        table = {"op": "adicionar_tabela", "nome": "T", "dados": self.ROWS, "x_mm": 20, "y_mm": 30}
        document, _report, _files = card(
            table,
            {"op": "alterar_tabela", "alvo": "T", "inserir_linhas": {"em": 2, "quantidade": 1},
             "celulas": [{"linha": 2, "coluna": 1, "ate_coluna": 2, "mesclar": True, "texto": "1º bimestre"}]})
        grid = named(document, "T")[1]
        self.assertEqual((grid["rows"], grid["columns"]), (4, 2))
        self.assertEqual(self.text(document, "T", 1, 0), "1º bimestre")
        self.assertEqual(self.text(document, "T", 2, 0), "Português")
        document, _report, _files = apply_operations(document, [
            {"op": "alterar_tabela", "alvo": "T", "celulas": [{"linha": 2, "coluna": 1, "separar": True}]},
            {"op": "alterar_tabela", "alvo": "T", "remover_linhas": {"em": 2, "quantidade": 1},
             "inserir_colunas": {"em": 3, "quantidade": 1}, "larguras_colunas_mm": [60, 20, 20]}])
        grid = named(document, "T")[1]
        self.assertEqual((grid["rows"], grid["columns"]), (3, 3))
        self.assertAlmostEqual(table_size(grid)[0] / MM, 100, delta=.1)

    def test_table_mistakes_are_refused(self):
        for operation in (
            {"op": "adicionar_tabela", "dados": [["a", "b"], ["c"]], "larguras_colunas_mm": [10]},
            {"op": "adicionar_tabela", "dados": self.ROWS, "estilo": {"cro": "#000000"}},
            {"op": "adicionar_tabela", "dados": self.ROWS, "celulas": [{"linha": 9, "coluna": 1, "texto": "x"}]},
        ):
            with self.subTest(operation=operation), self.assertRaises(EditError):
                card(operation)

    def test_tables_and_board_made_here_open_in_the_editor(self):
        """O editor lê, desenha e devolve o mesmo conteúdo."""
        from core.fornax_container import PUBLIC_MODE
        from core.fornax_session import FornaxSessionManager
        from features.editor.editor_window import EditorWindow
        path = self.root / "tabela.fornax"
        code, reply = run_cli("criar", "Boletim", "--saida", path, "--ops", json.dumps([
            {"op": "adicionar_tabela", "nome": "Notas", "dados": self.ROWS, "x_mm": 5, "largura_mm": 90,
             "y_mm": 5, "cabecalho": True}]))
        self.assertEqual(code, 0, reply)
        self.assertEqual(reply["conferencia"]["problemas"], [])
        sessions = FornaxSessionManager()
        self.addCleanup(sessions.close)
        status = sessions.select(path)
        window = EditorWindow()
        window.load_from_fornax(sessions.document(), path=path, mode=PUBLIC_MODE,
                                model_id=status.descriptor.model_id, asset_provider=sessions.asset,
                                session_manager=sessions)
        state = window.get_current_scene_state()
        original = named(sessions.document(), "Notas")[1]
        self.assertEqual([table["custom_name"] for table in state["tables"]], ["Notas"])
        self.assertEqual([cell["html"] for cell in state["tables"][0]["cells"]],
                         [cell["html"] for cell in original["cells"]])
        window._autosave_timer.stop()
        window._last_saved_state = state
        window._last_saved_document_state = window._capture_document_history_state()
        window.close()
        self.app.processEvents()


class BoardOperationsTest(Base):
    STRUCTURE = {"nome": "Direção", "pessoas": 1, "subordinados": [
        {"nome": "Financeiro", "pessoas": 3, "subordinados": [{"nome": "Compras", "pessoas": 2}]},
        {"nome": "Pessoal", "pessoas": 6, "colunas": 3}]}

    def board(self, *operations):
        document = add_organogram(blank_document("Quadro", 50, 65, "#ffffff"))
        with_model_type(document, ORGANOGRAM)
        return apply_operations(document, list(operations))

    @staticmethod
    def blocks(document):
        return {group["name"]: group for group in document["organogram"]["groups"]}

    def test_whole_board_from_a_hierarchy(self):
        document, _report, _files = self.board(
            {"op": "montar_organograma", "estrutura": self.STRUCTURE, "largura_cartao_mm": 35, "espaco_mm": 3,
             "titulos": True, "borda": {"cartoes": True, "raio_mm": 2}, "conectores": {"cor": "#1f3a5f"}})
        blocks = self.blocks(document)
        self.assertEqual(list(blocks), ["Direção", "Financeiro", "Compras", "Pessoal"])
        self.assertEqual((blocks["Pessoal"]["columns"], blocks["Pessoal"]["rows"]), (3, 2))
        names = {group["id"]: name for name, group in blocks.items()}
        links = {(names[edge["source"]], names[edge["target"]]) for edge in document["organogram"]["connections"]}
        self.assertEqual(links, {("Direção", "Financeiro"), ("Financeiro", "Compras"), ("Direção", "Pessoal")})
        rects = [group_rect(group) for group in blocks.values()]
        for index, first in enumerate(rects):
            for second in rects[index + 1:]:
                self.assertFalse(first.intersects(second))
        self.assertGreater(rects[1].top(), rects[0].bottom())
        self.assertAlmostEqual(rects[1].top(), rects[3].top(), delta=1)
        titles = {box["custom_name"] for box in document["organogram"]["boxes"]}
        self.assertEqual(titles, {f"Título do bloco {name}" for name in blocks})

    def test_blocks_are_added_changed_linked_and_removed(self):
        document, _report, _files = self.board(
            {"op": "montar_organograma", "estrutura": self.STRUCTURE, "titulos": True})
        document, _report, _files = apply_operations(document, [
            {"op": "adicionar_bloco", "nome": "Tecnologia", "superior": "Direção", "pessoas": 2},
            {"op": "alterar_bloco", "alvo": "Compras", "nome": "Compras & Cia", "superior": "Pessoal", "colunas": 1,
             "linhas": 4},
            {"op": "remover_bloco", "alvo": "Financeiro"},
            {"op": "organizar_blocos", "distancia_vertical_mm": 20}])
        blocks = self.blocks(document)
        self.assertEqual(list(blocks), ["Direção", "Compras & Cia", "Pessoal", "Tecnologia"])
        self.assertEqual(blocks["Tecnologia"]["card_w"], blocks["Pessoal"]["card_w"])
        self.assertEqual(len(document["organogram"]["connections"]), 3)
        # Os títulos mudam de nome e de lugar com os blocos.
        titles = {box["custom_name"]: box for box in document["organogram"]["boxes"]}
        self.assertEqual(set(titles), {f"Título do bloco {name}" for name in ("Direção", "Compras & Cia", "Pessoal")})
        title = titles["Título do bloco Compras & Cia"]
        self.assertIn("Compras &amp; Cia", title["html"])
        bounds = bordered_group_bounds(blocks["Compras & Cia"])
        self.assertAlmostEqual(title["x"] + title["w"] / 2, bounds.center().x(), delta=1)
        self.assertAlmostEqual(title["y"] + title["h"], bounds.top(), delta=MM)
        self.assertGreater(title["y"], group_rect(blocks["Pessoal"]).bottom())

    def test_rebuilding_leaves_no_old_titles(self):
        document, _report, _files = self.board(
            {"op": "montar_organograma", "estrutura": self.STRUCTURE, "titulos": True},
            {"op": "montar_organograma", "estrutura": {"nome": "Direção", "pessoas": 2}})
        self.assertEqual(document["organogram"]["boxes"], [])
        self.assertEqual(list(self.blocks(document)), ["Direção"])

    def test_text_on_the_board_and_refusals(self):
        document, _report, _files = self.board(
            {"op": "montar_organograma", "estrutura": self.STRUCTURE},
            {"op": "adicionar_texto", "pagina": "quadro", "nome": "Cabeçalho", "texto": "Quadro 2026",
             "largura_mm": 100, "acima_de": "Direção", "distancia_mm": 10, "alinhar": "centro"})
        head = named(document, "Cabeçalho", "organogram")[1]
        first = bordered_group_bounds(self.blocks(document)["Direção"])
        self.assertAlmostEqual(head["x"] + head["w"] / 2, first.center().x(), delta=1)
        self.assertAlmostEqual(head["y"] + head["h"], first.top() - 10 * MM, delta=1)
        built = {"op": "montar_organograma", "estrutura": self.STRUCTURE}
        for operation, code in (
            ({"op": "alterar_bloco", "alvo": "Direção", "superior": "Compras"}, "invalid_value"),
            ({"op": "alterar_bloco", "alvo": "Compras", "nome": "Pessoal"}, None),
            ({"op": "adicionar_bloco", "nome": "X", "superior": "Y"}, "target_not_found"),
            ({"op": "adicionar_texto", "pagina": "quadro", "texto": "{nome}"}, "unsupported"),
        ):
            with self.subTest(operation=operation), self.assertRaises(EditError) as caught:
                self.board(built, operation)
            if code:
                self.assertEqual(caught.exception.code, code)
        with self.assertRaises(EditError) as caught:
            card(built)
        self.assertEqual(caught.exception.code, "unsupported")

    def test_command_creates_an_organogram_ready_to_check(self):
        path = self.root / "quadro.fornax"
        code, reply = run_cli("criar", "Quadro", "--tipo", "organograma", "--saida", path, "--ops", json.dumps([
            {"op": "documento", "largura_mm": 50, "altura_mm": 65},
            {"op": "adicionar_texto", "texto": "{nome}", "x_mm": 2, "y_mm": 40, "largura_mm": 46, "tamanho": 9},
            {"op": "montar_organograma", "estrutura": self.STRUCTURE}]))
        self.assertEqual(code, 0, reply)
        self.assertEqual([block["nome"] for block in reply["modelo"]["organograma"]["estrutura"]],
                         ["Direção", "Financeiro", "Compras", "Pessoal"])
        people = [{"Bloco": "Direção", "nome": "Ana"}, {"Bloco": "Direção", "nome": "Bia"},
                  {"Bloco": "Portaria", "nome": "Caio"}]
        code, report = run_cli("conferir", path, "--dados", json.dumps(people))
        self.assertEqual(code, 0, report)
        self.assertFalse(report["aprovado"])
        self.assertTrue({2, 3} <= {row for problem in report["problemas"] for row in problem.get("linhas", [])})


if __name__ == "__main__":
    unittest.main()
