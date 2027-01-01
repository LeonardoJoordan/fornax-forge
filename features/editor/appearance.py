"""Identidade visual do editor. A biblioteca e as cores dos modelos são independentes."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QIcon, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from core.branding import APP_DISPLAY_NAME
from core.resources import app_icon_path, navigation_icon_path, object_icon_path
from core.theme_icons import themed_svg_icon
from core.themes import graphite_sheet, is_light_theme, sheet_color, theme_manager


_GRAPHITE_DETAILS = """
QLabel#forgeName { color: #E0B866; }
QFrame#compact, QLineEdit, QAbstractSpinBox, QComboBox, QTextEdit { border-color: transparent; }
QFrame#compact:hover, QComboBox:hover, QLineEdit:hover { border-color: #596374; }
QFrame#compact[focused="true"], QPushButton[insertAction="true"]:focus,
QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus, QTextEdit:focus {
 border-color: #78B8FA;
}
QPushButton#primary:enabled:hover, QFrame#saveButtonGroup:hover { border-color: #EEF2F7; }
QFrame#saveButtonGroup { background: #D3A64F; border-color: #D3A64F; }
QFrame#saveButtonGroup QPushButton#saveMain { background: #D3A64F; color: #0E1622; }
QFrame#saveButtonGroup QPushButton#saveMain:hover { background: #E0B866; }
QFrame#saveButtonGroup QPushButton#saveSecurity:hover { background: #E0B866; }
QPushButton#section:checked { border-left-color: #D3A64F; background: #292E38; }
QPushButton#section:checked:hover { background: #363B46; }
QComboBox#documentSizePreset { border-color: transparent; }
QComboBox#documentSizePreset:hover, QComboBox#documentSizePreset[keyboardFocus="true"],
QComboBox#documentSizePreset:on { border-color: #636F83; }
QMenu#shapeMenu::item:selected { background: transparent; }
"""

# Cor, fundo do ícone. Mantém a associação visual com a mesma ferramenta
# quando Assinatura dá lugar a Quadro.
_INSERT_COLORS = {
    'text': ('#FFB06A', '#46362E'),
    'shapes': ('#BAABFF', '#393451'),
    'image': ('#6CDAC7', '#213F40'),
    'signature': ('#87BFFF', '#273C56'),
}


def _mix(color, base, amount):
    return QColor.fromRgbF(*(c * amount + b * (1 - amount) for c, b in zip(
        color.getRgbF()[:3], base.getRgbF()[:3])))


def insert_colors(key):
    """Cor do ícone e do fundo dele num botão de criação, no tema atual.

    O Grafite usa as cores aprovadas. Os outros temas partem do mesmo tom:
    nos escuros, o ícone claro sobre um fundo levemente tingido; nos claros,
    o ícone escurecido sobre um fundo tingido claro, para manter o contraste.
    """
    ink, tile = _INSERT_COLORS[key]
    if theme_manager().theme_id == 'graphite':
        return QColor(ink), QColor(tile)
    base = QColor(sheet_color('button'))
    color = QColor(ink)
    if is_light_theme(theme_manager().current['colors']):
        color = QColor.fromHslF(color.hslHueF(), min(1.0, color.hslSaturationF() * 0.75), 0.34)
        return color, _mix(color, base, 0.14)
    return color, _mix(color, base, 0.16)


def editor_sheet(template):
    return graphite_sheet(template, _GRAPHITE_DETAILS)


def document_identity(title):
    identity = QFrame()
    identity.setObjectName('documentIdentity')
    identity.setFixedSize(190, 40)
    layout = QHBoxLayout(identity)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)
    mark = QLabel()
    mark.setPixmap(QIcon(str(app_icon_path())).pixmap(QSize(36, 36), mark.devicePixelRatioF()))
    layout.addWidget(mark)
    lines = QVBoxLayout()
    lines.setSpacing(1)
    brand = QLabel(APP_DISPLAY_NAME.upper())
    brand.setObjectName('forgeName')
    lines.addWidget(brand)
    title.setFixedWidth(144)
    lines.addWidget(title)
    layout.addLayout(lines)
    return identity


class InsertAction(QHBoxLayout):
    """Rótulos passivos sobre o botão original, clicável em toda a extensão."""

    def __init__(self, button, name, title, detail, menu=False):
        super().__init__(button)
        self.setContentsMargins(10, 0, 12, 0)
        self.setSpacing(11)
        self.icon = QLabel()
        self.icon.setFixedSize(36, 36)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.addWidget(self.icon)
        lines = QVBoxLayout()
        lines.setSpacing(1)
        self.title = QLabel()
        self.detail = QLabel()
        self.title.setObjectName('insertTitle')
        self.detail.setObjectName('insertDetail')
        lines.addStretch()
        lines.addWidget(self.title)
        lines.addWidget(self.detail)
        lines.addStretch()
        self.addLayout(lines, 1)
        self.action = QLabel()
        self.addWidget(self.action)
        for label in (self.icon, self.title, self.detail, self.action):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.set_content(name, title, detail, menu)
        theme_manager().changed.connect(self.refresh_icons)

    def set_content(self, name, title, detail, menu):
        if getattr(self, 'name', None) == name and self.title.text() == title:
            return
        self.name, self.menu = name, menu
        self.title.setText(title)
        self.detail.setText(detail)
        self.parentWidget().setAccessibleName(f'{title} ({detail})')
        self.refresh_icons()

    def refresh_icons(self):
        scale = self.icon.devicePixelRatioF()
        symbol = themed_svg_icon(object_icon_path(self.name)).pixmap(QSize(24, 24), scale)
        # Ícone colorido em todos os temas (antes, só no Grafite).
        ink, tile = insert_colors('signature' if self.name == 'organogram' else self.name)
        with QPainter(symbol) as painter:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            painter.fillRect(symbol.rect(), ink)
        self.icon.setStyleSheet(f'background: {tile.name()}; border-radius: 9px;')
        self.icon.setPixmap(symbol)
        glyph = 'chevron-down' if self.menu else 'plus'
        self.action.setPixmap(themed_svg_icon(navigation_icon_path(glyph), 'muted').pixmap(
            QSize(18, 18), scale))
