"""Barra superior do editor: quebra em linhas em vez de rolar."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

from PySide6.QtWidgets import QScrollArea

from core.control_sizes import EDITOR_FIELD
from features.editor.toolbar_flow import BREAK_PROPERTY
import test_editor_performance_contracts as contracts


class EditorToolbarWrapTest(unittest.TestCase):
    setUpClass = classmethod(contracts.PerformanceContractsTest.setUpClass.__func__)
    setUp = contracts.PerformanceContractsTest.setUp
    editor = contracts.PerformanceContractsTest.editor

    def placed(self, bar):
        """Controles na área da barra (separadores ocultos ficam fora dela)."""
        return [child for child in bar.children()
                if child.isWidgetType() and child.isVisible()
                and bar.rect().intersects(child.geometry())]

    def test_toolbar_wraps_between_groups_instead_of_scrolling(self):
        w = self.editor('simple', 1)
        w.show()
        bar = w.editor_toolbar
        self.assertNotIsInstance(bar.parentWidget(), QScrollArea)
        heights = {}
        for width in (1900, 1366, 1280, 1100, 640):
            w.resize(width, 800)
            self.app.processEvents()
            heights[width] = bar.height()
            placed = self.placed(bar)
            for index, first in enumerate(placed):
                self.assertTrue(bar.rect().contains(first.geometry()), (width, first))
                for second in placed[index + 1:]:
                    self.assertFalse(first.geometry().intersects(second.geometry()), (width, first, second))
            # Nenhuma linha começa ou termina com um separador.
            rows = {}
            for child in placed:
                rows.setdefault(child.geometry().center().y() // 40, []).append(child)
            for row in rows.values():
                row.sort(key=lambda child: child.x())
                self.assertFalse(row[0].property(BREAK_PROPERTY), width)
                self.assertFalse(row[-1].property(BREAK_PROPERTY), width)
        self.assertEqual(heights[1900], EDITOR_FIELD + 24)  # Uma linha.
        self.assertEqual(heights[1366], heights[1900])
        self.assertEqual(heights[1280], heights[1900])
        self.assertGreater(heights[1100], heights[1900])
        self.assertGreater(heights[640], heights[1100])
        # X e Y continuam lado a lado, no mesmo grupo.
        x_field, y_field = w.spin_pos_x.parentWidget(), w.spin_pos_y.parentWidget()
        self.assertEqual(x_field.mapTo(bar, x_field.rect().center()).y(),
                         y_field.mapTo(bar, y_field.rect().center()).y())


if __name__ == '__main__':
    unittest.main()
