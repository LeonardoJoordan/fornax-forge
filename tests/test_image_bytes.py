"""Imagens dos modelos decodificadas sem QBuffer do Python (core/image_bytes.py)."""
import os
import struct
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter
from PySide6.QtWidgets import QApplication

from core.image_bytes import decode_image_bytes, encode_png, jpeg_orientation, raster_size, svg_size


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


    @staticmethod
    def reader_size(data):
        source = QByteArray(data)
        buffer = QBuffer(source)
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        size = QImageReader(buffer).size()
        return size.width(), size.height()

    def test_header_size_matches_qt(self):
        for fmt in ("PNG", "JPEG", "BMP"):
            data = encoded(self.image, fmt)
            self.assertEqual(raster_size(data), (40, 20), fmt)
            self.assertEqual(raster_size(data), self.reader_size(data), fmt)
        # O Qt não grava GIF: um GIF de 1 x 1 pronto.
        gif = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff"
               b"!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")
        self.assertEqual(raster_size(gif), (1, 1))
        self.assertEqual(raster_size(gif), self.reader_size(gif))
        progressive = with_orientation(self.jpeg, 6)
        self.assertEqual(raster_size(progressive), (40, 20))
        self.assertIsNone(raster_size(b"isto nao e imagem"))
        self.assertIsNone(raster_size(b"\x89PNG\r\n\x1a\n"))
        self.assertIsNone(raster_size(b"\xff\xd8\xff\xe0\x00"))
        self.assertIsNone(raster_size(None))

    def test_svg_size_matches_qt(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        samples = [
            b'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="45"/>',
            b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 150"/>',
            (root / "assets/icons/fornax-forge.svg").read_bytes(),
        ]
        for data in samples:
            self.assertEqual(svg_size(data), self.reader_size(data))
        self.assertIsNone(svg_size(b"<svg"))

    def test_png_in_memory_keeps_every_pixel(self):
        image = QImage(7, 3, QImage.Format.Format_ARGB32)
        image.fill(QColor(10, 20, 30, 40))
        image.setPixelColor(6, 2, QColor(250, 0, 0, 255))
        data = encode_png(image)
        decoded = QImage.fromData(data, "PNG")
        self.assertEqual(decoded.convertToFormat(QImage.Format.Format_RGBA8888),
                         image.convertToFormat(QImage.Format.Format_RGBA8888))
        self.assertEqual(encode_png(QImage()), b"")

    def test_model_assets_are_checked_without_a_python_buffer(self):
        # Abrir um modelo examinava cada imagem com QImageReader sobre um
        # QBuffer do Python, o mesmo padrão que travava a geração.
        from unittest.mock import patch
        import core.fornax_container as container
        png = encoded(self.image, "PNG")
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>'
        with patch("PySide6.QtCore.QBuffer", side_effect=AssertionError("QBuffer do Python")), \
                patch("PySide6.QtGui.QImageReader", side_effect=AssertionError("QImageReader")):
            container._validate_image_asset(png, reference="assets/a.png")
            container._validate_image_asset(self.jpeg, reference="assets/a.jpg")
            container._validate_image_asset(svg, reference="assets/a.svg")
            # Outro formato com extensão .png: o Qt decodifica, como antes.
            container._validate_image_asset(encoded(self.image, "BMP"), reference="assets/b.png")
        huge = png[:16] + struct.pack(">II", 40_000, 10) + png[24:]
        with self.assertRaises(container.FornaxLimitError):
            container._validate_image_asset(huge, reference="assets/huge.png")
        many = png[:16] + struct.pack(">II", 10_000, 10_000) + png[24:]
        with self.assertRaises(container.FornaxLimitError):
            container._validate_image_asset(many, reference="assets/many.png")
        with self.assertRaises(container.FornaxFormatError):
            container._validate_image_asset(b"isto nao e imagem", reference="assets/x.png")
        with self.assertRaises(container.FornaxFormatError):
            container._validate_image_asset(b"<svg", reference="assets/x.svg")

    def test_screen_capture_does_not_use_a_python_buffer(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from PySide6.QtGui import QPixmap
        from features.workspace.live_control import LiveControlServer
        pixmap = QPixmap.fromImage(self.image)
        window = SimpleNamespace(grab=lambda: pixmap)
        server = SimpleNamespace(window=window, _hidden=lambda _request: False,
                                 _image_reply=LiveControlServer._image_reply)
        with patch("PySide6.QtCore.QBuffer", side_effect=AssertionError("QBuffer do Python")):
            result = LiveControlServer.action_captura(server, {})
        import base64
        decoded = QImage.fromData(base64.b64decode(result["png_base64"]), "PNG")
        self.assertEqual(decoded.convertToFormat(QImage.Format.Format_RGB32), self.image)
        self.assertEqual((result["largura_px"], result["altura_px"]), (40, 20))


if __name__ == "__main__":
    unittest.main()
