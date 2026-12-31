"""Sobre o FORNAX Forge: o que é o programa, de onde vem o nome e quem o fez.

A história do nome e da ideia foi escrita pelo autor: não resumir nem reescrever.
À esquerda ficam a identidade e os créditos; à direita, a história. Quando a tela
é baixa demais, só a história rola, e o botão continua à vista.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from core.branding import APP_DISPLAY_NAME
from core.dialog_buttons import style_dialog_button_box
from core.i18n import tr
from core.resources import app_icon_path
from core.themes import graphite_sheet, themed_style
from core.version import APP_VERSION

_STYLE = """
QDialog, QScrollArea, QWidget#aboutStory { background: @surface@; border: none; }
QLabel { background: transparent; color: @text@; font-size: 13px; }
QFrame#aboutSide { background: @panel@; border: none; border-right: 1px solid @border@; }
QLabel#aboutProduct { font-size: 20px; font-weight: 700; }
QLabel#aboutHint, QLabel#aboutCredit { color: @muted@; font-size: 12px; }
QLabel#aboutTitle { color: @accent@; font-size: 20px; font-weight: 700; }
QLabel#aboutClosing { font-size: 14px; font-weight: 600; font-style: italic; }
QFrame#aboutLine { background: @border@; border: none; }
"""
_WIDTH = 920
_SIDE = 224
_ICON = 96
# Do menor para o maior: entre parágrafos, do título ao texto, entre as partes.
_PARAGRAPH_GAP, _TITLE_GAP, _SECTION_GAP = 9, 15, 30
_BAR_ROOM = 14  # a barra de rolagem corre aqui, sem encostar no texto


def about_story():
    """Cada parte da história: o título e os parágrafos."""
    return (
        (tr('O nome'), (
            tr('O nome nasceu no céu.'),
            tr('Entre as estrelas do hemisfério sul, há uma discreta constelação chamada Fornax, a '
               'Fornalha. Seu nome evoca o fogo e sua antiga relação com a capacidade humana de '
               'transformar a matéria.'),
            tr('A ela se uniu Forge, a forja, onde a matéria bruta ganha forma pelas mãos de quem '
               'cria.'),
            tr('Da união entre as estrelas e o ofício de criar, nasceu o FORNAX Forge.'),
        )),
        (tr('A ideia'), (
            tr('Há algo de especial em receber um convite que traz o nosso nome, um cartão escrito '
               'para nós ou um diploma que carrega a história de uma conquista.'),
            tr('Para quem cria, entretanto, existe uma distância considerável entre fazer algo '
               'especial para uma pessoa e fazê-lo para centenas delas.'),
            tr('Foi para encurtar essa distância que o FORNAX nasceu.'),
            tr('Aqui, a criatividade pertence a você. Cada escolha, cada detalhe e cada traço dão '
               'forma à sua ideia. Ao FORNAX cabe o trabalho da repetição, preservando, em cada '
               'exemplar, aquilo que o torna único.'),
            tr('Porque, para quem recebe, pouco importa se aquele foi o primeiro ou o milésimo a ser '
               'produzido.'),
            tr('O que importa é que foi feito para ele.'),
        )),
    )


def about_credits():
    return (
        tr('Desenvolvido por Leonardo Joordan Belisário Lima da Silva.'),
        tr('Licenciado sob a GNU GPL v3 exclusivamente.'),
        tr('Interface desenvolvida com <a href="https://www.qt.io/qt-for-python">Qt for Python (PySide6)</a>.'),
    )


def _label(text, name, alignment=Qt.AlignmentFlag.AlignLeft):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    label.setAlignment(alignment | Qt.AlignmentFlag.AlignTop)
    label.setOpenExternalLinks(True)
    return label


def _paragraph(text):
    return _label(f'<p style="line-height:135%" align="justify">{text}</p>', 'aboutText')


def _line():
    line = QFrame()
    line.setObjectName('aboutLine')
    line.setFixedHeight(1)
    return line


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('aboutDialog')
        self.setWindowTitle(tr('Sobre o FORNAX Forge'))
        themed_style(self, graphite_sheet(_STYLE))
        columns = QHBoxLayout(self)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(0)
        columns.addWidget(self._build_side())
        self.right = QVBoxLayout()
        self.right.setContentsMargins(34, 26, 34 - _BAR_ROOM, 22)
        self.right.setSpacing(18)
        columns.addLayout(self.right, 1)

        self.area = QScrollArea()
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.story = self._build_story()
        self.area.setWidget(self.story)
        # A altura vem de _fit; sem isto, a área pediria mais do que cabe na tela.
        self.area.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.area.setMinimumHeight(120)
        self.right.addWidget(self.area, 1)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        self.buttons.accepted.connect(self.accept)
        style_dialog_button_box(self.buttons)
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, _BAR_ROOM, 0)
        footer.addWidget(self.buttons)
        self.right.addLayout(footer)
        self._fit()

    def _build_side(self):
        side = QFrame()
        side.setObjectName('aboutSide')
        side.setFixedWidth(_SIDE)
        layout = QVBoxLayout(side)
        layout.setContentsMargins(22, 30, 22, 24)
        layout.setSpacing(0)
        center = Qt.AlignmentFlag.AlignHCenter
        icon = QLabel()
        icon.setFixedSize(_ICON, _ICON)
        icon.setPixmap(QIcon(str(app_icon_path(256))).pixmap(icon.size(), self.devicePixelRatioF()))
        layout.addWidget(icon, 0, center)
        layout.addSpacing(16)
        layout.addWidget(_label(APP_DISPLAY_NAME, 'aboutProduct', center))
        layout.addSpacing(6)
        layout.addWidget(_label(tr('Geração de material personalizado em lote.'), 'aboutHint', center))
        layout.addSpacing(10)
        self.version = _label(tr('Versão {version}').format(version=APP_VERSION), 'aboutHint', center)
        layout.addWidget(self.version)
        layout.addStretch(1)
        layout.addSpacing(20)
        layout.addWidget(_line())
        self.credits = [_label(text, 'aboutCredit') for text in about_credits()]
        for credit in self.credits:
            layout.addSpacing(12)
            layout.addWidget(credit)
        return side

    def _build_story(self):
        story = QWidget()
        story.setObjectName('aboutStory')
        layout = QVBoxLayout(story)
        layout.setContentsMargins(0, 0, _BAR_ROOM, 0)
        layout.setSpacing(0)
        for number, (title, paragraphs) in enumerate(about_story()):
            if number:
                layout.addSpacing(_SECTION_GAP)
            layout.addWidget(_label(title, 'aboutTitle'))
            for position, text in enumerate(paragraphs):
                layout.addSpacing(_PARAGRAPH_GAP if position else _TITLE_GAP)
                layout.addWidget(_paragraph(text))
        layout.addSpacing(_SECTION_GAP - 8)
        layout.addWidget(_line())
        layout.addSpacing(_SECTION_GAP - 12)
        layout.addWidget(_label(
            tr('Crie uma vez. Personalize para muitos. Faça cada um se sentir único.'), 'aboutClosing',
            Qt.AlignmentFlag.AlignHCenter))
        layout.addStretch(1)
        return story

    def _fit(self):
        """A janela tem a altura do texto, até o limite da tela."""
        self.ensurePolished()
        for label in self.findChildren(QLabel):
            label.ensurePolished()
        screen = self.screen().availableGeometry()
        width = min(_WIDTH, screen.width() - 40)
        margins = self.right.contentsMargins()
        story = self.story.layout().totalHeightForWidth(
            width - _SIDE - margins.left() - margins.right())
        # O rodapé só refaz a conta dele ao aparecer; o botão já tem a altura final.
        button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        around = margins.top() + margins.bottom() + self.right.spacing() + button.height()
        self.resize(width, min(around + story, screen.height() - 60))


def show_about(parent):
    dialog = AboutDialog(parent)
    dialog.exec()
    dialog.deleteLater()
