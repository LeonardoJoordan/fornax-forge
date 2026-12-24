"""Balão e destaque dos tutoriais interativos.

O balão mostra uma instrução curta ao lado do controle que a pessoa deve usar,
com a janela em volta escurecida. Nada fica bloqueado: o destaque não recebe
cliques, e o controle real continua por baixo dele.

Nada aqui guarda a janela em um atributo: o caminho até ela é sempre o pai do
Qt. Uma caixa de mensagem ou um editor pertence ao Python; com a referência no
filho, soltar a janela a destruía no meio da destruição do próprio filho, e o
programa caía sem aviso.
"""

from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve, QEvent, QObject, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer, Signal,
)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget
from shiboken6 import isValid

from core.backlight import install_backlight
from core.dialog_buttons import ACCEPT_STYLE
from core.i18n import tr
from core.resources import action_icon_path
from core.theme_icons import themed_svg_icon
from core.themes import graphite_sheet, keep_fixed_size, sheet_color, theme_color, themed_style


def visible_rect(widget, host, margin=5):
    """Onde o controle aparece na janela; vazio enquanto ele não estiver à vista."""
    if widget is None or not isValid(widget) or not widget.isVisible():
        return QRect()
    rect = QRect(widget.mapTo(host, QPoint(0, 0)), widget.size())
    # Um controle dentro de um painel com rolagem pode estar cortado ou fora dele.
    parent = widget.parentWidget()
    while parent is not None and parent is not host:
        rect = rect.intersected(QRect(parent.mapTo(host, QPoint(0, 0)), parent.size()))
        parent = parent.parentWidget()
    return rect.adjusted(-margin, -margin, margin, margin) if rect.isValid() else QRect()


class Spotlight(QWidget):
    """Escurece a janela em volta dos alvos e pulsa um contorno neles."""

    RING = 6  # espaço que o contorno ocupa para fora do alvo

    def __init__(self, host: QWidget, *, dim=True):
        super().__init__(host)
        self._dim = dim
        self._targets: list[QRect] = []
        self._lit: list[QRect] = []
        self._phase = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.hide()
        self._pulse = QTimer(self)
        self._pulse.setInterval(50)
        self._pulse.timeout.connect(self._advance_pulse)

    def set_targets(self, targets, lit=()):
        """``lit`` fica claro como os alvos, mas sem o contorno."""
        targets = [QRect(rect) for rect in targets if rect.isValid()]
        lit = [QRect(rect) for rect in lit if rect.isValid()]
        if (targets, lit) != (self._targets, self._lit):
            self._targets, self._lit = targets, lit
            self.update()

    def start(self):
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self._pulse.start()

    def stop(self):
        self._pulse.stop()
        self.hide()

    def _advance_pulse(self):
        self._phase = (self._phase + 0.18) % (math.pi * 2)
        # Só o contorno muda: repintar a janela inteira a cada pulso pesaria
        # nos computadores antigos.
        ring = QRegion()
        for rect in self._targets:
            edge = self.RING
            ring += QRegion(rect.adjusted(-edge, -edge, edge, edge)) - QRegion(rect.adjusted(edge, edge, -edge, -edge))
        if not ring.isEmpty():
            self.update(ring)

    def paintEvent(self, event):
        painter = QPainter(self)
        if self._dim:
            shade = QRegion(event.rect())
            for rect in (*self._targets, *self._lit):
                shade -= QRegion(rect)
            painter.save()
            painter.setClipRegion(shade)
            painter.fillRect(event.rect(), QColor(8, 11, 18, 105))
            painter.restore()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        pulse = (math.sin(self._phase) + 1.0) / 2.0
        color = QColor(theme_color("accent"))
        for rect in self._targets:
            halo = QColor(color)
            halo.setAlpha(int(30 + 70 * pulse))
            painter.setPen(QPen(halo, 6.0 + 3.0 * pulse))
            painter.drawRoundedRect(rect, 8, 8)
            painter.setPen(QPen(color, 2.4))
            painter.drawRoundedRect(rect, 8, 8)


class StepDots(QWidget):
    """Mostra quanto falta: um ponto por passo, com o atual alongado."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current = 0
        self._total = 0
        self.setFixedHeight(8)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_progress(self, current, total):
        self._current, self._total = current, total
        self.setVisible(total > 0)
        self.setFixedWidth(max(0, total * 10 + 10))
        self.setAccessibleName(tr("Passo {atual} de {total}").format(atual=current + 1, total=total))
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        x = 0.0
        for index in range(self._total):
            width = 16 if index == self._current else 6
            painter.setBrush(QColor(theme_color("accent") if index <= self._current else sheet_color("border_strong")))
            painter.drawRoundedRect(QRectF(x, 1, width, 6), 3, 3)
            x += width + 4


class Bubble(QWidget):
    """O balão: uma instrução, um porquê de uma linha e no máximo dois botões."""

    MARGIN = 14   # folga em volta do balão, onde ficam a ponta e a sombra
    RADIUS = 11
    WIDTH = 340

    closeRequested = Signal()
    helpRequested = Signal()
    nextRequested = Signal()

    def __init__(self, host: QWidget):
        super().__init__(host)
        self._tail = None
        self._extra = None
        self._drag_offset = None
        self.moved_by_hand = False
        self.setObjectName("tutorialBubble")
        self.setCursor(Qt.CursorShape.ArrowCursor)

        edge = self.MARGIN
        layout = QVBoxLayout(self)
        layout.setContentsMargins(edge + 18, edge + 12, edge + 18, edge + 16)
        layout.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.dots = StepDots(self)
        self.close_button = QToolButton(self)
        self.close_button.setObjectName("tutorialClose")
        self.close_button.setIcon(themed_svg_icon(action_icon_path("cancel"), "muted"))
        self.close_button.setIconSize(QSize(14, 14))
        self.close_button.setFixedSize(24, 24)
        self.close_button.setToolTip(tr("Sair do tutorial"))
        self.close_button.setAccessibleName(tr("Sair do tutorial"))
        self.close_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.close_button.clicked.connect(self.closeRequested)
        top.addWidget(self.dots, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addStretch(1)
        top.addWidget(self.close_button)
        layout.addLayout(top)
        layout.addSpacing(6)

        self.title = self._label("tutorialTitle")
        self.body = self._label("tutorialBody")
        self.tip = self._label("tutorialTip")
        self._extra_slot = QVBoxLayout()
        self._extra_slot.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.title)
        layout.addSpacing(5)
        layout.addWidget(self.body)
        layout.addLayout(self._extra_slot)
        layout.addWidget(self.tip)

        self._buttons = QWidget(self)
        self._buttons.setObjectName("tutorialButtons")
        buttons = QHBoxLayout(self._buttons)
        buttons.setContentsMargins(0, 14, 0, 0)
        buttons.setSpacing(10)
        self.help_button = QPushButton(self._buttons)
        self.help_button.setObjectName("tutorialHelp")
        self.next_button = QPushButton(self._buttons)
        self.next_button.setObjectName("tutorialNext")
        for button in (self.help_button, self.next_button):
            # O balão não toma o teclado de quem está escrevendo no cartão.
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.help_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.help_button.clicked.connect(self.helpRequested)
        self.next_button.clicked.connect(self.nextRequested)
        buttons.addWidget(self.help_button)
        buttons.addStretch(1)
        buttons.addWidget(self.next_button)
        layout.addWidget(self._buttons)

        themed_style(self, graphite_sheet("""
            QWidget#tutorialButtons { background: transparent; }
            QLabel { background: transparent; border: none; }
            QLabel#tutorialTitle { color: @text@; font-size: 16px; font-weight: 700; }
            QLabel#tutorialTitle[done="true"] { color: @success@; }
            QLabel#tutorialBody { color: @text@; font-size: 13px; }
            QLabel#tutorialTip { color: @muted@; font-size: 12px; margin-top: 8px; }
            QToolButton#tutorialClose { background: transparent; border: none; border-radius: 5px; }
            QToolButton#tutorialClose:hover { background: @hover@; }
            QPushButton#tutorialHelp {
                background: transparent; border: none; color: @muted@; min-height: 0;
                padding: 0; font-size: 12px; font-weight: 600; text-align: left;
            }
            QPushButton#tutorialHelp:hover { color: @accent@; text-decoration: underline; }
            QPushButton#tutorialHelp:focus { color: @accent@; text-decoration: underline; }
        """))
        themed_style(self.next_button, graphite_sheet(ACCEPT_STYLE))
        install_backlight(self.next_button, active="glow_confirm", hover="glow_primary_hover",
                          focus="glow_primary_focus")
        for button in (self.help_button, self.next_button):
            keep_fixed_size(button, height=30)
        self._slide = QPropertyAnimation(self, b"pos", self)
        self._slide.setDuration(200)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _label(self, name):
        label = QLabel(self)
        label.setObjectName(name)
        label.setWordWrap(True)
        label.setIndent(0)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        # Sem isto, o rótulo ficaria com os cliques e o balão não seria arrastado.
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        return label

    def set_content(self, *, title, body="", tip="", next_text="", help_text="", extra=None,
                    progress=None, width=None):
        self.dots.set_progress(*(progress or (0, 0)))
        if extra is not self._extra:
            if self._extra is not None and isValid(self._extra):
                self._extra_slot.removeWidget(self._extra)
                self._extra.hide()
                self._extra.deleteLater()
            self._extra = extra
            if extra is not None:
                self._extra_slot.addWidget(extra)
                extra.show()  # escondida, não entraria na conta da altura
        self._extra_slot.setContentsMargins(0, 12 if extra is not None else 0, 0, 0)
        self.setFixedWidth((width or self.WIDTH) + 2 * self.MARGIN)
        self.set_texts(title=title, body=body, tip=tip, next_text=next_text, help_text=help_text)

    def set_texts(self, *, title, body="", tip="", next_text="", help_text="", done=False):
        self.title.setText("✓ " + title if done else title)
        self._set_done(done)
        for label, text in ((self.body, body), (self.tip, tip)):
            label.setText(text)
            label.setVisible(bool(text))
        for button, text in ((self.next_button, next_text), (self.help_button, help_text)):
            button.setText(text)
            button.setVisible(bool(text))
            button.setEnabled(True)
        self.next_button.setFixedWidth(max(104, self.next_button.sizeHint().width()))
        self._buttons.setVisible(bool(next_text or help_text))
        self.fit_height()

    def fit_height(self):
        layout = self.layout()
        layout.invalidate()
        layout.activate()
        self.setFixedHeight(layout.totalHeightForWidth(self.width()))

    def celebrate(self, text):
        """Avisa que a ação deu certo, sem mudar o tamanho do balão."""
        self.title.setText("✓ " + text)
        self._set_done(True)
        self.help_button.setEnabled(False)
        self.next_button.setEnabled(False)

    def _set_done(self, done):
        if self.title.property("done") != done:
            self.title.setProperty("done", done)
            self.title.style().unpolish(self.title)
            self.title.style().polish(self.title)

    def set_tail(self, side, offset):
        tail = (side, offset) if side else None
        if tail != self._tail:
            self._tail = tail
            self.update()

    def place(self, position, *, animated):
        moving = self._slide.state() == QPropertyAnimation.State.Running
        if moving and self._slide.endValue() == position:
            return
        self._slide.stop()
        if animated and self.isVisible():
            self._slide.setStartValue(self.pos())
            self._slide.setEndValue(position)
            self._slide.start()
        else:
            self.move(position)

    def outline(self):
        """O contorno do balão com a ponta voltada para o alvo."""
        edge = self.MARGIN
        panel = QRectF(self.rect()).adjusted(edge, edge, -edge, -edge)
        path = QPainterPath()
        path.addRoundedRect(panel, self.RADIUS, self.RADIUS)
        if self._tail is not None:
            side, offset = self._tail
            reach, half = 10.0, 9.0
            if side in ("left", "right"):
                base = panel.left() if side == "left" else panel.right()
                tip = base - reach if side == "left" else base + reach
                points = (QPointF(base, offset - half), QPointF(tip, offset), QPointF(base, offset + half))
            else:
                base = panel.top() if side == "top" else panel.bottom()
                tip = base - reach if side == "top" else base + reach
                points = (QPointF(offset - half, base), QPointF(offset, tip), QPointF(offset + half, base))
            tail = QPainterPath(points[0])
            tail.lineTo(points[1])
            tail.lineTo(points[2])
            tail.closeSubpath()
            path = path.united(tail)
        return path

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = self.outline()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for spread, alpha in ((12, 10), (8, 16), (4, 26)):
            painter.setPen(QPen(QColor(0, 0, 0, alpha), spread))
            painter.drawPath(path.translated(0, 2))
        painter.setBrush(QColor(sheet_color("panel")))
        painter.setPen(QPen(QColor(theme_color("accent")), 1.4))
        painter.drawPath(path)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._slide.stop()
            self._drag_offset = event.position().toPoint()
        event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.moved_by_hand = True
            self.set_tail(None, 0)
            self.move(self.kept_inside(self.mapToParent(event.position().toPoint() - self._drag_offset)))
        event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        event.accept()

    def kept_inside(self, position):
        host = self.parentWidget()
        return QPoint(max(0, min(position.x(), host.width() - self.width())),
                      max(0, min(position.y(), host.height() - self.height())))


class CoachMark(QObject):
    """Junta o balão e o destaque em uma janela e os mantém no lugar."""

    GAP = 2  # a folga do balão já o afasta do alvo
    EDGE_SHARE = 0.1  # quanto do que só está claro o balão pode cobrir

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.spotlight = Spotlight(host)
        self.bubble = Bubble(host)
        self.bubble.hide()
        self._targets = lambda: []
        self._lit = lambda: []
        self._placed = None
        self._suspended = False
        self._quiet = False
        host.installEventFilter(self)

    @property
    def host(self):
        return self.parent()

    def show_step(self, *, targets=None, lit=None, quiet=False, **content):
        """``targets`` e ``lit`` são funções que devolvem retângulos na janela.

        Os alvos ganham o contorno. O que está em ``lit``, como o cartão que
        muda com a ação, só fica claro. O balão evita cobrir os dois.

        ``quiet`` não escurece nem aponta nada: o balão fica em um canto, com
        o objetivo, e a pessoa acha o caminho.
        """
        self._targets = targets or (lambda: [])
        self._lit = lit or (lambda: [])
        self._quiet = quiet
        self.bubble.moved_by_hand = False
        self.bubble.set_content(**content)
        self._placed = None
        if not self._suspended:
            self._light()
            self.refresh(animated=True)
            self.bubble.show()
            self.bubble.raise_()

    def _light(self):
        self.spotlight.stop() if self._quiet else self.spotlight.start()

    def set_suspended(self, suspended):
        """Some enquanto outra janela espera uma resposta por cima desta."""
        if suspended == self._suspended:
            return
        self._suspended = suspended
        if suspended:
            self.spotlight.stop()
            self.bubble.hide()
        else:
            self._light()
            self._placed = None
            self.refresh()
            self.bubble.show()
            self.bubble.raise_()

    def refresh(self, *, animated=False):
        """Acompanha rolagem, zoom e mudanças de tamanho dos alvos."""
        if self._suspended:
            return
        if self._quiet and self._placed == (self.host.size(), self.bubble.size()):
            return  # parado no canto: não foge do que a pessoa está fazendo
        targets = [QRect(rect) for rect in self._targets() if rect.isValid()]
        lit = [QRect(rect) for rect in self._lit() if rect.isValid()]
        if self._quiet:
            self._placed = (self.host.size(), self.bubble.size())
            self.bubble.set_tail(None, 0)
            wanted = (self.bubble.pos() if self.bubble.moved_by_hand else self._quiet_place(targets, lit))
            self.bubble.place(self.bubble.kept_inside(wanted), animated=animated)
            return
        state = (targets, lit, self.host.size(), self.bubble.size())
        if state == self._placed:
            return
        self._placed = state
        self.spotlight.setGeometry(self.host.rect())
        self.spotlight.set_targets(targets, lit)
        if self.bubble.moved_by_hand:
            self.bubble.move(self.bubble.kept_inside(self.bubble.pos()))
            return
        position, side = self._best_place(targets, lit)
        self.bubble.place(position, animated=animated)
        if side is None or len(targets) != 1:
            self.bubble.set_tail(None, 0)
            return
        center = targets[0].center() - position
        size = self.bubble.size()
        limit = Bubble.MARGIN + Bubble.RADIUS + 11
        if side in ("left", "right"):
            offset = max(limit, min(center.y(), size.height() - limit))
        else:
            offset = max(limit, min(center.x(), size.width() - limit))
        self.bubble.set_tail(side, float(offset))

    def _quiet_place(self, targets, lit):
        """O canto da janela que menos atrapalha."""
        size, area = self.bubble.size(), self.host.rect()
        right, bottom = area.width() - size.width(), area.height() - size.height()
        edge = Bubble.MARGIN - 2

        def covered(position):
            panel = QRect(position, size).adjusted(edge, edge, -edge, -edge)
            total = 0
            for weight, rects in ((8, targets), (1, lit)):
                for rect in rects:
                    overlap = panel.intersected(rect)
                    total += weight * max(0, overlap.width()) * max(0, overlap.height())
            return total
        corners = [QPoint(x, y) for y in (bottom, 0, bottom // 2) for x in (0, right, right // 2)]
        return min(corners, key=covered)

    def _best_place(self, targets, lit):
        """Ao lado do alvo, onde cobrir menos do que a pessoa precisa ver."""
        size, area = self.bubble.size(), self.host.rect()
        middle = QPoint((area.width() - size.width()) // 2, (area.height() - size.height()) // 2)
        if not targets:
            return self.bubble.kept_inside(middle), None
        options = []
        # Um cartão que contém o alvo também serve de apoio: ao lado do papel,
        # e não por cima dele.
        holders = [rect for rect in lit if any(rect.intersects(target) for target in targets)]
        for rect in (*targets, *holders):
            x = rect.center().x() - size.width() // 2
            y = rect.center().y() - size.height() // 2
            # A ponta fica no lado do balão voltado para o alvo.
            options += [
                (QPoint(rect.right() + self.GAP, y), "left"),
                (QPoint(rect.left() - size.width() - self.GAP, y), "right"),
                (QPoint(x, rect.bottom() + self.GAP), "top"),
                (QPoint(x, rect.top() - size.height() - self.GAP), "bottom"),
            ]
        right, bottom = area.width() - size.width(), area.height() - size.height()
        options += [(QPoint(x, y), None) for x in (right, 0, middle.x()) for y in (bottom, 0, middle.y())]
        edge = Bubble.MARGIN - 2
        busy = [*targets, *holders]
        # O cartão que só mostra o resultado pode ficar com uma beirada coberta:
        # sem isso, com a folha grande, o balão iria para longe do que aponta.
        watched = [rect for rect in lit if rect not in holders]
        best = None
        for wanted, side in options:
            position = self.bubble.kept_inside(wanted)
            panel = QRect(position, size).adjusted(edge, edge, -edge, -edge)
            covered = 0
            for rect in busy:
                overlap = panel.intersected(rect)
                covered += max(0, overlap.width()) * max(0, overlap.height())
            for rect in watched:
                overlap = panel.intersected(rect)
                area_covered = max(0, overlap.width()) * max(0, overlap.height())
                if area_covered > rect.width() * rect.height() * self.EDGE_SHARE:
                    covered += area_covered
            # Deslizar ao longo do alvo é normal; afastar-se dele tira o sentido da ponta.
            away = abs(wanted.x() - position.x()) if side in ("left", "right") else abs(wanted.y() - position.y())
            if away and side is not None:
                covered += 1
                side = None
            if best is None or covered < best[0]:
                best = (covered, position, side)
            if covered == 0:
                break
        return best[1], best[2]

    def close(self):
        # Estas funções costumam guardar a janela (ver o início do arquivo).
        self._targets = self._lit = lambda: []
        self.host.removeEventFilter(self)
        if isValid(self.spotlight):
            self.spotlight.stop()
            self.spotlight.deleteLater()
        if isValid(self.bubble):
            self.bubble.hide()
            self.bubble.deleteLater()
        self.deleteLater()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize and not self._suspended:
            QTimer.singleShot(0, self, self.refresh)
        return False
