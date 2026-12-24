"""Demonstrações pequenas que ficam dentro do balão do tutorial.

Mostrar o resultado mudando na hora ensina mais do que um texto explicando.
"""

from __future__ import annotations

import re
from html import escape

from PySide6.QtCore import QEasingCurve, QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImageReader, QPainter, QPen, QPixmap, QPolygonF, QTextDocument, QTransform
from PySide6.QtWidgets import QGridLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from core.i18n import tr
from core.themes import graphite_sheet, sheet_color, theme_color, themed_style
from features.generator.renderer import resolved_box_html


def _scaled_picture(path, size):
    """Lê a imagem já reduzida: abrir a arte inteira pesaria à toa."""
    reader = QImageReader(str(path))
    reader.setScaledSize(size)
    return QPixmap.fromImage(reader.read())


class LayersPicture(QWidget):
    """As camadas do cartão como folhas empilhadas, na ordem da lista."""

    SHEET = QSize(140, 99)
    RISE = 38  # distância entre uma folha e a de cima

    def __init__(self, artwork, parent=None):
        super().__init__(parent)
        self._artwork = _scaled_picture(artwork, self.SHEET * 2)
        self.setFixedHeight(self.SHEET.height() // 2 + self.RISE * 2 + 4)
        self.setAccessibleName(tr("As camadas são folhas empilhadas"))

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        width, height = self.SHEET.width(), self.SHEET.height()
        sheet = QRectF(0, 0, width, height)
        accent, text = QColor(theme_color("accent")), QColor(sheet_color("text"))
        font = QFont(self.font())
        font.setPixelSize(12)
        for level, label in enumerate((tr("Plano de fundo"), tr("Arte do convite"), tr("Texto"))):
            top = 2 + self.RISE * (2 - level)
            painter.save()
            # A folha deitada: a borda de trás fica mais para a direita.
            painter.setTransform(QTransform(1, 0, -0.5, 0.5, 2 + height * 0.5, top), True)
            pen = QPen(accent if level == 1 else QColor("#A9B1BE"), 2 if level == 1 else 1)
            pen.setCosmetic(True)
            painter.setPen(pen)
            if level == 2:
                painter.setBrush(QColor(255, 255, 255, 165))
                painter.drawRect(sheet)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#1D2430"))
                for line, share in enumerate((0.34, 0.56, 0.48)):
                    painter.drawRect(QRectF(width * (1 - share) / 2, height * (0.42 + line * 0.14), width * share, 6))
            else:
                painter.fillRect(sheet, QColor("#FFFFFF"))
                if level == 1:
                    painter.drawPixmap(sheet, self._artwork, QRectF(self._artwork.rect()))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(sheet)
            painter.restore()
            middle = top + height * 0.25
            left = 2 + width + height * 0.25
            painter.setPen(QPen(accent if level == 1 else text, 1))
            painter.drawLine(QPointF(left + 4, middle), QPointF(left + 16, middle))
            font.setBold(level == 1)
            painter.setFont(font)
            painter.drawText(QRectF(left + 22, middle - 10, self.width() - left - 22, 20),
                             Qt.AlignmentFlag.AlignVCenter, label)


class CardsReveal(QWidget):
    """Os cartões que acabaram de sair, surgindo um a um.

    São os arquivos gerados, lidos da pasta. Cada um é aberto só na sua vez, e
    já reduzido, para a janela não parar em computadores antigos. O PDF não
    pode ser lido aqui: no lugar do arquivo vai uma função que desenha o
    cartão e devolve a imagem.
    """

    LIMIT = 10
    COLUMNS = 5
    GAP = 10
    NEXT_MS = 150
    POP_MS = 280

    def __init__(self, paths, width, parent=None):
        super().__init__(parent)
        self._waiting = list(paths)[:self.LIMIT]
        self._cards = []  # (imagem, instante em que surgiu)
        self._columns = max(1, min(self.COLUMNS, len(self._waiting)))
        # Uma ou duas figuras têm espaço de sobra: aparecem maiores.
        self._tallest = {1: 230, 2: 200}.get(len(self._waiting), 130)
        cell = min(max(190, self._tallest), (width - self.GAP * (self._columns - 1)) // self._columns)
        self._first = self._waiting[0]() if self._waiting and callable(self._waiting[0]) else None
        self._cell = self._fitted(self._first_size(), cell)
        rows = -(-len(self._waiting) // self._columns)
        self.setFixedHeight(rows * self._cell.height() + max(0, rows - 1) * self.GAP + 8)
        self.setAccessibleName(tr("Os cartões prontos"))
        self._curve = QEasingCurve(QEasingCurve.Type.OutBack)
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._advance)

    def _first_size(self):
        if self._first is not None:
            return self._first.size()
        return QImageReader(str(self._waiting[0])).size() if self._waiting else QSize()

    def _picture(self, source, size):
        if not callable(source):
            return _scaled_picture(source, size)
        image, self._first = self._first if self._first is not None else source(), None
        return QPixmap.fromImage(image.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))

    def _fitted(self, size, side):
        if size.isEmpty():
            return QSize(side, side)
        return size.scaled(side, min(side, self._tallest), Qt.AspectRatioMode.KeepAspectRatio)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._clock.isValid():
            self._clock.start()
            self._timer.start()

    def _advance(self):
        now = self._clock.elapsed()
        if self._waiting and (not self._cards or now - self._cards[-1][1] >= self.NEXT_MS):
            ratio = self.devicePixelRatioF()
            picture = self._picture(self._waiting.pop(0), self._cell * ratio)
            picture.setDevicePixelRatio(ratio)
            self._cards.append((picture, self._clock.elapsed()))
        elif not self._waiting and (not self._cards or now - self._cards[-1][1] > self.POP_MS):
            self._timer.stop()
        self.update()

    def _place(self, index):
        width, height = self._cell.width(), self._cell.height()
        used = self._columns * width + (self._columns - 1) * self.GAP
        left = (self.width() - used) / 2 + (index % self._columns) * (width + self.GAP)
        return QRectF(left, 4 + (index // self._columns) * (height + self.GAP), width, height)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        now = self._clock.elapsed() if self._clock.isValid() else 0
        for index, (picture, born) in enumerate(self._cards):
            progress = min(1.0, (now - born) / self.POP_MS)
            place = self._place(index)
            painter.save()
            if progress < 1.0:
                scale = 0.5 + 0.5 * self._curve.valueForProgress(progress)
                painter.translate(place.center())
                painter.scale(scale, scale)
                painter.translate(-place.center())
                painter.setOpacity(min(1.0, progress * 2.5))
            painter.drawPixmap(place, picture, QRectF(picture.rect()))
            painter.setPen(QPen(QColor(0, 0, 0, 60), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(place)
            painter.restore()


class Checklist(QWidget):
    """As partes de um passo, marcadas à medida que ficam prontas."""

    ROW = 24

    def __init__(self, labels, parent=None):
        super().__init__(parent)
        self._labels = list(labels)
        self._done = [False] * len(self._labels)
        self.setFixedHeight(self.ROW * len(self._labels))

    def set_done(self, done):
        if list(done) != self._done:
            self._done = list(done)
            self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        success, text, muted = (QColor(color) for color in (
            sheet_color("success"), sheet_color("text"), sheet_color("muted")))
        font = QFont(self.font())
        font.setPixelSize(13)
        current = next((index for index, done in enumerate(self._done) if not done), -1)
        for index, (label, done) in enumerate(zip(self._labels, self._done)):
            top = index * self.ROW
            circle = QRectF(1.5, top + 4.5, 14, 14)
            painter.setPen(QPen(success if done else muted, 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(circle)
            if done:
                painter.drawPolyline(QPolygonF([QPointF(5, top + 11.8), QPointF(7.6, top + 14.4),
                                                QPointF(12.2, top + 8.8)]))
            font.setBold(index == current)
            painter.setFont(font)
            painter.setPen(muted if done else text)
            painter.drawText(QRectF(24, top, self.width() - 24, self.ROW - 1), Qt.AlignmentFlag.AlignVCenter, label)


class FieldsPicture(QWidget):
    """Uma tabela com três linhas virando três cartões."""

    def __init__(self, field, names, parent=None):
        super().__init__(parent)
        self._field = field
        self._names = [name.split()[0] for name in names[:3]]
        self.setFixedHeight(104)
        self.setAccessibleName(tr("Cada linha da tabela vira um cartão"))

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(self.font())
        font.setPixelSize(12)
        bold = QFont(font)
        bold.setBold(True)
        accent, text = QColor(theme_color("accent")), QColor(sheet_color("text"))
        row_height = 26
        table = QRectF(0.5, 0.5, 116, row_height * 4 - 1)
        painter.setPen(QPen(QColor(sheet_color("border_strong")), 1))
        painter.setBrush(QColor(sheet_color("field")))
        painter.drawRoundedRect(table, 5, 5)
        for index, label in enumerate((self._field, *self._names)):
            row = QRectF(table.left(), table.top() + index * row_height, table.width(), row_height)
            if index:
                painter.setPen(QPen(QColor(sheet_color("border")), 1))
                painter.drawLine(row.topLeft(), row.topRight())
            painter.setFont(font if index else bold)
            painter.setPen(text if index else accent)
            label = painter.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, int(row.width() - 20))
            painter.drawText(row.adjusted(10, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter, label)
        cards_left = self.width() - 148.5
        painter.setFont(font)
        for index, name in enumerate(self._names):
            middle = table.top() + (index + 1.5) * row_height
            painter.setPen(QPen(accent, 1.6))
            painter.drawLine(QPointF(table.right() + 10, middle), QPointF(cards_left - 14, middle))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            painter.drawPolygon(QPolygonF([QPointF(cards_left - 8, middle), QPointF(cards_left - 15, middle - 4),
                                           QPointF(cards_left - 15, middle + 4)]))
            card = QRectF(cards_left, middle - 11, 148, 22)
            painter.setPen(QPen(QColor("#B9C0CB"), 1))
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawRoundedRect(card, 3, 3)
            painter.setPen(QColor("#1D2430"))
            painter.drawText(card, Qt.AlignmentFlag.AlignCenter, tr("Olá, {nome}!").format(nome=name))


class CardPaper(QWidget):
    """O cartão pronto, ou o lugar vazio quando a caixa de texto some."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._text = ""
        self.setFixedHeight(76)

    def set_text(self, text):
        self._text = text
        self.setAccessibleName(text or tr("a caixa de texto sumiu"))
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paper = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor("#B9C0CB"), 1))
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawRoundedRect(paper, 4, 4)
        font = QFont(self.font())
        font.setPixelSize(15 if self._text else 12)
        painter.setFont(font)
        inner = paper.adjusted(16, 12, -16, -12)
        if self._text:
            painter.setPen(QColor("#1D2430"))
        else:
            painter.setPen(QPen(QColor("#A9B1BE"), 1.2, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(inner, 4, 4)
            painter.setPen(QColor("#6B7483"))
        flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
        painter.drawText(inner, flags, self._text or tr("a caixa de texto sumiu"))


class MissingDataDemo(QWidget):
    """Apagar um dado e ver o que acontece, com e sem as barras.

    O resultado vem da mesma função usada na geração (``resolved_box_html``):
    o que aparece aqui é o que sairia impresso.
    """

    changed = Signal()

    def __init__(self, name, role, parent=None):
        super().__init__(parent)
        self.optional = False
        self._name_key, self._role_key = tr("nome"), tr("função")
        self._result = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        fields = QGridLayout()
        fields.setHorizontalSpacing(8)
        fields.setVerticalSpacing(3)
        self.name_edit = QLineEdit(name)
        self.role_edit = QLineEdit(role)
        for column, (key, edit) in enumerate(((self._name_key, self.name_edit), (self._role_key, self.role_edit))):
            header = self._caption(key)
            header.setBuddy(edit)
            edit.setObjectName("demoField")
            edit.setAccessibleName(key)
            edit.setClearButtonEnabled(True)
            fields.addWidget(header, 0, column)
            fields.addWidget(edit, 1, column)
        layout.addWidget(self._caption(tr("NA TABELA")))
        layout.addLayout(fields)
        layout.addSpacing(7)
        layout.addWidget(self._caption(tr("NO MODELO")))
        self.template_label = QLabel()
        self.template_label.setObjectName("demoTemplate")
        self.template_label.setTextFormat(Qt.TextFormat.RichText)
        self.template_label.setWordWrap(True)
        layout.addWidget(self.template_label)
        layout.addSpacing(7)
        layout.addWidget(self._caption(tr("NO CARTÃO")))
        self.paper = CardPaper()
        layout.addWidget(self.paper)
        themed_style(self, graphite_sheet("""
            QLabel#demoCaption { color: @muted@; font-size: 11px; font-weight: 600; }
            QLabel#demoTemplate {
                color: @text@; background: @field@; border: 1px solid @border@;
                border-radius: 5px; padding: 8px 10px; font-size: 13px;
            }
            QLineEdit#demoField {
                color: @text@; background: @field@; border: 1px solid @border_strong@;
                border-radius: 5px; padding: 0 8px; min-height: 28px; font-size: 13px;
            }
            QLineEdit#demoField:focus { border-color: @accent@; }
        """))
        self.name_edit.textChanged.connect(self._refresh)
        self.role_edit.textChanged.connect(self._refresh)
        self._refresh()

    @staticmethod
    def _caption(text):
        label = QLabel(text)
        label.setObjectName("demoCaption")
        return label

    @property
    def vanished(self):
        return self._result is None

    def template(self):
        name, role = "{" + self._name_key + "}", "{" + self._role_key + "}"
        if self.optional:
            return tr("Convidamos {nome}|, {funcao},| para a festa.").format(nome=name, funcao=role)
        return tr("Convidamos {nome}, {funcao}, para a festa.").format(nome=name, funcao=role)

    def clear_role(self):
        self.role_edit.clear()

    def add_bars(self):
        self.optional = True
        self._refresh()

    def _refresh(self, *_args):
        template = self.template()
        row = {self._name_key: self.name_edit.text().strip(), self._role_key: self.role_edit.text().strip()}
        html = resolved_box_html({"html": escape(template), "rich_text_version": 1}, row)
        self._result = None
        if html is not None:
            document = QTextDocument()
            document.setHtml(html)
            self._result = re.sub(r"\s+", " ", document.toPlainText()).strip()
        accent = theme_color("accent")
        marked = re.sub(r"(\{\w+\}|\|)", rf'<b style="color:{accent}">\1</b>', escape(template))
        self.template_label.setText(marked)
        self.paper.set_text(self._result or "")
        self.changed.emit()
