"""Fases 2 a 5 do tutorial: do começo ao fim com a ajuda e os desvios feitos à mão."""
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from pypdf import PdfReader

from core.starter_templates import TEMPLATES_DIR
from features.tutorial import catalog
from features.tutorial.people import NAMES
from features.workspace import main_window as workspace_module
from tutorial_driver import PhaseCase
from qt_waiting import wait_until

MM = 72 / 25.4


class WholePhaseTest(PhaseCase):
    def test_christmas_card(self):
        self.start("natal")
        cards = self.made(".jpg")
        self.assertEqual(len(cards), 10)
        image = QImage(str(cards[0]))
        self.assertEqual((image.width(), image.height()), (2480, 1748))  # A5 deitado a 300 DPI
        self.assertIn("natal", catalog.done_phases())
        page = self.saved_document()["pages"][0]
        band = next(shape for shape in page["shapes"] if not shape.get("is_document_background"))
        self.assertLess(band["fill_opacity"], 0.95)

    def test_digital_invitation_has_a_link_on_the_map(self):
        self.start("digital")
        files = self.made(".pdf")
        self.assertEqual(len(files), 10)
        page = PdfReader(str(files[0])).pages[0]
        self.assertAlmostEqual(float(page.mediabox.width), 90 * MM, delta=1)
        self.assertAlmostEqual(float(page.mediabox.height), 160 * MM, delta=1)
        links = [note.get_object()["/A"]["/URI"] for note in page["/Annots"]]
        self.assertEqual(len(links), 1)
        self.assertTrue(str(links[0]).startswith("https://"))

    def test_photo_badge(self):
        self.start("cracha")
        cards = [QImage(str(path)) for path in self.made(".jpg")]
        self.assertEqual(len(cards), 10)
        # A foto muda de um crachá para o outro, no mesmo lugar.
        colors = {card.pixelColor(card.width() // 2, int(card.height() * 0.49)).name() for card in cards}
        self.assertGreater(len(colors), 5)
        self.assertTrue(self.window.start_image_folder)
        self.tutorial.finish()
        self.assertEqual(self.window.start_image_folder, "")

    def test_badges_on_printing_sheets(self):
        folders, real = [], workspace_module.SheetPreviewWorker

        def worker(template, *values, **options):
            folders.append(template.get("__dynamic_image_dir") or "")
            return real(template, *values, **options)
        self.enterContext(patch.object(workspace_module, "SheetPreviewWorker", worker))
        self.start("impressao")
        # A prévia "Folha de impressão" também mostra as fotos.
        self.assertTrue(folders and folders[-1].endswith("fotos"), folders)
        files = self.made(".pdf")
        self.assertEqual(len(files), 1)
        pages = PdfReader(str(files[0])).pages
        # Dez crachás em uma folha A4, com o verso na página seguinte.
        self.assertEqual(len(pages), 2)
        self.assertEqual(sorted(round(float(side) / MM) for side in pages[0].mediabox[2:]), [210, 297])
        settings = self.saved_document()["imposition_settings"]
        self.assertTrue(settings["enabled"])
        self.assertEqual(settings["active_preset_name"], "Crachás na folha A4")


class ArtTest(unittest.TestCase):
    def test_backgrounds_are_larger_than_the_sheet(self):
        """O tutorial ensina a diminuir a imagem, nunca a esticar uma pequena."""
        sheets = {"natal/fundo-natal.jpg": (210, 148), "digital/fundo-formatura.jpg": (90, 160),
                  "cracha/fundo-cracha.jpg": (54, 86), "impressao/verso-cracha.jpg": (54, 86),
                  "certificado/fundo-certificado.jpg": (297, 210), "boletim/fundo-boletim.jpg": (148, 210),
                  "texto-longo/papel-timbrado.jpg": (210, 297), "organograma/fundo-cartao.jpg": (90, 130)}
        for name, sheet in sheets.items():
            image = QImage(str(TEMPLATES_DIR / "tutorial" / name))
            for pixels, side in zip((image.width(), image.height()), sheet):
                self.assertAlmostEqual(pixels / (side / 25.4 * 300), 1.15, delta=0.01, msg=name)


class ByHandTest(PhaseCase):
    def test_known_steps_only_point_when_asked(self):
        self.start("natal", until="save")
        # O passo já ensinado diz o objetivo, sem contornar nada.
        self.assertTrue(self.tutorial.steps["save"].known)
        self.assertEqual(self.bubble.help_button.text(), "Mostrar onde")
        self.assertIsNotNone(self.tutorial._hidden)
        self.bubble.help_button.click()
        self.assertEqual(self.bubble.help_button.text(), "Fazer por mim")
        self.assertIsNone(self.tutorial._hidden)

    def test_after_asking_where_the_text_panel_goes_dark(self):
        # A regra que mantém o balão longe do painel valia também depois, e ele ficava aceso.
        self.start("natal", until="save")
        coach, panel = self.tutorial.coach, self.tutorial.editor._text_section
        self.assertIn(self.tutorial._at(panel), coach._lit())
        self.bubble.help_button.click()
        self.assertNotIn(self.tutorial._at(panel), coach._lit())

    def test_size_chosen_upright_asks_to_turn_the_sheet(self):
        self.start("natal", until="size")
        sizes = self.tutorial.editor.document_size_controls
        sizes.apply("A5", 148, 210)
        self.assertTrue(wait_until(lambda: "deitada" in self.bubble.body.text()))
        sizes.landscape.click()
        self.wait_stage("image")

    def test_own_photo_in_place_of_the_file_and_deleted_later(self):
        tutorial = self.start("natal", until="image")
        tutorial.editor.add_image_file(str(TEMPLATES_DIR / "tutorial" / "convite-aniversario.jpg"))
        self.wait_stage("cover")
        image = tutorial._item("background")
        tutorial.editor.scene.removeItem(image)
        tutorial._changed()
        self.wait_stage("image")

    def test_art_is_reduced_until_it_meets_the_edges(self):
        tutorial = self.start("natal", until="cover")
        editor, image = tutorial.editor, tutorial._item("background")
        page = editor._document_rect
        area = image.sceneBoundingRect()
        # Já cobre a folha, mas sobra: o passo só termina com ela ajustada.
        self.assertTrue(area.contains(page))
        self.assertTrue(image.isSelected())
        seen = editor.view.mapToScene(editor.view.viewport().rect()).boundingRect()
        self.assertTrue(seen.contains(image.mapToScene(image.rect()).boundingRect()))
        wait_until(lambda: False, 200)
        self.assertEqual(tutorial.stage, "cover")
        # Quase na beirada, o tutorial encaixa o resto.
        ratio = image._logical_h / image._logical_w
        image.resize_custom(page.width() + 20, (page.width() + 20) * ratio)
        image.setPos(page.left() - 8, page.top() - 9)
        self.wait_stage("lock")
        rect = tutorial._item("background").mapToScene(image.rect()).boundingRect()
        self.assertAlmostEqual(rect.width(), page.width(), delta=2)
        self.assertAlmostEqual(rect.left(), page.left(), delta=2)

    def test_art_dragged_to_a_corner_and_pulled_by_the_other(self):
        """O gesto que o balão ensina, com o mouse."""
        from features.editor.canvas_items import ResizeHandle
        tutorial = self.start("natal", until="cover")
        editor, image = tutorial.editor, tutorial._item("background")
        editor.resize(1366, 740)
        self.app.processEvents()
        editor._zoom_to_fit()
        view, page = editor.view, editor._document_rect

        def drag(start, end):
            port = view.viewport()
            first, last = view.mapFromScene(start), view.mapFromScene(end)
            QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=first)
            for step in range(1, 9):
                QTest.mouseMove(port, first + (last - first) * step / 8)
                self.app.processEvents()
            QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=last)
            self.app.processEvents()

        def corner(name):
            return getattr(image.mapToScene(image.rect()).boundingRect(), name)()
        middle = corner("center")
        # Alguns pixels fora do lugar, como a mão de qualquer pessoa.
        drag(middle, middle + page.topLeft() - corner("topLeft") + QPointF(12, -10))
        self.assertAlmostEqual(corner("left"), page.left(), delta=15)
        wait_until(lambda: False, 120)
        self.assertEqual(tutorial.stage, "cover")
        handle = next(item for item in image.childItems()
                      if isinstance(item, ResizeHandle) and (item.x_dir, item.y_dir) == (1, 1))
        spot = handle.sceneBoundingRect().center()
        drag(spot, spot + page.bottomRight() - corner("bottomRight") + QPointF(8, 8))
        self.wait_stage("lock")
        self.assertAlmostEqual(corner("width"), page.width(), delta=2)

    def test_step_waits_while_another_page_is_open(self):
        tutorial = self.start("impressao", until="background")
        self.assertEqual(tutorial.editor._active_page_id, "back")
        tutorial.editor.switch_model_page("front")
        self.assertTrue(wait_until(lambda: "outra página" in self.bubble.body.text()))
        tutorial.editor.switch_model_page("back")
        self.assertTrue(wait_until(lambda: "verso-cracha.jpg" in self.bubble.body.text()))
        self.assertEqual(tutorial.stage, "background")

    def test_closing_the_output_window_early_asks_to_open_it_again(self):
        self.start("impressao", until="output")
        seen = []

        def close_it():
            if self.at("sheet"):
                seen.append(self.bubble.title.text())
                self.tutorial.dialog.reject()
        self.tutorial._timer.timeout.connect(close_it)
        self.bubble.help_button.click()
        self.bubble.help_button.click()
        self.assertTrue(wait_until(lambda: bool(seen) and self.at("output")), self.tutorial.stage)
        self.tutorial._timer.timeout.disconnect(close_it)

    def test_checking_between_ok_and_saving_does_not_ask_for_the_window_again(self):
        """O relógio podia cair entre o OK e a gravação, e o passo voltava para abrir a janela."""
        self.start("impressao", until="output")
        opened = []

        def check_at_once():
            dialog = self.tutorial.dialog
            if dialog is not None and not any(dialog is known for known in opened):
                opened.append(dialog)
                dialog.finished.connect(lambda _result: self.tutorial._tick())
        self.tutorial._timer.timeout.connect(check_at_once)
        self.go_on("generate")
        self.tutorial._timer.timeout.disconnect(check_at_once)
        self.assertEqual(len(opened), 1)

    def test_closing_the_editor_halfway_ends_the_phase(self):
        tutorial = self.start("cracha", until="photo")
        editor = tutorial.editor
        editor._last_saved_state = editor.get_current_scene_state()
        editor._last_saved_document_state = editor._capture_document_history_state()
        editor.close()
        self.assertTrue(wait_until(lambda: tutorial._finished))
        self.assertIsNone(self.window._active_tutorial)

    def test_list_pasted_in_a_model_with_other_field_names(self):
        tutorial = self.start("cracha", until="texts")
        for role, text in (("name", "{pessoa}"), ("job", "{setor}")):
            tutorial.editor.btn_add.click()
            self.assertTrue(wait_until(lambda: tutorial._item(role) is not None))
            tutorial._write(tutorial._item(role), text)
        self.wait_stage("save")
        self.go_on("preview")
        table = tutorial._table()
        self.assertEqual(table.item(0, tutorial._column("pessoa")).text(), NAMES[0])
        self.assertEqual(table.item(0, tutorial._column("setor")).text(), "Gerente")


if __name__ == "__main__":
    unittest.main()
