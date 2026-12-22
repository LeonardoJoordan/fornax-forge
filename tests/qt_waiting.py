"""Esperas curtas para o que só a janela real tem: menus e área de transferência."""
import time

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


def wait_until(condition, milliseconds=2000):
    """Atende o Qt até a condição valer; devolve se ela valeu no prazo."""
    limit = time.monotonic() + milliseconds / 1000
    while not condition():
        if time.monotonic() >= limit:
            return False
        QTest.qWait(10)
    return True


def copy_text(text):
    """Copia o texto, repetindo enquanto outro programa usa a área de transferência.

    O histórico do Windows (Win+V) lê cada cópia. Uma cópia feita nesse
    instante, comum entre testes seguidos, é recusada (0x800401d0), e o Qt não
    tenta de novo.
    """
    clipboard = QApplication.clipboard()

    def copied():
        if clipboard.text() == text:
            return True
        clipboard.setText(text)
        return clipboard.text() == text

    clipboard.setText(text)
    if not wait_until(copied, 5000):
        raise AssertionError('a área de transferência continuou ocupada por outro programa')
