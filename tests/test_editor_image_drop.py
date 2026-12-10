"""Arrastar imagens do computador e soltar no canvas."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QImage
from PySide6.QtWidgets import QApplication

from features.editor.canvas_items import ImageItem, mm_to_px
from features.editor.image_drop import dropped_image_paths
import test_editor_performance_contracts as contracts


def image_file(folder, name, size=(120, 80)):
    image = QImage(*size, QImage.Format.Format_RGB32)
    image.fill(QColor('#3366aa'))
    path = Path(folder) / name
    image.save(str(path))
    return path


class EditorImageDropTest(unittest.TestCase):
    setUpClass = classmethod(contracts.PerformanceContractsTest.setUpClass.__func__)
    setUp = contracts.PerformanceContractsTest.setUp
    editor = contracts.PerformanceContractsTest.editor

    def images(self, w):
        return [item for item in w.scene.items() if type(item) is ImageItem]

    def drag(self, w, urls, point):
        mime = QMimeData()
        mime.setUrls(urls)
        viewport = w.view.viewport()
        enter = QDragEnterEvent(point, Qt.DropAction.CopyAction, mime,
                                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(viewport, enter)
        if not enter.isAccepted():
            return False
        drop = QDropEvent(QPointF(point), Qt.DropAction.CopyAction, mime,
                          Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(viewport, drop)
        self.app.processEvents()
        return drop.isAccepted()

    def test_dropped_files_become_new_images_where_released(self):
        w = self.editor('simple', 1)
        w.show()
        self.app.processEvents()
        with TemporaryDirectory() as folder:
            first = image_file(folder, 'brasao.png')
            second = image_file(folder, 'foto.JPG')
            point = w.view.viewport().rect().center() + QPoint(40, 30)
            before = len(self.images(w))
            index = w.history._current_index
            self.assertTrue(self.drag(w, [QUrl.fromLocalFile(str(first)), QUrl.fromLocalFile(str(second))], point))
            added = sorted(self.images(w), key=lambda i: i.zValue())[before:]
            self.assertEqual(len(self.images(w)), before + 2)
            target = w.view.mapToScene(point)
            centers = sorted((item.sceneBoundingRect().center() for item in added), key=lambda p: p.x())
            self.assertAlmostEqual(centers[0].x(), target.x(), delta=1)
            self.assertAlmostEqual(centers[0].y(), target.y(), delta=1)
            self.assertAlmostEqual(centers[1].x() - centers[0].x(), mm_to_px(5), delta=1)
            self.assertEqual({item.custom_name for item in added}, {'brasao', 'foto'})
            self.assertTrue(all(item.isSelected() for item in added))
            # Um passo no desfazer para o arraste inteiro.
            self.assertEqual(w.history._current_index, index + 1)

            # Soltar sobre uma imagem cria outra; não substitui.
            on_top = w.view.mapFromScene(centers[0])
            self.assertTrue(self.drag(w, [QUrl.fromLocalFile(str(first))], on_top))
            self.assertEqual(len(self.images(w)), before + 3)

    def test_internet_addresses_and_other_files_are_refused(self):
        w = self.editor('simple', 1)
        w.show()
        self.app.processEvents()
        with TemporaryDirectory() as folder:
            text = Path(folder) / 'notas.txt'
            text.write_text('não é imagem', encoding='utf-8')
            fake = Path(folder) / 'falsa.png'
            fake.write_text('também não', encoding='utf-8')
            point = w.view.viewport().rect().center()
            before = len(self.images(w))
            for urls in ([QUrl('https://exemplo.org/foto.png')], [QUrl.fromLocalFile(str(text))],
                         [QUrl.fromLocalFile(str(fake))]):
                with self.subTest(urls=urls):
                    mime = QMimeData()
                    mime.setUrls(urls)
                    self.assertEqual(dropped_image_paths(mime), [])
                    self.drag(w, urls, point)
                    self.assertEqual(len(self.images(w)), before)


if __name__ == '__main__':
    unittest.main()
