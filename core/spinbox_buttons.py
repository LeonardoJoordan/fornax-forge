"""Campos numéricos sem as setinhas de aumentar/diminuir.

No Qt 6.11.3, um QAbstractSpinBox com folha de estilo e
``ButtonSymbols.NoButtons`` recebe uma área de texto de 1 px: o valor existe,
mas não aparece. No Qt 6.11.0 isso não acontecia. Para não depender da
versão, as setas continuam ligadas e são escondidas pelo estilo do próprio
campo, com largura zero. Teclado e roda do mouse seguem funcionando.
"""
from PySide6.QtWidgets import QAbstractSpinBox

HIDDEN_BUTTONS_STYLE = (
    'QAbstractSpinBox::up-button, QAbstractSpinBox::down-button '
    '{ width: 0px; border: none; background: transparent; } '
    'QAbstractSpinBox::up-arrow, QAbstractSpinBox::down-arrow '
    '{ image: none; width: 0px; height: 0px; }'
)


def hide_spin_buttons(spin):
    """Esconde as setas. Se o campo usar themed_style depois, a regra é
    reaplicada automaticamente (ver ThemeManager._widget_style)."""
    spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.UpDownArrows)
    spin.setProperty('hiddenSpinButtons', True)
    style = spin.styleSheet()
    if HIDDEN_BUTTONS_STYLE not in style:
        spin.setStyleSheet((style + ' ' if style else '') + HIDDEN_BUTTONS_STYLE)
