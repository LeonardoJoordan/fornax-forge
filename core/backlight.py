"""Contraluz nos controles: a luz nasce atrás do controle e contorna a borda.

O controle continua sólido e cobre o centro; aparece só a auréola em volta,
mais forte rente à borda e sumindo até uns 7 px para fora, como num eclipse.
A luz acende em 400 ms e apaga em 240 ms, partindo sempre do que está na
tela (uma mudança no meio da transição não dá salto).

Uso::

    install_backlight(botao)                      # cores padrão dos botões
    install_backlight(combo, radius=7)
    install_backlight(botao, active='#C49A45')    # cor fixa em vez de papel

As cores repetem as das bordas que o controle já mostra: ``active`` para
marcado ou pressionado (no QSS, ``border-color: @accent@``), ``hover`` para o
mouse em cima (``HOVER_LIGHT``) e ``focus`` para o foco vindo do teclado.
Aceitam papel do tema (``'accent'``) ou cor fixa (``'#78B8FA'``) e são lidas a
cada desenho, então acompanham a troca de tema.

Regras:

- Só em controles "folha" (botões, combos). Num painel, o efeito passaria a
  valer para todos os filhos.
- O Qt aceita um efeito por widget: ``install_backlight`` recusa um widget
  que já tem outro, em vez de apagá-lo em silêncio. Para um controle que
  também esmaece, use ``setOpacity`` do próprio efeito no lugar de
  ``QGraphicsOpacityEffect``.
- A luz sai uns 8 px do controle; se o pai não tiver essa folga, ela é
  cortada.
- Custo: ~0,1 ms por repintura com a luz acesa; parado, nada.
"""
from PySide6.QtCore import (
    QEasingCurve, QElapsedTimer, QEvent, QObject, QPersistentModelIndex, QRectF, QSize, Qt,
    QTimer, QVariantAnimation,
)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QAbstractButton, QComboBox, QGraphicsEffect, QMenu, QStyle, QStyledItemDelegate,
    QStyleOptionViewItem,
)

from core.themes import sheet_color, theme_manager

# Temas em que a luz aparece; nos demais, o efeito fica desligado e não custa
# nada. None liga em todos.
BACKLIGHT_THEMES = ('graphite',)

# Opacidade de cada camada, da borda para fora (1 px cada). Somadas, formam a
# queda da luz.
FALLOFF = (0.15, 0.10, 0.065, 0.045, 0.03, 0.018, 0.012)
MARGIN = len(FALLOFF) + 1
FADE_IN_MS = 400
FADE_OUT_MS = 240

# Intensidade por estado (1,0 = marcado em repouso).
ACTIVE, ACTIVE_HOVER, FOCUS, HOVER = 1.0, 1.2, 0.7, 0.8
# Com o mouse em cima, um azul mais claro que a borda: a cor dela
# (@border_strong@) é escura demais para a luz aparecer.
HOVER_LIGHT = '#96ACCC'

_KEYBOARD = (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
             Qt.FocusReason.ShortcutFocusReason)
# Trocar de janela ou abrir a lista do combo não muda quem trouxe o foco.
_KEEP = (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason)
_REPAINT = (QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.FocusIn,
            QEvent.Type.FocusOut, QEvent.Type.EnabledChange)


def _color(value):
    return QColor(value if value.startswith('#') else sheet_color(value))


class Backlight(QGraphicsEffect):
    """Use ``install_backlight``; a classe fica exposta para testes."""

    def __init__(self, control):
        super().__init__(control)
        self.active, self.hover, self.focus = 'accent', HOVER_LIGHT, None
        self.radius, self.active_on_focus, self.themes = 5, False, BACKLIGHT_THEMES
        self._keyboard_focus = False
        self._opacity = 1.0  # esmaecimento do próprio controle, não da luz
        # Luz na tela agora, ponto de partida e destino da transição atual.
        self._shown = self._start = self._goal = (None, 0.0)
        self._fade = QVariantAnimation(self)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.valueChanged.connect(self._step)
        control.installEventFilter(self)
        control.setGraphicsEffect(self)
        theme_manager().changed.connect(self.sync_theme)

    def lit_theme(self):
        return self.themes is None or theme_manager().theme_id in self.themes

    def sync_theme(self):
        # Fora dos temas com luz, só continua ligado para esmaecer o controle.
        self.setEnabled(self.lit_theme() or self._opacity < 1)

    def opacity(self):
        return self._opacity

    def setOpacity(self, value):
        """Esmaece o controle, como ``QGraphicsOpacityEffect.setOpacity``."""
        self._opacity = float(value)
        self.sync_theme()
        self.update()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Type.FocusIn and event.reason() not in _KEEP:
            self._keyboard_focus = event.reason() in _KEYBOARD
        elif kind == QEvent.Type.FocusOut and event.reason() not in _KEEP:
            self._keyboard_focus = False
        if kind in _REPAINT:
            # Sem regra de :hover no QSS, o Qt nem repinta ao passar o mouse.
            self.update()
        return False

    def boundingRectFor(self, rect):
        return rect.adjusted(-MARGIN, -MARGIN, MARGIN, MARGIN)

    def state(self):
        """'active', 'focus', 'hover' ou None, além do mouse em cima."""
        control = self.parent()
        hover = control.underMouse()
        if not control.isEnabled():
            return None, False
        if control.property('active') is True:  # grupo marcado, como o ímã
            active = True
        elif isinstance(control, QAbstractButton):
            active = control.isDown() or (control.isCheckable() and control.isChecked())
        elif isinstance(control, QComboBox):
            active = control.view().isVisible()
        else:
            active = control.hasFocus()
        if self.active_on_focus and control.hasFocus():
            active = True
        if active:
            return 'active', hover
        if self._keyboard_focus and control.hasFocus():
            return 'focus', hover
        return ('hover' if hover else None), hover

    def target(self):
        state, hover = self.state()
        if state is None or (state == 'hover' and self.hover is None):
            # Apagando, a cor continua a mesma até sumir.
            return self._goal[0], 0.0
        if state == 'active':
            return _color(self.active).name(), ACTIVE_HOVER if hover else ACTIVE
        if state == 'focus':
            return _color(self.focus or self.active).name(), FOCUS
        return _color(self.hover).name(), HOVER

    def _step(self, progress):
        (color0, strength0), (color1, strength1) = self._start, self._goal
        if color0 is None or color0 == color1:
            color = color1
        else:
            first, last = QColor(color0), QColor(color1)
            color = QColor(*(round(a + (b - a) * progress) for a, b in
                             zip(first.getRgb()[:3], last.getRgb()[:3]))).name()
        self._shown = color, strength0 + (strength1 - strength0) * progress
        self.update()

    def _follow(self, goal):
        """Parte da luz que está na tela, mesmo no meio de outra transição."""
        if goal == self._goal:
            return
        color, strength = self._shown
        if strength == 0:
            color = goal[0]  # acendendo do zero: já nasce na cor certa
        self._start, self._goal = (color, strength), goal
        rising = goal[1] > strength
        self._fade.stop()
        self._fade.setDuration(FADE_IN_MS if rising else FADE_OUT_MS)
        self._fade.setEasingCurve(QEasingCurve.Type.OutSine if rising else QEasingCurve.Type.InOutSine)
        self._fade.start()

    def draw(self, painter):
        lit = self.lit_theme()
        if lit:
            self._follow(self.target())
        color, strength = self._shown
        if lit and color and strength > 0:
            rect = self.sourceBoundingRect()
            base = QColor(color)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            # Um pouco mais de luz embaixo, como o sol atrás e abaixo do controle.
            gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            top = QColor(base)
            top.setAlpha(190)
            gradient.setColorAt(0, top)
            gradient.setColorAt(1, base)
            painter.setBrush(gradient)
            opacity = painter.opacity() * strength
            for spread, alpha in enumerate(FALLOFF, start=1):
                painter.setOpacity(alpha * opacity)
                radius = self.radius + spread
                painter.drawRoundedRect(rect.adjusted(-spread, -spread, spread, spread), radius, radius)
            painter.restore()
        painter.save()
        painter.setOpacity(painter.opacity() * self._opacity)
        self.drawSource(painter)
        painter.restore()


def install_backlight(control, *, active='accent', hover=HOVER_LIGHT, focus=None,
                      radius=5, active_on_focus=False, themes=BACKLIGHT_THEMES):
    """Liga a contraluz em ``control`` e devolve o efeito.

    ``active``, ``hover`` e ``focus``: papel do tema ou cor ``#RRGGBB``. Sem
    ``focus``, o foco pelo teclado usa a cor de ``active``; ``hover=None``
    não acende com o mouse (para botões cujo hover só muda o fundo). ``radius``: o
    ``border-radius`` do controle no QSS. ``active_on_focus``: qualquer foco,
    também o do clique, conta como ativo. Chamar de novo no mesmo controle só
    troca a configuração. Um controle com outro efeito é recusado.
    """
    effect = control.graphicsEffect()
    if effect is not None and not isinstance(effect, Backlight):
        raise ValueError(
            f'{type(control).__name__} {control.objectName()!r} já tem '
            f'{type(effect).__name__}; o Qt aceita um efeito por widget.')
    if effect is None:
        effect = Backlight(control)
    effect.active, effect.hover, effect.focus = active, hover, focus
    effect.radius, effect.active_on_focus, effect.themes = radius, active_on_focus, themes
    effect.sync_theme()
    effect.update()
    return effect


def lit_lists():
    """As listas e menus com contraluz só mudam nos temas de ``BACKLIGHT_THEMES``."""
    return BACKLIGHT_THEMES is None or theme_manager().theme_id in BACKLIGHT_THEMES


class _Fades(QObject):
    """Transição de cada item de uma lista ou menu, nos tempos dos botões.

    Cada item tem a própria luz: o anterior apaga enquanto o novo acende.
    ``repaint`` é chamado a cada quadro enquanto alguma luz se move.
    """

    def __init__(self, parent, repaint):
        super().__init__(parent)
        self._repaint = repaint
        self._items = {}  # chave -> [luz na tela, partida, destino, início em ms]
        self._clock = QElapsedTimer()
        self._clock.start()
        self._tick = QTimer(self)
        self._tick.setInterval(16)
        self._tick.timeout.connect(self._advance)

    def clear(self):
        self._tick.stop()
        self._items.clear()

    def follow(self, key, lit):
        """Atualiza o destino do item e devolve a luz que está na tela."""
        goal = 1.0 if lit else 0.0
        item = self._items.get(key)
        if item is None:
            if not lit:
                return 0.0
            item = self._items[key] = [0.0, 0.0, 0.0, 0]
        if item[2] != goal:
            item[1:] = item[0], goal, self._clock.elapsed()
            self._tick.start()
        return item[0]

    def _advance(self):
        now, moving = self._clock.elapsed(), False
        for item in self._items.values():
            shown, start, goal, since = item
            if shown == goal:
                continue
            rising = goal > start
            progress = min(1.0, (now - since) / (FADE_IN_MS if rising else FADE_OUT_MS))
            curve = QEasingCurve(QEasingCurve.Type.OutSine if rising else QEasingCurve.Type.InOutSine)
            item[0] = goal if progress >= 1 else start + (goal - start) * curve.valueForProgress(progress)
            moving = moving or progress < 1
        if not moving:
            self._tick.stop()
        self._repaint()


# Folga entre a faixa do item e a linha: é nela que a luz aparece. Fora da
# faixa a lista não repintaria e sobraria rastro.
ITEM_INSET = 4


def paint_item_light(painter, band, color, line, strength, radius=5):
    """Linha e luz de um item apontado, dentro da faixa ``band``; o miolo fica intacto."""
    inner = QRectF(band).adjusted(ITEM_INSET, ITEM_INSET, -ITEM_INSET, -ITEM_INSET)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    face = inner.adjusted(0.5, 0.5, -0.5, -0.5)
    outside, hole = QPainterPath(), QPainterPath()
    outside.addRect(QRectF(band))
    hole.addRoundedRect(face, radius, radius)
    painter.save()
    painter.setClipPath(outside.subtracted(hole))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(_color(color))
    for spread, alpha in zip(range(1, ITEM_INSET + 1), (0.22, 0.14, 0.08, 0.04)):
        painter.setOpacity(alpha * strength)
        painter.drawRoundedRect(inner.adjusted(-spread, -spread, spread, spread),
                                radius + spread, radius + spread)
    painter.restore()
    painter.setOpacity(strength)
    painter.setPen(_color(line))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(hole)
    painter.restore()


class BacklightDelegate(QStyledItemDelegate):
    """A contraluz no item apontado de uma lista (opções de um combo).

    Ao fechar a lista, tudo volta ao zero. O QSS da lista deve deixar o item
    apontado sem fundo e sem borda (``[backlit="true"]``): quem desenha é aqui.
    """
    INSET = ITEM_INSET

    def __init__(self, color, parent=None, line=None):
        super().__init__(parent)
        self.color, self.line = color, line or color
        self._view = None
        self._fades = _Fades(self, self._repaint)

    def _repaint(self):
        if self._view is not None:
            self._view.viewport().update()

    def eventFilter(self, watched, event):
        if watched is self._view and event.type() == QEvent.Type.Hide:
            self._fades.clear()
        return super().eventFilter(watched, event)

    def _follow(self, view, index, lit):
        if view is not None and view is not self._view:
            self._view = view
            view.installEventFilter(self)
        return self._fades.follow(QPersistentModelIndex(index), lit)

    @property
    def _items(self):
        return self._fades._items

    @staticmethod
    def _lit():
        return lit_lists()

    @staticmethod
    def _is_separator(index):
        return index.data(Qt.ItemDataRole.AccessibleDescriptionRole) == 'separator'

    def sizeHint(self, option, index):
        if self._is_separator(index):
            return QSize(0, 2 * self.INSET + 1)
        size = super().sizeHint(option, index)
        return size + QSize(0, 2 * self.INSET) if self._lit() else size

    def paint(self, painter, option, index):
        if self._is_separator(index):
            line = option.rect.adjusted(10, option.rect.height() // 2, -10, 0)
            line.setHeight(1)
            painter.fillRect(line, _color('border_strong'))
            return
        if not self._lit():
            super().paint(painter, option, index)
            return
        inner = QStyleOptionViewItem(option)
        inner.rect = option.rect.adjusted(self.INSET, self.INSET, -self.INSET, -self.INSET)
        pointed = bool(option.state & QStyle.StateFlag.State_Enabled) and bool(
            option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver))
        strength = self._follow(option.widget, index, pointed)
        super().paint(painter, inner, index)
        if strength > 0:
            paint_item_light(painter, option.rect, self.color, self.line, strength)


class BacklightMenu(QMenu):
    """Menu cujo item apontado acende como as listas dos combos.

    O QSS deve deixar ``::item:selected`` sem fundo neste menu nos temas com
    luz; a linha e a luz são desenhadas por cima, dentro da faixa do item.
    """

    def __init__(self, parent=None, color=HOVER_LIGHT, line='border_strong'):
        super().__init__(parent)
        self.color, self.line = color, line
        self._fades = _Fades(self, self.update)

    def hideEvent(self, event):
        self._fades.clear()
        super().hideEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not lit_lists():
            return
        painter = QPainter(self)
        active = self.activeAction()
        for action in self.actions():
            if action.isSeparator() or not action.isVisible():
                continue
            strength = self._fades.follow(action, action is active and action.isEnabled())
            if strength > 0:
                paint_item_light(painter, self.actionGeometry(action), self.color, self.line, strength)
        painter.end()
