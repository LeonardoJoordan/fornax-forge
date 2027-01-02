"""Botões que seguem o mesmo padrão, a pedido do usuário (2027-01-01).

A pergunta depois de salvar o modelo é igual à de fechar o programa no X. Todo
botão amarelo acende com o mouse do mesmo jeito: a linha fina e a luz de "Editar
modelo", sem perder o amarelo.
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

from PySide6.QtCore import QPoint, QSettings, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QPushButton, QScrollArea, QWidget

from core.backlight import Backlight
from core.dialog_buttons import get_text
from core.i18n import current_locale, initialize_i18n, set_preferred_locale, tr
from core.themes import theme_manager
from features.editor.editor_window import EditorWindow
from features.workspace.main_window import ask_close_after_editor
from qt_waiting import wait_until
import test_control_sizes as sizes
import test_light_not_cut as lights

THEMES = ('graphite', 'carbon', 'rose', 'light')


def colors(button):
    """Fundo, borda e luz (2 px acima do botão), como aparecem na tela."""
    window = button.window()
    corner, image = button.mapTo(window, QPoint(0, 0)), window.grab().toImage()
    points = (QPoint(5, button.height() // 2), QPoint(button.width() // 2, 0), QPoint(button.width() // 2, -2))
    return [image.pixelColor(corner + point).name() for point in points]


class SaveQuestionTest(unittest.TestCase):
    setUpClass = classmethod(sizes.ControlSizesTest.setUpClass.__func__)

    def setUp(self):
        self.addCleanup(theme_manager().select, theme_manager().theme_id)

        class Editor(QWidget):
            closed = False

            def close(self):
                self.closed = True
                return True

        self.editor = Editor()
        self.editor.show()
        self.addCleanup(self.editor.deleteLater)

    def answer(self, open_dialog, choice=None):
        """Abre a pergunta, devolve (texto, cores, é a padrão) e responde."""
        seen = []

        def look():
            dialog = QApplication.activeModalWidget()
            if dialog is None:
                return
            timer.stop()
            try:
                wait_until(lambda: False, 500)  # a luz acende em 400 ms
                box = dialog.findChild(QDialogButtonBox)
                buttons = sorted(box.buttons(), key=lambda button: button.x())
                seen.extend((button.text(), colors(button), button.isDefault()) for button in buttons)
            finally:
                if choice is None:
                    dialog.reject()
                else:
                    buttons[choice].click()

        timer = QTimer()
        timer.timeout.connect(look)
        timer.start(20)
        open_dialog()
        timer.stop()
        return seen

    def test_looks_like_the_question_on_closing_the_program(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                theme_manager().select(theme)
                closing = self.answer(lambda: ask_close_after_editor(self.editor))
                saved = self.answer(lambda: EditorWindow._show_save_success_dialog(self.editor))
                self.assertEqual([text for text, *_ in saved], ['Encerrar edição', 'Continuar editando'])
                self.assertEqual([look for _, *look in saved], [look for _, *look in closing])

    def test_answers_still_work(self):
        question = lambda: EditorWindow._show_save_success_dialog(self.editor)
        self.answer(question, choice=1)
        self.assertFalse(self.editor.closed)
        self.answer(question, choice=0)
        self.assertTrue(self.editor.closed)


class GenerateButtonTest(unittest.TestCase):
    setUpClass = classmethod(sizes.ControlSizesTest.setUpClass.__func__)
    setUp = sizes.ControlSizesTest.setUp
    window = sizes.ControlSizesTest.window

    def test_mouse_brings_the_line_and_the_light_but_keeps_the_color(self):
        self.addCleanup(theme_manager().select, theme_manager().theme_id)
        window = self.window()
        generate, edit = window.btn_generate_cards, window.btn_config_model

        def look(button, inside):
            place = button.mapTo(window, button.rect().center()) if inside else QPoint(5, window.height() // 2)
            QTest.mouseMove(window.windowHandle(), place)
            self.assertTrue(wait_until(lambda: button.underMouse() == inside, 1000))
            wait_until(lambda: False, 500)
            return *colors(button), button.graphicsEffect().target()

        for theme in THEMES:
            with self.subTest(theme=theme):
                theme_manager().select(theme)
                for button in (generate, edit):
                    button.setEnabled(True)
                background, border, outside, resting = look(generate, False)
                self.assertEqual(background, border)
                self.assertEqual(resting[1], 0.0)  # apagada
                lit_background, line, light, goal = look(generate, True)
                self.assertEqual(lit_background, background)
                _, edit_line, _, edit_goal = look(edit, True)
                self.assertEqual(line, '#eef2f7' if theme == 'graphite' else edit_line)
                self.assertNotEqual(light, outside)
                if theme == 'graphite':
                    self.assertEqual(background, '#d3a64f')
                self.assertEqual(goal, edit_goal)  # a mesma cor e a mesma força

    def test_bigger_letters_fit_in_every_language(self):
        settings = QSettings(str(self.root / 'idioma.ini'), QSettings.Format.IniFormat)

        def use(locale):
            set_preferred_locale(settings, locale)
            initialize_i18n(self.app, settings)

        self.addCleanup(use, current_locale())
        for locale in ('pt_BR', 'en_US', 'es_ES'):
            use(locale)
            window = self.window()
            button, width = window.btn_generate_cards, window.btn_generate_cards.width()
            for text in (tr('Gerar material'), tr('Gerando… Aguarde')):
                with self.subTest(locale=locale, text=text):
                    button.setText(text)
                    self.assertEqual(button.font().pixelSize(), 13)
                    self.assertLessEqual(button.sizeHint().width(), width)


class YellowButtonsTest(unittest.TestCase):
    setUpClass = classmethod(sizes.ControlSizesTest.setUpClass.__func__)
    window = sizes.ControlSizesTest.window
    editor = sizes.EditorSizesTest.editor

    def setUp(self):
        sizes.ControlSizesTest.setUp(self)
        self.addCleanup(theme_manager().select, theme_manager().theme_id)
        theme_manager().select('graphite')

    def check(self, control, under_mouse=None):
        """Com o mouse: amarelo, linha branca e a luz branca inteira, em volta do botão todo."""
        window, under_mouse = control.window(), under_mouse or control
        self.assertEqual(colors(control)[:2], ['#d3a64f', '#d3a64f'])
        # Numa janela recém-aberta, o Qt só vê a entrada a partir do segundo movimento.
        for place in (QPoint(2, 2), under_mouse.mapTo(window, under_mouse.rect().center())):
            QTest.mouseMove(window.windowHandle(), place)
            QTest.qWait(50)
        self.assertTrue(under_mouse.underMouse())
        self.assertEqual(colors(control)[1], '#eef2f7')
        light = lights.light_of(control)
        self.assertIsInstance(light, Backlight)
        self.assertEqual(light.target()[0], '#96accc')
        self.assertEqual(lights.dark_sides(window, control), [])
        QTest.mouseMove(window.windowHandle(), QPoint(2, 2))
        self.assertTrue(wait_until(lambda: not under_mouse.underMouse(), 1000))

    def test_main_window(self):
        window = self.window()
        window.btn_generate_cards.setEnabled(True)
        self.check(window.btn_generate_cards)
        self.assertEqual(colors(window.btn_generate_cards)[0], '#d3a64f')
        window.preview_panel.set_empty_library(True)
        self.app.processEvents()
        self.check(window.preview_panel.btn_create_model)

    def test_save_model_lights_whole_from_both_halves(self):
        editor = self.editor('simple', 12)
        editor.resize(1366, 700)
        editor.show()
        self.app.processEvents()
        for half in (editor.btn_save, editor.btn_save_security):
            self.check(editor.save_button_group, half)

    def test_finish_mask(self):
        editor = self.editor('mixed', 60)
        editor.resize(1366, 700)
        editor.show()
        shape, image = editor._mask_shapes()[0], editor._free_mask_images()[0]
        editor.create_mask(image, shape)
        editor.begin_mask_edit(image)
        self.addCleanup(editor.finish_mask_edit, False)
        finish = next(button for button in editor.findChildren(QPushButton, 'primary'))
        for section in editor.findChildren(QPushButton, 'section'):
            if section.isVisible() and not section.isChecked():
                section.click()
        wait_until(lambda: False, 400)  # as seções abrem aos poucos
        editor.findChild(QScrollArea, 'inspectorScroll').ensureWidgetVisible(finish)
        wait_until(lambda: False, 50)
        self.check(finish)

    def test_dialog_confirmation(self):
        parent = QWidget()
        parent.show()
        self.addCleanup(parent.deleteLater)
        seen = []

        def look():
            dialog = QApplication.activeModalWidget()
            if dialog is None:
                return
            timer.stop()
            try:
                self.check(dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok))
                seen.append(True)
            finally:
                dialog.reject()

        timer = QTimer()
        timer.timeout.connect(look)
        timer.start(20)
        get_text(parent, 'Salvar modelo', 'Nome do modelo:')
        self.assertEqual(seen, [True])


if __name__ == '__main__':
    unittest.main()
