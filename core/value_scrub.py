"""Ajuste de campos numéricos arrastando o ícone ou a unidade.

Usado pelos campos limpos do editor (sem setinhas): arrastar o ícone para a
direita aumenta o valor e para a esquerda diminui. Shift multiplica o passo por
10, também nas setas do teclado. Ao soltar o mouse o campo emite
``editingFinished``, para gravar um único passo no histórico, como ao digitar.
"""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractSpinBox
from shiboken6 import isValid

PIXELS_PER_STEP = 4
FAST_FACTOR = 10


class SpinScrubber(QObject):
    def __init__(self, spin: QAbstractSpinBox, handles=(), frame=None):
        super().__init__(spin)
        self.spin = spin
        self.frame = frame
        self.handles = [handle for handle in handles if handle is not None]
        self._origin = None
        self._remainder = 0.0
        self._dragged = False
        for handle in self.handles:
            handle.setCursor(Qt.CursorShape.SizeHorCursor)
            handle.installEventFilter(self)
        spin.installEventFilter(self)

    def _set_focused(self, focused):
        if self.frame is None or not isValid(self.frame) or self.frame.property('focused') == focused:
            return
        self.frame.setProperty('focused', focused)
        self.frame.style().unpolish(self.frame)
        self.frame.style().polish(self.frame)

    def _step(self, steps):
        if steps:
            self.spin.stepBy(steps)

    def eventFilter(self, watched, event):
        if not isValid(self.spin):
            return False  # O campo já foi destruído junto com o painel.
        kind = event.type()
        if watched is self.spin:
            if kind == QEvent.Type.FocusIn:
                self._set_focused(True)
            elif kind == QEvent.Type.FocusOut:
                self._set_focused(False)
            elif (kind == QEvent.Type.KeyPress
                  and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
                  and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down)
                  and not self.spin.isReadOnly()):
                self._step(FAST_FACTOR if event.key() == Qt.Key.Key_Up else -FAST_FACTOR)
                return True
            return False
        if not self.spin.isEnabled() or self.spin.isReadOnly():
            return False
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.globalPosition().x()
            self._remainder = 0.0
            self._dragged = False
            return True
        if kind == QEvent.Type.MouseMove and self._origin is not None:
            x = event.globalPosition().x()
            self._remainder += x - self._origin
            self._origin = x
            steps = int(self._remainder / PIXELS_PER_STEP)
            if steps:
                self._remainder -= steps * PIXELS_PER_STEP
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    steps *= FAST_FACTOR
                self._dragged = True
                self._step(steps)
            return True
        if kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            if self._origin is None:
                return False
            self._origin = None
            if self._dragged:
                self.spin.editingFinished.emit()
            else:
                # Um clique simples no ícone leva ao campo, pronto para digitar.
                self.spin.setFocus(Qt.FocusReason.MouseFocusReason)
                self.spin.selectAll()
            return True
        return False


def install_scrubber(spin, handles=(), frame=None):
    scrubber = SpinScrubber(spin, handles, frame)
    spin.setProperty('valueScrubber', True)
    spin._value_scrubber = scrubber
    return scrubber
