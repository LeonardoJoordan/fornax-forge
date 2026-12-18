"""Área de texto longo da tabela de dados (modelos de textos longos).

Decisão do usuário (2026-12-10): nos textos longos, a tabela mostra uma única
linha com os campos comuns do modelo e, logo abaixo, uma área maior para os
campos da caixa adaptativa, onde a pessoa lê o texto com conforto antes de
gerar. Por baixo, cada campo continua sendo uma célula da mesma linha (a coluna
fica oculta): geração, prévia, controle por IA e cópia funcionam como sempre.
Nada é gravado em disco.
"""
from PySide6.QtCore import Qt, QSize, QSignalBlocker
from shiboken6 import isValid
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QTableWidgetItem,
                               QVBoxLayout)

from core.backlight import install_backlight
from core.i18n import tr
from core.resources import align_icon_path
from core.theme_icons import themed_svg_icon
from core.themes import graphite_sheet, themed_style
from .frontend import CellContentEditor


class LongTextEditor(CellContentEditor):
    """Como o campo fx, mas Enter cria um parágrafo: aqui se escreve o texto todo."""

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            # Sem o atalho de confirmar do campo fx.
            super(CellContentEditor, self).keyPressEvent(event)
            return
        super().keyPressEvent(event)


class LongTextArea(QFrame):
    """Um editor grande para cada campo da caixa adaptativa, ligado à célula dele."""

    ROW = 0

    def __init__(self, table, parent=None):
        super().__init__(parent)
        self.setObjectName('longTextArea')
        self.table = table
        self.editors = {}  # nome do campo -> (editor, coluna)
        self._writing = False
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(12, 10, 12, 12)
        self._layout.setSpacing(6)
        themed_style(self, graphite_sheet('''
            QFrame#longTextArea { background: @panel@; border: none; border-top: 1px solid @border@; }
            QLabel#longTextTitle { color: @muted@; font-size: 11px; font-weight: 600; letter-spacing: 1px; }
            QTextEdit#longTextEditor { background: @field@; color: @text@; border: 1px solid @border@;
                border-radius: 8px; padding: 10px 12px; font-size: 14px;
                selection-background-color: @selection@; selection-color: @text@; }
            QTextEdit#longTextEditor:focus { border-color: @accent@; }
        '''))
        table.itemChanged.connect(self._on_item_changed)
        table.dataBatchChanged.connect(lambda *_: self.refresh_from_table())
        for signal in (table.model().rowsInserted, table.model().rowsRemoved, table.model().modelReset):
            signal.connect(lambda *_: self.refresh_from_table())

    def set_fields(self, fields):
        """``fields``: lista de (nome do campo, coluna lógica na tabela)."""
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                _delete_layout(item.layout())
        self.editors = {}
        for name, column in fields:
            heading = QHBoxLayout()
            heading.setSpacing(4)
            title = QLabel(name.upper())
            title.setObjectName('longTextTitle')
            heading.addWidget(title)
            heading.addStretch(1)
            editor = LongTextEditor(self)
            editor.setObjectName('longTextEditor')
            editor.setAccessibleName(tr('Texto do campo {campo}').format(campo=name))
            editor.setPlaceholderText(tr('Escreva ou cole aqui o texto de {campo}. '
                                         'Enter começa um novo parágrafo.').format(campo=name))
            buttons = {}
            for asset_name, tag, tooltip in (('bold', 'b', tr('Negrito · Ctrl+B')),
                                             ('italic', 'i', tr('Itálico · Ctrl+I')),
                                             ('underline', 'u', tr('Sublinhado · Ctrl+U'))):
                button = QPushButton()
                button.setObjectName('sheetSquare')
                button.setCheckable(True)
                button.setFixedSize(30, 30)
                button.setToolTip(tooltip)
                button.setAccessibleName(tooltip)
                button.setIcon(themed_svg_icon(align_icon_path(asset_name)))
                button.setIconSize(QSize(14, 14))
                button.clicked.connect(lambda _checked=False, target=editor, kind=tag: target.toggle_format(kind))
                install_backlight(button, radius=6)
                buttons[tag] = button
                heading.addWidget(button)
            editor.formatStateChanged.connect(
                lambda bold, italic, underline, group=buttons: _check_buttons(group, bold, italic, underline))
            editor.textChanged.connect(lambda field=name, source=editor: self._write_cell(field, source))
            self._layout.addLayout(heading)
            self._layout.addWidget(editor, 1)
            self.editors[name] = (editor, column)
        self.refresh_from_table()

    def editor(self, name):
        return self.editors[name][0]

    def has_text(self):
        return any(editor.toPlainText().strip() for editor, _column in self.editors.values())

    def refresh_from_table(self):
        """Mostra o que está nas células (colagem, controle por IA, Limpar...)."""
        if self._writing or not isValid(self) or not isValid(self.table):
            return
        for editor, column in self.editors.values():
            item = self.table.item(self.ROW, column) if self.table.rowCount() else None
            rich = item.data(self.table.RICH_ROLE) if item else None
            text = item.text() if item else ''
            current_rich = editor.toHtml() if editor.has_rich_formatting() else None
            if editor.toPlainText() == text and current_rich == rich:
                continue
            with QSignalBlocker(editor):
                if rich:
                    editor.set_rich_html(rich)
                else:
                    editor.setPlainText(text)
            editor._emit_format_state()

    def _on_item_changed(self, item):
        if item.row() == self.ROW and any(column == item.column() for _e, column in self.editors.values()):
            self.refresh_from_table()

    def _write_cell(self, name, source):
        """Mesmo formato do campo fx: texto simples e, se houver formatação, o HTML."""
        editor, column = self.editors.get(name, (None, None))
        # Um editor de um modelo anterior (já substituído) não escreve mais.
        if editor is not source or not isValid(self.table) or self.table.rowCount() == 0:
            return
        # Ler o editor antes de mexer na célula: criar a célula avisa a tabela.
        value = editor.toPlainText()
        rich = editor.toHtml() if editor.has_rich_formatting() else None
        item = self.table.item(self.ROW, column)
        if item is not None and item.text() == value and item.data(self.table.RICH_ROLE) == rich:
            return
        self._writing = True
        try:
            if item is None:
                item = QTableWidgetItem()
                self.table.setItem(self.ROW, column, item)
            item.setText(value)
            item.setData(self.table.RICH_ROLE, rich)
        finally:
            self._writing = False


def _check_buttons(buttons, bold, italic, underline):
    for tag, checked in (('b', bold), ('i', italic), ('u', underline)):
        with QSignalBlocker(buttons[tag]):
            buttons[tag].setChecked(checked)


def _delete_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().deleteLater()
        elif item.layout() is not None:
            _delete_layout(item.layout())
