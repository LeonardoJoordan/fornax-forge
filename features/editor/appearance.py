"""Identidade visual do editor. A biblioteca e as cores dos modelos são independentes."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from core.branding import APP_DISPLAY_NAME
from core.resources import app_icon_path, navigation_icon_path, object_icon_path
from core.theme_icons import themed_svg_icon
from core.themes import theme_manager


# O cobre vem do fogo da marca. O azul continua identificando a seleção e
# os controles ativos, inclusive no desenho. Estes papéis são locais ao QSS.
_GRAPHITE = {
    'surface': '#20232B', 'window': '#171A20', 'panel': '#191C23',
    'button': '#2D323D', 'hover': '#383F4C', 'field': '#15181F',
    'border': '#333944', 'border_strong': '#636F83', 'disabled': '#80899A',
    'text': '#F2F4F8', 'muted': '#B1BBCB', 'selection': '#263F59',
    'scroll_track': '#1B1E25', 'scroll_handle': '#414955',
}

_GRAPHITE_DETAILS = """
QLabel#forgeName { color: #FFAC68; }
QFrame#compact, QLineEdit, QAbstractSpinBox, QComboBox, QTextEdit { border-color: transparent; }
QFrame#compact:hover, QComboBox:hover, QLineEdit:hover { border-color: #596374; }
QFrame#compact[focused="true"], QPushButton[insertAction="true"]:focus,
QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus, QTextEdit:focus {
 border-color: #78B8FA;
}
QFrame#saveButtonGroup { background: #FF9E54; border-color: #FF9E54; }
QFrame#saveButtonGroup QPushButton#saveMain { background: #FF9E54; color: #24180F; }
QFrame#saveButtonGroup QPushButton#saveMain:hover { background: #FFB477; }
QFrame#saveButtonGroup QPushButton#saveSecurity {
 background: #39312D; border: none;
}
QFrame#saveButtonGroup QPushButton#saveSecurity:hover { background: #63412A; }
QPushButton#section:checked { border-left-color: #FF9E54; background: #292E38; }
QPushButton#section:checked:hover { background: #363B46; }
"""

# Cor, fundo do ícone. Mantém a associação visual com a mesma ferramenta
# quando Assinatura dá lugar a Quadro.
_INSERT_COLORS = {
    'text': ('#FFB06A', '#46362E'),
    'shapes': ('#BAABFF', '#393451'),
    'image': ('#6CDAC7', '#213F40'),
    'signature': ('#87BFFF', '#273C56'),
}


def editor_sheet(template):
    """Prepara as duas versões uma única vez, antes de o Qt aplicar o tema."""
    graphite = template
    for role, color in _GRAPHITE.items():
        graphite = graphite.replace(f'@{role}@', color)
    graphite += _GRAPHITE_DETAILS
    return lambda theme_id: graphite if theme_id == 'graphite' else template


def paint_paper_shadow(painter, page, exposed):
    """Contorno em coordenadas da tela, sem imagem intermediária ou item na cena."""
    if page is None or page.contains(exposed) or theme_manager().theme_id != 'graphite':
        return
    painter.save()
    sheet = painter.worldTransform().mapRect(page)
    painter.resetTransform()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    # Contornos concêntricos de baixa opacidade, com peso maior sob a folha.
    for spread, alpha in ((14, 6), (10, 10), (7, 15), (4, 24), (2, 36)):
        painter.setPen(QPen(QColor(0, 0, 0, alpha), spread * 2))
        painter.drawRect(sheet.translated(0, spread * .3))
    painter.restore()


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
        if theme_manager().theme_id == 'graphite':
            key = 'signature' if self.name == 'organogram' else self.name
            ink, tile = _INSERT_COLORS[key]
            with QPainter(symbol) as painter:
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
                painter.fillRect(symbol.rect(), QColor(ink))
            self.icon.setStyleSheet(f'background: {tile}; border-radius: 9px;')
        else:
            self.icon.setStyleSheet('')
        self.icon.setPixmap(symbol)
        glyph = 'chevron-down' if self.menu else 'plus'
        self.action.setPixmap(themed_svg_icon(navigation_icon_path(glyph), 'muted').pixmap(
            QSize(18, 18), scale))
