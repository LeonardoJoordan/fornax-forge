"""A luz aparece inteira em volta dos botões: em cima, embaixo e dos dois lados.

Numa faixa da altura do botão, o Qt corta a luz em cima e embaixo e deixa um
recorte nas quinas. Acontecia nos botões OK e Cancelar de todas as janelas.
"""
import gc
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import (QApplication, QColorDialog, QDialogButtonBox, QMessageBox,
                               QPushButton, QWidget)

from core import support
from core.backlight import Backlight, _HostedLights
from core.dialog_buttons import get_text, install_dialog_button_style
from core.themes import theme_manager
from features.editor.canvas_items import RectangleItem
from features.support.support_dialog import SupportDialog
from features.tutorial import coach_marks
import test_editor_performance_contracts as contracts

LIT = '#00FF00'


def light_of(control):
    return getattr(control, '_fornax_hosted_light', None) or control.graphicsEffect()


def dark_sides(window, control):
    """Acende a luz do controle e devolve os lados em que ela não aparece."""
    light = light_of(control)
    if not isinstance(light, Backlight):
        return ['sem luz']
    images = []
    for strength in (0.0, 1.0):
        goal = (LIT, strength)
        with patch.object(light, 'target', lambda goal=goal: goal, create=True):
            light._fade.stop()
            light._shown = light._goal = goal
            light.refresh()
            QApplication.processEvents()
            images.append(window.grab().toImage().convertToFormat(QImage.Format.Format_RGB32))
    off, on = images
    center = control.mapTo(window, control.rect().center())
    left, top = (control.mapTo(window, QPoint(0, 0)).x(), control.mapTo(window, QPoint(0, 0)).y())
    right, bottom = left + control.width() - 1, top + control.height() - 1
    around = {'cima': (center.x(), top - 2), 'baixo': (center.x(), bottom + 2),
              'esquerda': (left - 2, center.y()), 'direita': (right + 2, center.y())}
    return [side for side, point in around.items()
            if on.pixelColor(*point).green() <= off.pixelColor(*point).green() + 10]


class LightNotCutTest(contracts.PerformanceContractsTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        install_dialog_button_style(cls.app)

    def setUp(self):
        super().setUp()
        theme_manager().select('graphite')
        self.parent = QWidget()
        self.parent.show()
        self.addCleanup(self.parent.deleteLater)

    def check_dialog(self, open_dialog):
        """Abre uma janela modal, confere os botões dela e a fecha."""
        found = []

        def look():
            dialog = QApplication.activeModalWidget()
            if dialog is None:
                return
            timer.stop()
            try:
                # As janelas prontas são criadas pelo Qt: sem cuidado, o Python
                # solta os objetos da luz com elas ainda abertas.
                gc.collect()
                box = dialog.findChild(QDialogButtonBox)
                buttons = [button for button in box.buttons() if button.isVisible()]
                self.assertEqual(box.height(), buttons[0].height(), 'a janela não muda de tamanho')
                self.assertEqual(len(box.graphicsEffect().lights), len(buttons), 'uma luz por botão')
                found.extend((button.text(), dark_sides(dialog, button)) for button in buttons)
            finally:
                dialog.reject()

        timer = QTimer()
        timer.timeout.connect(look)
        timer.start(20)
        open_dialog()
        timer.stop()
        self.assertEqual(len(found), 2)
        for text, sides in found:
            self.assertEqual(sides, [], text)

    def test_save_model_name(self):
        self.check_dialog(lambda: get_text(self.parent, 'Salvar modelo', 'Nome do modelo:'))

    def test_questions_created_by_qt(self):
        self.check_dialog(lambda: QMessageBox.question(self.parent, 'Atenção', 'Confirma?'))

    def test_colors_created_by_qt(self):
        self.check_dialog(lambda: QColorDialog.getColor(
            QColor('red'), self.parent, options=QColorDialog.ColorDialogOption.DontUseNativeDialog))

    def test_support_buttons(self):
        dialog = SupportDialog(kind=support.ERROR)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        for button in (dialog.save_button, dialog.mail_button, dialog.gmail_button, dialog.other_button):
            self.assertEqual(dark_sides(dialog, button), [], button.text())

    def test_tutorial_next_button(self):
        self.parent.resize(1000, 700)
        coach = coach_marks.CoachMark(self.parent)
        coach.show_step(title='Pronto', body='Uma frase curta.', next_text='Continuar',
                        targets=lambda: [QRect(400, 300, 200, 60)], lit=lambda: [])
        self.app.processEvents()
        button = coach.bubble.next_button
        self.assertTrue(button.isVisible())
        self.assertEqual(dark_sides(self.parent, button), [])

    def test_corner_buttons_are_not_blank(self):
        window = self.editor('mixed', 60)
        window.show()
        window.resize(1366, 700)
        item = next(item for item in window.scene.items() if isinstance(item, RectangleItem))
        window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        for name in ('outlineJoinStraight', 'outlineJoinRound', 'syncCornerRadii',
                     'boardBorderJoinStraight', 'boardBorderJoinRound', 'boardSyncCornerRadii'):
            button = window.findChild(QPushButton, name)
            self.assertIsInstance(light_of(button).host, _HostedLights)
        # Um efeito dentro de um bloco que já desenha a luz deixa o controle em branco.
        blank = []
        for control in window.findChildren(QWidget):
            above = control.parentWidget()
            while isinstance(control.graphicsEffect(), Backlight) and above is not None:
                if isinstance(above.graphicsEffect(), _HostedLights):
                    blank.append(f'{type(control).__name__} {control.objectName()} {control.toolTip()}')
                above = above.parentWidget()
        self.assertEqual(blank, [])


# Os contratos do editor já rodam no próprio arquivo.
for _name in dir(contracts.PerformanceContractsTest):
    if _name.startswith('test_'):
        setattr(LightNotCutTest, _name, None)
del _name


if __name__ == '__main__':
    unittest.main()
