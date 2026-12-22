"""Comando ``comparar``: refazer um documento a partir da foto dele."""

import json
import unittest

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPolygonF, QTransform

from core.model_types import CARDS, with_model_type
from features.cli.authoring import blank_document
from features.cli.editing import apply_operations
from features.generator.reference_compare import PhotoError, ReferenceCompare, load_photo
from features.generator.renderer import renderers_for_document

from test_ai_control import Base, run_cli

CORNERS = ((9.0, 12.5), (92.0, 8.0), (95.5, 90.0), (5.0, 86.0))
LAYERS = [
    {"op": "adicionar_forma", "nome": "Faixa", "forma": "retangulo", "x_mm": 15, "y_mm": 12, "largura_mm": 118,
     "altura_mm": 12, "cor": "#1f3a5f"},
    {"op": "adicionar_texto", "nome": "Título", "texto": "CERTIFICADO", "x_mm": 24, "y_mm": 32, "largura_mm": 100,
     "tamanho": 30, "negrito": True, "alinhamento": "centro"},
    {"op": "adicionar_texto", "nome": "Corpo", "texto": "Concluiu o curso de informática básica com quarenta horas",
     "x_mm": 14, "y_mm": 55, "largura_mm": 120, "tamanho": 12, "alinhamento": "centro"},
    {"op": "adicionar_texto", "nome": "Diretora", "texto": "Diretora da escola", "x_mm": 20, "y_mm": 85,
     "largura_mm": 50, "tamanho": 11, "alinhamento": "centro"},
]


def certificate(shift=None, size=None):
    operations = []
    for operation in LAYERS:
        operation = dict(operation)
        dx, dy = (shift or {}).get(operation["nome"], (0, 0))
        operation["x_mm"] += dx
        operation["y_mm"] += dy
        if operation["nome"] in (size or {}):
            operation["tamanho"] = size[operation["nome"]]
        operations.append(operation)
    document = blank_document("Certificado", 148, 105, "#ffffff")
    with_model_type(document, CARDS)
    return apply_operations(document, operations)[0]


class CompareTest(Base):
    def setUp(self):
        super().setUp()
        self.photo = self.root / "foto.jpg"
        self.take_photo(certificate())

    def take_photo(self, document):
        """Foto torta sobre uma mesa escura, com a luz caindo para um lado."""
        page = renderers_for_document(document)[0].render_preview_image(None, 1700)
        width, height = 2000, 1450
        photo = QImage(width, height, QImage.Format.Format_RGB32)
        photo.fill(QColor("#6b5238"))
        source = QPolygonF([QPointF(0, 0), QPointF(page.width(), 0), QPointF(page.width(), page.height()),
                            QPointF(0, page.height())])
        target = QPolygonF([QPointF(x * width / 100, y * height / 100) for x, y in CORNERS])
        painter = QPainter(photo)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setTransform(QTransform.quadToQuad(source, target))
        painter.drawImage(0, 0, page)
        painter.resetTransform()
        for step in range(20):
            painter.fillRect(QRectF(width * step / 20, 0, width / 20, height), QColor(40, 25, 5, step * 4))
        painter.end()
        photo.save(str(self.photo), "JPG", 80)

    def test_shifts_and_text_sizes_are_measured(self):
        shift = {"Título": (3, -4), "Corpo": (-2, 2.5), "Diretora": (0, -3)}
        model = certificate(shift, {"Título": 25})
        found = ReferenceCompare(model, load_photo(self.photo), corners=CORNERS).compare()
        layers = {layer["nome"]: layer for layer in found.layers}
        self.assertEqual((set(layers), found.unmatched), ({"Faixa", "Título", "Corpo", "Diretora"}, []))
        self.assertTrue(layers["Faixa"]["no_lugar"])
        for name in ("Corpo", "Diretora"):
            self.assertAlmostEqual(layers[name]["mover_x_mm"], -shift[name][0], delta=.5)
            self.assertAlmostEqual(layers[name]["mover_y_mm"], -shift[name][1], delta=.5)
        self.assertAlmostEqual(layers["Título"]["tamanho_sugerido_pt"], 30, delta=1)
        # O azul da faixa (#1f3a5f) sai perto do verdadeiro, mesmo com a sombra da foto.
        colors = [QColor(entry["cor"]) for entry in found.colors]
        self.assertTrue(any(abs(color.red() - 0x1f) + abs(color.green() - 0x3a) + abs(color.blue() - 0x5f) < 60
                            for color in colors), found.colors)

    def test_one_round_of_suggestions_puts_everything_in_place(self):
        """O caminho inteiro pela linha de comando, como um assistente faria."""
        path = self.root / "modelo.fornax"
        operations = json.dumps([{**operation, "y_mm": operation["y_mm"] + (3 if operation["nome"] == "Corpo" else 0),
                                  **({"tamanho": 24} if operation["nome"] == "Título" else {})}
                                 for operation in LAYERS])
        code, reply = run_cli("criar", "Certificado", "--saida", path, "--largura-mm", 148, "--altura-mm", 105,
                              "--ops", operations)
        self.assertEqual(code, 0, reply)
        command = ("comparar", path, "--referencia", self.photo, "--saida", self.root / "comparacao.png",
                   "--cantos", " ".join(f"{x},{y}" for x, y in CORNERS))
        code, first = run_cli(*command)
        self.assertEqual(code, 0, first)
        self.assertEqual({operation["op"] for operation in first["operacoes_sugeridas"]}, {"alterar"})
        code, reply = run_cli("editar", path, "--ops", json.dumps(first["operacoes_sugeridas"]))
        self.assertEqual(code, 0, reply)
        code, second = run_cli(*command)
        self.assertEqual(code, 0, second)
        for layer in second["camadas"]:
            with self.subTest(camada=layer["nome"]):
                self.assertLess(abs(layer["mover_x_mm"]) + abs(layer["mover_y_mm"]), 1.2)

    def test_modes_area_and_ruler(self):
        path = self.root / "modelo.fornax"
        run_cli("criar", "Certificado", "--saida", path, "--largura-mm", 148, "--altura-mm", 105,
                "--ops", json.dumps(LAYERS))
        corners = " ".join(f"{x},{y}" for x, y in CORNERS)
        sizes = {}
        for mode in ("sobrepor", "lado-a-lado", "referencia", "foto"):
            output = self.root / f"{mode}.png"
            code, reply = run_cli("comparar", path, "--referencia", self.photo, "--saida", output, "--modo", mode,
                                  "--cantos", corners, "--lado-max", 900)
            self.assertEqual(code, 0, reply)
            self.assertEqual(QImage(str(output)).width(), reply["largura_px"])
            self.assertLessEqual(max(reply["largura_px"], reply["altura_px"]), 900 + 60)
            sizes[mode] = reply
        self.assertNotIn("operacoes_sugeridas", sizes["foto"])
        code, reply = run_cli("comparar", path, "--referencia", self.photo, "--saida", self.root / "zoom.png",
                              "--cantos", corners, "--area-mm", "20,30,60,30")
        self.assertEqual((code, reply["area_mm"]), (0, [20, 30, 60, 30]))
        self.assertGreater(reply["pixels_por_mm"], sizes["sobrepor"]["pixels_por_mm"] * 1.5)

    def test_mistakes_are_explained(self):
        path = self.root / "modelo.fornax"
        run_cli("criar", "Certificado", "--saida", path, "--ops", json.dumps(LAYERS))
        pdf = self.root / "certificado.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF")
        output = self.root / "saida.png"
        for reference, extra, code in ((self.root / "nao-existe.png", (), "invalid_reference"),
                                       (pdf, (), "invalid_reference"),
                                       (self.photo, ("--cantos", "1,2 3,4"), "invalid_value"),
                                       (self.photo, ("--cantos", "0,0 100,100 100,0 0,100"), "invalid_reference"),
                                       (self.photo, ("--pagina", "5"), None)):
            with self.subTest(referencia=reference.name, extra=extra):
                exit_code, reply = run_cli("comparar", path, "--referencia", reference, "--saida", output, *extra)
                self.assertNotEqual(exit_code, 0, reply)
                if code:
                    self.assertEqual(reply["erro"]["codigo"], code)
        same = self.root / "logo.png"
        exit_code, reply = run_cli("comparar", path, "--referencia", same, "--saida", same)
        self.assertEqual((exit_code, reply["erro"]["codigo"]), (2, "invalid_output"))
        with self.assertRaises(PhotoError):
            load_photo(pdf)

    def test_the_wrong_paper_shape_is_noticed(self):
        """Modelo em pé e foto deitada: o tamanho do papel está errado."""
        document = blank_document("Certificado", 105, 148, "#ffffff")
        with_model_type(document, CARDS)
        found = ReferenceCompare(document, load_photo(self.photo), corners=CORNERS).compare(suggest=False)
        self.assertTrue(found.notes)


if __name__ == "__main__":
    unittest.main()
