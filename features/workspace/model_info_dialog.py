"""Consulta dos estados de origem e atual de um modelo."""

from __future__ import annotations

from PySide6.QtCore import QDateTime, QLocale, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QLabel, QTabWidget, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from core.font_utils import is_font_available, system_font_families
from core.i18n import current_locale, decimal_text, tr
from core.model_info import ORGANOGRAM_PAGE
from core.dialog_buttons import style_dialog_button_box, style_form
from core.resources import action_icon_path
from core.themes import theme_color


_INFO = """
QTabWidget::pane { border: none; background: @surface@; }
QTabBar::tab { color: @muted@; padding: 8px 22px; background: @surface@;
    border-bottom: 2px solid @border@; font-size: 13px; font-weight: 600; }
QTabBar::tab:hover { background: @hover@; }
QTabBar::tab:selected { color: @text@; border-bottom-color: @accent@; }
QWidget#snapshot { background: @surface@; }
QLabel#infoKey { color: @muted@; }
QLabel#infoSection { font-size: 11px; font-weight: 600; letter-spacing: 1px; padding-top: 5px; }
QTreeWidget { background: @field@; alternate-background-color: @alternate@;
    border: 1px solid @border@; border-radius: 6px; font-size: 12px;
    selection-background-color: @selection@; selection-color: @text@; }
QTreeWidget::item { padding: 3px 8px; }
QHeaderView::section { background: @header@; color: @text@; border: 0;
    border-right: 1px solid @border@; padding: 7px 10px; font-weight: 600; }
"""

_INFO_GRAPHITE = """
QTabBar::tab:selected { border-bottom-color: #D3A64F; }
QLabel#infoSection { color: #E0B866; }
"""


def _display_timestamp(value) -> str:
    if not value:
        return tr("Não informado")
    when = QDateTime.fromString(str(value), Qt.DateFormat.ISODate)
    if not when.isValid():
        return str(value)
    # Dia/mês ou mês/dia, conforme o idioma do programa.
    return QLocale(current_locale()).toString(when.toLocalTime(), QLocale.FormatType.ShortFormat)


def _source_label(source: str) -> str:
    return {
        "imported": tr("Importado"),
        "created": tr("Criado neste aplicativo"),
        "legacy": tr("Modelo anterior a este registro"),
        "fornax": tr("Modelo anterior a este registro"),
        "current": tr("Estado atual"),
    }.get(source, source or tr("Não informado"))


def _page_label(entry: dict) -> str:
    page = str(entry.get("page", ""))
    return tr("Organograma") if page == ORGANOGRAM_PAGE else page


class ModelInfoDialog(QDialog):
    def __init__(self, origin: dict, current: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Informações do modelo"))
        self.resize(760, 680)

        layout = QVBoxLayout(self)
        style_form(self, action_icon_path('info'), 500, extra=_INFO, graphite=_INFO_GRAPHITE)
        tabs = QTabWidget()
        tabs.addTab(self._snapshot_widget(origin), tr("Origem"))
        tabs.addTab(self._snapshot_widget(current), tr("Atual"))
        layout.addWidget(tabs, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        style_dialog_button_box(buttons)
        layout.addWidget(buttons)

    def _snapshot_widget(self, snapshot: dict) -> QWidget:
        widget = QWidget()
        widget.setObjectName('snapshot')
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(8)
        form = QFormLayout()
        form.setHorizontalSpacing(20)
        form.setVerticalSpacing(5)
        form.addRow(tr("Registro:"), QLabel(_source_label(str(snapshot.get("source", "")))))
        form.addRow(tr("Data:"), QLabel(_display_timestamp(snapshot.get("captured_at"))))
        form.addRow(tr("Nome:"), QLabel(str(snapshot.get("name") or tr("Não informado"))))
        width = snapshot.get("width_mm")
        height = snapshot.get("height_mm")
        dimensions = tr("Não informado")
        if width is not None and height is not None:
            dimensions = f"{decimal_text(width, 2)} × {decimal_text(height, 2)} mm"
        form.addRow(tr("Dimensões:"), QLabel(dimensions))
        form.addRow(tr("Páginas:"), QLabel(str(snapshot.get("page_count", 0))))
        for row in range(form.rowCount()):
            form.itemAt(row, QFormLayout.ItemRole.LabelRole).widget().setObjectName('infoKey')
            form.itemAt(row, QFormLayout.ItemRole.FieldRole).widget().setWordWrap(True)
        layout.addLayout(form)

        fonts_tree = QTreeWidget()
        fonts_tree.setHeaderLabels([tr("Página"), tr("Caixa de texto"), tr("Fontes")])
        fonts_tree.setRootIsDecorated(False)
        available = system_font_families()
        danger = QColor(theme_color("danger"))
        for entry in snapshot.get("text_boxes", []):
            fonts = entry.get("fonts", [])
            display = []
            has_missing = False
            for family in fonts:
                missing = not is_font_available(family, available)
                display.append(tr("{fonte} (ausente)").format(fonte=family) if missing else family)
                has_missing = has_missing or missing
            item = QTreeWidgetItem([
                _page_label(entry),
                str(entry.get("name", "")),
                ", ".join(display) if display else tr("Não informada"),
            ])
            if has_missing:
                item.setForeground(2, danger)
            fonts_tree.addTopLevelItem(item)
        fonts_tree.header().setStretchLastSection(True)
        fonts_tree.setColumnWidth(0, 85)
        fonts_tree.setColumnWidth(1, 210)
        fonts_tree.setMinimumHeight(150)
        layout.addWidget(QLabel(tr("FONTES POR CAIXA DE TEXTO"), objectName='infoSection'))
        layout.addWidget(fonts_tree, 2)

        assets = snapshot.get("assets", [])
        assets_tree = QTreeWidget()
        assets_tree.setHeaderLabels([tr("Página"), tr("Asset")])
        assets_tree.setRootIsDecorated(False)
        for entry in assets:
            assets_tree.addTopLevelItem(QTreeWidgetItem([
                _page_label(entry), str(entry.get("name", "")),
            ]))
        assets_tree.header().setStretchLastSection(True)
        assets_tree.setMinimumHeight(110)
        assets_tree.setColumnWidth(0, 85)
        for tree in (fonts_tree, assets_tree):
            tree.setAlternatingRowColors(True)
            tree.setUniformRowHeights(True)
        layout.addWidget(QLabel(tr("ASSETS"), objectName='infoSection'))
        layout.addWidget(assets_tree, 1)
        return widget
