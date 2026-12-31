"""Apresentação da planilha; preserva os controles e as operações da tabela."""
from PySide6.QtCore import Qt, QSize, QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QFrame, QLabel, QBoxLayout, QHBoxLayout, QVBoxLayout, QPushButton, QTextEdit, QLineEdit,
)
from PySide6.QtGui import QFont, QTextCharFormat, QTextCursor
from shiboken6 import isValid
from core.backlight import install_backlight
from core.control_sizes import BUTTON, FIELD
from core.resources import action_icon_path, align_icon_path, object_icon_path
from core.theme_icons import themed_svg_icon
from core.themes import graphite_sheet, themed_style, theme_color, theme_manager
from core.i18n import tr
from core.long_text_field import field_label
from .headers import is_signature_header


class CellContentEditor(QTextEdit):
    """Campo superior: Enter confirma; Shift+Enter cria uma nova linha."""

    commitRequested = Signal()
    formatStateChanged = Signal(bool, bool, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptRichText(True)
        self.document().setDefaultStyleSheet("b, strong { font-weight: 800; }")
        self.currentCharFormatChanged.connect(lambda *_: self._emit_format_state())
        self.cursorPositionChanged.connect(self._emit_format_state)

    def insertFromMimeData(self, source):
        from .clipboard import paste_into_text_editor
        paste_into_text_editor(self, source)

    def _emit_format_state(self):
        fmt = self.currentCharFormat()
        self.formatStateChanged.emit(
            fmt.fontWeight() >= QFont.Weight.Bold,
            fmt.fontItalic(),
            fmt.fontUnderline(),
        )

    def toggle_format(self, kind):
        current = self.currentCharFormat()
        fmt = QTextCharFormat()
        if kind == 'b':
            fmt.setFontWeight(
                QFont.Weight.Normal
                if current.fontWeight() >= QFont.Weight.Bold else QFont.Weight.ExtraBold
            )
        elif kind == 'i':
            fmt.setFontItalic(not current.fontItalic())
        elif kind == 'u':
            fmt.setFontUnderline(not current.fontUnderline())
        else:
            return
        cursor = self.textCursor()
        if cursor.hasSelection():
            cursor.mergeCharFormat(fmt)
            self.setTextCursor(cursor)
        else:
            self.mergeCurrentCharFormat(fmt)
        self.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self._emit_format_state()

    def has_rich_formatting(self):
        block = self.document().begin()
        while block.isValid():
            iterator = block.begin()
            while not iterator.atEnd():
                fragment = iterator.fragment()
                if fragment.isValid():
                    fmt = fragment.charFormat()
                    if (fmt.fontWeight() >= QFont.Weight.Bold
                            or fmt.fontItalic() or fmt.fontUnderline()):
                        return True
                iterator += 1
            block = block.next()
        return False

    def set_rich_html(self, html):
        self.setHtml(html)
        ranges = []
        block = self.document().begin()
        while block.isValid():
            iterator = block.begin()
            while not iterator.atEnd():
                fragment = iterator.fragment()
                if fragment.isValid() and fragment.charFormat().fontWeight() >= QFont.Weight.Bold:
                    ranges.append((fragment.position(), fragment.length()))
                iterator += 1
            block = block.next()
        for position, length in ranges:
            cursor = self.textCursor()
            cursor.setPosition(position)
            cursor.setPosition(position + length, QTextCursor.MoveMode.KeepAnchor)
            fmt = cursor.charFormat()
            fmt.setFontWeight(QFont.Weight.ExtraBold)
            cursor.mergeCharFormat(fmt)

    def keyPressEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            formats = {
                Qt.Key.Key_B: 'b', Qt.Key.Key_I: 'i', Qt.Key.Key_U: 'u',
            }
            if event.key() in formats:
                self.toggle_format(formats[event.key()])
                event.accept()
                return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.commitRequested.emit()
                event.accept()
                return
        super().keyPressEvent(event)


class SheetMark(QLabel):
    def __init__(self):
        super().__init__()
        self.setObjectName('sheetMark')
        self.setFixedSize(FIELD, FIELD)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        theme_manager().changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        icon = themed_svg_icon(object_icon_path('table'))
        self.setPixmap(icon.pixmap(QSize(20, 20), self.devicePixelRatioF()))


class SheetToolbar(QFrame):
    """Quando faltar largura, a opção de exibição fica abaixo das ações de linha."""
    def __init__(self, wrap_button):
        super().__init__()
        self.wrap_button = wrap_button
        self.setObjectName('sheetToolbar')
        self.row_actions = QHBoxLayout()
        self.groups = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.groups.setContentsMargins(14, 6, 14, 10)
        self.groups.setSpacing(6)
        self.groups.addLayout(self.row_actions)
        self.setMinimumWidth(1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow()

    def reflow(self):
        margins = self.groups.contentsMargins()
        wide = (self.row_actions.sizeHint().width() + self.wrap_button.sizeHint().width()
                + margins.left() + margins.right() + self.groups.spacing())
        self.groups.setDirection(QBoxLayout.Direction.LeftToRight if self.width() >= wide
                                 else QBoxLayout.Direction.TopToBottom)


def install_frontend(panel):
    layout = panel.layout()
    layout.setSpacing(0)
    layout.setContentsMargins(0, 0, 0, 0)

    heading = QFrame()
    heading.setObjectName('sheetHeading')
    heading.setFixedHeight(58)
    head = QHBoxLayout(heading)
    head.setContentsMargins(14, 11, 14, 10)  # o Qt desconta 1 px da linha de baixo
    head.setSpacing(10)
    head.addWidget(SheetMark())
    title = QLabel(tr('Dados para o modelo'))
    title.setObjectName('sheetTitle')
    head.addWidget(title)
    head.addStretch(1)
    count = QLabel()
    count.setObjectName('sheetCount')
    count.setFixedHeight(26)
    count.setMinimumWidth(72)
    count.setAlignment(Qt.AlignmentFlag.AlignCenter)
    head.addWidget(count)
    layout.addWidget(heading)

    toolbar = SheetToolbar(panel.btn_toggle_wrap)
    panel.sheet_toolbar = toolbar
    toolbar_layout = QVBoxLayout(toolbar)
    toolbar_layout.setContentsMargins(0, 0, 0, 0)
    toolbar_layout.setSpacing(0)
    line_tools_title = QLabel(tr('LINHAS'))
    line_tools_title.setObjectName('sheetSectionTitle')
    line_tools_title.setAlignment(Qt.AlignmentFlag.AlignLeft)
    line_tools_title.setContentsMargins(14, 8, 14, 0)
    toolbar_layout.addWidget(line_tools_title)
    actions = toolbar.row_actions
    actions.setSpacing(6)
    panel.spin_add_rows.setFixedWidth(56)
    panel.spin_add_rows.setAlignment(Qt.AlignmentFlag.AlignCenter)
    panel.spin_add_rows.setAccessibleName(tr('Quantidade de linhas a adicionar'))
    specs = (
        (panel.btn_add_rows, 'plus', tr('Adicionar'), tr('Adicionar linhas')),
        (panel.btn_duplicate_row, 'duplicate', tr('Duplicar'), tr('Duplicar linhas selecionadas')),
        (panel.btn_delete_rows, 'delete', tr('Excluir'), tr('Excluir linhas selecionadas')),
    )
    for button, icon, text, tip in specs:
        button.setText(text)
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.setIcon(themed_svg_icon(action_icon_path(icon)))
        button.setIconSize(QSize(16, 16))
        button.setObjectName('sheetLineAction')
        button.setProperty('lineIcon', icon)
        if icon == 'delete':
            install_backlight(button, hover='danger', radius=6)
        else:
            install_backlight(button, radius=6)
    actions.addWidget(panel.spin_add_rows)
    actions.addWidget(panel.btn_add_rows)
    separator = QFrame()
    separator.setFixedSize(1, 20)
    themed_style(separator, 'background: @border@; border: none;')
    actions.addWidget(separator)
    actions.addWidget(panel.btn_duplicate_row)
    actions.addWidget(panel.btn_delete_rows)
    # Textos longos têm uma linha só: no lugar dos botões de linhas, "Limpar".
    panel.btn_clear_data = QPushButton(tr('Limpar'))
    panel.btn_clear_data.setObjectName('sheetLineAction')
    panel.btn_clear_data.setToolTip(tr('Apagar todos os dados digitados'))
    panel.btn_clear_data.setAccessibleName(tr('Apagar todos os dados digitados'))
    panel.btn_clear_data.setIcon(themed_svg_icon(action_icon_path('delete')))
    panel.btn_clear_data.setIconSize(QSize(16, 16))
    panel.btn_clear_data.setProperty('lineIcon', 'delete')
    install_backlight(panel.btn_clear_data, hover='danger', radius=6)
    panel.btn_clear_data.hide()
    actions.addWidget(panel.btn_clear_data)
    panel.row_tools = (panel.spin_add_rows, panel.btn_add_rows, separator,
                       panel.btn_duplicate_row, panel.btn_delete_rows)
    panel.lbl_line_tools = line_tools_title
    panel.lbl_row_count = count
    actions.addStretch()
    panel.btn_toggle_wrap.setText(tr('Exibir conteúdo completo'))
    panel.btn_toggle_wrap.setToolTip(
        tr('Alterna entre linhas compactas e altura automática para mostrar todo o conteúdo')
    )
    panel.btn_toggle_wrap.setIcon(themed_svg_icon(action_icon_path('expand-content')))
    panel.btn_toggle_wrap.setIconSize(QSize(16, 16))
    panel.btn_toggle_wrap.setObjectName('sheetLineAction')
    install_backlight(panel.btn_toggle_wrap, radius=6)
    toolbar.groups.addWidget(panel.btn_toggle_wrap, 0, Qt.AlignmentFlag.AlignLeft)
    toolbar_layout.addLayout(toolbar.groups)
    layout.addWidget(toolbar)

    formula_bar = QFrame()
    formula_bar.setObjectName('formulaBar')
    formula_layout = QVBoxLayout(formula_bar)
    formula_layout.setContentsMargins(0, 0, 0, 0)
    formula_layout.setSpacing(0)
    editor_row = QHBoxLayout()
    editor_row.setContentsMargins(14, 10, 14, 6)
    editor_row.setSpacing(8)
    formula_label = QLabel('fx')
    formula_label.setObjectName('formulaLabel')
    formula_label.setFixedWidth(24)
    formula_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    editor_row.addWidget(formula_label)
    cell_editor = CellContentEditor()
    panel.cell_editor = cell_editor
    cell_editor.setObjectName('cellEditor')
    cell_editor.setPlaceholderText(tr('Selecione uma célula para visualizar ou editar seu conteúdo'))
    cell_editor.setFixedHeight(58)
    cell_editor.setEnabled(False)
    editor_row.addWidget(cell_editor, 1)
    formula_layout.addLayout(editor_row)
    format_row = QHBoxLayout()
    format_row.setContentsMargins(46, 0, 14, 8)
    format_row.setSpacing(4)
    format_buttons = {}
    for asset_name, tag, tooltip in [
        ('bold', 'b', tr('Negrito · Ctrl+B')),
        ('italic', 'i', tr('Itálico · Ctrl+I')),
        ('underline', 'u', tr('Sublinhado · Ctrl+U')),
    ]:
        button = QPushButton()
        button.setObjectName('sheetSquare')
        button.setCheckable(True)
        button.setFixedSize(BUTTON, BUTTON)
        button.setToolTip(tooltip)
        button.setIcon(themed_svg_icon(align_icon_path(asset_name)))
        button.setIconSize(QSize(14, 14))
        button.clicked.connect(lambda checked=False, t=tag: cell_editor.toggle_format(t))
        install_backlight(button, radius=6)
        format_buttons[tag] = button
        format_row.addWidget(button)
    panel.format_buttons = format_buttons
    format_row.addStretch(1)
    formula_layout.addLayout(format_row)
    layout.addWidget(formula_bar)

    hint = QLabel(tr('Selecione uma célula para começar · Cole do Excel ou Google Sheets com Ctrl+V'))
    hint.setObjectName('sheetHint')
    hint.setWordWrap(True)
    layout.addWidget(hint)
    overflow_notice = QLabel()
    overflow_notice.setObjectName('textOverflowNotice')
    overflow_notice.setWordWrap(True)
    overflow_notice.setContentsMargins(14, 5, 14, 5)
    overflow_notice.hide()
    layout.addWidget(overflow_notice)
    panel.lbl_text_overflow = overflow_notice

    def refresh_overflow_notice_style():
        if not isValid(overflow_notice):
            return
        from .delegates import overflow_colors
        row_color, _cell = overflow_colors()
        overflow_notice.setStyleSheet(
            'QLabel#textOverflowNotice { background: rgba(%d, %d, %d, %d); color: %s; font-size: 12px; '
            'border-bottom: 1px solid %s; }' % (
                row_color.red(), row_color.green(), row_color.blue(), row_color.alpha(),
                theme_color('text'), theme_color('border')))

    refresh_overflow_notice_style()
    theme_manager().changed.connect(refresh_overflow_notice_style)

    def show_text_overflow(rows):
        if rows:
            overflow_notice.setText(tr(
                '⚠ {quantidade} linha(s) com texto maior que o espaço do modelo. Isso pode afetar '
                'a arte final; os campos em vermelho indicam onde.').format(quantidade=rows))
        overflow_notice.setVisible(bool(rows))

    panel.show_text_overflow = show_text_overflow
    table = panel.table
    cell_editor.commitRequested.connect(lambda: table.setFocus(Qt.FocusReason.OtherFocusReason))
    table.setObjectName('dataGrid')
    table.setAlternatingRowColors(True)
    table.verticalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
    table.verticalHeader().setDefaultSectionSize(30)
    table.verticalHeader().setMinimumSectionSize(30)
    table.verticalHeader().setMinimumWidth(38)
    table.horizontalHeader().setMinimumSectionSize(64)
    table.horizontalHeader().setDefaultSectionSize(150)
    table.horizontalHeader().setFixedHeight(36)
    table.setCornerButtonEnabled(True)
    table.setWordWrap(False)
    panel.btn_toggle_wrap.setChecked(False)
    table.setTextElideMode(Qt.TextElideMode.ElideRight)
    themed_style(table, '')
    layout.addWidget(table, 1)
    table.show()

    panel.lbl_board_status = QLabel()
    panel.lbl_board_status.setObjectName('sheetHint')
    panel.lbl_board_status.setWordWrap(True)
    panel.lbl_board_status.setContentsMargins(14, 6, 14, 6)
    layout.addWidget(panel.lbl_board_status)
    panel.lbl_board_status.hide()

    image_footer = QFrame()
    image_footer.setObjectName('dynamicImageFooter')
    # Alinha o início deste rodapé ao conjunto de saída (100 px) e à barra
    # de progresso (8 px) existentes no painel de pré-visualização.
    image_footer.setMinimumHeight(108)
    image_footer_layout = QVBoxLayout(image_footer)
    image_footer_layout.setContentsMargins(14, 9, 14, 11)
    image_footer_layout.setSpacing(6)
    image_title = QLabel(tr('IMAGENS VARIÁVEIS'))
    image_title.setObjectName('sheetSectionTitle')
    image_title.setAlignment(Qt.AlignmentFlag.AlignLeft)
    image_footer_layout.addWidget(image_title)
    image_row = QHBoxLayout()
    image_row.setSpacing(8)
    image_path = QLineEdit()
    image_path.setObjectName('dynamicImageDirectory')
    image_path.setReadOnly(True)
    image_path.setFixedHeight(FIELD)
    image_path.setPlaceholderText(tr('Selecione a pasta que contém as imagens'))
    image_path.setToolTip(tr('Pasta usada para localizar os arquivos indicados na tabela'))
    image_button = QPushButton()
    # Usa exatamente a mesma construção visual do seletor de pasta de saída.
    image_button.setObjectName('outputFolderBrowse')
    image_button.setIcon(themed_svg_icon(action_icon_path('library')))
    image_button.setIconSize(QSize(18, 18))
    image_button.setFixedSize(BUTTON, BUTTON)
    image_button.setToolTip(tr('Selecionar pasta de imagens'))
    install_backlight(image_button, radius=6)
    image_row.addWidget(image_path, 1)
    image_row.addWidget(image_button)
    image_footer_layout.addLayout(image_row)
    image_status = QLabel()
    image_status.setObjectName('dynamicImageStatus')
    image_status.setWordWrap(True)
    image_footer_layout.addWidget(image_status)
    layout.addWidget(image_footer)
    image_footer.hide()
    panel.dynamic_image_footer = image_footer
    panel.txt_dynamic_image_dir = image_path
    panel.btn_dynamic_image_dir = image_button
    panel.lbl_dynamic_image_status = image_status

    def update_format_buttons(bold, italic, underline):
        for button, checked in zip(
            (format_buttons['b'], format_buttons['i'], format_buttons['u']),
            (bold, italic, underline),
        ):
            with QSignalBlocker(button):
                button.setChecked(checked)
    cell_editor.formatStateChanged.connect(update_format_buttons)

    def update_state(*_):
        if not isValid(table) or not isValid(count):
            return
        rows = table.rowCount()
        count.setText(
            tr('{count} linha').format(count=rows)
            if rows == 1 else tr('{count} linhas').format(count=rows)
        )
        selected = bool(table.selectedIndexes())
        panel.btn_duplicate_row.setEnabled(selected)
        panel.btn_delete_rows.setEnabled(selected)
    table.model().rowsInserted.connect(update_state)
    table.model().rowsRemoved.connect(update_state)
    table.model().modelReset.connect(update_state)
    table.itemSelectionChanged.connect(update_state)
    def load_cell_editor(row, column, *_):
        header = table.horizontalHeaderItem(column) if column >= 0 else None
        signature_cell = is_signature_header(header)
        hint.setText(
            tr('Linha {row}  /  {column}    ·    Duplo clique para editar').format(
                row=row + 1, column=field_label(header.text())
            ) if row >= 0 and header else tr('Cole do Excel ou Google Sheets com Ctrl+V')
        )
        item = table.item(row, column) if row >= 0 and column >= 0 else None
        with QSignalBlocker(cell_editor):
            rich = item.data(table.RICH_ROLE) if item else None
            if rich:
                cell_editor.set_rich_html(rich)
            else:
                cell_editor.setPlainText(item.text() if item else '')
        cell_editor.setEnabled(row >= 0 and column >= 0 and not signature_cell)
        for button in format_buttons.values():
            button.setEnabled(row >= 0 and column >= 0 and not signature_cell)
        cell_editor._emit_format_state()

    updating_from_formula = False
    def update_from_formula():
        nonlocal updating_from_formula
        row, column = table.currentRow(), table.currentColumn()
        if row < 0 or column < 0:
            return
        item = table.item(row, column)
        if item is None:
            from PySide6.QtWidgets import QTableWidgetItem
            item = QTableWidgetItem()
            table.setItem(row, column, item)
        value = cell_editor.toPlainText()
        rich = cell_editor.toHtml() if cell_editor.has_rich_formatting() else None
        if item.text() != value or item.data(table.RICH_ROLE) != rich:
            updating_from_formula = True
            try:
                item.setText(value)
                item.setData(table.RICH_ROLE, rich)
            finally:
                updating_from_formula = False
            table.viewport().update()

    def refresh_formula_from_item(item):
        if item.row() == table.currentRow() and item.column() == table.currentColumn():
            if updating_from_formula:
                return
            # A edição no campo superior já contém este mesmo valor. Recarregá-lo
            # a cada tecla levaria o cursor para o início e inverteria a digitação.
            with QSignalBlocker(cell_editor):
                rich = item.data(table.RICH_ROLE)
                if rich:
                    cell_editor.set_rich_html(rich)
                else:
                    cell_editor.setPlainText(item.text())
            cell_editor._emit_format_state()

    table.currentCellChanged.connect(load_cell_editor)
    table.itemChanged.connect(refresh_formula_from_item)
    table.dataBatchChanged.connect(
        lambda _cells: load_cell_editor(table.currentRow(), table.currentColumn())
    )
    cell_editor.textChanged.connect(update_from_formula)
    update_state()
    themed_style(panel, graphite_sheet(SHEET_STYLE, SHEET_GRAPHITE))
    image_path.setFixedHeight(FIELD)
    image_button.setFixedSize(BUTTON, BUTTON)


SHEET_STYLE = """
QWidget#dataPanel { background: @field@; border: none; padding: 0; }
QFrame#sheetHeading, QFrame#sheetToolbar, QFrame#formulaBar {
 background: @surface@; border: none; border-bottom: 1px solid @border@;
}
QFrame#sheetToolbar { background: @panel@; }
QLabel#sheetMark { background: @selection@; border-radius: 9px; }
QLabel#sheetTitle { color: @text@; font-size: 16px; font-weight: 600; }
QLabel#sheetCount {
 background: @button@; color: @text@; padding: 5px 9px; border-radius: 11px;
 font-size: 12px; font-weight: 500;
}
QLabel#sheetSectionTitle { color: @muted@; font-size: 11px; font-weight: 600; letter-spacing: 1px; }
QLabel#formulaLabel { color: @muted@; font-size: 17px; font-weight: 600; font-style: italic; }
QTextEdit#cellEditor {
 background: @field@; color: @text@; border: 1px solid @border@; border-radius: 8px;
 padding: 5px 8px; selection-background-color: @selection@; font-size: 13px;
}
QTextEdit#cellEditor:focus { border-color: @accent@; }
QTextEdit#cellEditor:disabled { color: @muted@; background: @field@; }
QLabel#sheetHint {
 background: @panel@; color: @muted@; padding: 9px 14px; font-size: 12px;
 border-bottom: 1px solid @border@;
}
QFrame#dynamicImageFooter { background: @surface@; border: none; border-top: 1px solid @border@; }
QLabel#dynamicImageStatus { color: @muted@; font-size: 12px; }
QPushButton#sheetSquare, QPushButton#sheetLineAction {
 background: @button@; color: @text@; border: 1px solid transparent; border-radius: 7px;
 padding: 0 8px; min-height: 28px; max-height: 28px; font-weight: 500;
}
QPushButton#sheetSquare {
 padding: 0; min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px;
}
QPushButton#sheetLineAction[lineIcon="plus"] { background: @selection@; border-color: @accent@; }
QPushButton#sheetSquare:hover, QPushButton#sheetLineAction:hover { background: @hover@; border-color: @border_strong@; }
QPushButton#sheetLineAction[lineIcon="delete"]:enabled:hover { background: @danger_background@; color: @on_danger@; }
QPushButton#sheetSquare:checked, QPushButton#sheetLineAction:checked,
QPushButton#sheetSquare:pressed, QPushButton#sheetLineAction:pressed {
 background: @selection@; color: @text@; border-color: @accent@;
}
QPushButton#sheetSquare:disabled, QPushButton#sheetLineAction:disabled { color: @disabled@; background: @surface@; }
QSpinBox {
 background: @field@; color: @text@; border: 1px solid @border@; border-radius: 7px;
 padding: 0 5px; min-height: 32px; max-height: 32px;
}
QSpinBox::up-button, QSpinBox::down-button {
 subcontrol-origin: border; width: 18px; background: @button@; border: none;
}
QSpinBox::up-button { subcontrol-position: top right; border-top-right-radius: 7px; }
QSpinBox::down-button { subcontrol-position: bottom right; border-bottom-right-radius: 7px; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background: @hover@; }
QSpinBox::up-arrow { image: url(@spin_up@); width: 10px; height: 6px; }
QSpinBox::down-arrow { image: url(@spin_down@); width: 10px; height: 6px; }
QTableWidget#dataGrid {
 background: @field@; color: @text@; alternate-background-color: @alternate@;
 border: none; border-radius: 0; gridline-color: @grid@; font-size: 13px;
 selection-background-color: @selection@; selection-color: @text@;
}
QTableWidget#dataGrid::item { padding: 4px 8px; }
QHeaderView { background: @surface@; }
QHeaderView::section {
 background: @header@; color: @icon@; font-size: 12px; font-weight: 600;
 border: none; border-right: 1px solid @border@; border-bottom: 1px solid @border@;
 padding: 4px 6px;
}
QHeaderView::section:vertical { font-weight: 500; color: @muted@; padding: 2px 5px; }
QHeaderView::section:checked { background: @selection@; color: @text@; }
QTableCornerButton::section { background: @header@; border: none; }
QTextEdit {
 background: @field@; color: @text@; border: 2px solid @accent@; border-radius: 0;
 padding: 2px 6px; selection-background-color: @selection@; selection-color: @text@;
}
QAbstractScrollArea::corner { background: @scroll_track@; }
"""

SHEET_GRAPHITE = """
QLabel#formulaLabel, QLabel#sheetSectionTitle { color: #E0B866; }
QLabel#sheetCount { background: #293C50; color: #B7D9FF; }
QLabel#sheetMark { background: #294458; }
QTextEdit#cellEditor:focus, QSpinBox:focus, QPushButton#sheetLineAction:focus,
QPushButton#sheetSquare:focus { border-color: #78B8FA; }
QPushButton#sheetLineAction[lineIcon="plus"]:hover { background: #33577C; }
QHeaderView::section:checked { color: #BFDDFF; background: #2A4563; }
"""
