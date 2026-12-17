"""Barra superior do editor que quebra em mais linhas quando falta largura.

Antes, em telas pequenas, a barra ganhava uma rolagem horizontal e parte das
ferramentas ficava escondida. Agora, se a largura não basta, a barra passa
para duas (ou mais) linhas. A quebra acontece nos separadores, para que um
grupo (X e Y; L, A e o cadeado; rotação e opacidade...) fique sempre junto; o
separador no ponto da quebra some. Só um grupo mais largo que a janela inteira
é quebrado entre os seus próprios controles.
"""
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout

BREAK_PROPERTY = 'toolbarBreak'
ROW_GAP = 4  # Entre as linhas, além da faixa de arraste dos campos.


class WrappingToolbarLayout(QLayout):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []

    # --- Interface de QLayout ---------------------------------------------
    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, apply=True)

    def sizeHint(self):
        # Tudo numa linha só, como a barra era antes.
        items = self._visible()
        margins = self.contentsMargins()
        width = sum(item.sizeHint().width() for item in items)
        width += self.spacing() * max(0, len(items) - 1)
        height = max((item.sizeHint().height() for item in items), default=0)
        return QSize(width + margins.left() + margins.right(),
                     height + margins.top() + margins.bottom())

    def minimumSize(self):
        # O controle mais largo; abaixo disso a barra só ficaria cortada.
        items = self._visible()
        margins = self.contentsMargins()
        width = max((item.minimumSize().width() for item in items), default=0)
        height = max((item.sizeHint().height() for item in items), default=0)
        return QSize(width + margins.left() + margins.right(),
                     height + margins.top() + margins.bottom())

    # --- Distribuição -------------------------------------------------------
    def _visible(self):
        return [item for item in self._items
                if not (item.widget() is not None and item.widget().isHidden())
                and not item.isEmpty()]

    @staticmethod
    def _is_break(item):
        widget = item.widget()
        return widget is not None and bool(widget.property(BREAK_PROPERTY))

    def _segments(self):
        """Grupos entre separadores: [(separador antes do grupo, [itens])]."""
        segments, separator, current = [], None, []
        for item in self._visible():
            if self._is_break(item):
                if current:
                    segments.append((separator, current))
                    current = []
                separator = item
            else:
                current.append(item)
        if current:
            segments.append((separator, current))
        return segments

    def _width_of(self, items):
        return sum(i.sizeHint().width() for i in items) + self.spacing() * max(0, len(items) - 1)

    def _wrap_segments(self, available):
        """Quebra gulosa nos separadores: [linhas de itens], [separadores ocultos]."""
        spacing = self.spacing()
        lines, hidden, line, x = [], [], [], 0
        for separator, items in self._segments():
            needed = self._width_of(items)
            if line and separator is not None:
                needed += separator.sizeHint().width() + spacing
            if line:
                needed += spacing
            if not line or x + needed <= available:
                if line and separator is not None:
                    line.append(separator)
                elif separator is not None:
                    hidden.append(separator)  # Separador no começo da linha.
                line.extend(items)
                x += needed
                continue
            # Não cabe: o grupo começa a linha seguinte, sem o separador.
            lines.append(line)
            if separator is not None:
                hidden.append(separator)
            line, x = list(items), self._width_of(items)
        if line:
            lines.append(line)
        return lines, hidden

    def _lines(self, available):
        lines, hidden = self._wrap_segments(available)
        widest = max((self._width_of(items) for _sep, items in self._segments()), default=0)
        if len(lines) > 1 and widest <= available:
            # Linhas equilibradas: a menor largura que ainda dá o mesmo número
            # de linhas. Sem isso, a 2ª linha podia ficar com um botão só.
            low, high = widest, available
            while low < high:
                middle = (low + high) // 2
                if len(self._wrap_segments(middle)[0]) <= len(lines):
                    high = middle
                else:
                    low = middle + 1
            lines, hidden = self._wrap_segments(low)

        # Um grupo mais largo que a barra inteira quebra entre seus controles.
        spacing = self.spacing()
        split = []
        for line in lines:
            row, x = [], 0
            for item in line:
                width = item.sizeHint().width()
                if row and x + spacing + width > available:
                    split.append(row)
                    row, x = [], 0
                x += width + (spacing if row else 0)
                row.append(item)
            if row:
                split.append(row)
        return split, hidden

    def _arrange(self, rect, apply):
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        lines, hidden = self._lines(max(1, area.width()))
        y = area.y()
        for index, line in enumerate(lines):
            if index:
                y += ROW_GAP
            height = max(item.sizeHint().height() for item in line)
            if apply:
                x = area.x()
                # Primeiro recuperar o espaçamento confortável entre controles,
                # depois afastar os grupos. A quebra usa sempre a medida mínima.
                spare = max(0, area.width() - self._width_of(line))
                gaps = max(1, len(line) - 1)
                extra = min(4, spare // gaps)
                separators = sum(self._is_break(item) for item in line)
                inset = min(18, (spare - extra * gaps) // max(1, 2 * separators))
                for item in line:
                    pad = inset if self._is_break(item) else 0
                    x += pad
                    hint = item.sizeHint()
                    top = y + (height - hint.height()) // 2
                    item.setGeometry(QRect(QPoint(x, top), hint))
                    x += hint.width() + self.spacing() + extra + pad
            y += height
        if apply:
            for item in hidden:
                # Fora da área visível, pelo próprio widget: o QWidgetItem
                # recusa essa posição e o deixava no canto, sobre o nome do modelo.
                item.widget().setGeometry(QRect(QPoint(-10000, -10000), item.sizeHint()))
        return y - rect.y() + margins.bottom()
