"""Estrutura visual compartilhada pelos seletores de importação e exportação."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QDialogButtonBox,
)
from core.i18n import tr
from core.resources import action_icon_path
from core.theme_icons import themed_svg_icon
from core.themes import graphite_sheet, themed_style
from core.backlight import install_backlight
from core.dialog_buttons import style_dialog_button_box, style_form, NEUTRAL_STYLE


_TRANSFER_STYLE = """
QLabel#transferDescription { color: @muted@; }
QLabel#transferCount { font-weight: 600; }
QLabel#transferSummary { color: @muted@; font-size: 12px; }
QLabel#transferSummary[replacing="true"] { color: @warning@; font-weight: 600; }
QListWidget, QTableWidget {
    background: @panel@; alternate-background-color: @alternate@; color: @text@;
    border: 1px solid @border@; border-radius: 7px; outline: none;
    selection-background-color: @selection@; selection-color: @text@; font-size: 13px;
}
QListWidget::item, QTableWidget::item { padding: 0 10px; border-bottom: 1px solid @surface@; }
QListWidget::item { min-height: 38px; }
QListWidget::item:hover, QTableWidget::item:hover { background: @hover@; }
QListWidget::item:selected, QTableWidget::item:selected { background: @selection@; color: @text@; }
QListWidget::indicator, QTableWidget::indicator {
    width: 15px; height: 15px; background: @field@;
    border: 1px solid @border_strong@; border-radius: 4px;
}
QListWidget::indicator:checked, QTableWidget::indicator:checked {
    background: @accent@; border-color: @accent@; image: url(@check@);
}
QListWidget::indicator:hover, QTableWidget::indicator:hover { border-color: @accent@; }
QHeaderView::section {
    background: @button@; color: @text@; padding: 9px 10px; border: none;
    font-size: 12px; font-weight: 600;
}
"""


class TransferDialog(QDialog):
    def __init__(self, parent, title, description, *, icon):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(760, 540)
        self.setMinimumSize(600, 420)
        self.body = QVBoxLayout(self)
        style_form(self, action_icon_path(icon), 600, extra=_TRANSFER_STYLE)
        self.body.setSpacing(12)
        subtitle = QLabel(description, objectName='transferDescription')
        subtitle.setWordWrap(True)
        self.body.addWidget(subtitle)
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr('Buscar modelos…'))
        self.search.setAccessibleName(tr('Buscar modelos'))
        self.search.setClearButtonEnabled(True)
        toolbar.addWidget(self.search, 1)
        self.select_all = QPushButton(tr('Selecionar todos'))
        self.clear_selection = QPushButton(tr('Limpar seleção'))
        for button, glyph in ((self.select_all, 'select-all'), (self.clear_selection, 'cancel')):
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setIcon(themed_svg_icon(action_icon_path(glyph)))
            themed_style(button, graphite_sheet(NEUTRAL_STYLE + """
                QPushButton { min-height: 32px; padding: 0 10px; }
                QPushButton:focus { border-color: @accent@; }
            """))
            install_backlight(button)
            toolbar.addWidget(button)
        self.body.addLayout(toolbar)

    def add_footer(self, action):
        self.summary = QLabel(objectName='transferSummary')
        self.summary.setWordWrap(True)
        self.body.addWidget(self.summary)
        footer = QHBoxLayout()
        self.counter = QLabel(objectName='transferCount')
        footer.addWidget(self.counter, 1)
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.primary = self.button_box.button(QDialogButtonBox.StandardButton.Ok)
        self.primary.setText(action)
        self.button_box.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Cancelar'))
        self.primary.setDefault(True)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        style_dialog_button_box(self.button_box)
        footer.addWidget(self.button_box)
        self.body.addLayout(footer)

    def update_count(self, selected, total):
        self.counter.setText(tr('{selected} de {total} selecionados').format(
            selected=selected, total=total))
        self.primary.setEnabled(selected > 0)
