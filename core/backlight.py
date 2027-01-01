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
Os botões de ligar e desligar têm a luz a 60% (``TOGGLE_STRENGTH``), sem
precisar pedir. As listas (``QComboBox``) só acendem com o mouse em cima: nem o foco nem a
lista aberta contam (pedido do usuário, 2026-12-30). Para quem usa o Tab, a
propriedade ``keyboardFocus`` deixa o QSS mostrar só a linha da borda.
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
  cortada. Nesse caso, ``host`` indica quem a desenha. Nos botões das janelas
  (``QDialogButtonBox``: OK, Cancelar, Salvar...) isso é automático.
- Custo: ~0,1 ms por repintura com a luz acesa; parado, nada.
"""
from PySide6.QtCore import (
    QEasingCurve, QElapsedTimer, QEvent, QObject, QPersistentModelIndex, QPoint, QRect, QRectF,
    QSize, Qt,
    QTimer, QVariantAnimation,
)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QAbstractButton, QComboBox, QDialogButtonBox, QGraphicsEffect, QMenu, QStyle,
    QStyledItemDelegate, QStyleOptionViewItem,
)

from shiboken6 import isValid

from core.themes import is_light_theme, sheet_color, theme_manager

# Temas em que a luz aparece; nos demais, o efeito fica desligado e não custa
# nada. None liga em todos.
BACKLIGHT_THEMES = None

# Opacidade de cada camada, da borda para fora (1 px cada). Somadas, formam a
# queda da luz.
FALLOFF = (0.15, 0.10, 0.065, 0.045, 0.03, 0.018, 0.012)
MARGIN = len(FALLOFF) + 1
FADE_IN_MS = 400
FADE_OUT_MS = 240

# Intensidade por estado (1,0 = marcado em repouso).
ACTIVE, ACTIVE_HOVER, FOCUS, HOVER = 1.0, 1.2, 0.7, 0.8
# Força da luz nos botões que ligam e desligam, os de ``TOGGLE_STYLE``, no
# programa todo e em todos os estados. A borda e o botão não mudam (decisão do
# usuário, 2026-12-30).
TOGGLE_STRENGTH = 0.6
# Com o mouse em cima, uma cor mais clara que a borda (no Grafite, um azul
# suave): a cor dela (@border_strong@) é escura demais para a luz aparecer.
HOVER_LIGHT = 'glow_hover'

# Nos temas claros, o halo precisa de mais força para aparecer sobre o fundo.
LIGHT_THEME_GAIN = 1.6

# Papéis só da luz, sem entrada no JSON dos temas: no Grafite, as cores
# aprovadas; nos outros, um papel do próprio tema.
_GLOWS = {
    'glow_primary_focus': ('glow_hover', 'accent_hover'),
    'glow_focus': ('#78B8FA', 'accent'),
    'glow_cancel': ('glow_hover', 'danger'),
}

KEYBOARD_REASONS = (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
                    Qt.FocusReason.ShortcutFocusReason)
# Trocar de janela ou abrir a lista do combo não muda quem trouxe o foco.
KEEP_REASONS = (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason)
_REPAINT = (QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.FocusIn,
            QEvent.Type.FocusOut, QEvent.Type.EnabledChange)


def _color(value):
    if value.startswith('#'):
        return QColor(value)
    graphite = theme_manager().theme_id == 'graphite'
    if value in _GLOWS:
        return _color(_GLOWS[value][0 if graphite else 1])
    if value == 'glow_hover':
        if graphite:
            return QColor('#96ACCC')
        first = QColor(sheet_color('border_strong'))
        if _light_theme():
            return first
        second = QColor(sheet_color('text'))
        return QColor(*((a + b) // 2 for a, b in zip(first.getRgb()[:3], second.getRgb()[:3])))
    return QColor(sheet_color(value))


def _light_theme():
    return is_light_theme(theme_manager().current['colors'])


def _gain():
    return LIGHT_THEME_GAIN if _light_theme() else 1.0


class Backlight(QGraphicsEffect):
    """Use ``install_backlight``; a classe fica exposta para testes."""

    # Falso até o efeito estar montado e de novo quando o coletor de lixo do
    # Python desfaz o objeto: ele limpa os atributos antes de o Qt destruir o
    # controle, e o Qt ainda manda eventos e pinturas a este efeito. Sem esta
    # guarda, cada chamada dava AttributeError, cada erro abria "Erro fatal"
    # num laço aninhado com mais eventos, e o programa caía sem aviso.
    _ready = False

    def __init__(self, control, host=None):
        super().__init__(control)
        self.control = control
        # Com ``host``, a luz é desenhada pelo efeito do contêiner (ver
        # ``_HostedLights``) e o controle fica sem efeito próprio.
        self.host = _HostedLights.of(host) if host is not None else None
        self.active, self.hover, self.focus = 'accent', HOVER_LIGHT, None
        self.radius, self.themes = 5, BACKLIGHT_THEMES
        self._keyboard_focus = False
        self._opacity = 1.0  # esmaecimento do próprio controle, não da luz
        # Luz na tela agora, ponto de partida e destino da transição atual.
        self._shown = self._start = self._goal = (None, 0.0)
        self._fade = QVariantAnimation(self)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.valueChanged.connect(self._step)
        self._ready = True
        control.installEventFilter(self)
        if self.host is None:
            control.setGraphicsEffect(self)
        else:
            self.host.lights.append(self)
            control._fornax_hosted_light = self
        theme_manager().changed.connect(self.sync_theme)

    def refresh(self):
        if self._ready:
            (self.host or self).update()

    def lit_theme(self):
        return self.themes is None or theme_manager().theme_id in self.themes

    def sync_theme(self):
        if not self._ready:
            return
        # Fora dos temas com luz, só continua ligado para esmaecer o controle.
        self.setEnabled(self.lit_theme() or self._opacity < 1)

    def opacity(self):
        return self._opacity

    def setOpacity(self, value):
        """Esmaece o controle, como ``QGraphicsOpacityEffect.setOpacity``."""
        self._opacity = float(value)
        self.sync_theme()
        self.refresh()

    def eventFilter(self, watched, event):
        if not self._ready:
            return False
        kind = event.type()
        if kind == QEvent.Type.FocusIn and event.reason() not in KEEP_REASONS:
            self._keyboard_focus = event.reason() in KEYBOARD_REASONS
        elif kind == QEvent.Type.FocusOut and event.reason() not in KEEP_REASONS:
            self._keyboard_focus = False
        if isinstance(watched, QComboBox):
            if kind == QEvent.Type.MouseButtonPress:
                self._keyboard_focus = False
            if bool(watched.property('keyboardFocus')) != self._keyboard_focus:
                watched.setProperty('keyboardFocus', self._keyboard_focus)
                watched.style().unpolish(watched)
                watched.style().polish(watched)
        if kind in _REPAINT:
            # Sem regra de :hover no QSS, o Qt nem repinta ao passar o mouse.
            self.refresh()
        return False

    def boundingRectFor(self, rect):
        return rect.adjusted(-MARGIN, -MARGIN, MARGIN, MARGIN)

    def state(self):
        """'active', 'focus', 'hover' ou None, além do mouse em cima."""
        control = self.control
        # O Qt ainda pode pintar o efeito enquanto o botão está sendo apagado.
        if not isValid(control):
            return None, False
        hover = control.underMouse()
        if not control.isEnabled() or (self.host is not None and not control.isVisible()):
            return None, False
        if isinstance(control, QComboBox):
            return ('hover' if hover else None), hover
        if control.property('active') is True:  # grupo marcado, como o ímã
            active = True
        elif isinstance(control, QAbstractButton):
            active = control.isDown() or (control.isCheckable() and control.isChecked())
        else:
            active = control.hasFocus()
        if active:
            return 'active', hover
        if self._keyboard_focus and control.hasFocus():
            return 'focus', hover
        return ('hover' if hover else None), hover

    def strength(self):
        control = self.control
        if not isValid(control):
            return 1.0
        toggle = (control.property('active') is not None  # grupo, como o ímã
                  or isinstance(control, QAbstractButton) and control.isCheckable())
        return TOGGLE_STRENGTH if toggle else 1.0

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
        if not self._ready:
            return
        (color0, strength0), (color1, strength1) = self._start, self._goal
        if color0 is None or color0 == color1:
            color = color1
        else:
            first, last = QColor(color0), QColor(color1)
            color = QColor(*(round(a + (b - a) * progress) for a, b in
                             zip(first.getRgb()[:3], last.getRgb()[:3]))).name()
        self._shown = color, strength0 + (strength1 - strength0) * progress
        self.refresh()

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
        if not self._ready:
            self.drawSource(painter)
            return
        self.paint_light(painter, self.sourceBoundingRect())
        painter.save()
        painter.setOpacity(painter.opacity() * self._opacity)
        self.drawSource(painter)
        painter.restore()

    def paint_light(self, painter, rect):
        """Desenha só a luz em volta de ``rect`` (coordenadas de quem pinta)."""
        if not self._ready:
            return
        lit = self.lit_theme()
        if lit:
            self._follow(self.target())
        color, strength = self._shown
        if lit and color and strength > 0:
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
            opacity = painter.opacity() * strength * self.strength() * _gain()
            for spread, alpha in enumerate(FALLOFF, start=1):
                painter.setOpacity(alpha * opacity)
                radius = self.radius + spread
                painter.drawRoundedRect(rect.adjusted(-spread, -spread, spread, spread), radius, radius)
            painter.restore()


class _HostedLights(QGraphicsEffect):
    """Desenha, no contêiner, a luz dos controles que ele hospeda.

    O Qt corta o desenho de um widget nas bordas do pai. Um botão numa faixa
    da altura dele perde a luz em cima e embaixo, mesmo com espaço livre em
    volta. Com o efeito no contêiner, quem corta é o pai do contêiner, que
    tem folga, e o layout não muda.
    """

    lights = ()  # o mesmo cuidado da Backlight com o coletor de lixo

    @classmethod
    def of(cls, host):
        effect = host.graphicsEffect()
        if isinstance(effect, cls):
            return effect
        if effect is not None:
            raise ValueError(
                f'{type(host).__name__} {host.objectName()!r} já tem '
                f'{type(effect).__name__}; o Qt aceita um efeito por widget.')
        return cls(host)

    def __init__(self, host):
        super().__init__(host)
        self.lights = []
        host.setGraphicsEffect(self)

    def boundingRectFor(self, rect):
        return rect.adjusted(-MARGIN, -MARGIN, MARGIN, MARGIN)

    def draw(self, painter):
        host = self.parent()
        # Botões apagados (barras refeitas, por exemplo) saem da lista.
        self.lights = [light for light in self.lights
                       if isValid(light) and light._ready and isValid(light.control)]
        if isinstance(host, QDialogButtonBox):
            # A faixa dos botões das janelas é transparente: a luz vai por
            # baixo, como nos botões soltos, e o texto não passa por uma
            # imagem, que mudaria o contorno das letras.
            for light, rect in self.visible_lights(host):
                light.paint_light(painter, rect)
            self.drawSource(painter)
            return
        # Primeiro o conteúdo, depois a luz com um recorte no formato do
        # controle: um widget entre o contêiner e o botão (a faixa em volta
        # dele) pode ter fundo próprio, que cobriria a luz nas laterais.
        # O conteúdo vem como imagem: desenhado direto, o Qt deixa um recorte
        # interno nas bordas do contêiner e a luz por cima sumiria.
        offset = QPoint()
        pixmap = self.sourcePixmap(Qt.CoordinateSystem.LogicalCoordinates, offset)
        painter.drawPixmap(offset, pixmap)
        for light, rect in self.visible_lights(host):
            outside = QPainterPath()
            outside.addRect(rect.adjusted(-MARGIN, -MARGIN, MARGIN, MARGIN))
            inside = QPainterPath()
            inside.addRoundedRect(rect, light.radius, light.radius)
            painter.save()
            painter.setClipPath(outside.subtracted(inside), Qt.ClipOperation.IntersectClip)
            light.paint_light(painter, rect)
            painter.restore()

    def visible_lights(self, host):
        """Cada luz com o lugar do controle dela dentro do contêiner."""
        return [(light, QRectF(QRect(light.control.mapTo(host, QPoint(0, 0)), light.control.size())))
                for light in self.lights if light.control.isVisible()]


# Faixas de botões das janelas com luz. Várias são criadas pelo próprio Qt (as
# perguntas prontas, por exemplo): sem uma referência aqui, o Python solta os
# objetos delas com a janela ainda aberta, e a luz some.
_button_boxes = []


def _keep_button_box(box):
    """Guarda a faixa até o Qt a destruir; as já destruídas saem da lista."""
    _button_boxes[:] = [kept for kept in _button_boxes if isValid(kept) and kept is not box]
    _button_boxes.append(box)


def install_backlight(control, *, active='accent', hover=HOVER_LIGHT, focus=None,
                      radius=5, themes=BACKLIGHT_THEMES, host=None):
    """Liga a contraluz em ``control`` e devolve o efeito.

    ``active``, ``hover`` e ``focus``: papel do tema ou cor ``#RRGGBB``. Sem
    ``focus``, o foco pelo teclado usa a cor de ``active``; ``hover=None``
    não acende com o mouse (para botões cujo hover só muda o fundo). ``radius``: o
    ``border-radius`` do controle no QSS. Chamar de novo no mesmo controle só
    troca a configuração. Um controle com outro efeito é recusado.

    ``host``: contêiner (ancestral do controle) que desenha a luz, para quando
    o pai imediato é justo demais e a cortaria. O controle fica sem efeito
    próprio, então pode ter outro (por exemplo, de opacidade); ``setOpacity``
    não o esmaece. Depois de hospedada, a luz continua no mesmo contêiner.
    Os botões de um ``QDialogButtonBox`` usam a própria faixa, que tem a altura
    deles, sem precisar pedir.
    """
    box = control.parentWidget()
    if host is None and isinstance(box, QDialogButtonBox):
        host = box
        _keep_button_box(box)
    effect = getattr(control, '_fornax_hosted_light', None)
    if effect is None and host is not None:
        if isinstance(control.graphicsEffect(), Backlight):
            control.setGraphicsEffect(None)  # a luz passa para o contêiner
        effect = Backlight(control, host)
    if effect is None:
        effect = control.graphicsEffect()
        if effect is not None and not isinstance(effect, Backlight):
            raise ValueError(
                f'{type(control).__name__} {control.objectName()!r} já tem '
                f'{type(effect).__name__}; o Qt aceita um efeito por widget.')
    if effect is None:
        effect = Backlight(control)
    effect.active, effect.hover, effect.focus = active, hover, focus
    effect.radius, effect.themes = radius, themes
    effect.sync_theme()
    effect.refresh()
    return effect


def install_primary_light(control, **options):
    """A luz dos botões principais, os amarelos do Grafite: a mesma em todos.

    Branca, com o mouse ou com o Tab. O fundo não muda; o QSS de cada tela mostra a
    linha fina (decisão do usuário, 2027-01-01).
    """
    return install_backlight(control, active=HOVER_LIGHT, focus='glow_primary_focus', **options)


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
        painter.setOpacity(min(1.0, alpha * strength * _gain()))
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
    _view = _fades = None  # o mesmo cuidado da Backlight com o coletor de lixo

    def __init__(self, color, parent=None, line=None):
        super().__init__(parent)
        self.color, self.line = color, line or color
        self._view = None
        self._fades = _Fades(self, self._repaint)

    def _repaint(self):
        if self._view is not None:
            self._view.viewport().update()

    def eventFilter(self, watched, event):
        if watched is self._view and event.type() == QEvent.Type.Hide and self._fades is not None:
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

    _fades = None  # o mesmo cuidado da Backlight com o coletor de lixo

    def __init__(self, parent=None, color=HOVER_LIGHT, line='border_strong'):
        super().__init__(parent)
        self.color, self.line = color, line
        self._fades = _Fades(self, self.update)

    def hideEvent(self, event):
        if self._fades is not None:
            self._fades.clear()
        super().hideEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not lit_lists() or self._fades is None:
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
