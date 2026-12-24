"""A janela das fases, os arquivos que elas usam e a janela principal."""
import unittest
from unittest.mock import patch

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImageReader
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from features.tutorial import catalog, materials
from features.tutorial.first_steps import FirstStepsTutorial
from features.tutorial.menu import TutorialMenu
from features.tutorial.phase import Phase
from tutorial_driver import PhaseCase
from qt_waiting import wait_until


class CatalogTest(PhaseCase):
    def test_every_phase_opens_and_has_its_files(self):
        entries = catalog.phases()
        self.assertEqual(len(entries), 9)
        self.assertEqual(len({entry.id for entry in entries}), 9)
        for entry in entries:
            with self.subTest(entry.id):
                kind = entry.load()
                self.assertEqual(kind.ID, entry.id)
                self.assertTrue(QImageReader(str(entry.art)).size().isValid())
                for name in getattr(kind, "MATERIALS", ()):
                    self.assertTrue((materials.SOURCE / entry.id / name).is_file(), name)

    def test_only_the_code_of_the_phase_is_kept(self):
        self.assertEqual(catalog.done_phases(), set())
        catalog.mark_done("natal")
        self.assertEqual(catalog.done_phases(), {"natal"})  # uma só vira texto no arquivo
        catalog.mark_done("convite")
        catalog.mark_done("natal")
        self.assertEqual(catalog.done_phases(), {"natal", "convite"})

    def test_short_balloons(self):
        """No máximo duas frases e uma dica: é o que mantém os passos curtos."""
        for entry in catalog.phases()[1:]:
            phase = entry.load()(self.window)
            self.addCleanup(phase.deleteLater)
            self.assertIsInstance(phase, Phase)
            self.assertLessEqual(len(phase.order), 14, entry.id)
            for step in phase.steps.values():
                with self.subTest(phase=entry.id, step=step.id):
                    for text in (step.body, step.wait, step.tip):
                        self.assertLessEqual(len(text), 140, text)
                        self.assertLessEqual(text.replace("Ctrl+V.", "").count(". "), 1, text)
                    # Quem se perder sempre tem quem faça por ele.
                    for part in step.parts:
                        self.assertIsNotNone(part.action)

    def test_essential_actions_come_back_in_every_phase(self):
        for entry in catalog.phases()[1:]:
            order = entry.load()(self.window).order
            self.assertIn("save", order, entry.id)
            self.assertIn("generate", order, entry.id)
            self.assertTrue({"paste", "fill"} & set(order), entry.id)

    def test_files_are_copied_to_where_the_person_can_find_them(self):
        folder = materials.tutorial_folder("cracha", ("fundo-cracha.jpg", "fotos/ana.jpg"))
        self.assertTrue(folder.is_relative_to(self.root))
        copy = folder / "fotos" / "ana.jpg"
        copy.write_bytes(b"estragado")
        materials.tutorial_folder("cracha", ("fotos/ana.jpg",))
        self.assertEqual(copy.read_bytes(), (materials.SOURCE / "cracha" / "fotos" / "ana.jpg").read_bytes())


class MenuTest(PhaseCase):
    def open_menu(self, action):
        """Abre pelo menu Ajuda e responde com ``action``."""
        seen = []

        def answer():
            dialog = QApplication.activeModalWidget()
            if not isinstance(dialog, TutorialMenu):
                QTimer.singleShot(15, answer)
                return
            seen.append(dialog)
            action(dialog)
        QTimer.singleShot(0, answer)
        self.window._tutorial_action.trigger()
        self.assertTrue(seen)

    def test_help_menu_shows_the_phases_and_starts_the_chosen_one(self):
        catalog.mark_done("convite")
        state = []

        def choose(dialog):
            state.extend((card.done, card.following) for card in dialog.cards[:3])
            dialog.cards[1].click()
        self.open_menu(choose)
        self.assertEqual(state, [(True, False), (False, True), (False, False)])
        self.assertTrue(wait_until(lambda: getattr(self.window, "_active_tutorial", None) is not None))
        self.tutorial = self.window._active_tutorial
        self.assertEqual(self.tutorial.ID, "natal")
        self.wait_stage("welcome")

    def test_first_phase_is_suggested_and_answers_to_enter(self):
        def press(dialog):
            card = dialog.cards[0]
            self.assertTrue(card.following)
            QTest.keyClick(card, Qt.Key.Key_Return)
        self.open_menu(press)
        self.assertTrue(wait_until(lambda: getattr(self.window, "_active_tutorial", None) is not None))
        self.assertIsInstance(self.window._active_tutorial, FirstStepsTutorial)

    def test_closing_starts_nothing(self):
        self.open_menu(lambda dialog: dialog.buttons.button(dialog.buttons.StandardButton.Close).click())
        self.app.processEvents()
        self.assertIsNone(getattr(self.window, "_active_tutorial", None))

    def test_fits_in_a_small_screen(self):
        self.window.resize(800, 560)
        self.app.processEvents()

        def measure(dialog):
            sizes.append((dialog.width(), dialog.height()))
            dialog.reject()
        sizes = []
        self.open_menu(measure)
        self.assertLessEqual(sizes[0][0], max(800, self.window.width()))
        self.assertLessEqual(sizes[0][1], self.window.height())


if __name__ == "__main__":
    unittest.main()
