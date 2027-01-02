"""Botões de ligar e desligar com as cores de "Habilitar link" em todos os temas."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

from PySide6.QtCore import QPoint, QSignalBlocker
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from core.themes import theme_manager
from features.editor.canvas_items import ImageItem
from features.workspace.import_models_dialog import _conflict_button
from qt_waiting import wait_until
import test_control_sizes as sizes
import test_output_layout as fixtures


class ToggleColorsTest(unittest.TestCase):
    setUpClass = classmethod(sizes.ControlSizesTest.setUpClass.__func__)
    setUp = sizes.ControlSizesTest.setUp
    window = sizes.ControlSizesTest.window
    editor = sizes.EditorSizesTest.editor
    config = fixtures.OutputLayoutTest.config
    dialog = fixtures.OutputLayoutTest.dialog

    def colors(self, button):
        """Fundo e borda, como aparecem na tela: desligado, ligado e indisponível."""
        result = []
        with QSignalBlocker(button):
            group = button.group()
            if group:
                group.setExclusive(False)
            for checked, enabled in ((False, True), (True, True), (False, False)):
                button.setChecked(checked)
                button.setEnabled(enabled)
                self.app.processEvents()
                window = button.window()
                corner, image = button.mapTo(window, QPoint(0, 0)), window.grab().toImage()
                result.append((image.pixelColor(corner + QPoint(5, button.height() // 2)).name(),
                               image.pixelColor(corner + QPoint(button.width() // 2, 0)).name()))
            button.setEnabled(True)
            if group:
                group.setExclusive(True)
        return result

    def test_every_theme_uses_the_colors_of_the_link_button(self):
        self.addCleanup(theme_manager().select, theme_manager().theme_id)
        editor = self.editor('mixed', 12)
        editor.resize(1366, 700)
        editor.show()
        link = next(button for button in editor.findChildren(QPushButton)
                    if button.text() == 'Habilitar link')
        for item in [item for item in editor.scene.items() if isinstance(item, ImageItem)]:
            editor.scene.clearSelection()
            item.setSelected(True)
            if wait_until(link.isVisible, 300):  # nem toda imagem aceita link
                break
        self.assertTrue(link.isVisible())
        wait_until(lambda: False, 300)  # o painel ainda se arruma depois de aparecer
        window = self.window()
        # O grupo da prévia volta a marcar sozinho; aqui só interessa a cor.
        preview = window.preview_panel
        preview.set_page_navigation(2, 0)
        preview.set_navigation('item', 0, 3, sheet_available=True)
        dialog = self.dialog()
        dialog.show()
        panel = dialog.tiling_panel
        conflict = QWidget()
        self.addCleanup(conflict.deleteLater)
        keep = _conflict_button('Criar cópia', checkable=True)
        QVBoxLayout(conflict).addWidget(keep)
        conflict.show()
        buttons = {button.text(): button for button in (
            *preview.view_buttons, panel.margin_enabled, panel.crop_marks,
            panel.items_button, panel.labels_button, panel.tiles_button, keep)}
        self.assertEqual(len(buttons), 10)
        for theme_id in ('graphite', 'carbon', 'rose', 'light'):
            theme_manager().select(theme_id)
            self.app.processEvents()
            expected = self.colors(link)
            self.assertEqual(len(set(expected)), 3, theme_id)
            for name, button in buttons.items():
                with self.subTest(theme=theme_id, button=name):
                    self.assertTrue(button.isVisible())
                    self.assertEqual(self.colors(button), expected)

    def test_option_buttons_have_room_for_the_light_on_both_sides(self):
        dialog = self.dialog()
        dialog.show()
        self.app.processEvents()
        panel = dialog.tiling_panel
        controls = panel.findChild(QWidget, 'printControls')
        for button in (panel.margin_enabled, panel.crop_marks):
            left = button.mapTo(controls, QPoint(0, 0)).x()
            self.assertGreaterEqual(left, 8)
            self.assertGreaterEqual(controls.width() - left - button.width(), 8)
            self.assertIsNone(button.graphicsEffect())  # quem desenha a luz é o painel


if __name__ == '__main__':
    unittest.main()
