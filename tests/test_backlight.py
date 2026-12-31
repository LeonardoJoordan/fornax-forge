"""Contraluz dos controles (core/backlight.py)."""
import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QFocusEvent
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QListWidget, QPushButton,
    QWidget,
)

from core.backlight import (
    _color, ACTIVE, FADE_IN_MS, FADE_OUT_MS, FOCUS, HOVER, TOGGLE_STRENGTH, BacklightDelegate,
    install_backlight,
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

    def test_lit_in_every_theme_unless_limited(self):
        button = QPushButton()
        effect = install_backlight(button)
        for theme_id in ('graphite', 'carbon', 'rose', 'light'):
            theme_manager().select(theme_id)
            self.assertTrue(effect.isEnabled(), theme_id)
        install_backlight(button, themes=('graphite',))
        self.assertFalse(effect.isEnabled())

    def test_graphite_keeps_the_approved_glow_colors(self):
        # O laranja do Grafite virou o dourado do Marinho (2026-12-17).
        expected = {'glow_hover': '#96accc', 'glow_primary': '#c49a45',
                    'glow_primary_hover': '#e0b866', 'glow_primary_focus': '#f1dda6',
                    'glow_focus': '#78b8fa', 'glow_confirm': '#c49a45', 'glow_cancel': '#96accc'}
        for role, color in expected.items():
            self.assertEqual(_color(role).name(), color, role)

    def test_other_themes_take_the_glow_from_their_own_colors(self):
        for theme_id in ('carbon', 'light'):
            theme_manager().select(theme_id)
            for role, source in (('glow_primary_hover', 'accent_hover'),
                                 ('glow_confirm', 'border_strong'), ('glow_cancel', 'danger')):
                self.assertEqual(_color(role), _color(source), (theme_id, role))
        self.assertEqual(_color('glow_hover'), _color('border_strong'))  # claro: halo da borda
        theme_manager().select('carbon')
        self.assertNotEqual(_color('glow_hover'), _color('border_strong'))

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

    def test_list_lights_only_under_the_mouse(self):
        host, combo = self.build(QComboBox())
        combo.addItems(['PNG', 'PDF'])
        effect = install_backlight(combo, radius=7)
        # Selecionada, pelo clique ou pelo Tab, ou com a lista aberta: sem luz.
        combo.hasFocus = lambda: True
        effect._keyboard_focus = True
        self.assertEqual(effect.target()[1], 0.0)
        combo.showPopup()
        self.app.processEvents()
        self.assertEqual(effect.target()[1], 0.0)
        combo.hidePopup()
        combo.underMouse = lambda: True
        self.assertEqual(effect.target(), (_color('glow_hover').name(), HOVER))

    def test_list_marks_the_keyboard_focus_for_the_border_and_not_the_click(self):
        host, combo = self.build(QComboBox())
        install_backlight(combo, radius=7)
        def focus(reason):
            QApplication.sendEvent(combo, QFocusEvent(QEvent.Type.FocusIn, reason))
            return bool(combo.property('keyboardFocus'))
        self.assertFalse(focus(Qt.FocusReason.ActiveWindowFocusReason))
        self.assertFalse(focus(Qt.FocusReason.MouseFocusReason))
        self.assertTrue(focus(Qt.FocusReason.TabFocusReason))
        self.assertFalse(focus(Qt.FocusReason.MouseFocusReason))

    def test_toggles_have_a_softer_light_and_the_same_button(self):
        images = {}
        for toggle in (False, True):
            host, button = self.build()
            effect = install_backlight(button, active='#E2B254')
            button.setCheckable(toggle)
            button.setChecked(toggle)
            button.setDown(True)
            self.settle(host, effect, FADE_IN_MS / 1000 + 0.15)
            point = button.geometry().center()
            inside = host.grab().toImage().pixelColor(point.x() - 30, point.y())
            point.setY(button.geometry().bottom() + 2)
            images[toggle] = host.grab().toImage().pixelColor(point).red(), inside.name()
        background = QColor(BACKGROUND).red()
        full, dim = images[False][0] - background, images[True][0] - background
        self.assertEqual(TOGGLE_STRENGTH, 0.6)  # escolha do usuário
        self.assertAlmostEqual(dim / full, TOGGLE_STRENGTH, delta=0.08)
        self.assertEqual(images[False][1], images[True][1])

    def test_groups_that_turn_on_count_as_toggles(self):
        host, group = self.build(QFrame())
        effect = install_backlight(group)
        self.assertEqual(effect.strength(), 1.0)
        for active in (False, True):  # ímã e páginas do editor
            group.setProperty('active', active)
            self.assertEqual(effect.strength(), TOGGLE_STRENGTH)

    def test_light_rises_smoothly_and_is_full_at_400_ms(self):
        host, button = self.build()
        effect = install_backlight(button, active='#E2B254')
        button.setCheckable(True)
        button.setChecked(True)
        halfway = self.settle(host, effect, FADE_IN_MS / 2000)
        self.assertGreater(halfway, 0.2)
        self.assertLess(halfway, 0.95)
        self.assertEqual(self.settle(host, effect, FADE_IN_MS / 1000 + 0.15), ACTIVE)

    def test_strip_of_the_button_height_draws_the_light_it_would_cut(self):
        # Um botão numa faixa da altura dele: sozinho, a faixa corta a luz em
        # cima e embaixo; com host=faixa, a luz aparece e o layout não muda.
        results = {}
        for hosted in (False, True):
            outer = QWidget()
            outer.setStyleSheet(f'QWidget {{ background: {BACKGROUND}; }}'
                                'QPushButton { border: 1px solid #333944; border-radius: 5px; }')
            layout = QHBoxLayout(outer)
            layout.setContentsMargins(20, 20, 20, 20)
            strip = QWidget()
            # Faixa com fundo próprio: ele cobria a luz nas laterais do botão.
            strip.setStyleSheet(f'background: {BACKGROUND};')
            row = QHBoxLayout(strip)
            row.setContentsMargins(0, 0, 0, 0)
            button = QPushButton('Sombra')
            button.setCheckable(True)
            button.setFixedSize(76, 26)
            strip.setFixedHeight(26)
            row.addWidget(button)
            layout.addWidget(strip)
            outer.resize(160, 70)
            outer.show()
            self.addCleanup(outer.deleteLater)
            effect = install_backlight(button, active='#E2B254', host=strip if hosted else None)
            self.assertEqual(button.graphicsEffect() is None, hosted)
            button.setChecked(True)
            self.settle(outer, effect, FADE_IN_MS / 1000 + 0.15)
            image = outer.grab().toImage()
            below = button.mapTo(outer, button.rect().center())
            below.setY(strip.geometry().bottom() + 2)
            side = button.mapTo(outer, button.rect().center())
            side.setX(button.mapTo(outer, button.rect().topLeft()).x() - 2)
            results[hosted] = image.pixelColor(below), image.pixelColor(side)
            self.assertEqual(strip.height(), 26)
        self.assertEqual(results[False][0].name(), QColor(BACKGROUND).name())
        for lit in results[True]:
            self.assertGreater(lit.red(), QColor(BACKGROUND).red())

    def test_light_shows_outside_the_border_and_not_when_the_theme_is_left_out(self):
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
        install_backlight(button, active='#E2B254', themes=('carbon',))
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


    def test_deleted_buttons_do_not_break_the_light(self):
        import shiboken6
        from PySide6.QtGui import QImage
        window = QWidget()
        layout = QHBoxLayout(window)
        strip = QWidget()
        QHBoxLayout(strip).addWidget(hosted := QPushButton('Faixa'))
        layout.addWidget(strip)
        layout.addWidget(direct := QPushButton('Direto'))
        light = install_backlight(direct)
        install_backlight(hosted, host=strip)
        window.show()
        self.app.processEvents()
        shiboken6.delete(direct)
        shiboken6.delete(hosted)
        # Pintar depois que os botões foram apagados não pode dar erro.
        self.assertEqual(light.state(), (None, False))
        window.render(QImage(200, 80, QImage.Format.Format_ARGB32))
        self.assertEqual(strip.graphicsEffect().lights, [])
        window.close()

    def test_light_torn_down_by_the_garbage_collector_stays_quiet(self):
        # O coletor de lixo limpa os atributos da luz antes de o Qt destruir o
        # controle, que ainda lhe manda eventos e pinturas. Cada AttributeError
        # abria "Erro fatal" num laço aninhado, e o programa caía sem aviso.
        import gc
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QVBoxLayout
        errors = []
        previous = sys.excepthook
        sys.excepthook = lambda kind, value, trace: errors.append(value)
        self.addCleanup(setattr, sys, 'excepthook', previous)
        for hosted in (False, True):
            window = QWidget()
            strip = QWidget(window)
            QVBoxLayout(window).addWidget(strip)
            button = QPushButton('Gerar', strip)
            QHBoxLayout(strip).addWidget(button)
            effect = install_backlight(button, host=strip if hosted else None)
            window._cycle = effect  # ciclo Python como o dos diálogos descartados
            effect._window = window
            window.show()
            self.app.processEvents()
            effect.__dict__.clear()  # o que o coletor faz antes de apagar o controle
            for kind in (QEvent.Type.Enter, QEvent.Type.FocusIn, QEvent.Type.Leave):
                QApplication.sendEvent(button, QEvent(kind))
            window.grab()
            window.hide()
            del window, strip, button, effect
            gc.collect()
            self.app.processEvents()
        self.assertEqual(errors, [])

if __name__ == '__main__':
    unittest.main()
