"""Tutorial de primeiros passos: o percurso inteiro e os desvios do caminho."""
import gc
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, QSettings, Qt, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGraphicsItem, QInputDialog, QMessageBox, QTableWidgetItem, QWidget
from shiboken6 import isValid

from core.model_types import CARDS, LONG_TEXT
from core.paths import get_models_dir
from core.ui_font import install_ui_font
from features.tutorial import base, coach_marks, first_steps
from features.tutorial.demos import CardsReveal, MissingDataDemo
from features.workspace import main_window as workspace_module
from qt_waiting import copy_text, wait_until


class TutorialTest(unittest.TestCase):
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
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.enterContext(patch("features.workspace.main_window.get_app_settings", return_value=settings))
        self.enterContext(patch("core.settings.get_app_settings", return_value=settings))
        self.enterContext(patch.object(base, "PRAISE_MS", 20))
        self.enterContext(patch.object(base, "TICK_MS", 15))
        from core.initial_library import ensure_initial_library
        ensure_initial_library(get_models_dir())
        self.window = workspace_module.MainWindow()
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.close_everything)

    def close_everything(self):
        tutorial = self.window._active_tutorial if hasattr(self.window, "_active_tutorial") else None
        if tutorial is not None:
            tutorial.finish()
        self.window._discard_without_prompt = True
        self.window.close()
        # A tela simulada só solta a área de transferência depois do Python, e
        # o processo cairia ao terminar.
        QApplication.clipboard().clear()
        self.app.processEvents()

    # --- apoio ---------------------------------------------------------------

    def start(self):
        self.tutorial = first_steps.start_first_steps_tutorial(self.window)
        return self.tutorial

    def wait_stage(self, stage, milliseconds=6000):
        reached = wait_until(
            lambda: self.tutorial.stage == stage and not self.tutorial._praising, milliseconds)
        self.assertTrue(reached, f"esperava {stage!r}, está em {self.tutorial.stage!r}")

    @property
    def bubble(self):
        return self.tutorial.coach.bubble

    def in_dialog(self, action):
        """Roda ``action`` com a janela que espera resposta já aberta."""
        errors = []

        def run():
            dialog = QApplication.activeModalWidget()
            if dialog is None:
                QTimer.singleShot(15, run)
                return
            try:
                action(dialog)
            except BaseException as error:
                errors.append(error)
                dialog.reject()
        QTimer.singleShot(0, run)
        return errors

    def open_blank_card(self, by_hand):
        """Da janela de novo modelo até o editor aberto."""
        def answer(dialog):
            self.wait_stage("model_type")
            self.assertIs(self.tutorial.coach.host, dialog)
            if by_hand:
                dialog.type_buttons[CARDS].click()
            else:
                self.bubble.help_button.click()
            self.wait_stage("blank")
            if by_hand:
                dialog.accept()
            else:
                self.bubble.help_button.click()
        errors = self.in_dialog(answer)
        if by_hand:
            self.window._new_model_action.trigger()
        else:
            self.bubble.help_button.click()
        if errors:
            raise errors[0]
        self.wait_stage("add_image")
        self.assertIs(self.tutorial.editor, self.window.editor_window)

    def place_artwork(self):
        """A arte colocada e trancada, até o passo do texto."""
        self.bubble.help_button.click()
        self.wait_stage("lock")
        self.bubble.help_button.click()
        self.wait_stage("add_text")

    def lock_button(self):
        return self.tutorial._lock_button()

    def assertCoversThePage(self, image):
        page = self.tutorial.editor._document_rect
        rect = image.sceneTransform().mapRect(image.rect())
        self.assertTrue(rect.adjusted(-0.01, -0.01, 0.01, 0.01).contains(page), rect)
        self.assertAlmostEqual(rect.center().x(), page.center().x(), 1)
        self.assertAlmostEqual(rect.center().y(), page.center().y(), 1)

    def save_and_leave(self, click):
        """Responde ao nome, à proteção e à pergunta de sair do editor."""
        seen = []

        def answer(dialog):
            # O contorno só aparece depois que o relógio vê a caixa.
            if isinstance(dialog, QInputDialog):
                self.assertTrue(wait_until(lambda: bool(dialog.textValue())))
                seen.append(dialog.textValue())
                dialog.accept()
            else:
                self.assertTrue(wait_until(lambda: self.tutorial._box_spotlight is not None
                                           and self.tutorial._box_spotlight.parentWidget() is dialog))
                right = next(button for button in dialog.buttons()
                             if dialog.buttonRole(button) == QMessageBox.ButtonRole.AcceptRole)
                seen.append(right.text())
                last = self.tutorial._saved
                right.click()
                if last:
                    return
            QTimer.singleShot(30, again)

        def again():
            errors.extend(self.in_dialog(answer))
        errors = self.in_dialog(answer)
        click()
        self.wait_stage("paste", 9000)
        self.assertEqual(errors, [])
        self.assertTrue(wait_until(self.window.isVisible))
        return seen

    def names_in_table(self):
        return [self.tutorial._table().item(row, self.tutorial._column()).text()
                for row in self.tutorial._filled_rows()]

    @staticmethod
    def leave_without_saving(dialog):
        next(button for button in dialog.buttons()
             if dialog.buttonRole(button) == QMessageBox.ButtonRole.DestructiveRole).click()

    # --- percurso ------------------------------------------------------------

    def test_everything_done_by_hand(self):
        copy_text("texto da pessoa")
        self.start()
        self.wait_stage("welcome")
        QTest.mouseClick(self.bubble.next_button, Qt.MouseButton.LeftButton)
        self.wait_stage("new_model")
        self.open_blank_card(by_hand=True)
        editor = self.tutorial.editor
        editor.resize(1366, 740)
        # Nada foi copiado antes da hora.
        self.assertEqual(QApplication.clipboard().text(), "texto da pessoa")

        # O botão Imagens entrega a arte, sem abrir a janela de arquivos, e um
        # clique duplo não coloca duas.
        with patch("features.editor.editor_window.QFileDialog.getOpenFileName",
                   side_effect=AssertionError("abriu a janela de arquivos")):
            QTest.mouseDClick(editor.btn_add_img, Qt.MouseButton.LeftButton)
            QTest.mouseClick(editor.btn_add_img, Qt.MouseButton.LeftButton)
        self.assertEqual(sum(editor._is_mask_image(item) for item in editor.scene.items()), 1)
        self.wait_stage("lock")
        self.assertCoversThePage(self.tutorial._image())
        self.assertIn("Arte do convite", [editor._generate_layer_name(None, self.tutorial._image())])
        self.assertTrue(self.tutorial.coach.spotlight._targets[0].isValid())
        QTest.mouseClick(self.lock_button(), Qt.MouseButton.LeftButton)
        self.wait_stage("add_text")
        self.assertFalse(self.tutorial._image().flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable)
        self.assertEqual(editor.ready_image, "")

        QTest.mouseClick(editor.btn_add, Qt.MouseButton.LeftButton)
        self.wait_stage("field")
        box = self.tutorial.text_box
        self.assertIs(editor.canvas_edit.box, box)
        self.assertGreater(box.zValue(), self.tutorial._image().zValue())
        self.assertEqual(self.tutorial._box_text().splitlines()[0], "Olá, !")
        self.assertEqual(box.text_item.textCursor().position(), len("Olá, "))
        cursor = box.text_item.textCursor()
        cursor.insertText("{primeiro nome}")
        self.assertTrue(wait_until(lambda: "sem espaços" in self.bubble.body.text()))
        for _ in range(len("{primeiro nome}")):
            cursor.deletePreviousChar()
        editor.canvas_edit.finish()
        self.assertTrue(wait_until(lambda: "dois cliques" in self.bubble.body.text()))
        editor.canvas_edit.begin(box)
        cursor = box.text_item.textCursor()
        cursor.setPosition(len("Olá, "))
        cursor.insertText("{aluno}")
        self.wait_stage("column")
        self.assertEqual(self.tutorial.field, "aluno")
        self.assertIn("{aluno}", self.bubble.title.text())
        self.assertEqual([editor.lst_placeholders.item(i).text() for i in range(editor.lst_placeholders.count())],
                         ["aluno"])

        QTest.mouseClick(self.bubble.next_button, Qt.MouseButton.LeftButton)
        self.wait_stage("style")
        # Ensina os dois caminhos de uma vez: a barra flutuante e o painel.
        self.assertTrue(wait_until(lambda: len(self.tutorial.coach.spotlight._targets) == 2))
        self.assertTrue(editor.object_floating_bar.isVisible())
        self.assertIn("barra junto do texto, que é um atalho", self.bubble.body.text())
        editor.editor_texto_panel.spin_size.setValue(30)
        self.assertTrue(wait_until(lambda: "Isso" in self.bubble.title.text()))
        self.assertIn("font-size:30pt", box.state.html_content)
        QTest.mouseClick(self.bubble.next_button, Qt.MouseButton.LeftButton)
        self.wait_stage("save")
        del editor, box, cursor

        seen = self.save_and_leave(lambda: QTimer.singleShot(0, self.tutorial.editor.btn_save.click))
        self.assertEqual(seen, ["Meu primeiro cartão", "Sem proteção", "Encerrar edição"])
        self.assertIsNone(self.tutorial.editor)
        self.assertIsNone(self.tutorial.text_box)
        self.assertIs(self.tutorial.coach.host, self.window)
        self.assertEqual(self.window.preview_panel.cbo_models.currentText(), "Meu primeiro cartão")

        table = self.tutorial._table()
        self.assertTrue(wait_until(lambda: self.tutorial._copied))
        table.setCurrentCell(0, self.tutorial._column())
        table._paste_from_clipboard()
        self.wait_stage("preview")
        self.assertEqual(self.names_in_table(), list(first_steps.NAMES))
        # A pessoa recebe de volta o que tinha copiado.
        self.assertEqual(QApplication.clipboard().text(), "texto da pessoa")
        table.setCurrentCell(2, self.tutorial._column())
        self.wait_stage("missing")

        demo = self.tutorial.demo
        self.assertIn("faltar", self.bubble.title.text())
        demo.role_edit.clear()
        self.assertTrue(demo.vanished)
        self.assertIn("inteira sumiu", self.bubble.title.text())
        self.bubble.next_button.click()
        self.assertEqual(demo.paper._text, "Convidamos Ana Silva para a festa.")
        self.assertIn("opcional", self.bubble.title.text())
        self.assertIn("Ctrl+2", self.bubble.tip.text())
        self.bubble.next_button.click()

        self.wait_stage("folder")
        self.assertFalse(self.bubble.help_button.isVisible())
        output = self.root / "saida"
        output.mkdir()
        self.window.txt_output_path.setText(str(output))
        self.wait_stage("generate")
        self.window.btn_generate_cards.click()
        self.assertFalse(self.window.btn_generate_cards.isEnabled())  # apagado só enquanto gera
        self.wait_stage("ready", 20000)
        self.assertTrue(self.window.btn_generate_cards.isEnabled())
        # O tutorial troca o PNG de um modelo novo pelo JPEG, que é mais rápido.
        self.assertEqual(len(list(output.rglob("*.jpg"))), 10)
        self.assertRegex(self.bubble.title.text(), r"10 cartões em \d+,\d s")
        reveal = self.bubble.findChild(CardsReveal)
        self.assertTrue(wait_until(lambda: len(reveal._cards) == 10 and not reveal._timer.isActive(), 8000))
        self.assertFalse(any(picture.isNull() for picture, _born in reveal._cards))
        # O botão do fim leva às outras fases, com esta já marcada.
        seen = []

        def look(dialog):
            seen.append([card.done for card in dialog.cards])
            dialog.reject()
        errors = self.in_dialog(look)
        self.bubble.next_button.click()
        self.assertIsNone(self.window._active_tutorial)
        self.assertTrue(wait_until(lambda: bool(seen or errors)))
        self.assertEqual(errors, [])
        self.assertEqual(seen, [[True] + [False] * 8])

    def test_do_it_for_me_reaches_the_end(self):
        output = self.root / "saida"
        output.mkdir()
        self.window.txt_output_path.setText(str(output))
        self.start()
        self.bubble.next_button.click()
        self.wait_stage("new_model")
        self.open_blank_card(by_hand=False)
        self.place_artwork()
        self.bubble.help_button.click()
        self.wait_stage("field")
        self.tutorial.text_box.text_item.textCursor().insertText("{no")
        self.bubble.help_button.click()
        self.wait_stage("column")
        self.assertEqual(self.tutorial.field, "nome")
        self.assertEqual(self.tutorial._box_text(), "Olá, {nome}!\nEspero você na minha festa, sábado, às 16h.")
        self.tutorial.editor.resize(600, 600)
        self.bubble.next_button.click()
        self.wait_stage("style")
        # Sem lugar para a barra flutuante, o texto não manda procurá-la.
        self.assertTrue(wait_until(lambda: self.bubble.body.text().startswith("Use o painel")))
        self.bubble.help_button.click()
        self.assertTrue(wait_until(lambda: "Isso" in self.bubble.title.text()))
        self.assertIn("#a8405c", self.tutorial.text_box.state.html_content.lower())
        self.bubble.next_button.click()
        self.wait_stage("save")
        self.save_and_leave(self.bubble.help_button.click)
        self.bubble.help_button.click()
        self.wait_stage("preview")
        self.bubble.help_button.click()
        self.wait_stage("missing")
        for _ in range(3):
            self.bubble.next_button.click()
        # A pasta de saída já estava escolhida: não pergunta de novo.
        self.wait_stage("generate")
        self.bubble.help_button.click()
        self.wait_stage("ready", 20000)
        self.assertEqual(len(list(output.rglob("*.jpg"))), 10)
        card = QImage(str(next(output.rglob("*.jpg"))))
        self.assertEqual((card.width(), card.height()), (1748, 1240))
        # A arte vai até a borda da folha: nada do branco de baixo aparece.
        artwork = QImage(str(first_steps.ARTWORK))
        for x, y in ((0, 0), (1747, 0), (0, 1239), (1747, 1239), (874, 700)):
            made, wanted = card.pixelColor(x, y), artwork.pixelColor(x, y)
            if (x, y) != (874, 700):
                self.assertLess(abs(made.red() - wanted.red()) + abs(made.blue() - wanted.blue()), 60, (x, y))

    # --- desvios -------------------------------------------------------------

    def test_giving_up_the_new_model_dialog_returns_to_the_first_step(self):
        self.start()
        self.bubble.next_button.click()
        self.wait_stage("new_model")

        def cancel(dialog):
            self.wait_stage("model_type")
            self.assertTrue(dialog.type_buttons[LONG_TEXT].testAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents))
            dialog.reject()
        errors = self.in_dialog(cancel)
        self.window._new_model_action.trigger()
        self.wait_stage("new_model")
        self.assertEqual(errors, [])
        self.assertIs(self.tutorial.coach.host, self.window)
        self.assertIsNone(self.tutorial.dialog)

    def test_leaving_inside_the_dialog_gives_the_other_types_back(self):
        self.start()
        self.bubble.next_button.click()

        def leave(dialog):
            self.wait_stage("model_type")
            self.bubble.close_button.click()
            self.assertIsNone(self.window._active_tutorial)
            self.assertFalse(dialog.type_buttons[LONG_TEXT].testAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents))
            dialog.reject()
        errors = self.in_dialog(leave)
        self.window._new_model_action.trigger()
        self.assertEqual(errors, [])

    def test_closing_the_editor_halfway_ends_and_releases_it(self):
        self.start()
        self.bubble.next_button.click()
        self.wait_stage("new_model")
        self.open_blank_card(by_hand=False)
        editor = self.tutorial.editor
        errors = self.in_dialog(self.leave_without_saving)
        editor.close()
        self.assertEqual(errors, [])
        self.assertIsNone(self.window._active_tutorial)
        self.assertIsNone(self.tutorial.editor)
        self.assertIsNone(self.tutorial.coach)
        del editor
        QTest.qWait(100)

    def test_deleting_the_text_box_asks_for_another(self):
        self.start()
        self.bubble.next_button.click()
        self.wait_stage("new_model")
        self.open_blank_card(by_hand=False)
        self.place_artwork()
        self.bubble.help_button.click()
        self.wait_stage("field")
        editor = self.tutorial.editor
        editor.canvas_edit.finish()
        editor.scene.removeItem(self.tutorial.text_box)
        self.wait_stage("add_text")
        self.in_dialog(self.leave_without_saving)
        editor.close()

    def test_artwork_moved_or_deleted_before_being_locked(self):
        self.start()
        self.bubble.next_button.click()
        self.wait_stage("new_model")
        self.open_blank_card(by_hand=False)
        editor = self.tutorial.editor
        self.bubble.help_button.click()
        self.wait_stage("lock")
        editor.scene.removeItem(self.tutorial._image())
        self.wait_stage("add_image")
        self.bubble.help_button.click()
        self.wait_stage("lock")
        # Desfazer e refazer recriam a imagem: o tutorial segue com a nova.
        editor.undo()
        editor.redo()
        self.wait_stage("lock")
        self.tutorial._image().moveBy(300, 200)
        self.lock_button().click()
        self.wait_stage("add_text")
        self.assertCoversThePage(self.tutorial._image())
        self.in_dialog(self.leave_without_saving)
        editor.close()

    def test_own_photo_and_a_text_made_too_early(self):
        """Quem arrasta uma foto e clica em Texto antes da hora também chega lá."""
        photo = self.root / "foto.png"
        image = QImage(400, 900, QImage.Format.Format_RGB32)
        image.fill(QColor("#336699"))
        self.assertTrue(image.save(str(photo)))
        self.start()
        self.bubble.next_button.click()
        self.wait_stage("new_model")
        self.open_blank_card(by_hand=False)
        editor = self.tutorial.editor
        editor.btn_add.click()
        editor.add_image_file(str(photo))
        self.wait_stage("lock")
        image = self.tutorial._image()
        self.assertCoversThePage(image)
        self.assertAlmostEqual(image._current_h / image._current_w, 900 / 400, 3)
        self.lock_button().click()
        # O texto já existe: passa para a frente da foto, e o passo é cumprido.
        self.wait_stage("field")
        self.assertGreater(self.tutorial.text_box.zValue(), self.tutorial._image().zValue())
        self.in_dialog(self.leave_without_saving)
        editor.close()

    def test_images_button_is_back_to_normal_after_the_tutorial(self):
        self.start()
        self.bubble.next_button.click()
        self.wait_stage("new_model")
        self.open_blank_card(by_hand=False)
        editor = self.tutorial.editor
        self.assertTrue(editor.ready_image)
        self.tutorial.finish()
        with patch("features.editor.editor_window.QFileDialog.getOpenFileName", return_value=("", "")) as asked:
            editor.btn_add_img.click()
        asked.assert_called_once()
        self.in_dialog(self.leave_without_saving)
        editor.close()

    def test_a_format_chosen_by_the_person_is_kept(self):
        formats = self.window.cbo_export_format
        for chosen, expected in (("pdf_item", "pdf_item"), ("png", "jpeg")):
            formats.setCurrentIndex(formats.findData(chosen))
            self.start()
            self.tutorial._go("generate")
            self.assertEqual(formats.currentData(), expected)
            self.assertEqual("JPEG" in self.bubble.body.text(), expected == "jpeg")
            self.tutorial.finish()

    def test_balloon_hides_while_another_window_waits_for_an_answer(self):
        self.start()
        self.assertTrue(self.bubble.isVisible())
        box = QMessageBox(self.window)
        states = []

        def check():
            states.append(wait_until(lambda: not self.bubble.isVisible()))
            box.reject()
        QTimer.singleShot(0, check)
        box.exec()
        self.assertEqual(states, [True])
        self.assertTrue(wait_until(self.bubble.isVisible))

    def test_warns_before_clearing_a_filled_table(self):
        self.start()
        self.assertFalse(self.bubble.tip.isVisible())
        self.tutorial.finish()
        table = self.window.table_panel.table
        column = next(c for c in range(table.columnCount())
                      if not workspace_module.is_quantity_header(table.horizontalHeaderItem(c).text()))
        table.setItem(0, column, QTableWidgetItem("Ana"))
        self.start()
        self.assertTrue(self.bubble.tip.isVisible())

    def test_what_the_person_copied_later_is_kept(self):
        self.start()
        copy_text("antes")
        self.tutorial._copy_names()
        self.assertTrue(wait_until(lambda: self.tutorial._copied or self.tutorial._copy_names()))
        copy_text("depois")
        self.tutorial.finish()
        self.assertEqual(QApplication.clipboard().text(), "depois")

    def test_an_unexpected_error_ends_it_instead_of_repeating(self):
        tutorial = self.start()
        tutorial._timer.stop()

        def broken(_modal):
            raise RuntimeError("falha de teste")
        tutorial._check_welcome = broken
        with self.assertRaisesRegex(RuntimeError, "falha de teste"):
            tutorial._tick()
        self.assertTrue(tutorial._finished)
        self.assertIsNone(self.window._active_tutorial)

    def test_starting_again_replaces_the_tutorial(self):
        first = self.start()
        second = self.start()
        self.assertTrue(first._finished)
        self.assertIs(self.window._active_tutorial, second)


class BalloonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        install_ui_font(cls.app)

    def balloon(self, size, target, lit=()):
        host = QWidget()
        host.resize(*size)
        host.show()
        self.addCleanup(host.deleteLater)
        coach = coach_marks.CoachMark(host)
        coach.show_step(title="Clique em Texto", body="Uma frase curta.", help_text="Fazer por mim",
                        targets=lambda: [target], lit=lambda: list(lit))
        edge = coach_marks.Bubble.MARGIN - 2
        return coach, QRect(coach.bubble.pos(), coach.bubble.size()).adjusted(edge, edge, -edge, -edge)

    def test_never_covers_the_control_it_points_to(self):
        for target in (QRect(10, 10, 90, 30), QRect(900, 10, 90, 30), QRect(10, 640, 120, 30),
                       QRect(860, 640, 130, 40), QRect(400, 300, 200, 60)):
            with self.subTest(target=target):
                coach, panel = self.balloon((1000, 700), target)
                self.assertFalse(panel.intersects(target))
                self.assertTrue(coach.host.rect().contains(panel))
                self.assertIsNotNone(coach.bubble._tail)

    def test_stays_beside_the_card_being_edited(self):
        paper, text = QRect(300, 200, 370, 260), QRect(340, 280, 290, 80)
        _coach, panel = self.balloon((1366, 740), text, [paper])
        self.assertFalse(panel.intersects(paper))
        self.assertLess(panel.left() - paper.right(), 40)

    def test_a_big_card_does_not_push_it_away_from_the_control(self):
        """A folha, quando só mostra o resultado, pode ficar com a beirada coberta."""
        padlock, layers, paper = QRect(218, 392, 24, 24), QRect(8, 384, 246, 304), QRect(308, 134, 706, 500)
        _coach, panel = self.balloon((1366, 740), padlock, [layers, paper])
        self.assertLess(abs(panel.center().x() - padlock.center().x()), 200)
        self.assertFalse(panel.intersects(layers))

    def test_follows_the_control_when_it_moves(self):
        target = QRect(40, 40, 80, 30)
        coach, _panel = self.balloon((1000, 700), target)
        coach.bubble._slide.stop()
        before = coach.bubble.pos()
        target.translate(0, 300)
        coach.refresh()
        self.assertGreater(coach.bubble.y(), before.y() + 200)

    def test_dragging_moves_it_and_keeps_it_inside(self):
        coach, _panel = self.balloon((1000, 700), QRect(40, 40, 80, 30))
        start = coach.bubble.rect().center()
        QTest.mousePress(coach.bubble, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(coach.bubble, start + QPoint(5000, 5000))
        QTest.mouseRelease(coach.bubble, Qt.MouseButton.LeftButton)
        coach.bubble.moved_by_hand = True
        coach.bubble.move(coach.bubble.kept_inside(QPoint(5000, 5000)))
        coach.refresh()
        self.assertTrue(coach.host.rect().contains(coach.bubble.geometry()))

    def test_children_never_hold_the_window(self):
        """A janela solta pelo Python some de uma vez, sem esperar os filhos.

        Com uma referência a ela no contorno, a caixa de mensagem era destruída
        no meio da destruição do próprio filho, e o programa caía.
        """
        parent = QWidget()
        self.addCleanup(parent.deleteLater)
        for _ in range(3):
            box = QMessageBox(parent)
            ring = coach_marks.Spotlight(box, dim=False)
            ring.start()
            coach = coach_marks.CoachMark(box)
            coach.show_step(title="Um", targets=lambda: [QRect(5, 5, 40, 20)])
            for name, value in [*vars(ring).items(), *vars(coach).items(), *vars(coach.bubble).items()]:
                self.assertIsNot(value, box, name)
            self.app.processEvents()
            ring.stop()
            ring.deleteLater()
            coach.close()
            del ring, coach
            box.deleteLater()
            del box
            QTest.qWait(5)
            gc.collect()

    def test_only_the_ring_is_repainted_while_it_pulses(self):
        coach, _panel = self.balloon((1000, 700), QRect(400, 300, 200, 60))
        areas = []
        with patch.object(coach_marks.Spotlight, "update", lambda _self, *args: areas.extend(args)):
            coach.spotlight._advance_pulse()
        self.assertEqual(len(areas), 1)
        self.assertLess(areas[0].boundingRect().width(), 230)
        self.assertFalse(areas[0].contains(QPoint(500, 330)))


class ArtworkTest(unittest.TestCase):
    def test_has_the_exact_size_of_the_blank_card_and_goes_in_the_package(self):
        from core.model_document import DEFAULT_NEW_MODEL_SIZE_MM
        from scripts.release_tools import selected_files
        artwork = QImage(str(first_steps.ARTWORK))
        self.assertEqual((artwork.width(), artwork.height()),
                         tuple(round(side * 300 / 25.4) for side in DEFAULT_NEW_MODEL_SIZE_MM))
        self.assertIn(first_steps.ARTWORK.resolve(), [path.resolve() for path in selected_files()])


class CardsRevealTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_shows_up_to_ten_cards_one_at_a_time(self):
        with TemporaryDirectory() as folder:
            paths = []
            for index in range(12):
                image = QImage(300, 500, QImage.Format.Format_RGB32)
                image.fill(QColor.fromHsv(index * 25, 200, 200))
                paths.append(Path(folder) / f"{index:02d}.png")
                image.save(str(paths[-1]))
            for count, rows in ((12, 2), (5, 1), (1, 1)):
                with self.subTest(count=count), patch.object(CardsReveal, "NEXT_MS", 40):
                    reveal = CardsReveal(paths[:count], 660)
                    self.addCleanup(reveal.deleteLater)
                    reveal.resize(660, reveal.height())
                    reveal.show()
                    self.assertTrue(wait_until(lambda: len(reveal._cards) == 1))
                    self.assertTrue(wait_until(lambda: not reveal._timer.isActive(), 8000))
                    self.assertEqual(len(reveal._cards), min(10, count))
                    # Cartões em pé mantêm a proporção.
                    self.assertAlmostEqual(reveal._cell.width() / reveal._cell.height(), 0.6, 1)
                    self.assertEqual(reveal.height(), rows * reveal._cell.height() + (rows - 1) * 10 + 8)
                    self.assertFalse(reveal.grab().isNull())


class MissingDataDemoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_shows_what_the_generation_does(self):
        demo = MissingDataDemo("Ana & Cia", "professora")
        self.addCleanup(demo.deleteLater)
        self.assertEqual(demo.paper._text, "Convidamos Ana & Cia, professora, para a festa.")
        demo.clear_role()
        self.assertTrue(demo.vanished)
        demo.add_bars()
        self.assertEqual(demo.paper._text, "Convidamos Ana & Cia para a festa.")
        demo.name_edit.clear()
        self.assertTrue(demo.vanished)
        demo.name_edit.setText("Bruno")
        demo.role_edit.setText("diretor")
        self.assertEqual(demo.paper._text, "Convidamos Bruno, diretor, para a festa.")


if __name__ == "__main__":
    unittest.main()
