"""PDF editável: um item por arquivo, com textos de verdade e sem as assinaturas."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QTableWidgetItem
from pypdf import PdfReader

from core.fornax_container import FULL_MODE, SIGNATURES_MODE, open_public_fornax, save_protected_fornax
from core.model_document import normalize_model_document
from core.paths import get_models_dir
from core.template_manager import slugify_model_name
from core.text_flow import document_lines, flow_document
from core.ui_font import install_ui_font
from features.cli import app as cli
from features.generator import editable_pdf
from features.generator.editable_pdf import editable_pdf_name, save_editable_pdf
from features.generator.renderer import NativeRenderer, draw_document_lines, resolved_box_html

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "assets" / "templates" / "models"
BIRTHDAY = MODELS / "birthday-personnel.fornax"
PRAISE = MODELS / "praise-reference.fornax"
BOARD = MODELS / "corporate-organogram.fornax"
ROW = {"nome": "Ana Conceição", "cargo": "Analista", "data": "12 de março"}
LONG = "\n".join(
    f"Parágrafo P{number:02d}, com acentuação e um texto comprido o bastante para ocupar mais de uma "
    "linha da folha, como nas referências de verdade." for number in range(40))


def text_box(x, y, html, **extra):
    return {"x": x, "y": y, "w": 500, "h": 90, "html": html, "rich_text_version": 1, "font_size": 12,
            "font_color": "#000000", **extra}


def small_model(front, back=None, **extra):
    """Cartão de 90 × 50 mm com as caixas de cada lado; ``extra`` entra só na frente."""
    fields = set(re.findall(r"\{(\w+)\}", "".join(box["html"] for box in front)))
    document = normalize_model_document({
        "name": "Cartão", "canvas_size": {"w": 1063, "h": 591}, "target_w_mm": 90, "target_h_mm": 50,
        "boxes": front, "placeholders": sorted(fields), **extra})
    if back is not None:
        document["pages"].append({**small_model(back)["pages"][0], "page_id": "back", "name": "Verso"})
    return document


def page_sizes_mm(pdf):
    return [tuple(round(float(side) * 25.4 / 72, 2) for side in page.mediabox[2:]) for page in pdf.pages]


def run_cli(*argv):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = cli.main(["--json", "--silencioso", *map(str, argv)])
    return code, json.loads(output.getvalue())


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
        self.target = self.root / "item.pdf"

    def signature(self, **extra):
        path = self.root / "assinatura.png"
        image = QImage(300, 100, QImage.Format.Format_ARGB32)
        image.fill(QColor("#112233"))
        image.save(str(path))
        return {"signature_id": "s1", "path": str(path), "x": 300, "y": 400, "width": 300, "height": 100, **extra}


class EditablePdfTest(Base):
    def save(self, document, row=ROW, **options):
        return save_editable_pdf(document, self.target, dict(row), dict(row), **options)

    def test_texts_are_real_and_the_page_has_the_exact_size(self):
        model = open_public_fornax(BIRTHDAY)
        saved = self.save(model.document(), asset_provider=model.asset)
        pdf = PdfReader(self.target)
        self.assertEqual((saved.pages, page_sizes_mm(pdf)), (1, [(148.0, 105.0)]))
        text = pdf.pages[0].extract_text()
        self.assertIn("Ana Conceição", text)
        self.assertIn("12 de março", text)
        # O Qt grava alguns espaços como tabulação, e o texto sairia estranho ao editar.
        self.assertNotIn("\t", text)
        self.assertEqual([path.name for path in self.root.iterdir()], ["item.pdf"])

    def test_front_back_and_links(self):
        front = [text_box(50, 50, "<p>{nome}</p>", has_link=True, link_key="url")]
        document = small_model(front, [text_box(50, 50, "<p>Verso de {nome}</p>")])
        self.assertEqual(self.save(document, {"nome": "Ana", "url": "https://example.org/a"}).pages, 2)
        pdf = PdfReader(self.target)
        self.assertEqual(page_sizes_mm(pdf), [(90.0, 50.0)] * 2)
        self.assertEqual([" ".join(page.extract_text().split()) for page in pdf.pages], ["Ana", "Verso de Ana"])
        self.assertEqual([[note.get_object()["/A"]["/URI"] for note in page.annotations or []] for page in pdf.pages],
                         [["https://example.org/a"], []])

    def test_each_sheet_of_a_long_text_has_only_its_own_paragraphs(self):
        model = open_public_fornax(PRAISE)
        names = set(re.findall(r"\{(\w+)\}", json.dumps(model.document(), ensure_ascii=False)))
        saved = self.save(model.document(), {**dict.fromkeys(names, "Ana"), "texto_longo": LONG},
                          asset_provider=model.asset)
        found = [re.findall(r"P\d\d", page.extract_text()) for page in PdfReader(self.target).pages]
        self.assertEqual(saved.pages, len(found))
        self.assertGreater(len(found), 1)
        # Sem repetição: o texto inteiro em todas as folhas apareceria ao abrir no editor de PDF.
        self.assertEqual([name for sheet in found for name in sheet], [f"P{number:02d}" for number in range(40)])

    def test_drawing_line_by_line_gives_the_same_image(self):
        # A linha a linha só existe no PDF editável; a tela e a impressão desenham o texto inteiro.
        box = text_box(0, 0, "", w=900, align="justify", indent_px=60)
        doc = flow_document(box, resolved_box_html({**box, "html": "<p>{t}</p>", "flow": True}, {
            "t": "<br>".join(f"<b>Parágrafo {n}</b> com <i>itálico</i>, <u>sublinhado</u> e um texto que passa "
                             "para a linha de baixo mais de uma vez, até o fim." for n in range(4))}), 1.15, .5)
        lines = document_lines(doc)
        self.assertGreater(len(lines), 8)
        pictures = []
        for draw in (lambda painter: doc.drawContents(painter),
                     lambda painter: draw_document_lines(painter, doc, 0, len(lines) - 1)):
            picture = QImage(920, int(doc.size().height()) + 20, QImage.Format.Format_ARGB32_Premultiplied)
            picture.fill(QColor("white"))
            painter = QPainter(picture)
            draw(painter)
            painter.end()
            pictures.append(picture)
        self.assertEqual(pictures[0], pictures[1])
        blank = QImage(pictures[0].size(), pictures[0].format())
        blank.fill(QColor("white"))
        self.assertNotEqual(pictures[0], blank)

    def test_signatures_stay_out_and_are_counted(self):
        document = small_model([text_box(50, 50, "<p>{nome}</p>")], signatures=[self.signature()])
        drawn = []
        original = NativeRenderer.paint_card

        def recording(renderer, painter, plain, rich, *args, **kwargs):
            drawn.append(plain)
            return original(renderer, painter, plain, rich, *args, **kwargs)

        with patch.object(NativeRenderer, "paint_card", recording):
            self.assertEqual(self.save(document).signatures, 1)
        self.assertEqual(drawn[0]["__signature_visibility__"], {"s1": False})
        self.assertEqual(list(PdfReader(self.target).pages[0].images), [])
        # Desmarcada na tabela, ela não ia aparecer: não há o que avisar.
        self.assertEqual(self.save(document, {**ROW, "__signature_visibility__": {"s1": False}}).signatures, 0)

    def test_an_image_of_the_model_stays_as_an_image(self):
        picture = {**self.signature(), "object_id": "i1"}
        picture.pop("signature_id")
        self.save(small_model([text_box(50, 50, "<p>{nome}</p>")], images=[picture]))
        self.assertEqual(len(PdfReader(self.target).pages[0].images), 1)

    def test_transparency_goes_inside_the_image(self):
        # O LibreOffice Draw ignora a transparência gravada fora da imagem.
        path = self.root / "foto.png"
        image = QImage(40, 20, QImage.Format.Format_RGB32)
        image.fill(QColor("#aa3311"))
        image.save(str(path))
        self.save(small_model([text_box(50, 50, "<p>{nome}</p>")], images=[
            {"path": str(path), "x": 300, "y": 300, "width": 200, "height": 100, "opacity": .3, "layer_id": 9}]))
        page = PdfReader(self.target).pages[0]
        masks = [item.get_object()["/SMask"].get_object() for item in page["/Resources"]["/XObject"].values()]
        self.assertEqual([set(mask.get_data()) for mask in masks], [{round(255 * .3)}])
        states = [state.get_object() for state in page["/Resources"]["/ExtGState"].get_object().values()]
        self.assertEqual({float(state.get("/ca", 1)) for state in states}, {1.0})
        faded = editable_pdf._faded(image, .5).pixelColor(3, 3)
        self.assertEqual((faded.name(), faded.alpha()), ("#aa3311", 128))

    def test_a_failure_keeps_the_file_that_was_already_there(self):
        self.target.write_bytes(b"o arquivo de antes")
        with patch.object(editable_pdf, "inject_pdf_links", side_effect=OSError("disco cheio")):
            with self.assertRaises(OSError):
                self.save(small_model([text_box(50, 50, "<p>{nome}</p>")]))
        self.assertEqual(self.target.read_bytes(), b"o arquivo de antes")
        self.assertEqual([path.name for path in self.root.iterdir()], ["item.pdf"])

    def test_board_is_refused(self):
        with self.assertRaisesRegex(ValueError, "Gerar material"):
            self.save(open_public_fornax(BOARD).document())
        self.assertFalse(self.target.exists())

    def test_suggested_name(self):
        self.assertEqual(editable_pdf_name("{nome} - {cargo}", ROW), "Ana Conceição - Analista - editável.pdf")
        long_name = editable_pdf_name("{nome}", {"nome": "a" * 400})
        self.assertTrue(long_name.endswith(" - editável.pdf"))
        self.assertLess(len(long_name), 200)


class CommandTest(Base):
    def test_command_saves_the_chosen_row(self):
        rows = json.dumps([{**ROW, "nome": "Bia"}, ROW], ensure_ascii=False)
        code, result = run_cli("pdf-editavel", BIRTHDAY, "--saida", self.target, "--dados", rows, "--linha", 2)
        self.assertEqual((code, result["paginas"], result["assinaturas_de_fora"]), (0, 1, 0), result)
        self.assertIn("Ana Conceição", PdfReader(result["arquivo"]).pages[0].extract_text())
        again = ("pdf-editavel", BIRTHDAY, "--saida", self.target, "--dados", rows)
        code, result = run_cli(*again)
        self.assertEqual((code != 0, result["erro"]["codigo"]), (True, "already_exists"))
        self.assertEqual(run_cli(*again, "--substituir")[0], 0)
        self.assertIn("Bia", PdfReader(self.target).pages[0].extract_text())

    def test_refusals(self):
        for model, target, expected in ((BIRTHDAY, "item.png", "invalid_output"), (BOARD, "item.pdf", "unsupported")):
            with self.subTest(expected):
                code, result = run_cli("pdf-editavel", model, "--saida", self.root / target)
                self.assertNotEqual(code, 0)
                self.assertEqual(result["erro"]["codigo"], expected)
        self.assertEqual(list(self.root.iterdir()), [])


class WindowTest(Base):
    def setUp(self):
        super().setUp()
        from features.workspace.main_window import MainWindow
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.enterContext(patch("core.paths._data_home", return_value=self.root / "data"))
        self.enterContext(patch("core.settings.get_app_settings", return_value=settings))
        self.enterContext(patch("features.workspace.main_window.get_app_settings", return_value=settings))
        self.enterContext(patch("features.workspace.live_control.server_names",
                                return_value=[str(self.root / "canal")]))
        self.window = MainWindow()
        self.window._discard_without_prompt = True
        self.addCleanup(self.window.close)
        self.action = self.window._item_pdf_action
        self.folder = self.root / "saida"
        self.folder.mkdir()

    def fill(self, *rows):
        self.window.live_control.handle({"acao": "planilha_definir", "linhas": list(rows)})

    def trigger(self, button=QMessageBox.StandardButton.Ok):
        """Aciona o comando, responde ao aviso e devolve (nome sugerido, título, textos)."""
        suggested, notice = [], []

        def choose(_window, name):
            suggested.append(name)
            return self.target

        def answer():
            box = QApplication.activeModalWidget()
            notice.extend((box.windowTitle(), f"{box.text()}\n{box.informativeText()}"))
            (box.button(button) if isinstance(button, QMessageBox.StandardButton) else next(
                item for item in box.findChildren(QPushButton) if item.text() == button)).click()

        timer = QTimer(singleShot=True, timeout=answer)
        timer.start(0)
        with patch("features.workspace.item_pdf.ask_path", choose):
            self.action.trigger()
        return (suggested or [None])[0], *notice

    def test_saves_the_item_shown_and_opens_it_only_when_asked(self):
        self.fill({**ROW, "nome": "Bia", "cópias": 0}, {**ROW, "cópias": 7})
        self.window.table_panel.table.setCurrentCell(1, 1)
        with patch("features.workspace.item_pdf.QDesktopServices.openUrl", lambda url: opened.append(url)):
            opened = []
            name, title, text = self.trigger()
            self.assertEqual(opened, [])
            self.assertTrue(name.endswith(" - editável.pdf"), name)
            self.assertEqual(title, "PDF editável salvo")
            self.assertNotIn("assinatura", text)
            pdf = PdfReader(self.target)
            self.assertEqual(len(pdf.pages), 1)  # as cópias são só para imprimir
            self.assertIn("Ana Conceição", pdf.pages[0].extract_text())
            # A linha com zero cópias também pode ser salva: é ela que está na prévia.
            self.window.table_panel.table.setCurrentCell(0, 1)
            self.trigger("Abrir PDF")
            self.assertEqual([url.toLocalFile() for url in opened], [str(self.target)])
            self.assertIn("Bia", PdfReader(self.target).pages[0].extract_text())

    def test_failure_is_explained(self):
        self.fill(ROW)
        with patch("features.workspace.item_pdf.save_editable_pdf", side_effect=PermissionError("negado")):
            _name, title, text = self.trigger()
        self.assertEqual(title, "Não foi possível salvar o PDF")
        self.assertIn("aberto em outro programa", text)

    def test_menu_and_right_click_follow_the_model(self):
        self.assertTrue(self.action.isVisible() and self.action.isEnabled())
        preview = self.window.preview_panel.preview
        self.assertEqual(preview.contextMenuPolicy(), Qt.ContextMenuPolicy.CustomContextMenu)
        preview.customContextMenuRequested.emit(QPoint(5, 5))
        menu = QApplication.activePopupWidget()
        self.assertEqual([item.text() for item in menu.actions()], ["Salvar item em PDF editável…"])
        menu.close()
        # O organograma já sai com textos de verdade em Gerar material.
        self.assertEqual(run_cli("criar", "Quadro", "--exemplo", "corporate-organogram")[0], 0)
        handle = self.window.live_control.handle
        handle({"acao": "recarregar"})
        handle({"acao": "selecionar_modelo", "nome": "Quadro", "descartar": True})
        self.assertEqual(self.window._active_model_slug(), slugify_model_name("Quadro"))
        self.assertFalse(self.action.isVisible() or self.action.isEnabled())
        preview.customContextMenuRequested.emit(QPoint(5, 5))
        self.assertIsNone(QApplication.activePopupWidget())

    def test_ai_does_the_same_without_questions(self):
        self.fill({**ROW, "nome": "Bia"}, ROW)
        handle = self.window.live_control.handle_line

        def ask(**request):
            return handle(json.dumps({"acao": "pdf_editavel", **request}).encode())

        target = self.folder / "nova pasta" / "item.pdf"
        reply = ask(saida=str(target), linha=2)
        self.assertEqual(reply.get("paginas", reply), 1)
        self.assertIn("Ana Conceição", PdfReader(target).pages[0].extract_text())
        self.assertEqual(ask(saida=str(target))["erro"]["codigo"], "already_exists")
        self.assertEqual(ask(saida=str(target), linha=1, substituir=True)["paginas"], 1)
        self.assertIn("Bia", PdfReader(target).pages[0].extract_text())
        self.assertEqual(ask()["erro"]["codigo"], "invalid_value")
        self.assertEqual(ask(saida=str(self.folder / "x.png"))["erro"]["codigo"], "invalid_output")
        self.assertIn("erro", ask(saida=str(self.folder / "y.pdf"), linha=9))

    def test_protected_model_is_saved_only_after_the_password(self):
        document = small_model([text_box(50, 50, "<p>{nome}</p>")], signatures=[self.signature()])
        handle = self.window.live_control.handle
        for mode in (FULL_MODE, SIGNATURES_MODE):
            with self.subTest(mode):
                name = f"Protegido {mode}"
                save_protected_fornax({**document, "name": name}, get_models_dir() / f"{slugify_model_name(name)}.fornax",
                                      "senha-de-teste-1", mode=mode)
                before = handle({"acao": "modelos"})["modelos"]
                handle({"acao": "recarregar"})
                models = handle({"acao": "modelos"})["modelos"]
                new = next(index for index, model in enumerate(models) if model not in before)
                self.window.preview_panel.cbo_models.setCurrentIndex(new)
                if mode == FULL_MODE:
                    self.assertFalse(self.action.isEnabled())
                handle({"acao": "desbloquear", "senha": "senha-de-teste-1"})
                self.assertTrue(self.action.isEnabled())
                self.fill({"nome": "Ana Conceição"})
                _name, title, text = self.trigger()
                self.assertEqual(title, "PDF editável salvo")
                self.assertIn("A assinatura ficou de fora", text)
                page = PdfReader(self.target).pages[0]
                self.assertEqual((page.extract_text().strip(), list(page.images)), ("Ana Conceição", []))

    def test_photo_folder_missing_stops_before_saving(self):
        self.fill(ROW)
        from features.generator.job import GenerationProblem
        problem = GenerationProblem("dynamic_image_dir_missing", "Fotos", "Escolha a pasta das fotos.")
        with patch("features.workspace.item_pdf.check_dynamic_images", side_effect=problem):
            _name, title, text = self.trigger()
        self.assertEqual((title, text.strip()), ("Fotos", "Escolha a pasta das fotos."))
        self.assertFalse(self.target.exists())


if __name__ == "__main__":
    unittest.main()
