"""Fases 6 a 9 do tutorial: certificado, boletim, texto longo e organograma."""
import unittest

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from pypdf import PdfReader

from core.table_model import cell_at
from features.tutorial import catalog
from tutorial_driver import PhaseCase
from qt_waiting import wait_until

MM = 72 / 25.4


def sizes(path):
    """Largura e altura de cada página, em mm."""
    return [tuple(round(float(side) / MM) for side in page.mediabox[2:]) for page in PdfReader(str(path)).pages]


class WholePhaseTest(PhaseCase):
    def test_certificate(self):
        self.start("certificado")
        files = self.made(".pdf")
        # Um arquivo por pessoa, com o nome dela.
        self.assertEqual(len(files), 6)
        self.assertTrue(any("ana" in path.name.lower() for path in files), files)
        self.assertEqual(sizes(files[0]), [(297, 210)])
        page = self.saved_document()["pages"][0]
        self.assertEqual(len(page["signatures"]), 1)
        self.assertTrue(any("|, com nota {nota}|" in box["html"] for box in page["boxes"]))

    def test_report_card(self):
        self.start("boletim")
        files = self.made(".pdf")
        self.assertEqual(len(files), 1)
        self.assertEqual(sizes(files[0]), [(148, 210)] * 10)
        table = self.saved_document()["pages"][0]["tables"][0]
        self.assertEqual(cell_at(table, 0, 0)["column_span"], 3)
        self.assertEqual(len(self.saved_document()["placeholders"]), 11)
        # Todos os campos cabem na coluna deles, sem o aviso vermelho.
        self.assertIn("{faltas_mat}", cell_at(table, 3, 2)["html"])

    def test_long_document_grows_to_a_second_sheet(self):
        self.start("texto-longo")
        files = self.made(".pdf")
        self.assertEqual(len(files), 1)
        self.assertEqual(sizes(files[0]), [(210, 297)] * 2)
        self.assertIn("2 folhas", self.bubble.title.text())

    def test_staff_board_is_split_between_the_cards(self):
        self.start("organograma")
        files = self.made(".pdf")
        self.assertEqual(len(files), 1)
        self.assertEqual(sizes(files[0]), [(210, 297)] * 2)
        document = self.saved_document()
        self.assertEqual([(group["columns"], group["rows"]) for group in document["organogram"]["groups"]],
                         [(1, 1), (3, 3)])
        self.assertEqual(len(document["organogram"]["connections"]), 1)
        # Sem o ajuste do tutorial, o corte passaria no meio da última fileira.
        self.assertGreater(document["tiling_settings"]["offset_mm"][1], 0)
        self.assertEqual(self.bubble.tip.text(), "")


class ByHandTest(PhaseCase):
    def test_letterhead_dragged_below_the_ruler(self):
        from features.editor.editor_window import _SHEET_RULER_ROLE
        tutorial = self.start("texto-longo", until="ruler")
        rows = tutorial.editor.layer_list
        found = [rows.item(index) for index in range(rows.count())]
        paper = next(index for index, row in enumerate(found) if row._layer_owner is tutorial._item("background"))
        ruler = next(index for index, row in enumerate(found) if row.data(_SHEET_RULER_ROLE))
        self.assertLess(paper, ruler)
        rows.model().moveRow(QModelIndex(), paper, QModelIndex(), ruler + 1)
        self.assertTrue(wait_until(lambda: tutorial._waiting), self.bubble.body.text())
        self.bubble.next_button.click()
        self.wait_stage("lock")

    def test_long_texts_pasted_by_hand(self):
        tutorial = self.start("texto-longo", until="short")
        writer = tutorial._writer()
        self.assertTrue(wait_until(lambda: QApplication.clipboard().text() == tutorial.short_text()))
        writer.setFocus()
        writer.paste()
        self.wait_stage("long")
        self.assertEqual(tutorial._sheets(), 1)
        self.assertTrue(wait_until(lambda: QApplication.clipboard().text() == tutorial.long_text()))
        writer.selectAll()
        writer.paste()
        self.assertTrue(wait_until(lambda: tutorial._waiting))
        self.assertEqual(tutorial._sheets(), 2)

    def test_letterhead_is_locked_only_after_going_below_the_ruler(self):
        tutorial = self.start("texto-longo", until="ruler")
        self.assertLess(tutorial.order.index("ruler"), tutorial.order.index("lock"))
        paper = tutorial._item("background")
        self.assertTrue(paper.flags() & paper.GraphicsItemFlag.ItemIsMovable)
        # Quem trancou antes, por hábito, fica sabendo por que o papel não sai do lugar.
        tutorial._row_lock(paper).click()
        self.assertTrue(wait_until(lambda: "trancado" in self.bubble.body.text()), self.bubble.body.text())
        tutorial._row_lock(tutorial._item("background")).click()
        self.assertTrue(wait_until(lambda: "arraste o papel" in self.bubble.body.text()))

    def test_sample_text_is_formatted_and_stays_out_of_the_model(self):
        tutorial = self.start("texto-longo", until="body")
        editor, box = tutorial.editor, tutorial._text_box()
        self.assertIn("exemplo", box.text_item.toPlainText())
        editor.scene.clearSelection()
        self.assertTrue(wait_until(lambda: "Clique no texto" in self.bubble.body.text()))
        self.go_on("save")
        # O exemplo não passa por cima do que vem depois dele.
        closing = tutorial._item("closing").sceneBoundingRect()
        self.assertGreater(closing.top(), box.sceneBoundingRect().bottom())
        self.assertGreater(box.state.indent_px, 0)
        self.assertGreater(box.state.paragraph_spacing, 0)
        self.go_on("short")
        self.assertEqual(self.saved_document()["placeholders"], ["texto_longo", "nome", "data"])
        self.assertNotIn("exemplo", str(self.saved_document()["pages"]))

    def test_deleted_long_text_box_is_explained(self):
        tutorial = self.start("texto-longo", until="body")
        tutorial.editor.scene.removeItem(tutorial._text_box())
        tutorial._changed()
        self.assertTrue(wait_until(lambda: "Ctrl+Z" in self.bubble.body.text()))
        self.bubble.help_button.click()
        self.assertTrue(wait_until(lambda: tutorial._text_box() is not None))

    def test_blocks_of_another_name_and_size_still_receive_everyone(self):
        from core.organogram import new_group
        tutorial = self.start("organograma", until="chief")
        for stage, name, columns, rows in (("chief", "Chefia", 1, 1), ("team", "Plantão", 5, 2)):
            self.wait_stage(stage)
            tutorial.editor.add_board_group(
                dict(new_group(tutorial.editor._model_document, columns=columns, rows=rows), name=name))
        self.wait_stage("connect")
        # Ao contrário: o balão explica e a ajuda inverte.
        tutorial.editor.set_board_parent(tutorial.blocks["chief"], tutorial.blocks["team"])
        self.assertTrue(wait_until(lambda: "ao contrário" in self.bubble.body.text()))
        self.go_on("whole")
        table = tutorial._table()
        column = tutorial._column(tutorial.fields["bloco"])
        self.assertEqual([table.item(row, column).text() for row in range(10)], ["Chefia"] + ["Plantão"] * 9)

    def test_blocks_connected_by_clicking(self):
        tutorial = self.start("organograma", until="connect")
        editor = tutorial.editor
        self.assertTrue(wait_until(lambda: "Conectar a elemento" in self.bubble.body.text()))
        editor.scene.clearSelection()
        self.assertTrue(wait_until(lambda: "Clique no bloco Equipe" in self.bubble.body.text()))
        tutorial._block("team").setSelected(True)
        editor.start_board_connection()
        self.assertTrue(wait_until(lambda: "Diretoria" in self.bubble.body.text()))
        editor._connect_to_board_target(tutorial.blocks["chief"])
        self.wait_stage("save")

    def test_deleted_block_is_asked_again(self):
        tutorial = self.start("organograma", until="connect")
        tutorial.editor.scene.clearSelection()
        tutorial._block("team").setSelected(True)
        tutorial.editor.delete_selected_items()
        self.wait_stage("team")
        self.go_on("connect")

    def test_table_of_another_size_is_explained(self):
        tutorial = self.start("boletim", until="table")
        tutorial.editor.table_controller.add_table(4, 2)
        self.assertTrue(wait_until(lambda: "outro tamanho" in self.bubble.body.text()))
        tutorial.editor.table_controller.add_table(7, 3)
        self.wait_stage("merge")

    def test_optional_excerpt_marked_with_the_shortcut(self):
        tutorial = self.start("certificado", until="optional")
        editor, item = tutorial.editor, tutorial._item("text").text_item
        cursor = item.textCursor()
        start = item.toPlainText().index(tutorial.excerpt)
        cursor.setPosition(start)
        cursor.setPosition(start + len(tutorial.excerpt), cursor.MoveMode.KeepAnchor)
        item.setTextCursor(cursor)
        editor.activateWindow()
        editor.view.setFocus()
        item.setFocus()
        QTest.keyClick(editor.view.viewport(), Qt.Key.Key_2, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(wait_until(lambda: tutorial._waiting), item.toPlainText())
        self.assertIn("|, com nota {nota}|", item.toPlainText())

    def test_the_last_phase_congratulates_when_all_are_done(self):
        for entry in catalog.phases():
            if entry.id != "organograma":
                catalog.mark_done(entry.id)
        tutorial = self.start("organograma", until="whole")
        self.assertIn("todas as fases", tutorial.ready()["tip"])


if __name__ == "__main__":
    unittest.main()
