"""A janela com as fases: nenhuma fica trancada, e a próxima fica em destaque."""

from __future__ import annotations

from PySide6.QtCore import QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton, QDialog, QDialogButtonBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from core.backlight import install_backlight
from core.dialog_buttons import style_dialog_button_box
from core.i18n import tr
from core.themes import graphite_sheet, sheet_color, theme_manager, themed_style

from .catalog import done_phases, phases

COLUMNS = 3

_STYLE = """
QDialog, QWidget#phaseList, QScrollArea#phaseArea { background: @surface@; border: none; }
QLabel { background: transparent; color: @text@; }
QLabel#phasesTitle { font-size: 21px; font-weight: 700; }
QLabel#phasesHint { color: @muted@; font-size: 13px; }
QLabel#phaseNumber { color: @muted@; font-size: 11px; font-weight: 700; }
QLabel#phaseNumber[next="true"] { color: @accent@; }
QLabel#phaseTitle { font-size: 15px; font-weight: 700; }
QLabel#phaseTeaches { color: @muted@; font-size: 12px; }
"""


def _thumbnail(path, height):
    """A arte da fase, lida já pequena para abrir rápido."""
    reader = QImageReader(str(path))
    size = reader.size()
    if size.isValid():
        reader.setScaledSize(size.scaled(QSize(height, height), Qt.AspectRatioMode.KeepAspectRatio))
    return QPixmap.fromImage(reader.read())


class PhaseCard(QAbstractButton):
    """O cartão inteiro é o botão que começa a fase."""

    ART = 78

    def __init__(self, number, entry, *, done, following, parent=None):
        super().__init__(parent)
        self.entry, self.done, self.following = entry, done, following
        self.setObjectName("phaseCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(116)
        self.setAccessibleName(entry.title)
        self.setAccessibleDescription(entry.teaches)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.art = _thumbnail(entry.art, self.ART * 2)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(self.ART + 26, 10, 14, 10)
        layout.setSpacing(3)
        layout.addStretch()
        caption = tr("FASE {numero}").format(numero=number)
        if following:
            caption += " · " + tr("A PRÓXIMA")
        for name, text in (("phaseNumber", caption), ("phaseTitle", entry.title), ("phaseTeaches", entry.teaches)):
            label = QLabel(text)
            label.setObjectName(name)
            label.setWordWrap(True)
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            if name == "phaseNumber":
                label.setProperty("next", following)
            layout.addWidget(label)
        layout.addStretch()
        self.light = install_backlight(self, radius=11)
        theme_manager().changed.connect(self.update)

    def paintEvent(self, _event):
        state, hovered = self.light.state()
        outer = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            lit = state or self.following
            painter.setBrush(QColor(sheet_color("hover" if hovered else "button")))
            painter.setPen(QPen(QColor(sheet_color("accent" if lit else "border")), 1.4 if lit else 1))
            painter.drawRoundedRect(outer, 11, 11)
            if not self.art.isNull():
                size = self.art.size().scaled(self.ART, self.ART, Qt.AspectRatioMode.KeepAspectRatio)
                place = QRect(0, 0, size.width(), size.height())
                place.moveCenter(QRect(13, 0, self.ART, self.height()).center())
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(0, 0, 0, 45))
                painter.drawRoundedRect(place.adjusted(-1, 0, 1, 3), 4, 4)
                painter.save()
                rounded = QPainterPath()
                rounded.addRoundedRect(QRectF(place), 4, 4)
                painter.setClipPath(rounded)
                painter.drawPixmap(place, self.art)
                painter.restore()
            if self.done:
                painter.translate(self.width() - 19, 19)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(sheet_color("success")))
                painter.drawEllipse(QRectF(-9, -9, 18, 18))
                painter.setPen(QPen(QColor(sheet_color("surface")), 2, Qt.PenStyle.SolidLine,
                                    Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                check = QPainterPath()
                check.moveTo(-4, 0)
                check.lineTo(-1, 3)
                check.lineTo(4, -3)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(check)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)


class TutorialMenu(QDialog):
    """Mostra as fases e guarda em ``chosen`` a escolhida."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.chosen = None
        entries, done = phases(), done_phases()
        self.setWindowTitle(tr("Tutorial interativo"))
        themed_style(self, graphite_sheet(_STYLE))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 20, 22, 16)
        outer.setSpacing(4)
        title = QLabel(tr("Aprenda fazendo"))
        title.setObjectName("phasesTitle")
        outer.addWidget(title)
        hint = QLabel(tr("Cada fase cria um material de verdade, em poucos minutos. Siga a ordem ou vá direto ao que precisa."))
        hint.setObjectName("phasesHint")
        hint.setWordWrap(True)
        outer.addWidget(hint)
        outer.addSpacing(10)

        page = QWidget()
        page.setObjectName("phaseList")
        grid = QGridLayout(page)
        # A folga deixa a luz de cada cartão aparecer inteira.
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(12)
        following = next((entry.id for entry in entries if entry.id not in done), None)
        self.cards = []
        for index, entry in enumerate(entries):
            card = PhaseCard(index + 1, entry, done=entry.id in done, following=entry.id == following)
            card.clicked.connect(lambda _checked=False, value=entry: self._choose(value))
            grid.addWidget(card, index // COLUMNS, index % COLUMNS)
            self.cards.append(card)
        for column in range(COLUMNS):
            grid.setColumnStretch(column, 1)
        area = QScrollArea()
        area.setObjectName("phaseArea")
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(page)
        outer.addWidget(area, 1)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(6, 8, 6, 0)
        count = sum(entry.id in done for entry in entries)
        progress = QLabel(tr("{feitas} de {total} fases concluídas").format(feitas=count, total=len(entries)))
        progress.setObjectName("phasesHint")
        progress.setVisible(count > 0)
        bottom.addWidget(progress)
        bottom.addStretch(1)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr("Fechar"))
        self.buttons.rejected.connect(self.reject)
        style_dialog_button_box(self.buttons)
        bottom.addWidget(self.buttons)
        outer.addLayout(bottom)

        self.setMinimumSize(620, 420)
        room = parent.window().size() if parent is not None else QSize(1100, 700)
        self.resize(min(960, max(620, room.width() - 40)), min(570, max(420, room.height() - 40)))
        for card in self.cards:
            if card.following:
                card.setFocus()

    def _choose(self, entry):
        self.chosen = entry
        self.accept()


def show_tutorial_menu(workspace):
    """Abre as fases e começa a que a pessoa escolher."""
    dialog = TutorialMenu(workspace)
    dialog.exec()
    entry = dialog.chosen
    dialog.deleteLater()
    if entry is None:
        return
    from .base import start_tutorial
    kind = entry.load()
    # A janela das fases precisa sumir antes: o primeiro balão usa a tela inteira.
    QTimer.singleShot(0, workspace, lambda: start_tutorial(workspace, kind))
