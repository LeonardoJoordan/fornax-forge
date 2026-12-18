"""Contraluz dos controles (core/backlight.py)."""
import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QComboBox, QGraphicsOpacityEffect, QHBoxLayout, QListWidget, QPushButton, QWidget,
)

from core.backlight import (
    ACTIVE, FADE_IN_MS, FADE_OUT_MS, FOCUS, HOVER, BacklightDelegate, install_backlight,
)
from core.themes import sheet_color, theme_manager

BACKGROUND = '#20232B'


class BacklightTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        theme_manager().select('graphite')

    def build(self, widget=None):
        host = QWidget()
        host.setStyleSheet(f'QWidget {{ background: {BACKGROUND}; }}'
                           'QPushButton { border: 1px solid #333944; border-radius: 5px; }')
        layout = QHBoxLayout(host)
        layout.setContentsMargins(20, 20, 20, 20)
        widget = widget or QPushButton('Frente')
        widget.setFixedSize(76, 26)
        layout.addWidget(widget)
        host.resize(160, 70)
        host.show()
        self.app.processEvents()
        self.addCleanup(host.deleteLater)
        return host, widget

    def settle(self, host, effect, seconds):
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            self.app.processEvents()
            host.repaint()
            time.sleep(0.01)
        return effect._shown[1]

    def test_refuses_a_widget_that_already_has_another_effect(self):
        button = QPushButton()
        button.setObjectName('restore')
        opacity = QGraphicsOpacityEffect(button)
        button.setGraphicsEffect(opacity)
        with self.assertRaisesRegex(ValueError, 'QGraphicsOpacityEffect'):
            install_backlight(button)
        self.assertIs(button.graphicsEffect(), opacity)

    def test_installing_again_only_changes_the_configuration(self):
        button = QPushButton()
        first = install_backlight(button)
        second = install_backlight(button, active='#C49A45', radius=7)
        self.assertIs(first, second)
        self.assertEqual((second.active, second.radius), ('#C49A45', 7))

    def test_only_lit_in_the_chosen_themes(self):
        button = QPushButton()
        effect = install_backlight(button)
        self.assertTrue(effect.isEnabled())
        theme_manager().select('dark')
        self.assertFalse(effect.isEnabled())
        install_backlight(button, themes=None)
        self.assertTrue(effect.isEnabled())

    def test_colors_repeat_the_borders_of_each_state(self):
        host, button = self.build()
        effect = install_backlight(button)
        button.setCheckable(True)
        self.assertEqual(effect.target()[1], 0.0)
        button.setChecked(True)
        self.assertEqual(effect.target(), (QColor(sheet_color('accent')).name(), ACTIVE))
        button.setChecked(False)
        effect.hover = '#596374'
        button.underMouse = lambda: True
        self.assertEqual(effect.target(), ('#596374', HOVER))
        effect.hover = None  # hover que só muda o fundo
        self.assertEqual(effect.target()[1], 0.0)

    def test_focus_lights_only_when_it_comes_from_the_keyboard(self):
        host, button = self.build()
        effect = install_backlight(button, focus='#78B8FA')
        host.activateWindow()
        button.setFocus(Qt.FocusReason.MouseFocusReason)
        self.app.processEvents()
        if not button.hasFocus():
            self.skipTest('a plataforma de teste não deu foco à janela')
        self.assertEqual(effect.target()[1], 0.0)
        button.clearFocus()
        button.setFocus(Qt.FocusReason.TabFocusReason)
        self.app.processEvents()
        self.assertEqual(effect.target(), ('#78b8fa', FOCUS))

    def test_combo_lights_while_the_list_is_open_or_by_choice_with_focus(self):
        combo = QComboBox()
        effect = install_backlight(combo, radius=7)
        self.assertEqual(effect.state()[0], None)
        combo.hasFocus = lambda: True
        effect.active_on_focus = True
        self.assertEqual(effect.state()[0], 'active')

    def test_light_rises_smoothly_and_is_full_at_400_ms(self):
        host, button = self.build()
        effect = install_backlight(button, active='#E2B254')
        button.setCheckable(True)
        button.setChecked(True)
        halfway = self.settle(host, effect, FADE_IN_MS / 2000)
        self.assertGreater(halfway, 0.2)
        self.assertLess(halfway, 0.95)
        self.assertEqual(self.settle(host, effect, FADE_IN_MS / 1000 + 0.15), ACTIVE)

    def test_light_shows_outside_the_border_and_not_in_other_themes(self):
        host, button = self.build()
        effect = install_backlight(button, active='#E2B254')
        button.setCheckable(True)
        button.setChecked(True)
        self.settle(host, effect, FADE_IN_MS / 1000 + 0.15)
        # Logo abaixo da borda, fora do botão: só a luz pinta ali.
        point = button.geometry().center()
        point.setY(button.geometry().bottom() + 2)
        lit = host.grab().toImage().pixelColor(point)
        self.assertGreater(lit.red(), QColor(BACKGROUND).red())
        theme_manager().select('dark')
        self.app.processEvents()
        self.assertEqual(host.grab().toImage().pixelColor(point).name(), BACKGROUND.lower())

    def test_list_item_fades_in_and_out_and_resets_when_the_list_closes(self):
        view = QListWidget()
        view.addItem('Cartão')
        self.addCleanup(view.deleteLater)
        delegate = BacklightDelegate('#E2B254', view)
        index = view.model().index(0, 0)

        def run(lit, milliseconds):
            end = time.perf_counter() + milliseconds / 1000
            while time.perf_counter() < end:
                delegate._follow(view, index, lit)
                self.app.processEvents()
                time.sleep(0.01)
            return delegate._follow(view, index, lit)

        self.assertTrue(0.2 < run(True, FADE_IN_MS / 2) < 0.95)
        self.assertEqual(run(True, FADE_IN_MS), 1.0)
        self.assertTrue(0.0 < run(False, FADE_OUT_MS / 2) < 1.0)
        self.assertEqual(run(False, FADE_OUT_MS), 0.0)
        view.show()
        run(True, 100)
        view.hide()
        self.assertEqual(delegate._items, {})


if __name__ == '__main__':
    unittest.main()
