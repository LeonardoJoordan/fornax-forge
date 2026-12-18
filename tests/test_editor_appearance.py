"""Legibilidade, atalhos de criação e apresentação do editor Grafite."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel
from core.starter_templates import model_from_starter, starter_catalog
from core.themes import contrast_ratio, theme_manager
from features.editor.appearance import insert_colors
from features.editor.canvas_items import DesignerBox
import test_editor_performance_contracts as contracts


class EditorAppearanceTest(unittest.TestCase):
    setUpClass = classmethod(contracts.PerformanceContractsTest.setUpClass.__func__)
    editor = contracts.PerformanceContractsTest.editor

    def setUp(self):
        contracts.PerformanceContractsTest.setUp(self)
        self.addCleanup(theme_manager().select, theme_manager().theme_id)
        theme_manager().select('graphite')

    def settle(self):
        for _ in range(6):
            self.app.processEvents()

    def test_wide_toggles_get_the_light_from_their_block(self):
        # "Habilitar link", "Habilitar sombra" e afins: a faixa em volta tem a
        # altura do botão e cortaria a luz; quem a desenha é o bloco. Um efeito
        # próprio no botão (a opacidade antiga do link) o deixaria em branco.
        w = self.editor('simple', 1)
        panel = w.caixa_texto_panel
        for button in (panel.chk_link, panel.btn_restore,
                       w.text_shadow_controls.enabled, w.object_shadow_controls.enabled):
            with self.subTest(button=button.text()):
                self.assertIsNone(button.graphicsEffect())
                light = getattr(button, '_fornax_hosted_light', None)
                self.assertIsNotNone(light)
                self.assertIsNot(light.host.parent(), button.parentWidget())
        panel._set_widget_available(panel.chk_link, False)
        self.assertIsNone(panel.chk_link.graphicsEffect())
        self.assertFalse(panel.chk_link.isEnabled())

    def test_creation_labels_are_legible_and_clicks_reach_the_button(self):
        w = self.editor('simple', 1)
        w.resize(1280, 720)
        w.show()
        self.settle()
        for theme in ('graphite', 'light', 'rose', 'carbon', 'graphite'):
            theme_manager().select(theme)
            self.settle()
            for button in (w.btn_add, w.btn_elements, w.btn_add_img, w.btn_add_sig):
                self.assertGreaterEqual(button.height(), 50)
                self.assertTrue(button.accessibleName())
                for label in button.findChildren(QLabel):
                    self.assertTrue(label.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
                    self.assertTrue(button.rect().contains(label.geometry()))
                    self.assertGreaterEqual(label.width(), label.sizeHint().width())
                    self.assertGreaterEqual(label.height(), label.sizeHint().height())
                # Ícone colorido em todos os temas, legível sobre o fundo dele.
                tile = button.layout().icon
                self.assertIn('background', tile.styleSheet())
            for key in ('text', 'shapes', 'image', 'signature'):
                ink, background = insert_colors(key)
                self.assertGreaterEqual(contrast_ratio(ink.name(), background.name()), 3, (theme, key))

    def test_pages_zoom_and_save_do_not_overlap_in_narrow_windows(self):
        w = self.editor('simple', 1)
        w.show()
        footer = w._footer_save_alignment
        for pages in (1, 2):
            if pages == 2:
                w.add_model_page()
            for width in (1366, 1024, 800, 640):
                w.resize(width, 768)
                self.settle()
                controls = (footer.pages, footer.zoom, footer.button)
                for control in controls:
                    self.assertTrue(footer.footer_bar.rect().contains(control.geometry()), (width, pages))
                for a, b in zip(controls, controls[1:]):
                    self.assertLess(a.geometry().right(), b.x(), (width, pages))

    def test_empty_hint_is_not_a_field_and_follows_the_list(self):
        w = self.editor('simple', 1)
        hint = w.findChild(QLabel, 'emptyFields')
        fields = w.lst_placeholders
        fields.clear()
        self.assertFalse(hint.isHidden())
        self.assertIn('{nome}', hint.text())
        self.assertEqual(fields.count(), 0)
        fields.addItems(['cargo', 'nome'])
        self.assertTrue(hint.isHidden())
        self.assertFalse(fields.isHidden())
        self.assertEqual([fields.item(i).text() for i in range(2)], ['cargo', 'nome'])
        fields.takeItem(1)
        fields.takeItem(0)
        self.assertFalse(hint.isHidden())

    def test_floating_bar_avoids_the_header_until_manually_docked(self):
        w = self.editor('simple', 1)
        template = next(t for t in starter_catalog('model') if t.id == 'personnel')
        w.load_starter_document(*model_from_starter(template))
        w.resize(1366, 768)
        w.show()
        self.settle()
        boxes = [b for b in w.scene.items() if isinstance(b, DesignerBox)]
        box = next(b for b in boxes if b.text_item.toPlainText() == '{nome}')
        box.setSelected(True)
        self.settle()
        bar = w.object_floating_bar
        self.assertTrue(bar.isVisible())
        normal = bar.geometry()
        for b in boxes:
            self.assertFalse(normal.intersects(w.view.mapFromScene(b.sceneBoundingRect()).boundingRect()))
        bar.toggle_collapsed()
        self.assertEqual(bar.geometry().topRight(), normal.topRight())
        bar.toggle_collapsed()
        bar._user_docked = True
        bar.reposition()
        available = bar.parentWidget().rect().adjusted(8, 8, -8, -8)
        self.assertEqual(bar.geometry(), bar.dock_geometries(bar.target_rectangle(box), available)['top'])


if __name__ == '__main__':
    unittest.main()
