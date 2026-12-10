"""Texto corrido: caixa adaptativa que continua em novas folhas."""

import contextlib
import csv
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.text_flow import (
    MIN_LAST_LINES, document_lines, flow_document, flow_geometry, flow_roles, plan_text_flow,
)
from core.text_layout import build_document, paragraph_spacing_lines
from features.generator.renderer import NativeRenderer, resolved_box_html, row_page_renderers

SENTENCE = ("Por ocasião de sua transferência, registro com satisfação o excelente desempenho "
            "demonstrado pelo militar ao longo dos anos em que serviu nesta organização. ")


def text_box(object_id, y, html, h=80, **extra):
    return {"object_id": object_id, "x": 290, "y": y, "w": 1900, "h": h, "html": html,
            "rich_text_version": 1, "font_size": 12.8, "line_height": 1.15, "align": "left",
            "font_color": "#000000", **extra}


def template(**flow):
    """A4 a 300 DPI: título, corpo adaptativo, data e assinatura abaixo dele."""
    return {
        "canvas_size": {"w": 2480, "h": 3508}, "target_w_mm": 210, "target_h_mm": 297,
        "boxes": [
            text_box("titulo", 150, "<p>REFERÊNCIA ELOGIOSA</p>"),
            text_box("corpo", 700, "<p>{texto}</p>", h=800, flow=True, align="justify",
                     indent_px=180, flow_margin_top_mm=25, flow_margin_bottom_mm=25, **flow),
            text_box("data", 1650, "<p>Brasília, {data}.</p>", align="right"),
            text_box("assinante", 1900, "<p>{nome}</p>", h=160, align="center"),
        ],
        "images": [], "signatures": [], "tables": [],
        "shapes": [{"object_id": "fundo", "shape_type": "rectangle", "x": 0, "y": 0,
                    "width": 2480, "height": 3508, "is_document_background": True,
                    "fill_color": "#f3ecd9", "fill_opacity": 1.0}],
        "layer_order": ["fundo", "titulo", "corpo", "data", "assinante"],
        "__flow_enabled": True,
    }


def paragraphs(count, sentences=3):
    return "<br>".join(SENTENCE * sentences for _ in range(count))


def row(text):
    return {"texto": text, "data": "10 de dezembro de 2026", "nome": "FULANO DE TAL"}


class FlowTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def plan(self, tpl, text):
        box = next(item for item in tpl["boxes"] if item.get("flow"))
        roles, block_height = flow_roles(tpl, box)
        geometry = flow_geometry(tpl, box, block_height)
        html = resolved_box_html(box, row(text))
        return plan_text_flow(box, html, geometry), geometry, box, html


class ParagraphSpacingTest(FlowTestCase):
    def test_boxes_without_spacing_keep_their_paragraph_margins(self):
        html = '<p style="margin-top:12px">um</p><p>dois</p>'
        box = {"w": 500, "font_size": 6.4, "rich_text_version": 1}
        before = build_document(box, html)
        self.assertEqual(before.begin().blockFormat().topMargin(), 12)
        spaced = build_document({**box, "paragraph_spacing": 1.0}, html)
        self.assertEqual(spaced.begin().blockFormat().topMargin(), 0)
        self.assertGreater(spaced.begin().blockFormat().bottomMargin(), 0)
        self.assertGreater(spaced.size().height(), before.size().height())

    def test_spacing_is_clamped(self):
        self.assertEqual(paragraph_spacing_lines({"paragraph_spacing": "x"}), 0.0)
        self.assertEqual(paragraph_spacing_lines({"paragraph_spacing": 99}), 5.0)
        self.assertEqual(paragraph_spacing_lines({"paragraph_spacing": -1}), 0.0)

    def test_spreadsheet_line_breaks_become_paragraphs_only_in_flow_box(self):
        box = {"w": 1500, "font_size": 6.4, "rich_text_version": 1, "indent_px": 50}
        html = "<p>um<br>dois<br>três</p>"
        self.assertEqual(build_document(box, html).blockCount(), 1)
        flow = build_document({**box, "flow": True}, html)
        self.assertEqual(flow.blockCount(), 3)
        self.assertEqual(flow.lastBlock().blockFormat().textIndent(), 50)


class FlowRolesTest(FlowTestCase):
    def test_objects_below_the_box_follow_the_text(self):
        tpl = template()
        tpl["images"] = [{"object_id": "foto", "x": 0, "y": 0, "width": 2480, "height": 3508,
                          "path": "fundo.png"},
                         {"object_id": "brasao", "x": 100, "y": 100, "width": 200, "height": 200,
                          "path": "brasao.png"}]
        tpl["layer_order"] = ["foto", "fundo", "brasao", "titulo", "corpo", "data", "assinante"]
        box = tpl["boxes"][1]
        roles, block_height = flow_roles(tpl, box)
        named = {item["object_id"]: roles[id(item)]
                 for group in ("boxes", "images", "shapes") for item in tpl[group]}
        self.assertEqual(named, {
            "titulo": "header", "corpo": "flow", "data": "block", "assinante": "block",
            "foto": "background", "brasao": "header", "fundo": "background",
        })
        # Do pé da caixa (700 + 800) ao fim da assinatura (1900 + 160).
        self.assertEqual(block_height, 560)


class FlowPlanTest(FlowTestCase):
    def test_short_text_stays_on_one_page(self):
        plan, _geometry, _box, _html = self.plan(template(), paragraphs(1, 1))
        self.assertEqual(plan.mode, "natural")
        self.assertEqual(len(plan.pages), 1)
        self.assertEqual(plan.pages[0].body_top, 700)

    def test_long_text_continues_between_the_margins(self):
        plan, geometry, box, html = self.plan(template(), paragraphs(14))
        self.assertGreater(len(plan.pages), 2)
        self.assertEqual(plan.pages[0].first_line, 0)
        lines = document_lines(flow_document(box, html, plan.line_height, plan.paragraph_spacing))
        self.assertEqual(plan.pages[-1].last_line, len(lines) - 1)
        for previous, page in zip(plan.pages, plan.pages[1:]):
            self.assertEqual(page.first_line, previous.last_line + 1)
            self.assertAlmostEqual(page.body_top, geometry.margin_top + (
                plan.pages[1].body_top - geometry.margin_top))
        self.assertAlmostEqual(geometry.margin_top, 25 * 3508 / 297)

    def test_last_page_always_has_text_before_the_signature(self):
        tpl = template(paragraph_spacing=0.3)
        adjusted = set()
        for count in range(40, 900, 37):
            words = (SENTENCE * 60).split()[:count]
            text = "<br>".join(" ".join(words[start:start + 90]) for start in range(0, count, 90))
            plan, geometry, _box, _html = self.plan(tpl, text)
            adjusted.add(plan.mode)
            last = plan.pages[-1]
            self.assertLessEqual(plan.text_end + geometry.block_height,
                                 geometry.page_bottom + 0.5, count)
            if len(plan.pages) > 1:
                self.assertGreaterEqual(last.last_line - last.first_line + 1, MIN_LAST_LINES, count)
        self.assertIn("natural", adjusted)
        self.assertTrue(adjusted - {"natural"}, "nenhum texto precisou de ajuste")

    def test_adjustments_stay_within_their_ranges(self):
        tpl = template()
        base = tpl["boxes"][1]["line_height"]
        for count in range(40, 900, 23):
            words = (SENTENCE * 60).split()[:count]
            text = "<br>".join(" ".join(words[start:start + 90]) for start in range(0, count, 90))
            plan, *_ = self.plan(tpl, text)
            if plan.mode == "stretch":
                self.assertLessEqual(plan.line_height, base * 1.10 + 1e-9)
                self.assertLessEqual(plan.paragraph_spacing, 0.5 + 1e-9)
                self.assertLessEqual(plan.removed_lines, 3)
            elif plan.mode == "compress":
                self.assertGreaterEqual(plan.line_height, base * 0.90 - 1e-9)
                self.assertEqual(plan.removed_lines, 0)


class FlowRendererTest(FlowTestCase):
    def test_pages_keep_header_on_first_and_block_on_last(self):
        renderer = NativeRenderer(template())
        values = row(paragraphs(10))
        pages = row_page_renderers([renderer], values, values)
        self.assertGreater(len(pages), 1)
        names = [[box["object_id"] for box in page.tpl["boxes"]] for page in pages]
        self.assertEqual(names[0], ["titulo", "corpo"])
        for middle in names[1:-1]:
            self.assertEqual(middle, ["corpo"])
        self.assertEqual(names[-1], ["corpo", "data", "assinante"])
        for page in pages:
            self.assertEqual([shape["object_id"] for shape in page.tpl["shapes"]], ["fundo"])
        last = pages[-1].tpl["boxes"]
        self.assertGreater(last[2]["y"] - last[1]["y"], 0)
        self.assertEqual(last[2]["y"] - last[1]["y"], 1900 - 1650)

    def test_single_page_moves_the_block_up_to_the_text(self):
        renderer = NativeRenderer(template())
        values = row(paragraphs(1, 1))
        [page] = row_page_renderers([renderer], values, values)
        date = next(box for box in page.tpl["boxes"] if box["object_id"] == "data")
        self.assertLess(date["y"], 1650)
        self.assertIn("titulo", [box["object_id"] for box in page.tpl["boxes"]])

    def test_model_preview_without_record_keeps_the_design(self):
        designed = NativeRenderer({k: v for k, v in template().items() if k != "__flow_enabled"})
        self.assertEqual(NativeRenderer(template()).render_preview_image(None, 600),
                         designed.render_preview_image(None, 600))

    def test_preview_with_empty_flow_text_shows_the_page(self):
        # Antes, a prévia chamava a si mesma sem fim e a tela não atualizava.
        renderer = NativeRenderer(template())
        for values in ({"texto": "", "data": "", "nome": "FULANO"}, {"nome": "FULANO"}):
            with self.subTest(values=values):
                image = renderer.render_preview_image(values, 400)
                self.assertFalse(image.isNull())
                self.assertEqual(row_page_renderers([renderer], values, values), [renderer])

    def test_flow_needs_a_one_page_model(self):
        tpl = template()
        tpl.pop("__flow_enabled")
        renderer = NativeRenderer(tpl)
        self.assertIsNone(renderer.flow_box)
        values = row(paragraphs(10))
        self.assertEqual(row_page_renderers([renderer], values, values), [renderer])

    def test_preview_shows_every_page_side_by_side(self):
        renderer = NativeRenderer(template())
        single = NativeRenderer(template()).render_preview_image(row(paragraphs(1, 1)), 800)
        several = renderer.render_preview_image(row(paragraphs(10)), 800)
        self.assertGreater(several.width() / several.height(), single.width() / single.height())

    def test_continuation_is_drawn_and_page_is_not_blank(self):
        renderer = NativeRenderer(template())
        values = row(paragraphs(10))
        pages = row_page_renderers([renderer], values, values)
        image = pages[1].render_preview_image(values, 400)
        background = image.pixelColor(2, 2)
        width, height = image.width(), image.height()
        center = [image.pixelColor(x, y) for x in range(width // 5, width * 4 // 5, 5)
                  for y in range(height // 5, height * 4 // 5, 5)]
        self.assertTrue(any(color != background for color in center))


class FlowCliTest(FlowTestCase):
    def run_cli(self, *argv):
        from features.cli import app as cli
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = cli.main(["--json", "--silencioso", *map(str, argv)])
        return code, json.loads(output.getvalue())

    def test_create_describe_and_generate_flow_document(self):
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            ops = [
                {"op": "adicionar_texto", "texto": "TÍTULO", "x_mm": 25, "y_mm": 20,
                 "largura_mm": 160, "tamanho": 16},
                {"op": "adicionar_texto", "texto": "{texto}", "x_mm": 25, "y_mm": 50,
                 "largura_mm": 160, "altura_mm": 60, "tamanho": 12.8, "alinhamento": "justificado",
                 "recuo_mm": 15, "espaco_paragrafos": 0.5, "texto_corrido": True,
                 "margem_cima_mm": 25, "margem_baixo_mm": 25, "nome": "corpo"},
                {"op": "adicionar_texto", "texto": "{data}", "x_mm": 25, "y_mm": 125,
                 "largura_mm": 160, "tamanho": 12.8, "alinhamento": "direita"},
            ]
            (folder / "ops.json").write_text(json.dumps(ops), encoding="utf-8")
            model = folder / "referencia.fornax"
            code, created = self.run_cli("criar", "Referência", "--tipo", "textos-longos",
                                         "--ops", folder / "ops.json",
                                         "--saida", model)
            self.assertEqual(code, 0, created)
            code, described = self.run_cli("inspecionar", model)
            self.assertEqual(code, 0, described)
            self.assertEqual(described["tipo_de_modelo"], "textos-longos")
            self.assertEqual(described["tamanho_mm"], [210.0, 297.0])
            layers = [layer for page in described["paginas"] for layer in page["camadas"]]
            body = next(layer for layer in layers if layer.get("nome") == "corpo")
            self.assertEqual(body["texto_corrido"], {"margem_cima_mm": 25.0, "margem_baixo_mm": 25.0})
            self.assertEqual(body["espaco_paragrafos"], 0.5)

            data = folder / "dados.csv"
            with data.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["texto", "data"])
                writer.writerow([SENTENCE, "10/12/2026"])
                writer.writerow(["\n".join([SENTENCE * 4] * 14), "10/12/2026"])
            code, result = self.run_cli("gerar", model, "--dados", data, "--saida", folder / "out",
                                        "--formato", "png")
            self.assertEqual(code, 0, result)
            names = sorted(Path(path).name for path in result["arquivos"])
            self.assertTrue(any(name.endswith("_pag1.png") for name in names), names)
            self.assertGreater(len(names), 3)
            code, grouped = self.run_cli("gerar", model, "--dados", data, "--saida", folder / "out",
                                         "--formato", "pdf-agrupado")
            self.assertEqual(code, 0, grouped)
            from pypdf import PdfReader
            reader = PdfReader(grouped["arquivos"][0])
            self.assertEqual(len(reader.pages), len(names))

    def test_second_flow_box_replaces_the_first(self):
        from features.cli.editing import apply_operations
        from core.model_document import normalize_model_document
        with TemporaryDirectory() as folder:
            model = Path(folder) / "m.fornax"
            code, _ = self.run_cli("criar", "M", "--tipo", "textos-longos", "--largura-mm", 100,
                                   "--altura-mm", 100, "--saida", model)
            self.assertEqual(code, 0)
            from features.cli.models import load_model
            document = load_model(str(model)).document
            document, _report, _files = apply_operations(document, [
                {"op": "adicionar_texto", "texto": "a", "texto_corrido": True},
                {"op": "adicionar_texto", "texto": "b", "texto_corrido": True},
            ])
            boxes = normalize_model_document(document)["pages"][0]["boxes"]
            self.assertEqual([bool(box.get("flow")) for box in boxes], [False, True])

    def test_model_type_is_locked_in_the_command_line(self):
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            flow = json.dumps([{"op": "adicionar_texto", "texto": "{texto}", "texto_corrido": True}])
            back = json.dumps([{"op": "verso", "acao": "adicionar"}])
            # Cartões (o padrão) não têm texto corrido; textos longos não têm verso.
            code, refused = self.run_cli("criar", "C", "--ops", flow, "--saida", folder / "c.fornax")
            self.assertNotEqual(code, 0)
            self.assertIn("textos longos", json.dumps(refused, ensure_ascii=False))
            code, refused = self.run_cli("criar", "L", "--tipo", "textos-longos", "--ops", back,
                                         "--saida", folder / "l.fornax")
            self.assertNotEqual(code, 0)
            self.assertIn("verso", json.dumps(refused, ensure_ascii=False))
            code, _ = self.run_cli("criar", "C", "--ops", back, "--saida", folder / "c.fornax")
            self.assertEqual(code, 0)
            code, described = self.run_cli("inspecionar", folder / "c.fornax")
            self.assertEqual(described["tipo_de_modelo"], "cartoes")
            # O exemplo e a base dizem o tipo; pedir outro é recusado.
            code, refused = self.run_cli("criar", "X", "--exemplo", "personnel", "--tipo", "organograma",
                                         "--saida", folder / "x.fornax")
            self.assertNotEqual(code, 0)
            self.assertIn("type_locked", json.dumps(refused))
            code, refused = self.run_cli("criar", "Y", "--base", folder / "c.fornax",
                                         "--tipo", "textos-longos", "--saida", folder / "y.fornax")
            self.assertIn("type_locked", json.dumps(refused))
            code, organogram = self.run_cli("criar", "O", "--tipo", "organograma",
                                            "--saida", folder / "o.fornax")
            self.assertEqual(code, 0, organogram)
            code, described = self.run_cli("inspecionar", folder / "o.fornax")
            self.assertEqual(described["tipo_de_modelo"], "organograma")
            self.assertIsNotNone(described["organograma"])
            # 'aplicar' não troca o tipo de um modelo.
            code, internal = self.run_cli("documento", folder / "c.fornax")
            self.assertEqual(code, 0, internal)
            document = internal.get("documento", internal)
            document["model_type"] = "long_text"
            (folder / "doc.json").write_text(json.dumps(document), encoding="utf-8")
            code, refused = self.run_cli("aplicar", folder / "c.fornax", "--documento", folder / "doc.json")
            self.assertIn("type_locked", json.dumps(refused))
            code, examples = self.run_cli("exemplos")
            kinds = {item["id"]: item["tipo"] for item in examples["exemplos"]}
            self.assertEqual(kinds["personnel"], "cartoes")
            self.assertEqual(kinds["corporate-organogram"], "organograma")


if __name__ == "__main__":
    unittest.main()
