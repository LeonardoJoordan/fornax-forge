"""Em telas pequenas, a janela principal abria maior que a tela e escondia "Gerar material"."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import unittest

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication, QWidget

from core.window_geometry import FRAME_HEIGHT, FRAME_WIDTH, open_within_screen
from features.generator.export_dialog import ConfigDialog
from features.workspace.main_window import MainWindow


class _Screen:
    def __init__(self, area):
        self.area = area

    def availableGeometry(self):
        return self.area


class _Window(QWidget):
    """Janela que acredita estar numa tela com a área livre dada."""

    def __init__(self, area):
        super().__init__()
        self._area = area

    def screen(self):
        return _Screen(self._area)


class WindowOpeningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def opened(self, area):
        window = _Window(area)
        self.addCleanup(window.deleteLater)
        open_within_screen(window, size=(1440, 860), minimum=(1024, 680))
        # A barra de título e as bordas entram depois, a partir da posição pedida.
        outer = QRect(window.pos(), window.size())
        outer.setWidth(outer.width() + FRAME_WIDTH)
        outer.setHeight(outer.height() + FRAME_HEIGHT)
        return window, outer

    def test_window_with_its_title_bar_fits_every_screen(self):
        areas = [QRect(0, 0, width, height - 40) for width, height in (
            (1920, 1080), (1440, 900), (1366, 768), (1280, 720), (1024, 768), (1024, 600))]
        # Barra de tarefas em cima e à esquerda, e uma segunda tela.
        areas += [QRect(60, 40, 1306, 728), QRect(1920, 0, 1366, 728)]
        for area in areas:
            with self.subTest(area=area):
                self.assertTrue(area.contains(self.opened(area)[1]))

    def test_large_screens_keep_the_usual_size(self):
        window, _ = self.opened(QRect(0, 0, 1920, 1040))
        self.assertEqual((window.width(), window.height()), (1440, 860))
        self.assertEqual((window.minimumWidth(), window.minimumHeight()), (1024, 680))

    def test_main_window_opens_inside_the_screen(self):
        window = MainWindow()
        window._discard_without_prompt = True
        self.addCleanup(window.close)
        area = window.screen().availableGeometry()
        self.assertLessEqual(window.width(), area.width())
        self.assertLessEqual(window.height(), area.height())

    def output_dialog(self, area):
        parent = _Window(area)
        self.addCleanup(parent.deleteLater)
        dialog = ConfigDialog(parent, 'Modelo', ['nome'])
        self.addCleanup(dialog.tiling_panel.stop_preview)
        return dialog

    def test_output_dialog_keeps_ok_and_cancel_on_the_screen(self):
        """Em 1366 × 768, OK e Cancelar ficavam atrás da barra de tarefas."""
        for width, height in ((1366, 768), (1280, 720), (1024, 768)):
            with self.subTest(width=width, height=height):
                dialog = self.output_dialog(QRect(0, 0, width, height - 40))
                dialog.show()
                for button in (dialog.tiling_panel.labels_button, dialog.tiling_panel.tiles_button,
                               dialog.tiling_panel.items_button):
                    button.click()
                    self.app.processEvents()
                    self.assertLessEqual(dialog.width() + FRAME_WIDTH, width)
                    self.assertLessEqual(dialog.height() + FRAME_HEIGHT, height - 40)
                    buttons = dialog.buttonBox
                    self.assertTrue(dialog.rect().contains(buttons.geometry()))

    def test_output_dialog_keeps_the_usual_size_on_large_screens(self):
        dialog = self.output_dialog(QRect(0, 0, 1920, 1040))
        self.assertEqual((dialog.width(), dialog.height()), (980, 740))


if __name__ == '__main__':
    unittest.main()
