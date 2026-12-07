"""Seleção de cores com a mesma janela Qt e ações em todas as plataformas."""
from PySide6.QtCore import Qt, QCoreApplication
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QDialog, QLabel, QPushButton

from core.dialog_buttons import style_standard_dialog_later
from core.i18n import tr

RECENT_COLORS_KEY = 'ui/recent_colors'
RECENT_COLORS_LIMIT = 16  # Número de quadros de "Cores personalizadas" do Qt.


def _settings():
    from core.settings import get_app_settings
    return get_app_settings()


def recent_colors():
    """Cores escolhidas por último, da mais recente para a mais antiga."""
    value = _settings().value(RECENT_COLORS_KEY, []) or []
    if isinstance(value, str):
        value = [value]
    colors = []
    for name in value:
        color = QColor(str(name))
        if color.isValid() and color.name(QColor.NameFormat.HexArgb) not in colors:
            colors.append(color.name(QColor.NameFormat.HexArgb))
    return colors[:RECENT_COLORS_LIMIT]


def remember_color(color):
    name = QColor(color).name(QColor.NameFormat.HexArgb)
    colors = [name] + [value for value in recent_colors() if value != name]
    _settings().setValue(RECENT_COLORS_KEY, colors[:RECENT_COLORS_LIMIT])


def _show_recent_colors():
    # Os quadros de "Cores personalizadas" passam a mostrar as cores recentes.
    colors = recent_colors()
    for index in range(QColorDialog.customCount()):
        QColorDialog.setCustomColor(
            index, QColor(colors[index]) if index < len(colors) else QColor(Qt.GlobalColor.white))


def _present_recent_colors(dialog):
    """A área "Cores personalizadas" do Qt vira "Cores recentes".

    O botão de adicionar manualmente sai: a lista é refeita a cada escolha.
    """
    custom = QCoreApplication.translate('QColorDialog', '&Custom colors')
    add = QCoreApplication.translate('QColorDialog', '&Add to Custom Colors')
    for label in dialog.findChildren(QLabel):
        if label.text() == custom:
            label.setText(tr('Cores &recentes'))
    for button in dialog.findChildren(QPushButton):
        if button.text() == add:
            button.hide()


def get_color(initial=None, parent=None, title=None):
    _show_recent_colors()
    dialog = QColorDialog(QColor(Qt.GlobalColor.white) if initial is None else initial, parent)
    dialog.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
    dialog.setWindowTitle(tr('Cor') if title is None else title)
    _present_recent_colors(dialog)
    style_standard_dialog_later(dialog)
    try:
        if dialog.exec() == QDialog.DialogCode.Accepted:
            color = dialog.selectedColor()
            if color.isValid():
                remember_color(color)
            return color
        return QColor()
    finally:
        dialog.deleteLater()
