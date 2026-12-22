"""Conferência antes de gerar e a imagem dos piores casos."""

import json
import unittest

from PySide6.QtGui import QColor, QImage

from core.model_types import CARDS, with_model_type
from features.cli.authoring import blank_document
from features.cli.editing import apply_operations
from features.generator.model_check import ERROR, WARNING, ModelCheck, check_document
from features.generator.worst_cases import worst_cases_image, worst_rows

from test_ai_control import BIRTHDAY, Base, run_cli

LONG = "Maria Aparecida dos Santos Albuquerque Figueiredo de Mendonça e Vasconcelos"
NAME = {"op": "adicionar_texto", "nome": "Nome", "texto": "{nome}", "x_mm": 5, "y_mm": 10, "largura_mm": 60,
        "altura_mm": 8, "tamanho": 14}


def card(*operations, width=80, height=50):
    document = blank_document("Teste", width, height, "#ffffff")
    with_model_type(document, CARDS)
    return apply_operations(document, list(operations))[0]


def codes(report):
    return {problem.code for problem in report.problems}


def only(report, code):
    found = [problem for problem in report.problems if problem.code == code]
    if len(found) != 1:
        raise AssertionError(f"{code}: {[problem.as_dict() for problem in report.problems]}")
    return found[0]


class ModelCheckTest(Base):
    def check(self, document, rows=None, **options):
        return check_document(document, rows, **options)

    def test_a_good_model_is_approved_with_and_without_data(self):
        document = card(NAME)
        self.assertEqual(self.check(document).problems, [])
        report = self.check(document, [{"nome": "Ana Souza"}, {"nome": "Bia Lima"}])
        self.assertTrue(report.approved)
        self.assertEqual(report.as_dict()["resumo"],
                         {"erros": 0, "avisos": 0, "dicas": 0, "linhas_conferidas": 2})

    def test_long_text_tells_the_rows_and_the_size_that_fits(self):
        document = card(NAME)
        rows = [{"nome": "Ana"}, {"nome": LONG}, {"nome": "Bia"}, {"nome": LONG + " Filha"}]
        problem = only(self.check(document, rows), "texto_nao_cabe")
        self.assertEqual((problem.level, problem.rows, problem.column), (WARNING, [2, 4], "nome"))
        self.assertEqual(problem.details["pior_linha"], 4)
        size = problem.details["tamanho_que_cabe_pt"]
        self.assertLess(size, 14)
        smaller = apply_operations(document, [{"op": "alterar", "alvo": "Nome", "tamanho": size}])[0]
        self.assertNotIn("texto_nao_cabe", codes(self.check(smaller, rows)))

    def test_messages_never_carry_the_values(self):
        """A resposta da conferência é o que o assistente de IA vê."""
        document = card(NAME, {**NAME, "nome": "Cargo", "texto": "{cargo}", "y_mm": 14})
        rows = [{"nome": LONG, "cargo": "Coordenadora Pedagógica"}, {"nome": "", "cargo": "#REF!"},
                {"nome": "Ana", "cargo": "Zeladora"}, {"nome": "Ana", "cargo": "Zeladora"}]
        text = json.dumps(self.check(document, rows).as_dict(), ensure_ascii=False)
        for secret in ("Maria", "Aparecida", "Coordenadora", "Zeladora", "#REF"):
            self.assertNotIn(secret, text)
        self.assertTrue({"campo_vazio", "valor_suspeito", "linhas_repetidas"} <= codes(self.check(document, rows)))

    def test_overlap_only_counts_when_the_letters_touch(self):
        below = {**NAME, "nome": "Cargo", "texto": "{cargo}", "y_mm": 16}
        document = card({**NAME, "altura_mm": 20}, {**below, "altura_mm": 20})
        rows = [{"nome": "Ana", "cargo": "Professora"}, {"nome": LONG, "cargo": "Diretora"}]
        problem = only(self.check(document, rows), "sobreposicao")
        self.assertEqual((problem.level, problem.rows), (ERROR, [2]))
        self.assertEqual(self.check(document, rows[:1]).problems, [])

    def test_text_the_reader_would_not_see(self):
        document = card(
            {**NAME, "nome": "Claro", "texto": "Texto claro", "cor": "#fefefe"},
            {**NAME, "nome": "Coberto", "texto": "Texto coberto", "y_mm": 30},
            {"op": "adicionar_forma", "nome": "Tampa", "forma": "retangulo", "x_mm": 4, "y_mm": 28,
             "largura_mm": 70, "altura_mm": 14, "cor": "#335588"})
        report = self.check(document)
        self.assertEqual(only(report, "contraste_baixo").layer_name, "Claro")
        self.assertEqual(only(report, "texto_escondido").layer_name, "Coberto")

    def test_objects_and_text_outside_the_sheet(self):
        document = card({**NAME, "x_mm": 60}, {"op": "adicionar_forma", "nome": "Selo", "forma": "elipse",
                                               "x_mm": 120, "y_mm": 5, "largura_mm": 10, "altura_mm": 10})
        report = self.check(document, [{"nome": "Ana Beatriz Souza"}])
        layers = {problem.layer_name for problem in report.problems if problem.code == "fora_da_folha"}
        self.assertEqual(layers, {"Nome", "Selo"})

    def test_photos_missing_small_and_empty(self):
        folder = self.root / "fotos"
        folder.mkdir()
        for name, side in (("grande", 900), ("pequena", 60)):
            image = QImage(side, side, QImage.Format.Format_RGB32)
            image.fill(QColor("#668844"))
            image.save(str(folder / f"{name}.png"))
        document = card({"op": "adicionar_forma", "nome": "Foto", "forma": "retangulo", "x_mm": 5, "y_mm": 5,
                         "largura_mm": 30, "altura_mm": 30, "campo_imagem": "foto"},
                        {**NAME, "y_mm": 38})
        rows = [{"foto": foto, "nome": "Ana"} for foto in ("grande.png", "pequena.png", "sumiu.png", "")]
        report = self.check(document, rows, image_dir=str(folder))
        self.assertEqual(only(report, "foto_baixa_resolucao").rows, [2])
        self.assertEqual(only(report, "foto_nao_encontrada").rows, [3])
        self.assertEqual(only(report, "foto_vazia").rows, [4])
        self.assertNotIn("sumiu", json.dumps(report.as_dict()))
        self.assertIn("pasta_de_fotos_ausente", codes(self.check(document, rows[:1])))

    def test_copies_are_checked_once_and_rows_keep_their_numbers(self):
        rows = [{"nome": "Ana"}, {"nome": "Ana"}, {"nome": LONG}]
        report = self.check(card(NAME), rows, source_rows=[0, 0, 4])
        self.assertEqual(report.row_count, 2)
        self.assertEqual(only(report, "texto_nao_cabe").rows, [5])

    def test_steps_report_progress_until_the_end(self):
        check = ModelCheck(card(NAME), [{"nome": f"Pessoa {number}"} for number in range(30)])
        progress = list(check.steps())
        self.assertGreater(len(progress), 30)
        self.assertEqual(progress[-1][0], progress[-1][1])
        self.assertEqual([done for done, _total in progress], sorted(done for done, _total in progress))

    def test_the_ready_made_models_have_no_errors(self):
        """Um modelo do programa, sem dados, não pode sair reprovado."""
        from core.fornax_container import open_public_fornax
        from core.starter_templates import starter_catalog
        for item in starter_catalog("model"):
            container = open_public_fornax(item.path)
            report = check_document(container.document(), asset_provider=container.asset)
            errors = [problem.as_dict() for problem in report.problems if problem.level == ERROR]
            with self.subTest(modelo=item.id):
                self.assertEqual(errors, [])


class WorstCasesTest(Base):
    ROWS = [{"nome": name, "cargo": "Analista"} for name in ("Ana", LONG, "", "Beatriz Souza", "Caio Lima", "Eva")]
    CARD = (NAME, {**NAME, "nome": "Cargo", "texto": "{cargo}", "y_mm": 34})

    def test_problem_rows_come_first_then_the_extremes(self):
        check = ModelCheck(card(*self.CARD), self.ROWS)
        check.run()
        cases = worst_rows(check, 4)
        self.assertEqual({case.row for case in cases[:2]}, {2, 3})
        self.assertEqual(len(cases), 4)
        self.assertEqual(len({case.row for case in cases}), 4)
        self.assertTrue(all(case.layers for case in cases[:2]))
        self.assertEqual(len(worst_rows(check, 24)), 6)
        self.assertEqual(len(worst_rows(check, 1)), 1)

    def test_the_image_marks_problems_and_can_hide_the_data(self):
        check = ModelCheck(card(*self.CARD), self.ROWS)
        check.run()
        cases = worst_rows(check, 4)
        image = worst_cases_image(check, cases, max_side=1200)
        self.assertLessEqual(max(image.width(), image.height()), 1200)
        red = sum(QColor(image.pixel(x, y)).red() > 200 and QColor(image.pixel(x, y)).green() < 90
                  for x in range(0, image.width(), 2) for y in range(0, image.height(), 2))
        self.assertGreater(red, 20)
        hidden = worst_cases_image(check, cases, max_side=1200, hidden=True)
        self.assertEqual(hidden.size(), image.size())
        self.assertNotEqual(hidden, image)


class CheckCommandTest(Base):
    def test_loop_until_approved(self):
        path = self.root / "cracha.fornax"
        run_cli("criar", "Crachá", "--saida", path, "--largura-mm", 80, "--altura-mm", 50, "--ops",
                json.dumps([NAME]))
        rows = json.dumps([{"nome": LONG}, {"nome": "Ana"}])
        code, report = run_cli("conferir", path, "--dados", rows)
        self.assertEqual((code, report["aprovado"]), (0, False))
        problem = next(item for item in report["problemas"] if item["codigo"] == "texto_nao_cabe")
        code, edited = run_cli("editar", path, "--ops", json.dumps([
            {"op": "alterar", "alvo": problem["camada"], "tamanho": problem["tamanho_que_cabe_pt"]}]))
        self.assertEqual(code, 0, edited)
        code, report = run_cli("conferir", path, "--dados", rows)
        self.assertEqual((report["aprovado"], report["problemas"]), (True, []))
        self.assertEqual(report["dados"][0]["maior"], {"linha": 1, "letras": len(LONG)})

    def test_ignored_codes_and_worst_cases_preview(self):
        rows = json.dumps([{"nome": "", "cargo": "Analista"}, {"nome": LONG, "cargo": "Diretora"},
                           {"nome": "Ana", "cargo": "Professora"}])
        _code, report = run_cli("conferir", BIRTHDAY, "--dados", rows)
        found = {item["codigo"] for item in report["problemas"]}
        self.assertIn("campo_vazio", found)
        _code, report = run_cli("conferir", BIRTHDAY, "--dados", rows, "--ignorar", ",".join(found))
        self.assertTrue(report["aprovado"])
        self.assertEqual(set(report["ignorados"]), found)
        output = self.root / "piores.png"
        code, reply = run_cli("previa", BIRTHDAY, "--dados", rows, "--piores", 3, "--saida", output)
        self.assertEqual(code, 0, reply)
        self.assertEqual({case["linha"] for case in reply["casos"]}, {1, 2, 3})
        self.assertFalse(QImage(str(output)).isNull())
        for extra, error in ((("--piores", 3), "missing_data"), (("--piores", 99, "--dados", rows), "invalid_value")):
            code, reply = run_cli("previa", BIRTHDAY, "--saida", output, *extra)
            self.assertEqual((code, reply["erro"]["codigo"]), (2, error))

    def test_create_and_edit_answer_with_the_check(self):
        path = self.root / "m.fornax"
        _code, reply = run_cli("criar", "M", "--saida", path, "--largura-mm", 80, "--altura-mm", 50, "--ops",
                               json.dumps([{**NAME, "texto": "Fixo", "cor": "#ffffff"}]))
        self.assertIn(reply["conferencia"]["problemas"][0]["codigo"], ("contraste_baixo", "texto_escondido"))
        _code, reply = run_cli("editar", path, "--sem-conferencia", "--ops",
                               json.dumps([{"op": "alterar", "alvo": "Nome", "cor": "#000000"}]))
        self.assertNotIn("conferencia", reply)

    def test_a_name_that_looks_like_a_file_is_refused(self):
        code, reply = run_cli("criar", "novo.fornax")
        self.assertEqual(code, 2)
        self.assertIn("--saida", reply["erro"]["mensagem"])
        self.assertEqual(run_cli("listar")[1].get("modelos", []) and
                         [item for item in run_cli("listar")[1]["modelos"] if "novo" in item["nome"]], [])


if __name__ == "__main__":
    unittest.main()
