"""Imagens dos modelos decodificadas sem QBuffer do Python (core/image_bytes.py)."""
import os
import struct
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter
from PySide6.QtWidgets import QApplication

from core.image_bytes import decode_image_bytes, jpeg_orientation


def encoded(image, fmt):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, fmt, 100)
    buffer.close()
    return bytes(data)


def with_orientation(jpeg, orientation, order=b"MM"):
    pack = ">" if order == b"MM" else "<"
    tiff = (order + struct.pack(pack + "HI", 42, 8) + struct.pack(pack + "H", 1)
            + struct.pack(pack + "HHI", 0x0112, 3, 1) + struct.pack(pack + "H", orientation)
            + b"\x00\x00" + struct.pack(pack + "I", 0))
    app1 = b"Exif\x00\x00" + tiff
    return jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + jpeg[2:]


class ImageBytesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        image = QImage(40, 20, QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        painter = QPainter(image)
        painter.fillRect(0, 0, 10, 5, QColor("red"))
        painter.fillRect(30, 15, 10, 5, QColor("blue"))
        painter.end()
        cls.image = image
        cls.jpeg = encoded(image, "JPEG")

    def test_every_exif_orientation_matches_qt(self):
        for order in (b"MM", b"II"):
            for orientation in range(1, 9):
                data = with_orientation(self.jpeg, orientation, order)
                self.assertEqual(jpeg_orientation(data), orientation)
                source = QByteArray(data)
                buffer = QBuffer(source)
                buffer.open(QIODevice.OpenModeFlag.ReadOnly)
                reader = QImageReader(buffer)
                reader.setAutoTransform(True)
                expected = reader.read().convertToFormat(QImage.Format.Format_RGB32)
                actual = decode_image_bytes(data).convertToFormat(QImage.Format.Format_RGB32)
                self.assertEqual(actual, expected, (order, orientation))

    def test_png_without_exif_and_invalid_data(self):
        self.assertEqual(jpeg_orientation(self.jpeg), 1)
        png = decode_image_bytes(encoded(self.image, "PNG"))
        self.assertEqual(png.convertToFormat(QImage.Format.Format_RGB32), self.image)
        self.assertTrue(decode_image_bytes(b"isto nao e imagem").isNull())
        self.assertTrue(decode_image_bytes(None).isNull())
        self.assertEqual(jpeg_orientation(b"\xff\xd8\xff\xe1\x00"), 1)

    def test_model_images_do_not_use_a_python_buffer(self):
        # Um QBuffer do Python faz a leitura voltar ao Python segurando uma
        # trava do Qt; com outra thread gravando PDF, a geração parava.
        from unittest.mock import patch
        from features.generator.renderer import NativeRenderer
        renderer = NativeRenderer({"canvas_size": {"w": 100, "h": 100}},
                                  asset_provider=lambda _path: with_orientation(self.jpeg, 6))
        with patch("PySide6.QtCore.QBuffer", side_effect=AssertionError("QBuffer do Python")):
            image = renderer._get_image("assets/foto.jpg")
        self.assertEqual((image.width(), image.height()), (20, 40))


if __name__ == "__main__":
    unittest.main()
