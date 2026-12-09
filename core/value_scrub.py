"""Faixa de arraste dos campos numéricos do editor.

Abaixo de cada campo há uma faixa discreta com setas para os dois lados:
onde há faixa, dá para clicar e arrastar. Para a direita aumenta, para a
esquerda diminui. Shift deixa o ajuste 10 vezes mais lento (ajuste fino); nas
setas do teclado, Shift continua multiplicando o passo por 10.

Um campo pode definir o próprio passo do arraste com a propriedade
``scrubStep`` (ex.: rotação, 0,5° por passo). Nele, o Shift deixa cada passo
10 vezes menor (0,05°) em vez de exigir 10 vezes mais movimento: o passo do
teclado (``singleStep``) não limita a precisão do arraste.

Durante o arraste o cursor some e volta discretamente ao ponto de partida, de
modo que o gesto não esbarra na borda da tela (como no Blender). Onde o sistema
não permite reposicionar o cursor (Wayland), o arraste funciona até a borda.
Ao soltar, o campo emite ``editingFinished``: um único passo no histórico.
"""
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QAbstractSpinBox, QWidget
from shiboken6 import isValid

from core.i18n import tr
from core.themes import theme_color

PIXELS_PER_STEP = 4
FINE_FACTOR = 10           # Shift no arraste: 10x mais lento.
FAST_FACTOR = 10           # Shift nas setas do teclado: passo x10.
ACCELERATION_START = 6     # Movimentos rápidos (px por evento) aceleram.
MAX_ACCELERATION = 8
STRIP_HEIGHT = 8
CHEVRONS_PER_SIDE = 4
REST_OPACITY = .35
ACTIVE_OPACITY = .9
LIMIT_OPACITY = .12
DISABLED_OPACITY = .15


def cursor_warp_supported():
    """Reposicionar o cursor só funciona em X11, Windows e macOS."""
    name = QGuiApplication.platformName().lower()
    return not any(part in name for part in ('wayland', 'offscreen', 'minimal', 'vnc'))


class ScrubStrip(QWidget):
    """Setas serrilhadas, discretas em repouso; acendem no sentido do arraste
    e apagam do lado em que o valor já chegou ao limite."""

    def __init__(self, spin, parent=None):
        super().__init__(parent)
        self.spin = spin
        self.hovered = False
        self.direction = 0  # -1 ou 1 durante o arraste.
        self.setObjectName('scrubStrip')
        self.setFixedHeight(STRIP_HEIGHT)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setToolTip(tr('Arraste para ajustar'))
        self.setAccessibleName(tr('Arraste para ajustar'))
        spin.valueChanged.connect(self.update)

    def at_limit(self):
        if not isValid(self.spin):
            return False, False
        value, low, high = self.spin.value(), self.spin.minimum(), self.spin.maximum()
        return value <= low, value >= high

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        muted, accent = QColor(theme_color('muted')), QColor(theme_color('accent'))
        enabled = self.isEnabled() and isValid(self.spin) and self.spin.isEnabled()
        active = self.hovered or self.direction != 0
        low, high = self.at_limit()
        half_height, step, gap = 2.6, 6.5, 10
        center_x, center_y = self.width() / 2, self.height() / 2
        for index in range(CHEVRONS_PER_SIDE):
            for side in (-1, 1):
                color = QColor(muted)
                opacity = ACTIVE_OPACITY if active else REST_OPACITY
                if not enabled:
                    opacity = DISABLED_OPACITY
                elif (side < 0 and low) or (side > 0 and high):
                    opacity = LIMIT_OPACITY
                elif self.direction == side:
                    color, opacity = QColor(accent), 1.0
                color.setAlphaF(opacity)
                pen = QPen(color, 1.3)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                x = center_x + side * (gap + index * step)
                tip, back = x + side * half_height / 2, x - side * half_height / 2
                painter.drawPolyline([QPointF(back, center_y - half_height), QPointF(tip, center_y),
                                      QPointF(back, center_y + half_height)])
        painter.end()

    def set_hovered(self, hovered):
        if self.hovered != hovered:
            self.hovered = hovered
            self.update()

    def set_direction(self, direction):
        if self.direction != direction:
            self.direction = direction
            self.update()


class SpinScrubber(QObject):
    def __init__(self, spin: QAbstractSpinBox, strip=None, frame=None, hover_area=None):
        super().__init__(spin)
        self.spin = spin
        self.strip = strip
        self.frame = frame
        self.hover_area = hover_area
        self._last = None
        self._anchor = None
        self._remainder = 0.0
        self._dragged = False
        self._warp = False
        if strip is not None:
            strip.installEventFilter(self)
        if hover_area is not None:
            hover_area.installEventFilter(self)
        spin.installEventFilter(self)

    def _set_focused(self, focused):
        if self.frame is None or not isValid(self.frame) or self.frame.property('focused') == focused:
            return
        self.frame.setProperty('focused', focused)
        self.frame.style().unpolish(self.frame)
        self.frame.style().polish(self.frame)

    def _spin_event(self, kind, event):
        if kind == QEvent.Type.FocusIn:
            self._set_focused(True)
        elif kind == QEvent.Type.FocusOut:
            self._set_focused(False)
        elif (kind == QEvent.Type.KeyPress
              and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
              and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down)
              and not self.spin.isReadOnly()):
            self.spin.stepBy(FAST_FACTOR if event.key() == Qt.Key.Key_Up else -FAST_FACTOR)
            return True
        return False

    def _press(self, event):
        self._last = event.globalPosition().x()
        self._anchor = event.globalPosition().toPoint()
        self._remainder = 0.0
        self._dragged = False
        self._warp = cursor_warp_supported()
        return True

    def _move(self, event):
        x = event.globalPosition().x()
        delta = x - self._last
        self._last = x
        if not delta:
            return True
        if not self._dragged and self._warp:
            self.strip.setCursor(Qt.CursorShape.BlankCursor)
        fine = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        scrub_step = self.spin.property('scrubStep')
        if fine and not scrub_step:
            delta /= FINE_FACTOR
        elif abs(delta) > ACCELERATION_START and not fine:
            delta *= min(MAX_ACCELERATION, abs(delta) / ACCELERATION_START)
        self._dragged = True
        self._remainder += delta
        steps = int((self._remainder + (1e-6 if self._remainder > 0 else -1e-6)) / PIXELS_PER_STEP)
        if steps:
            self._remainder -= steps * PIXELS_PER_STEP
            if scrub_step:
                self._step_value(steps * float(scrub_step) / (FINE_FACTOR if fine else 1))
            else:
                self.spin.stepBy(steps)
            self.strip.set_direction(1 if steps > 0 else -1)
        if self._warp and self._anchor is not None:
            # Volta o cursor (invisível) ao ponto de partida: sem borda de tela.
            QCursor.setPos(self._anchor)
            self._last = self._anchor.x()
        return True

    def _step_value(self, amount):
        """Soma ``amount`` ao valor, dando a volta nos campos com ``wrapping``."""
        spin = self.spin
        low, high = spin.minimum(), spin.maximum()
        decimals = spin.decimals() if hasattr(spin, 'decimals') else 0
        # Arredondar antes de dar a volta: 359,95 + 0,05 dá 359,99999… em ponto
        # flutuante e precisa virar 0, não 359,99.
        value = round(spin.value() + amount, decimals)
        if spin.wrapping():
            # Na rotação (0 a 359,99), 359,95 + 0,1 vira 0,05.
            span = round(high - low + 10 ** -decimals, decimals)
            value = round(low + (value - low) % span, decimals)
        spin.setValue(min(max(value, low), high))

    def _release(self):
        if self._last is None:
            return False
        self._last = None
        self.strip.set_direction(0)
        self.strip.setCursor(Qt.CursorShape.SizeHorCursor)
        if self._dragged:
            self._dragged = False
            self.spin.editingFinished.emit()
        self._anchor = None
        return True

    def eventFilter(self, watched, event):
        if not isValid(self.spin):
            return False  # O campo já foi destruído junto com o painel.
        kind = event.type()
        if watched is self.spin:
            return self._spin_event(kind, event)
        if watched is self.hover_area or (watched is self.strip and kind in (QEvent.Type.Enter, QEvent.Type.Leave)):
            if kind == QEvent.Type.Enter:
                self.strip.set_hovered(True)
            elif kind == QEvent.Type.Leave and self._last is None:
                self.strip.set_hovered(False)
            return False
        if watched is not self.strip:
            return False
        usable = self.spin.isEnabled() and not self.spin.isReadOnly()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            return self._press(event) if usable else True
        if kind == QEvent.Type.MouseMove and self._last is not None:
            return self._move(event)
        if kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            handled = self._release()
            if self.hover_area is not None and not self.hover_area.underMouse():
                self.strip.set_hovered(False)
            return handled
        return False


def install_scrubber(spin, strip=None, frame=None, hover_area=None):
    scrubber = SpinScrubber(spin, strip, frame, hover_area)
    spin.setProperty('valueScrubber', True)
    spin._value_scrubber = scrubber
    return scrubber
