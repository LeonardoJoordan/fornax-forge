"""Fases 2 a 5 do tutorial: do começo ao fim com a ajuda e os desvios feitos à mão."""
import unittest
from unittest.mock import patch

from PySide6.QtGui import QImage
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
