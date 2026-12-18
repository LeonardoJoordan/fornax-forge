"""Campos numéricos sem setas continuam mostrando o valor (Qt 6.11.3)."""
import os
import re
import sys
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QHBoxLayout, QWidget

from core.spinbox_buttons import hide_spin_buttons
from core.themes import theme_manager, themed_style


class SpinBoxButtonsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def build(self):
        from features.editor.frontend import STYLE
        host = QWidget()
        themed_style(host, STYLE)
        layout = QHBoxLayout(host)
        spin = QDoubleSpinBox()
        spin.setValue(12.5)
        hide_spin_buttons(spin)
        themed_style(spin, 'padding: 0;')
        spin.setFixedWidth(60)
        layout.addWidget(spin)
        host.show()
        self.app.processEvents()
        self.addCleanup(host.deleteLater)
        return spin

    def test_value_area_keeps_its_width(self):
        spin = self.build()
        self.assertGreater(spin.lineEdit().width(), 30)
        self.assertEqual(spin.lineEdit().text(), spin.textFromValue(12.5))

    def test_theme_change_keeps_buttons_hidden(self):
        spin = self.build()
        manager = theme_manager()
        original = manager.theme_id
        try:
            for theme_id in ('light', 'carbon'):
                manager.select(theme_id)
                self.app.processEvents()
                self.assertGreater(spin.lineEdit().width(), 30, theme_id)
        finally:
            manager.select(original)

    def test_code_does_not_use_no_buttons_directly(self):
        offenders = []
        for folder in ('core', 'features'):
            for path in (ROOT / folder).rglob('*.py'):
                if path.name == 'spinbox_buttons.py':
                    continue
                if re.search(r'ButtonSymbols\.NoButtons', path.read_text(encoding='utf-8')):
                    offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [], 'Use core.spinbox_buttons.hide_spin_buttons')


if __name__ == '__main__':
    unittest.main()
