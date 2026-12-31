"""Botão com letras em brasa ("Gerar material", na tela inicial).

No botão, só a letra muda: ela esquenta e ganha um brilho curto, rente ao
desenho. O fundo, a borda, o tamanho e a posição ficam exatamente como estão,
inclusive com o mouse em cima (pedido do usuário: "não é fazer festa, é um
detalhe"). Atrás dele, ``EmberLight`` faz a luz de brasa, no lugar da contraluz
dos outros botões.

Acende com o mouse em cima, com o foco do teclado e enquanto a propriedade
``generating`` for verdadeira, mesmo com o botão desabilitado; nesse caso a
brasa respira devagar. Os brilhos são pintados uma vez e guardados: acender,
apagar e pulsar só mudam a opacidade deles e a cor da letra.
"""
import math

from PySide6.QtCore import QElapsedTimer, QEvent, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import (
    QColor, QFontInfo, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import QGraphicsEffect, QPushButton, QStyle, QStyleOptionButton

from shiboken6 import isValid

from core.backlight import KEEP_REASONS, KEYBOARD_REASONS
from core.motion import reduced_motion
from core.themes import contrast_ratio, theme_manager

FADE_IN_MS = 150
FADE_OUT_MS = 700
PULSE_MS = 2000
PULSE_LOW = 0.6
# 20 quadros por segundo bastam para um pulso de 2 s e quase não tiram tempo
# da geração nos computadores antigos.
PULSE_STEP_MS = 50

# Traços em volta das letras, do mais largo e fraco ao mais fino e forte:
# (largura em relação ao tamanho da fonte, opacidade). Curtos de propósito.
STROKES = ((0.54, 0.06), (0.32, 0.11), (0.16, 0.20))
GLOW = QColor('#FF4412')
# A letra, da brasa mais funda à mais quente. Vale a primeira que se lê bem
# sobre o fundo: funda no dourado, clara nos fundos escuros.
EMBERS = ('#A81600', '#FF7A3D', '#FFA76B', '#FFC896', '#FFE0C2')
READABLE = 3.3

# A luz atrás do botão: força de cada camada de 1 px, da borda para fora. Perto
# do botão ela é laranja; longe, vermelho escuro. As primeiras camadas são
# fracas de propósito: mais fortes, pareciam um contorno.
LIGHT_FALLOFF = (0.05, 0.055, 0.06, 0.055, 0.05, 0.04, 0.028, 0.014)
LIGHT_MARGIN = len(LIGHT_FALLOFF) + 1
LIGHT_HOT, LIGHT_COLD = QColor('#FF8A30'), QColor('#C21A00')
LIGHT_GAIN = 1.4      # força geral da luz
RADIUS = 6            # o ``border-radius`` do botão
LIGHT_TOP = 0.6       # a brasa fica embaixo: em cima chega menos luz
# As brasas não são iguais: dois desenhos se revezam devagar, e os pontos mais
# quentes parecem mudar de lugar.
DRIFT_MS = 5000
COALS = (0.0, 2.6)

_EVENTS = (QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.FocusIn, QEvent.Type.FocusOut,
           QEvent.Type.EnabledChange, QEvent.Type.DynamicPropertyChange,
           QEvent.Type.Show, QEvent.Type.Hide)


def _mix(first, second, amount):
    return QColor(*(round(a + (b - a) * amount) for a, b in
                    zip(first.getRgb()[:3], second.getRgb()[:3])))


def ember_on(background):
    """Cor da letra em brasa para um fundo."""
    for color in EMBERS:
        if contrast_ratio(color, background) >= READABLE:
            return QColor(color)
    return QColor(max(EMBERS, key=lambda color: contrast_ratio(color, background)))


def _coal(x, phase):
    """Calor da brasa na posição ``x``, entre 0,1 e 1."""
    return (0.55 + 0.30 * math.sin(2 * math.pi * x / 61 + phase)
            + 0.15 * math.sin(2 * math.pi * x / 23 + 2.1 * phase))


class EmberLight(QGraphicsEffect):
    """Luz de brasa atrás do botão, no ritmo da letra (``NeonButton.heat``)."""

    _button = None  # também depois que o coletor de lixo limpa os atributos

    def __init__(self, button):
        super().__init__(button)
        self._coals = self._coals_key = None
        self._button = button
        button.setGraphicsEffect(self)

    def boundingRectFor(self, rect):
        return rect.adjusted(-LIGHT_MARGIN, -LIGHT_MARGIN, LIGHT_MARGIN, LIGHT_MARGIN)

    def draw(self, painter):
        button = self._button
        if button is not None and isValid(button) and button._ready and button.heat() > 0:
            corner = self.sourceBoundingRect().topLeft() - QPointF(LIGHT_MARGIN, LIGHT_MARGIN)
            before = painter.opacity()
            for coals, share in zip(self._pixmaps(button), (button.drift(), 1 - button.drift())):
                painter.setOpacity(before * button.heat() * share)
                painter.drawPixmap(corner, coals)
            painter.setOpacity(before)
        self.drawSource(painter)

    def _pixmaps(self, button):
        ratio = button.devicePixelRatioF()
        key = button.size().toTuple(), ratio
        if key != self._coals_key:
            self._coals = [self._paint(button.width(), button.height(), ratio, phase) for phase in COALS]
            self._coals_key = key
        return self._coals

    @staticmethod
    def _paint(width, height, ratio, phase):
        full = QRectF(0, 0, width + 2 * LIGHT_MARGIN, height + 2 * LIGHT_MARGIN)
        pixmap = QPixmap(math.ceil(full.width() * ratio), math.ceil(full.height() * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        stops = max(2, round(full.width() / 8))
        # De fora para dentro, para o laranja ficar por cima, junto à borda.
        for spread in range(len(LIGHT_FALLOFF), 0, -1):
            near = 1 - (spread - 1) / len(LIGHT_FALLOFF)
            bed = QLinearGradient(full.topLeft(), full.topRight())
            for stop in range(stops + 1):
                heat = _coal(full.width() * stop / stops, phase)
                color = _mix(LIGHT_COLD, LIGHT_HOT, near * heat)
                color.setAlphaF(LIGHT_FALLOFF[spread - 1] * (0.35 + 0.65 * heat) * LIGHT_GAIN)
                bed.setColorAt(stop / stops, color)
            painter.setBrush(bed)
            inset = LIGHT_MARGIN - spread
            painter.drawRoundedRect(full.adjusted(inset, inset, -inset, -inset),
                                    RADIUS + spread, RADIUS + spread)
        fade = QLinearGradient(full.topLeft(), full.bottomLeft())
        fade.setColorAt(0, QColor(0, 0, 0, round(255 * LIGHT_TOP)))
        fade.setColorAt(1, QColor(0, 0, 0, 255))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        painter.fillRect(full, fade)
        painter.end()
        return pixmap


class NeonButton(QPushButton):
    # O mesmo cuidado de ``Backlight``: o coletor de lixo limpa os atributos
    # antes de o Qt destruir o botão, que ainda recebe eventos e pinturas.
    _ready = False

    def __init__(self, text='', parent=None):
        super().__init__(text, parent)
        self._level = 0.0  # 0 apagado, 1 aceso
        self._goal = 0.0
        self._beat = 1.0   # força do brilho dentro do pulso
        self._turn = 0.0   # revezamento das brasas da luz, de 0 a 1
        self._beating = False
        self._keyboard_focus = False
        self._still = None  # a pessoa pediu menos animação?
        self._glow = self._glow_key = None
        self._ember = self._ember_key = None
        self._fade = QVariantAnimation(self)
        self._fade.valueChanged.connect(self._step)
        self._clock = QElapsedTimer()
        self._pulse = QTimer(self)
        self._pulse.setInterval(PULSE_STEP_MS)
        self._pulse.timeout.connect(self._tick)
        self._ready = True
        self._light = EmberLight(self)

    def heat(self):
        """Quanto a brasa está acesa agora, na letra e na luz."""
        return self._level * self._beat

    def drift(self):
        return 0.5 + 0.5 * math.sin(2 * math.pi * self._turn)

    def _refresh(self):
        self._light.update()  # a luz sai do botão: ``update`` sozinho não a alcança
        self.update()

    # Quando acende ---------------------------------------------------------

    def generating(self):
        return self.property('generating') is True

    def lit(self):
        if self.generating():
            return True
        return self.isEnabled() and (self.underMouse() or (self._keyboard_focus and self.hasFocus()))

    def event(self, event):
        done = super().event(event)
        kind = event.type()
        if self._ready and kind in _EVENTS:
            if kind in (QEvent.Type.FocusIn, QEvent.Type.FocusOut) and event.reason() not in KEEP_REASONS:
                self._keyboard_focus = (kind == QEvent.Type.FocusIn
                                        and event.reason() in KEYBOARD_REASONS)
            self._follow()
        return done

    def _follow(self):
        starting = self.generating() and not self._beating
        if not self.isVisible():
            self._pulse.stop()
            self._beating, self._beat = False, 1.0
        elif self.lit():
            if starting or self._still is None:
                self._still = reduced_motion()  # relida a cada geração
            if not self._still:
                if starting:
                    self._beating = True
                    self._clock.start()
                if not self._pulse.isActive():
                    self._pulse.start()
        goal = 1.0 if self.lit() else 0.0
        if goal == self._goal:
            return
        self._goal = goal
        self._fade.stop()
        self._fade.setStartValue(self._level)
        self._fade.setEndValue(goal)
        self._fade.setDuration(FADE_IN_MS if goal else FADE_OUT_MS)
        self._fade.start()

    def _step(self, value):
        if self._ready:
            self._level = value
            self._refresh()

    def _tick(self):
        if not self._ready:
            return
        self._turn = (self._turn + PULSE_STEP_MS / DRIFT_MS) % 1
        if self._beating:
            turn = self._clock.elapsed() / PULSE_MS
            middle = (1 + PULSE_LOW) / 2
            self._beat = middle + (1 - middle) * math.cos(2 * math.pi * turn)
            if not self.generating() and self._beat > 0.98:
                self._beating, self._beat = False, 1.0  # termina o ciclo, sem salto
        if not self._beating and self._level <= 0 and not self._goal:
            self._pulse.stop()
        self._refresh()

    # Pintura ---------------------------------------------------------------

    def paintEvent(self, event):
        option = QStyleOptionButton()
        self.initStyleOption(option)
        # Com o mouse em cima, só a letra responde; o fundo continua igual.
        option.state &= ~QStyle.StateFlag.State_MouseOver
        lit = self._ready and self._level > 0
        if lit:
            option.text = ''
        painter = QPainter(self)
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, option, painter, self)
        if lit:
            contents = self.style().subElementRect(
                QStyle.SubElement.SE_PushButtonContents, option, self)
            heat = self.heat()
            painter.setOpacity(heat)
            painter.drawPixmap(0, 0, self._glow_pixmap(contents))
            painter.setOpacity(1.0)
            resting = self.palette().color(self.foregroundRole())
            painter.setPen(_mix(resting, self._ember_color(option), heat))
            # Sem corte: um texto mais longo (em inglês, o de "Gerando") pode usar
            # a folga lateral, que a folha de estilo deixaria vazia.
            painter.drawText(contents, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextShowMnemonic
                             | Qt.TextFlag.TextDontClip, self.text())
        painter.end()

    def _ember_color(self, option):
        """Escolhe a brasa pelo fundo que a folha de estilo pinta neste estado."""
        key = (self.isEnabled(), theme_manager().theme_id,
               theme_manager().color('accent'), theme_manager().color('surface'))
        if key != self._ember_key:
            sample = self._pixmap()
            painter = QPainter(sample)
            self.style().drawControl(QStyle.ControlElement.CE_PushButton, option, painter, self)
            painter.end()
            image = sample.toImage()
            self._ember = ember_on(image.pixelColor(image.width() // 2, image.height() // 2))
            self._ember_key = key
        return self._ember

    def _pixmap(self):
        ratio = self.devicePixelRatioF()
        pixmap = QPixmap(math.ceil(self.width() * ratio), math.ceil(self.height() * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        return pixmap

    def _glow_pixmap(self, contents):
        font = self.font()
        key = (self.text(), font.key(), self.size().toTuple(), contents.getRect(),
               self.devicePixelRatioF())
        if key == self._glow_key:
            return self._glow
        text = self.text().replace('&', '')
        metrics = QFontMetricsF(font)
        baseline = QPointF(contents.x() + (contents.width() - metrics.horizontalAdvance(text)) / 2,
                           contents.y() + (contents.height() - metrics.height()) / 2 + metrics.ascent())
        letters = QPainterPath()
        letters.addText(baseline, font, text)
        size = QFontInfo(font).pixelSize()
        glow = self._pixmap()
        painter = QPainter(glow)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for width, opacity in STROKES:
            shade = QColor(GLOW)
            shade.setAlphaF(opacity)
            painter.setPen(QPen(shade, width * size, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(letters)
        painter.end()
        self._glow, self._glow_key = glow, key
        return glow
