"""Padrão visual portátil para ações de aceitar e cancelar em diálogos."""

from functools import wraps

from PySide6.QtCore import QEvent, QObject, QSize, QTimer, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout, QFrame, QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QLabel, QSpacerItem, QSizePolicy,
)

from core.backlight import install_backlight, install_primary_light
from core.macos import IS_MACOS
from core.resources import state_icon_path
from core.theme_icons import themed_svg_icon
from core.themes import graphite_sheet, keep_fixed_size, themed_style, theme_manager
from core.i18n import tr


_FORM = """
QDialog { background: @surface@; color: @text@; }
QLabel { background: transparent; color: @text@; font-size: 13px; }
QFrame#dialogHeader { background: transparent; border-bottom: 1px solid @border@; }
QLabel#dialogMark { background: @selection@; border-radius: 9px; }
QLabel#dialogTitle { font-size: 17px; font-weight: 600; }
QLabel#dialogHint { color: @muted@; font-size: 12px; }
QLabel#dialogNote { background: @panel@; color: @muted@; padding: 10px 12px;
    border-radius: 6px; font-size: 12px; }
QLineEdit, QComboBox, QAbstractSpinBox {
    background: @field@; color: @text@; border: 1px solid @border@;
    padding: 6px 9px; min-height: 20px; border-radius: 6px; font-size: 13px;
    selection-background-color: @selection@;
}
QSpinBox, QDoubleSpinBox { padding: 5px 24px 5px 9px; }
QAbstractSpinBox QLineEdit { border: none; padding: 0 0 0 7px; min-height: 0; }
QSpinBox::up-button, QDoubleSpinBox::up-button {
    background: @button@; border: none; border-top-right-radius: 6px;
}
QSpinBox::down-button, QDoubleSpinBox::down-button {
    background: @button@; border: none; border-bottom-right-radius: 6px;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover { background: @hover@; }
QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover { border-color: @border_strong@; }
QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus { border-color: @accent@; }
"""

_FORM_GRAPHITE = """
QLabel#dialogMark { background: #294458; }
QLabel#dialogNote { color: #B7D9FF; background: #253547; }
QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus { border-color: #78B8FA; }
"""


class _DialogMark(QLabel):
    def __init__(self, path):
        super().__init__()
        self.setObjectName('dialogMark')
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(34, 34)
        self.icon = themed_svg_icon(path)
        theme_manager().changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.setPixmap(self.icon.pixmap(QSize(21, 21), self.devicePixelRatioF()))


def style_form(dialog, icon_path, width, *, extra='', graphite=''):
    """Cabeçalho e espaçamento dos formulários, sem interferir nos campos."""
    dialog.setMinimumWidth(width)
    layout = dialog.layout()
    layout.setContentsMargins(22, 20, 22, 18)
    layout.setSpacing(14)
    header = QFrame()
    header.setObjectName('dialogHeader')
    row = QHBoxLayout(header)
    row.setContentsMargins(0, 0, 0, 13)
    row.setSpacing(11)
    row.addWidget(_DialogMark(icon_path))
    title = QLabel(dialog.windowTitle())
    title.setTextFormat(Qt.TextFormat.PlainText)
    title.setObjectName('dialogTitle')
    row.addWidget(title, 1)
    if isinstance(layout, QFormLayout):
        layout.insertRow(0, header)
        layout.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.setVerticalSpacing(10)
    else:
        layout.insertWidget(0, header)
    themed_style(dialog, graphite_sheet(_FORM + extra, _FORM_GRAPHITE + graphite))


class _DialogButtonStyleFilter(QObject):
    """Captura também rodapés criados internamente pelos diálogos do Qt."""

    def eventFilter(self, watched, event):
        if isinstance(watched, QMessageBox) and event.type() == QEvent.Type.Polish:
            style_message_layout(watched)
        if (isinstance(watched, QDialogButtonBox)
                and event.type() == QEvent.Type.Show
                and not watched.property("fornaxActionButtonsStyled")):
            watched.setProperty("fornaxActionButtonsStyled", True)
            window = watched.window()
            if isinstance(window, QMessageBox):
                style_message_box(window)
            else:
                style_dialog_button_box(watched)
            _fit_height(window)
        return False


def _fit_height(window):
    """Aumenta a janela se o rodapé não couber depois do estilo.

    A janela calcula a altura antes de os botões ganharem 34 px. Com um texto
    que quebra linha (altura pela largura), o Qt não a corrige sozinho, e os
    botões saíam com a parte de baixo cortada.
    """
    layout = window.layout()
    if layout is None or not window.isWindow():
        return
    layout.activate()
    width = window.width()
    needed = (window.heightForWidth(width) if layout.hasHeightForWidth()
              else window.minimumSizeHint().height())
    if needed > window.height():
        window.resize(width, needed)


_style_filter = None

# No macOS, o Qt descarta o título de toda QMessageBox (as regras da Apple não
# preveem título em alertas), e o cabeçalho do programa saía vazio.
_TITLE_PROPERTY = 'fornaxMessageTitle'
_pending_titles = []
_titles_kept = False


def _keep_message_titles():
    """Guarda os títulos que o Qt descarta no macOS. Não faz nada nos outros."""
    global _titles_kept
    if not IS_MACOS or _titles_kept:
        return
    _titles_kept = True
    set_window_title = QMessageBox.setWindowTitle

    def keep_title(message_box, title):
        message_box.setProperty(_TITLE_PROPERTY, title)
        set_window_title(message_box, title)

    QMessageBox.setWindowTitle = keep_title

    def titled(show):
        # Estas funções criam a janela dentro do Qt; o título espera por ela.
        @wraps(show)
        def wrapper(parent, title, *args, **kwargs):
            _pending_titles.append([title])
            try:
                return show(parent, title, *args, **kwargs)
            finally:
                _pending_titles.pop()
        return staticmethod(wrapper)

    for name in ('information', 'question', 'warning', 'critical'):
        setattr(QMessageBox, name, titled(getattr(QMessageBox, name)))


def _message_title(message_box):
    title = message_box.windowTitle() or message_box.property(_TITLE_PROPERTY)
    if not title and _pending_titles and _pending_titles[-1]:
        title = _pending_titles[-1].pop()
    return title or ''


def style_message_layout(message_box):
    """Reserva uma estrutura comum sem trocar os papéis ou sinais dos botões Qt."""
    if message_box.property('fornaxMessageLayoutStyled'):
        return
    message_box.setProperty('fornaxMessageLayoutStyled', True)
    if (message_box.icon() == QMessageBox.Icon.Critical
            and len(message_box.text()) > 1000):
        full_text = message_box.text()
        first_line = full_text.splitlines()[0]
        message_box.setText(first_line if len(first_line) <= 160 else
                            tr('Não foi possível concluir a operação.'))
        existing = message_box.detailedText()
        message_box.setDetailedText(full_text + ('\n\n' + existing if existing else ''))
    layout = message_box.layout()
    layout.setContentsMargins(24, 20, 24, 20)
    layout.setHorizontalSpacing(16)
    layout.setVerticalSpacing(16)
    # Preservar a grade interna (ícone, mensagem, detalhes e botões).
    entries = []
    while layout.count():
        position = layout.getItemPosition(0)
        entries.append((layout.takeAt(0), position))
    for item, (row, column, rows, columns) in entries:
        layout.addItem(item, row + 1, column, rows, columns)
    heading = QLabel(_message_title(message_box), message_box)
    heading.setObjectName('fornaxMessageTitle')
    heading.setTextFormat(Qt.TextFormat.PlainText)
    heading.setWordWrap(True)
    layout.addWidget(heading, 0, 0, 1, layout.columnCount())
    # Alterar a folha da própria QMessageBox durante Polish recria a grade do Qt.
    themed_style(heading, graphite_sheet("""
        QLabel { background: transparent; color: @text@; font-size: 17px;
            font-weight: 600; padding-bottom: 12px; border-bottom: 1px solid @border@; }
    """))
    screen = message_box.screen()
    available = screen.availableGeometry().width() if screen else 800
    content_width = max(240, min(432, available - 96))
    layout.addItem(QSpacerItem(content_width, 8, QSizePolicy.Policy.Minimum,
                              QSizePolicy.Policy.Minimum), layout.rowCount(), 0,
                   1, layout.columnCount())
    message_box.setMinimumHeight(180)
    for label in message_box.findChildren(QLabel):
        if label.objectName() in ('qt_msgbox_label', 'qt_msgbox_informativelabel'):
            label.setWordWrap(True)
            if label.objectName() == 'qt_msgbox_label' and not message_box.informativeText():
                # O ícone ocupa duas linhas. Centralizar a mensagem ao lado dele.
                icon = message_box.findChild(QLabel, 'qt_msgboxex_icon_label')
                if icon and layout.indexOf(icon) >= 0 and layout.indexOf(label) >= 0:
                    row, column, _, span = layout.getItemPosition(layout.indexOf(label))
                    icon_row, _, rows, _ = layout.getItemPosition(layout.indexOf(icon))
                    if row == icon_row and rows > 1:
                        layout.removeWidget(label)
                        layout.addWidget(label, row, column, rows, span, Qt.AlignmentFlag.AlignVCenter)
            themed_style(label, graphite_sheet(
                'QLabel { background: transparent; color: @text@; font-size: 13px; }'
                if label.objectName() == 'qt_msgbox_label' else
                'QLabel { background: transparent; color: @muted@; font-size: 12px; }'
            ))
    button_box = message_box.findChild(QDialogButtonBox)
    if button_box is not None:
        button_box.setCenterButtons(True)


def install_dialog_button_style(app):
    """Garante o padrão inclusive em QMessageBox.question/getColor nativos."""
    global _style_filter
    if _style_filter is None:
        _style_filter = _DialogButtonStyleFilter(app)
        app.installEventFilter(_style_filter)
        _keep_message_titles()
    return _style_filter


ACCEPT_STYLE = """
QPushButton {
    background: @accent@;
    color: @on_accent@;
    border: 1px solid @accent@;
    border-radius: 5px;
    padding: 0 14px;
    text-align: center;
    font-weight: 600;
}
QPushButton:hover { background: @accent@; border-color: @border_strong@; }
QPushButton:pressed { background: @accent_hover@; border-color: @border_strong@; }
QPushButton:disabled {
    background: @surface@;
    color: @disabled@;
    border-color: @border@;
}
"""

CANCEL_STYLE = """
QPushButton {
    background: @button@;
    color: @text@;
    border: 1px solid @border@;
    border-radius: 5px;
    padding: 0 14px;
    text-align: center;
    font-weight: 600;
}
QPushButton:hover {
    background: @danger_background@;
    color: @on_danger@;
    border-color: @danger@;
}
QPushButton:pressed {
    background: @danger_background@;
    color: @on_danger@;
    border-color: @border_strong@;
}
QPushButton:disabled {
    background: @surface@;
    color: @disabled@;
    border-color: @border@;
}
"""

NEUTRAL_STYLE = """
QPushButton {
    background: @button@;
    color: @text@;
    border: 1px solid @border@;
    border-radius: 5px;
    padding: 0 14px;
    text-align: center;
    font-weight: 600;
}
QPushButton:hover { background: @hover@; border-color: @border_strong@; }
QPushButton:pressed { background: @selection@; border-color: @accent@; }
QPushButton:disabled { background: @surface@; color: @disabled@; border-color: @border@; }
"""


PRIMARY_SHEET = graphite_sheet(ACCEPT_STYLE, """
QPushButton:enabled { background: #D3A64F; border-color: #D3A64F; color: #0E1622; }
QPushButton:enabled:hover, QPushButton:enabled:focus { border-color: #EEF2F7; }
QPushButton:enabled:pressed { background: #C49A45; }
""")
_SECONDARY = graphite_sheet(CANCEL_STYLE, """
QPushButton:enabled:hover { color: #EEF2F7; background: #383F4C; border-color: #636F83; }
QPushButton:enabled:pressed { color: #EEF2F7; background: #284A73; }
QPushButton:enabled:focus { border-color: #78B8FA; }
""")


def style_neutral(button, extra=''):
    """Botão que não confirma nem cancela, com a linha e a luz de foco dos demais."""
    themed_style(button, graphite_sheet(
        NEUTRAL_STYLE + extra, 'QPushButton:enabled:focus { border-color: #78B8FA; }'))
    install_backlight(button, focus='glow_focus')


def style_action_pair(accept_buttons, cancel_buttons):
    """Remove ícones e iguala todos os botões do conjunto."""
    accept_buttons = [button for button in accept_buttons if button is not None]
    cancel_buttons = [button for button in cancel_buttons if button is not None]
    buttons = accept_buttons + cancel_buttons
    if not buttons:
        return

    for button in buttons:
        button.setIcon(QIcon())
        themed_style(
            button,
            PRIMARY_SHEET if button in accept_buttons else _SECONDARY,
        )
        # Cores das bordas de cada estado (ver _GLOWS em core/backlight.py).
        if button in accept_buttons:
            install_primary_light(button)
        else:
            install_backlight(button, active='border_strong', hover='glow_cancel', focus='glow_focus')

    # O cálculo ocorre depois que os textos traduzidos foram aplicados.
    width = max(96, max(button.sizeHint().width() for button in buttons))
    height = max(30, max(button.sizeHint().height() for button in buttons))
    for button in buttons:
        keep_fixed_size(button, width, height)


def style_dialog_button_box(button_box):
    accepts = [
        button_box.button(standard)
        for standard in (
            QDialogButtonBox.StandardButton.Ok,
            QDialogButtonBox.StandardButton.Save,
            QDialogButtonBox.StandardButton.Apply,
            QDialogButtonBox.StandardButton.Yes,
        )
    ]
    cancels = [
        button_box.button(standard)
        for standard in (
            QDialogButtonBox.StandardButton.Cancel,
            QDialogButtonBox.StandardButton.Close,
            QDialogButtonBox.StandardButton.No,
        )
    ]
    style_action_pair(accepts, cancels)



_EQUAL_CHOICES = 'fornaxEqualChoices'


def style_equal_choices(message_box):
    """Nenhuma resposta em dourado: só o foco marca a opção padrão.

    É o padrão da pergunta ao fechar no X, usado também depois de salvar. A marca
    fica na janela porque o estilo é reaplicado quando ela aparece.
    """
    message_box.setProperty(_EQUAL_CHOICES, True)
    style_message_box(message_box)


def style_message_box(message_box):
    """Aplica o padrão depois que todos os botões da QMessageBox existirem."""
    if message_box.property(_EQUAL_CHOICES):
        style_action_pair([], message_box.buttons())
        return
    accept_roles = {
        QMessageBox.ButtonRole.AcceptRole,
        QMessageBox.ButtonRole.YesRole,
        QMessageBox.ButtonRole.ApplyRole,
    }
    cancel_roles = {
        QMessageBox.ButtonRole.RejectRole,
        QMessageBox.ButtonRole.NoRole,
        QMessageBox.ButtonRole.DestructiveRole,
    }
    accepts, cancels = [], []
    for button in message_box.buttons():
        role = message_box.buttonRole(button)
        if role in accept_roles:
            accepts.append(button)
        elif role in cancel_roles:
            cancels.append(button)
    style_action_pair(accepts, cancels)

    # As escolhas adicionais (por exemplo, abrir sem assinaturas) são neutras.
    others = [button for button in message_box.buttons()
              if button not in accepts and button not in cancels]
    for button in others:
        button.setIcon(QIcon())
        style_neutral(button)
    buttons = accepts + cancels + others
    if buttons:
        width = max(96, *(button.sizeHint().width() for button in buttons))
        height = max(30, *(button.sizeHint().height() for button in buttons))
        for button in buttons:
            keep_fixed_size(button, width, height)


def style_standard_dialog_later(dialog):
    """Usado por diálogos Qt que criam o rodapé somente ao serem exibidos."""
    def apply():
        button_box = dialog.findChild(QDialogButtonBox)
        if button_box is not None:
            style_dialog_button_box(button_box)

    QTimer.singleShot(0, apply)


def get_text(parent, title, label, echo=QLineEdit.EchoMode.Normal, text=""):
    """Equivalente portátil a QInputDialog.getText, com ações padronizadas."""
    dialog = QInputDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setLabelText(label)
    dialog.setTextEchoMode(echo)
    dialog.setTextValue(text)
    if echo == QLineEdit.EchoMode.Password:
        dialog.sizeHint()  # O Qt monta o layout do QInputDialog sob demanda.
        style_form(dialog, state_icon_path('lock'), 420)
        dialog.resize(420, dialog.sizeHint().height())
    button_box = dialog.findChild(QDialogButtonBox)
    if button_box is not None:
        style_dialog_button_box(button_box)
    style_standard_dialog_later(dialog)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    value = dialog.textValue()
    if echo == QLineEdit.EchoMode.Password:
        dialog.deleteLater()
    return value, accepted
