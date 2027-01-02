"""Escolhas do modo Etiquetas: a folha, o encaixe da arte e a impressão."""
from PySide6.QtCore import QRect, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QStyle,
                               QStyledItemDelegate, QStyleOptionViewItem, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from core.control_sizes import BUTTON, FIELD
from core.custom_widgets import MathDoubleSpinBox
from core.dialog_buttons import get_text
from core.i18n import decimal_text, tr
from core.label_sheets import (CATALOG, MAX_PER_SIDE, MAX_SHIFT_MM, LabelSheet, clean_code, closest_sheet,
                               default_settings, find_code, grid_length, sheet_from_settings, validated_sheet)
from core.resources import action_icon_path, object_icon_path
from core.saved_label_sheets import (NameInUse, OTHER_PAPER, delete_sheet, find_saved, rename_sheet, save_sheet,
                                     saved_like, saved_sheets, search_key)
from core.theme_icons import themed_svg_icon
from core.themes import TOGGLE_STYLE, graphite_sheet, themed_style

_ROW = 26
_SAVED_ROW = 44  # o nome em cima e as medidas embaixo
_VISIBLE_ROWS = 7
_COLUMNS = (89, 74, 76, 75)  # Papel fica com o que sobra

_PICKER_STYLE = """
QLineEdit { color: @text@; background: @field@; border: 1px solid @border@; border-radius: 6px;
    padding: 0 9px; min-height: 32px;
    selection-color: @text@; selection-background-color: @selection@; }
QLineEdit:hover { border-color: @border_strong@; }
QLineEdit:focus { border-color: @accent@; }
QTableWidget { color: @text@; background: @field@; border: 1px solid @border@; border-radius: 6px;
    font-size: 13px; outline: none; }
QTableWidget::item { padding: 0 4px; border: none; border-bottom: 1px solid @border@; }
QTableWidget::item:hover { background: @hover@; }
QTableWidget::item:selected { color: @text@; background: @selection@; }
QHeaderView { background: @button@; border: none; border-top-left-radius: 5px; border-top-right-radius: 5px; }
QHeaderView::section { color: @muted@; background: transparent; border: none; border-bottom: 1px solid @border@;
    padding: 0 7px; font-size: 12px; font-weight: 600; }
QLabel { color: @muted@; font-size: 13px; }
"""


ROUND_ONLY = -1  # no filtro, no lugar de uma quantidade


def shape_names():
    return {'rounded': tr('Cantos arredondados'), 'square': tr('Cantos retos'), 'round': tr('Redonda')}


def shape_icon(shape):
    return themed_svg_icon(object_icon_path(f'label-{shape}'))


def option_button(text):
    button = QPushButton(text)
    button.setCheckable(True)
    button.setFixedHeight(BUTTON)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    themed_style(button, graphite_sheet(TOGGLE_STYLE + '''
        QPushButton { padding: 0 10px; min-height: 28px; max-height: 28px; }'''))
    return button


def plain_button(text, glyph):
    button = QPushButton(themed_svg_icon(action_icon_path(glyph)), text)
    button.setFixedHeight(BUTTON)
    button.setAutoDefault(False)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def measure_field(minimum, maximum, decimals=2, suffix=' mm'):
    field = MathDoubleSpinBox()
    field.setRange(minimum, maximum)
    field.setDecimals(decimals)
    field.setSuffix(suffix)
    field.setKeyboardTracking(False)
    return field


def field_row(*pairs):
    from features.editor.frontend import compact
    line = QWidget()
    row = QHBoxLayout(line)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(8)
    for label, field in pairs:
        row.addWidget(compact(label, field, width=None, height=FIELD), 1)
    return line


class SavedRowDelegate(QStyledItemDelegate):
    """Nas folhas salvas, o nome ocupa a linha inteira e as medidas ficam embaixo, nas colunas.

    Um nome não cabe na coluna do código. Cada célula desenha só o pedaço do nome que
    passa por ela: a célula seguinte cobriria um nome desenhado de uma vez.
    """

    def _saved(self, index):
        picker = self.parent()
        return isinstance(picker, SheetPicker) and index.row() < picker.saved_count

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QSize(0 if not index.column() else size.width(), _SAVED_ROW) if self._saved(index) else size

    def paint(self, painter, option, index):
        if not self._saved(index):
            super().paint(painter, option, index)
            return
        table, cell = option.widget, option.rect
        half = cell.height() // 2
        name = QStyleOptionViewItem(option)
        self.initStyleOption(name, index.siblingAtColumn(0))
        # Um ponto mais alto que a metade: a linha de baixo do estilo fica fora do recorte.
        name.rect = QRect(table.columnViewportPosition(0), cell.top(), table.horizontalHeader().length(), half + 1)
        measures = QStyleOptionViewItem(option)
        self.initStyleOption(measures, index)
        measures.rect = cell.adjusted(0, half, 0, 0)
        if not index.column():
            measures.text, measures.icon = '', QIcon()
        for part, area in ((name, QRect(cell.left(), cell.top(), cell.width(), half)), (measures, measures.rect)):
            painter.save()
            painter.setClipRect(area, Qt.ClipOperation.IntersectClip)
            table.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, part, painter, table)
            painter.restore()


class SheetPicker(QWidget):
    """As folhas prontas numa tabela, com a busca pelo código ou pela quantidade.

    As que a pessoa salvou vêm primeiro, com o nome no lugar do código.
    """

    changed = Signal()

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.search = QLineEdit()
        self.search.setFixedHeight(FIELD)
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(tr('Código, como 6180'))
        self.search.setAccessibleName(tr('Código da folha de etiquetas'))
        self.search.setToolTip(tr('O código está na caixa das etiquetas (Pimaco ou compatível). '
                                  'Nas folhas que você salvou, procure pelo nome.'))
        self.quantity = QComboBox()
        self.quantity.setMaxVisibleItems(12)
        self.quantity.setAccessibleName(tr('Filtrar as folhas'))
        self.quantity.setToolTip(tr('Mostra só as folhas com esta quantidade de etiquetas, ou só as redondas.'))
        filters.addWidget(self.search, 1)
        filters.addWidget(self.quantity, 1)
        layout.addLayout(filters)
        self._build_table()
        layout.addWidget(self.table)
        # Só para quem já salvou alguma folha. Ligados, só com uma delas escolhida.
        self.saved_actions = QWidget()
        actions = QHBoxLayout(self.saved_actions)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(8)
        self.rename_button = plain_button(tr('Renomear folha'), 'edit')
        self.delete_button = plain_button(tr('Excluir folha'), 'delete')
        self.delete_button.setObjectName('removeSheet')
        for button in (self.rename_button, self.delete_button):
            actions.addWidget(button, 1)
        layout.addWidget(self.saved_actions)
        self.reload()
        themed_style(self, graphite_sheet(_PICKER_STYLE))
        self.search.textEdited.connect(self._code_typed)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._confirm)
        self.quantity.activated.connect(self._quantity_chosen)
        self.table.currentCellChanged.connect(self._row_changed)

    def _build_table(self):
        titles = (tr('Código'), tr('Por folha'), tr('Largura'), tr('Altura'), tr('Papel'))
        self.table = table = QTableWidget(0, len(titles))
        table.setItemDelegate(SavedRowDelegate(self))
        table.setHorizontalHeaderLabels(titles)
        table.setAccessibleName(tr('Folhas de etiquetas prontas'))
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setTabKeyNavigation(False)
        table.setShowGrid(False)
        table.setWordWrap(False)
        table.verticalHeader().hide()
        table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        table.verticalHeader().setMinimumSectionSize(_ROW)
        table.verticalHeader().setDefaultSectionSize(_ROW)
        header = table.horizontalHeader()
        header.setFixedHeight(_ROW)
        header.setHighlightSections(False)
        header.setSectionsClickable(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(len(_COLUMNS), QHeaderView.ResizeMode.Stretch)
        for column, width in enumerate(_COLUMNS):
            table.setColumnWidth(column, width)
        table.setFixedHeight(_ROW * (_VISIBLE_ROWS + 1) + 2)
        left, right = (side | Qt.AlignmentFlag.AlignVCenter for side in (Qt.AlignmentFlag.AlignLeft,
                                                                         Qt.AlignmentFlag.AlignRight))
        self._sides = (left, right, right, right, left)
        for column, side in enumerate(self._sides):
            table.horizontalHeaderItem(column).setTextAlignment(side)
        table.setIconSize(QSize(16, 16))
        self.empty = QLabel(tr('Nenhuma folha com este código. Confira o número na caixa ou use Personalizada.'))
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.hide()
        inside = QVBoxLayout(table.viewport())
        inside.addWidget(self.empty)

    def reload(self):
        """Monta a lista de novo, com as folhas salvas no começo. Quem chama escolhe a folha."""
        saved = saved_sheets()
        self.saved_count = len(saved)
        # As do programa: por papel e depois por código, na ordem em que se procura numa lista.
        self.entries = saved + sorted(CATALOG, key=lambda entry: (entry.paper, len(entry.code.rstrip('FLAMV')),
                                                                  entry.code))
        table, names, papers = self.table, shape_names(), {OTHER_PAPER: tr('Outro')}
        icons = {shape: shape_icon(shape) for shape in names}
        with QSignalBlocker(table), QSignalBlocker(self.quantity):
            table.setCurrentCell(-1, -1)
            table.setRowCount(len(self.entries))
            for row, entry in enumerate(self.entries):
                sheet = entry.sheet
                table.setRowHeight(row, _SAVED_ROW if entry.saved else _ROW)
                # Sempre uma casa decimal, para as vírgulas ficarem uma embaixo da outra.
                for column, text in enumerate((entry.code, str(sheet.capacity), f'{decimal_text(sheet.label_w)} mm',
                                               f'{decimal_text(sheet.label_h)} mm',
                                               papers.get(entry.paper) or tr(entry.paper))):
                    item = QTableWidgetItem(text)
                    item.setTextAlignment(self._sides[column])
                    item.setToolTip(names[sheet.shape])
                    if not column:
                        item.setIcon(icons[sheet.shape])
                    table.setItem(row, column, item)
            self.quantity.clear()
            self.quantity.addItem(tr('Todas as folhas'), 0)
            self.quantity.addItem(tr('Só as redondas'), ROUND_ONLY)
            for count in sorted({entry.sheet.capacity for entry in self.entries}):
                self.quantity.addItem(tr('{quantidade} por folha').format(quantidade=count), count)
        self.saved_actions.setVisible(bool(saved))
        self._update_actions()

    def _update_actions(self):
        # Se a busca esconde a folha escolhida, excluir apagaria outra que não a que está à vista.
        row = self.table.currentRow()
        usable = 0 <= row < self.saved_count and not self.table.isRowHidden(row)
        for button in (self.rename_button, self.delete_button):
            button.setEnabled(usable)

    def showEvent(self, event):
        super().showEvent(event)
        self._show_chosen()

    def _show_chosen(self):
        row = self.table.currentRow()
        if row < 0 or self.table.isRowHidden(row):
            self.table.scrollToTop()
        else:
            self.table.scrollToItem(self.table.item(row, 0), QAbstractItemView.ScrollHint.PositionAtCenter)

    def _filter(self, *_):
        code, count = clean_code(self.search.text()), self.quantity.currentData()
        name, found = search_key(self.search.text()), 0
        for row, entry in enumerate(self.entries):
            wanted = entry.sheet.shape == 'round' if count == ROUND_ONLY else count in (0, entry.sheet.capacity)
            shown = (name in search_key(entry.code) if entry.saved else code in entry.code.casefold()) and wanted
            self.table.setRowHidden(row, not shown)
            found += shown
        self.empty.setVisible(not found)
        self._update_actions()
        self.table.doItemsLayout()  # sem isto, a rolagem ainda vale para as linhas de antes
        self._show_chosen()

    def _code_typed(self, text):
        # Uma busca de cada vez: as duas juntas esconderiam o código digitado.
        if text and self.quantity.currentIndex():
            self.quantity.setCurrentIndex(0)
            self._filter()
        entry = self._named(text)
        if entry:
            self._select(entry)

    def _named(self, text):
        """A folha com este código ou, nas salvas, com este nome."""
        return find_code(text) or find_saved(text, self.entries[:self.saved_count])

    def _quantity_chosen(self, _index):
        self.search.clear()
        self._filter()

    def _confirm(self):
        """Enter escolhe a primeira folha encontrada."""
        found = [entry for row, entry in enumerate(self.entries) if not self.table.isRowHidden(row)]
        if self.search.text().strip() and found:
            self._select(self._named(self.search.text()) or found[0])

    def _select(self, entry):
        self.table.setCurrentCell(self.entries.index(entry), 0)
        self._show_chosen()

    def _row_changed(self, row, _column, previous, _previous_column):
        self._update_actions()
        if row >= 0 and row != previous:
            self.changed.emit()

    def entry(self):
        return self.entries[max(0, self.table.currentRow())]

    def choose(self, sheet):
        """Escolhe uma folha, pelo código ou pela linha dela, e volta a mostrar a tabela inteira."""
        self.quantity.setCurrentIndex(0)
        self.search.clear()
        self._filter()
        self._select(self._named(sheet) if isinstance(sheet, str) else sheet)


class LabelControls(QWidget):
    changed = Signal()
    sheets_shown = Signal()  # a lista mudou e foi aberta: o painel rola até o começo

    def __init__(self, art_size):
        super().__init__()
        self.art_size = art_size
        self._loading = False
        self._measured = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(9)
        self._build_sheet(layout)
        self._build_art(layout)
        self._build_printing(layout)
        self.apply(None)

    def _group(self, layout, title):
        group = QGroupBox(title)
        form = QFormLayout(group)
        form.setContentsMargins(0, 8, 0, 0)
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.addWidget(group)
        return form

    def _build_sheet(self, layout):
        form = self._group(layout, tr('Folha de etiquetas'))
        self.ready_button = option_button(tr('Folhas prontas'))
        self.custom_button = option_button(tr('Personalizada'))
        self.source = QButtonGroup(self)
        sources = QHBoxLayout()
        sources.setSpacing(8)
        for button in (self.ready_button, self.custom_button):
            self.source.addButton(button)
            sources.addWidget(button, 1)
        form.addRow(sources)
        self.picker = SheetPicker()
        form.addRow(self.picker)
        # O QWidget some inteiro quando a folha é uma das prontas.
        self.custom = QWidget()
        custom = QVBoxLayout(self.custom)
        custom.setContentsMargins(0, 0, 0, 0)
        custom.setSpacing(6)
        self.page_w, self.page_h = measure_field(10, 5000), measure_field(10, 5000)
        self.label_w, self.label_h = measure_field(1, 5000), measure_field(1, 5000)
        self.diameter = measure_field(1, 5000)
        self.shape = QComboBox()
        for key, name in shape_names().items():
            self.shape.addItem(shape_icon(key), name, key)
        self.shape.setAccessibleName(tr('Formato da etiqueta'))
        self.columns = measure_field(1, MAX_PER_SIDE, 0, '')
        self.rows = measure_field(1, MAX_PER_SIDE, 0, '')
        self.left, self.right = measure_field(0, 5000), measure_field(0, 5000)
        self.top, self.bottom = measure_field(0, 5000), measure_field(0, 5000)
        self.gap_x, self.gap_y = measure_field(0, 5000), measure_field(0, 5000)
        # A redonda tem uma medida só: o diâmetro fica no lugar da largura e da altura.
        self.size_row = field_row((tr('Largura'), self.label_w), (tr('Altura'), self.label_h))
        self.diameter_row = field_row((tr('Diâmetro'), self.diameter))
        self.diameter_row.hide()
        for title, *rows in (
                (tr('Tamanho da folha'), field_row((tr('Largura'), self.page_w), (tr('Altura'), self.page_h))),
                (tr('Formato e tamanho de cada etiqueta'), self.shape, self.size_row, self.diameter_row),
                (tr('Quantidade'), field_row((tr('Colunas'), self.columns), (tr('Linhas'), self.rows))),
                (tr('Bordas da folha, fora das etiquetas'),
                 field_row((tr('Esquerda'), self.left), (tr('Direita'), self.right)),
                 field_row((tr('Em cima'), self.top), (tr('Embaixo'), self.bottom))),
                (tr('Espaço entre as etiquetas'),
                 field_row((tr('Colunas'), self.gap_x), (tr('Linhas'), self.gap_y)))):
            if custom.count():
                custom.addSpacing(4)
            custom.addWidget(QLabel(title, objectName='labelTitle'))
            for row in rows:
                custom.addWidget(row)
        self.save_button = plain_button(tr('Salvar folha'), 'plus')
        custom.addSpacing(4)
        custom.addWidget(self.save_button)
        custom.addWidget(self._hint(tr('A folha salva aparece em Folhas prontas, em todos os modelos.')))
        form.addRow(self.custom)
        self.save_button.clicked.connect(self._save_sheet)
        self.picker.rename_button.clicked.connect(self._rename_sheet)
        self.picker.delete_button.clicked.connect(self._delete_sheet)
        self.picker.changed.connect(self._sheet_chosen)
        self.custom_button.toggled.connect(self._source_changed)
        self.shape.currentIndexChanged.connect(self._shape_changed)
        self.diameter.valueChanged.connect(self._diameter_changed)
        for field in (self.page_w, self.label_w, self.columns):
            field.valueChanged.connect(lambda _value: self._resized('x'))
        for field in (self.page_h, self.label_h, self.rows):
            field.valueChanged.connect(lambda _value: self._resized('y'))
        for axis, first, last, gap in (('x', self.left, self.right, self.gap_x),
                                       ('y', self.top, self.bottom, self.gap_y)):
            first.valueChanged.connect(lambda _value, a=axis: self._first_or_gap_moved(a))
            gap.valueChanged.connect(lambda _value, a=axis: self._first_or_gap_moved(a))
            last.valueChanged.connect(lambda _value, a=axis: self._last_moved(a))

    def _build_art(self, layout):
        form = self._group(layout, tr('Arte na etiqueta'))
        self.fit = QComboBox()
        for name, key in ((tr('Mostrar inteira — pode sobrar uma faixa'), 'contain'),
                          (tr('Preencher — corta o que passar'), 'cover'),
                          (tr('Esticar — muda a proporção'), 'stretch')):
            self.fit.addItem(name, key)
        self.rotation = QComboBox()
        for name, key in ((tr('Automática — a que encaixa melhor'), 'auto'),
                          (tr('Como no modelo'), 'none'), (tr('Girada de lado'), 'quarter')):
            self.rotation.addItem(name, key)
        self.border = measure_field(0, 500)
        for name, combo in ((tr('Encaixe'), self.fit), (tr('Orientação'), self.rotation)):
            label = QLabel(name)
            label.setFixedHeight(FIELD)
            label.setBuddy(combo)
            combo.setAccessibleName(name)
            form.addRow(label, combo)
        form.addRow(field_row((tr('Borda em volta da arte'), self.border)))
        self.round_hint = self._hint(tr('A impressão passa da curva de propósito: se a impressora desviar um pouco, '
                                        'não fica uma linha branca. O que aparece esmaecido fica fora da etiqueta.'))
        form.addRow(self.round_hint)
        for combo in (self.fit, self.rotation):
            combo.currentIndexChanged.connect(self._notify)
        self.border.valueChanged.connect(self._notify)

    def _build_printing(self, layout):
        form = self._group(layout, tr('Na hora de imprimir'))
        self.start = measure_field(1, MAX_PER_SIDE * MAX_PER_SIDE, 0, '')
        self.shift_x = measure_field(-MAX_SHIFT_MM, MAX_SHIFT_MM)
        self.shift_y = measure_field(-MAX_SHIFT_MM, MAX_SHIFT_MM)
        form.addRow(field_row((tr('Começar na etiqueta número'), self.start)))
        shift = QLabel(tr('Ajuste fino, se a impressora sair do lugar'), objectName='labelTitle')
        form.addRow(shift)
        form.addRow(field_row((tr('Para a direita'), self.shift_x), (tr('Para baixo'), self.shift_y)))
        form.addRow(self._hint(tr('Antes de usar as etiquetas, imprima em papel comum, em tamanho real (100%), '
                                  'e confira contra a luz sobre uma folha de etiquetas.')))
        for field in (self.start, self.shift_x, self.shift_y):
            field.valueChanged.connect(self._notify)

    @staticmethod
    def _hint(text):
        label = QLabel(text)
        label.setWordWrap(True)
        themed_style(label, 'color: @muted@;')
        return label

    # --- medidas ligadas -------------------------------------------------------
    # Folha = borda + etiquetas + espaços + borda. Ao mudar uma parte, outra se
    # acerta sozinha, e a pessoa nunca fica com medidas que não fecham.

    def _axis(self, axis):
        return ((self.page_w, self.label_w, self.columns, self.left, self.right, self.gap_x) if axis == 'x' else
                (self.page_h, self.label_h, self.rows, self.top, self.bottom, self.gap_y))

    def _spare(self, axis, gap=None):
        """O que sobra da folha para as duas bordas."""
        page, label, count, _first, _last, gap_field = self._axis(axis)
        return page.value() - grid_length(label.value(), round(count.value()),
                                          gap_field.value() if gap is None else gap)

    @staticmethod
    def _set(field, value):
        with QSignalBlocker(field):
            field.setValue(max(0, value))

    def _resized(self, axis):
        if self._loading:
            return
        self._keep_centered(axis)
        self._notify()

    def _keep_centered(self, axis):
        """Mudou a folha, a etiqueta ou a quantidade: uma grade centralizada continua no centro."""
        _page, _label, _count, first, last, _gap = self._axis(axis)
        spare = self._spare(axis)
        if spare >= 0:
            if abs(first.value() - last.value()) < 1 or first.value() > spare:
                self._set(first, spare / 2)
            self._set(last, spare - first.value())

    def _shape_changed(self, *_):
        circle = self.shape.currentData() == 'round'
        self.size_row.setVisible(not circle)
        self.diameter_row.setVisible(circle)
        if self._loading:
            return
        if circle:
            self._set(self.diameter, min(self.label_w.value(), self.label_h.value()))
            self._diameter_changed()
        else:
            self._notify()

    def _diameter_changed(self, *_):
        if self._loading:
            return
        for axis, side in (('x', self.label_w), ('y', self.label_h)):
            self._set(side, self.diameter.value())
            self._keep_centered(axis)
        self._notify()

    def _first_or_gap_moved(self, axis):
        """A borda do começo ou o espaço mudou: a borda do fim recebe a diferença."""
        if self._loading:
            return
        _page, _label, _count, first, last, _gap = self._axis(axis)
        self._set(last, self._spare(axis) - first.value())
        self._notify()

    def _last_moved(self, axis):
        """A borda do fim mudou: o espaço entre as etiquetas se ajusta a ela."""
        if self._loading:
            return
        _page, _label, count, first, last, gap = self._axis(axis)
        number = round(count.value())
        free = self._spare(axis, gap=0) - first.value() - last.value()
        if number > 1 and free >= 0:
            self._set(gap, free / (number - 1))
        else:
            self._set(gap, 0)
            self._set(first, self._spare(axis) - last.value())
        self._notify()

    # --- folhas salvas -----------------------------------------------------------

    def buttons(self):
        """Os botões que acendem. A luz é do painel, que tem espaço em volta deles."""
        return (self.ready_button, self.custom_button, self.save_button,
                self.picker.rename_button, self.picker.delete_button)

    def _ask_name(self, title, text, action):
        """Pergunta o nome até ``action(nome, replace)`` dar certo ou a pessoa desistir."""
        while True:
            text, accepted = get_text(self, title, tr('Nome da folha de etiquetas:'), text=text)
            if not accepted:
                return None
            try:
                try:
                    return action(text, False)
                except NameInUse as used:
                    answer = QMessageBox.question(
                        self, tr('Nome já existe'),
                        tr("Já existe uma folha salva com o nome '{nome}'. Trocar as medidas dela por estas?").format(
                            nome=used.entry.code),
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No)
                    if answer == QMessageBox.StandardButton.Yes:
                        return action(text, True)
            except (ValueError, OSError) as error:
                QMessageBox.warning(self, title, str(error))

    def _save_sheet(self):
        self.interpret_text()
        sheet, current = self._measures(), self.picker.entry()
        if not self._fits(sheet):
            return  # a prévia já diz o que não cabe
        # Partindo de uma folha salva, o nome dela vem escrito: é o caminho para corrigir as medidas.
        entry = self._ask_name(tr('Salvar folha'), current.code if current.saved else '',
                               lambda name, replace: save_sheet(name, sheet, replace=replace))
        if entry:
            self._show_saved(entry)

    def _rename_sheet(self):
        current = self.picker.entry()
        entry = self._ask_name(tr('Renomear folha'), current.code,
                               lambda name, _replace: rename_sheet(current.code, name))
        if entry:
            self._show_saved(entry)

    def _delete_sheet(self):
        current = self.picker.entry()
        answer = QMessageBox.question(
            self, tr('Excluir folha'),
            tr("Excluir a folha '{nome}' da lista? Os modelos que já usam esta folha continuam iguais.").format(
                nome=current.code),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            delete_sheet(current.code)
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, tr('Não foi possível excluir'), str(error))
            return
        # As medidas continuam nos campos: a saída deste modelo não muda sozinha, e dá para salvar de novo.
        self._show_custom(current.sheet)

    def _show_saved(self, entry):
        self._loading = True
        try:
            self.picker.reload()
            self.picker.choose(entry)
            self._measured = None
            self.ready_button.setChecked(True)
        finally:
            self._loading = False
        self._notify()
        self.picker.table.setFocus()
        self.sheets_shown.emit()

    def _show_custom(self, sheet):
        self._loading = True
        try:
            self.picker.reload()
            self.picker.choose(closest_sheet(*self.art_size))
            self._show_sheet(sheet)
            self._measured = sheet
            self.custom_button.setChecked(True)
        finally:
            self._loading = False
        self._notify()
        self.sheets_shown.emit()

    # --- configuração ------------------------------------------------------------

    def _sheet_chosen(self):
        if self._loading:
            return
        self._measured = None
        self._notify()

    def _source_changed(self, custom):
        """Personalizada começa da folha escolhida; só olhar as prontas não perde o que foi medido."""
        if not self._loading:
            if custom:
                self._show_sheet(self._measured or self.picker.entry().sheet)
            else:
                self._measured = self._measures()
        self.picker.setVisible(not custom)
        self.custom.setVisible(custom)
        self._notify()

    def _show_sheet(self, sheet):
        loading, self._loading = self._loading, True
        try:
            for field, value in ((self.page_w, sheet.page_w), (self.page_h, sheet.page_h),
                                 (self.label_w, sheet.label_w), (self.label_h, sheet.label_h),
                                 (self.diameter, sheet.label_w),
                                 (self.columns, sheet.columns), (self.rows, sheet.rows),
                                 (self.left, sheet.left), (self.right, max(0, sheet.right)),
                                 (self.top, sheet.top), (self.bottom, max(0, sheet.bottom)),
                                 (self.gap_x, sheet.gap_x), (self.gap_y, sheet.gap_y)):
                field.setValue(value)
            self.shape.setCurrentIndex(self.shape.findData(sheet.shape))
        finally:
            self._loading = loading

    def _measures(self):
        return LabelSheet(self.page_w.value(), self.page_h.value(), self.label_w.value(), self.label_h.value(),
                          round(self.columns.value()), round(self.rows.value()), self.left.value(), self.top.value(),
                          self.gap_x.value(), self.gap_y.value(), self.shape.currentData())

    def sheet(self):
        return self._measures() if self.custom_button.isChecked() else self.picker.entry().sheet

    def configuration(self):
        entry = None if self.custom_button.isChecked() else self.picker.entry()
        # Uma folha salva vai para o modelo só com as medidas, para ele abrir igual em outro computador.
        code = '' if entry is None or entry.saved else entry.code
        return dict(code=code, sheet=self.sheet().as_dict(),
                    fit=self.fit.currentData(), rotation=self.rotation.currentData(),
                    border_mm=self.border.value(), start=round(self.start.value()),
                    shift_mm=[self.shift_x.value(), self.shift_y.value()])

    def apply(self, labels):
        """Mostra uma configuração salva ou, sem nenhuma, a folha mais parecida com a arte."""
        labels = {**default_settings(*self.art_size), **(labels or {})}
        try:
            sheet = sheet_from_settings(labels)
        except ValueError:
            labels = default_settings(*self.art_size)
            sheet = sheet_from_settings(labels)
        self._loading = True
        try:
            entry = find_code(labels['code']) or saved_like(sheet, self.picker.entries[:self.picker.saved_count])
            self.picker.choose(entry or closest_sheet(*self.art_size))
            self._show_sheet(sheet)
            self._measured = None
            (self.ready_button if entry else self.custom_button).setChecked(True)
            self._source_changed(entry is None)
            self.fit.setCurrentIndex(max(0, self.fit.findData(labels['fit'])))
            self.rotation.setCurrentIndex(max(0, self.rotation.findData(labels['rotation'])))
            self.border.setValue(labels['border_mm'])
            self.start.setValue(labels['start'])
            self.shift_x.setValue(labels['shift_mm'][0])
            self.shift_y.setValue(labels['shift_mm'][1])
        finally:
            self._loading = False
        self._notify()

    def _notify(self, *_):
        if self._loading:
            return
        sheet = self.sheet()
        self.round_hint.setVisible(sheet.shape == 'round')
        self.save_button.setEnabled(self._fits(sheet))
        # O número da primeira etiqueta nunca passa da quantidade da folha.
        with QSignalBlocker(self.start):
            self.start.setMaximum(sheet.capacity)
        self.changed.emit()

    @staticmethod
    def _fits(sheet):
        try:
            validated_sheet(sheet.as_dict())
        except ValueError:
            return False
        return True

    def interpret_text(self):
        for field in (self.page_w, self.page_h, self.label_w, self.label_h, self.diameter, self.columns, self.rows, self.left,
                      self.right, self.top, self.bottom, self.gap_x, self.gap_y, self.border, self.start,
                      self.shift_x, self.shift_y):
            field.interpretText()
