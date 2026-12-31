"""Letras em brasa do "Gerar material" (core/neon_button.py)."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import subprocess
import time
import unittest
from unittest.mock import patch

from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtGui import QFocusEvent
from PySide6.QtWidgets import QApplication, QWidget

from core import motion
from core.neon_button import FADE_IN_MS, FADE_OUT_MS, PULSE_LOW, NeonButton, ember_on
from core.themes import contrast_ratio, theme_manager
from core.ui_font import install_ui_font

SHEET = ('QWidget { background: #20232B; } QPushButton { background: #D3A64F; color: #0E1622;'
         ' border: 1px solid #D3A64F; border-radius: 6px; padding: 4px 8px; font-size: 12px; font-weight: 600; }'
         'QPushButton:hover { background: #FFFFFF; border-color: #96ACCC; }'
         'QPushButton:disabled { background: #2D323D; color: #919AAA; }')


class NeonButtonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        install_ui_font(cls.app)

    def setUp(self):
        theme_manager().select('graphite')
        self.enterContext(patch('core.neon_button.reduced_motion', lambda: False))
        self.host = QWidget()
        self.host.setStyleSheet(SHEET)
        self.host.resize(200, 70)
        self.button = NeonButton('Gerar material', self.host)
        self.button.setGeometry(20, 20, 157, 30)
        self.addCleanup(self.host.deleteLater)
        self.host.show()
        self.wait(20)

    def wait(self, milliseconds):
        end = time.perf_counter() + milliseconds / 1000
        while time.perf_counter() < end:
            self.app.processEvents()
            time.sleep(0.002)

    def hover(self, inside):
        self.button.underMouse = lambda: inside
        QApplication.sendEvent(self.button, QEvent(QEvent.Type.Leave))

    def picture(self):
        return self.host.grab().toImage()

    def test_lights_under_the_mouse_and_goes_back_exactly_to_normal(self):
        resting, place = self.picture(), self.button.geometry()
        self.hover(True)
        self.wait(FADE_IN_MS + 100)
        self.assertEqual(self.button._level, 1.0)
        lit = self.picture()
        self.assertNotEqual(lit, resting)
        self.assertEqual(self.button.geometry(), place)
        # No botão, só a letra muda; fora dele, só a luz de brasa, até 9 px.
        width = self.button.fontMetrics().horizontalAdvance(self.button.text())
        letters = QRect(0, 0, width + 12, 22)
        letters.moveCenter(place.center())
        for x in range(lit.width()):
            for y in range(lit.height()):
                # Os cantos arredondados deixam ver a luz de trás.
                corner = (min(x - place.left(), place.right() - x) < 6
                          and min(y - place.top(), place.bottom() - y) < 6)
                inside = place.contains(x, y) and not corner and not letters.contains(x, y)
                if inside or not place.adjusted(-9, -9, 9, 9).contains(x, y):
                    self.assertEqual(lit.pixel(x, y), resting.pixel(x, y), (x, y))
        below = lit.pixelColor(place.center().x(), place.bottom() + 3)
        before = resting.pixelColor(place.center().x(), place.bottom() + 3)
        self.assertGreater(below.red() - before.red(), 15)  # quente, e não clara
        self.assertGreater(below.red() - before.red(), 2 * (below.blue() - before.blue()))
        self.hover(False)
        self.wait(FADE_OUT_MS / 2)
        self.assertTrue(0 < self.button._level < 1)
        self.wait(FADE_OUT_MS / 2 + 150)
        self.assertEqual(self.picture(), resting)

    def test_letters_stay_in_the_same_place(self):
        resting = self.button.grab().toImage()
        self.button._level = 1e-9  # desenho próprio, ainda apagado
        self.button._beat = 0.0
        drawn = self.button.grab().toImage()
        worst = max(abs(a - b) for x in range(resting.width()) for y in range(resting.height())
                    for a, b in zip(resting.pixelColor(x, y).getRgb(), drawn.pixelColor(x, y).getRgb()))
        self.assertLessEqual(worst, 3)  # só arredondamento

    def test_keyboard_focus_lights_and_the_click_does_not(self):
        self.button.hasFocus = lambda: True
        for reason, lit in ((Qt.FocusReason.MouseFocusReason, False), (Qt.FocusReason.TabFocusReason, True)):
            QApplication.sendEvent(self.button, QFocusEvent(QEvent.Type.FocusIn, reason))
            self.assertEqual(self.button.lit(), lit, reason)

    def test_disabled_does_not_light_but_generating_does_and_pulses(self):
        self.button.setEnabled(False)
        self.hover(True)
        self.assertFalse(self.button.lit())
        self.hover(False)
        self.button.setProperty('generating', True)
        beats, end = [], time.perf_counter() + 2.1
        while time.perf_counter() < end:
            self.app.processEvents()
            beats.append(self.button._beat)
            time.sleep(0.005)
        self.assertEqual(self.button._level, 1.0)
        self.assertAlmostEqual(min(beats), PULSE_LOW, delta=0.02)
        self.assertAlmostEqual(max(beats), 1.0, delta=0.02)
        self.assertLess(max(abs(a - b) for a, b in zip(beats, beats[1:])), 0.15)  # sem piscar
        self.button.setProperty('generating', False)
        self.assertFalse(self.button.lit())
        self.wait(2100)
        self.assertEqual((self.button._level, self.button._beat), (0.0, 1.0))
        self.assertFalse(self.button._pulse.isActive())

    def test_reduced_motion_stays_lit_without_pulsing(self):
        with patch('core.neon_button.reduced_motion', lambda: True):
            self.button.setProperty('generating', True)
        self.wait(FADE_IN_MS + 100)
        self.assertEqual((self.button._level, self.button._beat), (1.0, 1.0))
        self.assertFalse(self.button._pulse.isActive())
        self.assertEqual(self.button.drift(), 0.5)  # as brasas da luz também param

    def test_glow_is_painted_once(self):
        self.hover(True)
        self.wait(FADE_IN_MS + 100)
        first = self.button._glow
        self.button._beat = 0.7
        self.picture()
        self.assertIs(self.button._glow, first)
        self.button.setText('Gerando… Aguarde')
        self.picture()
        self.assertIsNot(self.button._glow, first)

    def test_coals_drift_slowly_and_rest_when_the_light_goes_out(self):
        self.hover(True)
        self.wait(FADE_IN_MS + 100)
        seen = [self.button.drift()]
        for _ in range(12):
            self.wait(50)
            seen.append(self.button.drift())
        self.assertNotEqual(seen[0], seen[-1])
        self.assertLess(max(abs(a - b) for a, b in zip(seen, seen[1:])), 0.12)
        self.assertEqual(self.button._beat, 1.0)  # com o mouse, a força não pulsa
        painted = self.button._light._coals
        self.picture()
        self.assertIs(self.button._light._coals, painted)
        self.hover(False)
        self.wait(FADE_OUT_MS + 200)
        self.assertFalse(self.button._pulse.isActive())

    def test_ember_is_readable_on_the_button_of_every_theme(self):
        for theme_id in ('graphite', 'carbon', 'rose', 'light'):
            theme_manager().select(theme_id)
            for role in ('accent', 'surface', 'button'):
                background = theme_manager().color(role)
                self.assertGreaterEqual(contrast_ratio(ember_on(background), background), 3, (theme_id, role))
        self.assertEqual(ember_on('#D3A64F').name(), '#a81600')
        for gray in ('#000000', '#808080', '#ffffff'):  # temas criados pela pessoa
            ember_on(gray)

    def test_ember_follows_the_background_when_generation_starts(self):
        self.hover(True)
        self.wait(FADE_IN_MS + 100)
        self.assertEqual(self.button._ember, ember_on('#D3A64F'))
        self.button.setEnabled(False)
        self.button.setProperty('generating', True)
        self.wait(50)
        self.picture()
        self.assertEqual(self.button._ember, ember_on('#2D323D'))
        self.button.setProperty('generating', False)

    def test_events_after_the_garbage_collector_stay_quiet(self):
        self.button._light.__dict__.clear()
        self.host.grab()
        self.button.__dict__.clear()
        for kind in (QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.EnabledChange):
            QApplication.sendEvent(self.button, QEvent(kind))
        self.button.grab()


class ReducedMotionTest(unittest.TestCase):
    def ask(self, desktop, answer, code=0):
        asked = []

        def run(command, **_options):
            asked.append(command)
            return subprocess.CompletedProcess(command, code, answer, '')
        with patch('core.motion.sys.platform', 'linux'), patch('core.motion.subprocess.run', run), \
                patch.dict(os.environ, {'XDG_CURRENT_DESKTOP': desktop}):
            return motion.reduced_motion(), asked[0][2]

    def test_linux_asks_the_desktop_in_use(self):
        self.assertEqual(self.ask('X-Cinnamon', 'false\n'), (True, 'org.cinnamon.desktop.interface'))
        self.assertEqual(self.ask('GNOME', 'true\n'), (False, 'org.gnome.desktop.interface'))

    def test_without_an_answer_the_animation_stays(self):
        self.assertFalse(self.ask('GNOME', '', code=1)[0])


if __name__ == '__main__':
    unittest.main()
