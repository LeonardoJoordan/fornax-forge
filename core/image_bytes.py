"""Decodificação de imagens a partir de bytes, segura em várias threads.

``QImageReader`` sobre um ``QBuffer`` criado pelo Python trava a geração: o
Qt lê o buffer segurando uma trava interna dos leitores e gravadores de
imagem, e cada leitura do buffer volta ao Python, que precisa do GIL. Outra
thread que grava um PDF ou uma imagem segura o GIL e espera a mesma trava, e
as duas param para sempre. ``QImage.fromData`` usa um buffer interno do Qt,
sem passar pelo Python. Como ele não aplica a orientação EXIF das fotos JPEG,
ela é lida aqui, como o ``setAutoTransform(True)`` fazia.

O mesmo vale para gravar: ``QImage.save`` num ``QBuffer`` do Python passa
pelo Python a cada bloco gravado. ``encode_png`` monta o PNG com ``zlib``.
"""
import struct
import zlib

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QImage, QTransform

# Pontos por polegada: abaixo disto, a imagem fica aquém do recomendado para
# impressão no tamanho em que está. Vale no aviso do editor e no `conferir`.
LOW_DPI = 150

# Orientação EXIF -> (espelhar na horizontal, espelhar na vertical, girar 90°
# no sentido horário depois), a mesma tabela do Qt (qimagereader.cpp).
_EXIF_TRANSFORMS = {
    2: (True, False, False),
    3: (True, True, False),
    4: (False, True, False),
    5: (False, True, True),
    6: (False, False, True),
    7: (True, False, True),
}
_ROTATE_270 = 8


def jpeg_orientation(data: bytes) -> int:
    """Valor da tag Orientation do EXIF de um JPEG (1 quando não há)."""
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return 1
    position = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            return 1
        marker = data[position + 1]
        if marker in (0xD9, 0xDA):  # fim da imagem ou início dos dados
            return 1
        length = struct.unpack(">H", data[position + 2:position + 4])[0]
        segment = data[position + 4:position + 2 + length]
        if marker == 0xE1 and segment.startswith(b"Exif\x00\x00"):
            return _tiff_orientation(segment[6:])
        position += 2 + length
    return 1


def _tiff_orientation(tiff: bytes) -> int:
    if len(tiff) < 8 or tiff[:2] not in (b"II", b"MM"):
        return 1
    order = "<" if tiff[:2] == b"II" else ">"
    offset = struct.unpack(order + "I", tiff[4:8])[0]
    if offset + 2 > len(tiff):
        return 1
    count = struct.unpack(order + "H", tiff[offset:offset + 2])[0]
    for index in range(count):
        entry = offset + 2 + index * 12
        if entry + 12 > len(tiff):
            return 1
        tag, kind = struct.unpack(order + "HH", tiff[entry:entry + 4])
        if tag == 0x0112 and kind == 3:  # Orientation, SHORT
            value = struct.unpack(order + "H", tiff[entry + 8:entry + 10])[0]
            return value if 1 <= value <= 8 else 1
    return 1


def apply_orientation(image: QImage, orientation: int) -> QImage:
    if image.isNull() or orientation <= 1:
        return image
    if orientation == _ROTATE_270:
        return image.transformed(QTransform().rotate(270))
    mirror, flip, rotate = _EXIF_TRANSFORMS.get(orientation, (False, False, False))
    if mirror or flip:
        image = image.transformed(QTransform().scale(-1 if mirror else 1, -1 if flip else 1))
    if rotate:
        image = image.transformed(QTransform().rotate(90))
    return image


def decode_image_bytes(data) -> QImage:
    """Imagem dos bytes, já na orientação do EXIF; nula se não abrir."""
    raw = bytes(data or b"")
    image = QImage.fromData(raw)
    return apply_orientation(image, jpeg_orientation(raw))


# Marcadores JPEG que trazem as dimensões (SOF0–SOF15, exceto DHT, JPG e DAC).
_JPEG_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
# Marcadores sem tamanho: TEM e RST0–RST7.
_JPEG_STANDALONE = {0x01, *range(0xD0, 0xD8)}


def _jpeg_size(data: bytes):
    position = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            return None
        marker = data[position + 1]
        if marker == 0xFF:  # preenchimento entre marcadores
            position += 1
            continue
        if marker in _JPEG_STANDALONE:
            position += 2
            continue
        if marker in (0xD9, 0xDA):
            return None
        length = struct.unpack(">H", data[position + 2:position + 4])[0]
        if length < 2:
            return None
        if marker in _JPEG_SOF:
            if position + 9 > len(data):
                return None
            height, width = struct.unpack(">HH", data[position + 5:position + 9])
            return width, height
        position += 2 + length
    return None


def raster_size(data) -> tuple[int, int] | None:
    """Largura e altura lidas do cabeçalho de PNG, JPEG, GIF ou BMP.

    Não decodifica a imagem nem usa ``QImageReader``: serve para recusar
    imagens grandes demais antes de reservar memória para elas. Devolve
    ``None`` para outros formatos ou cabeçalhos incompletos.
    """
    data = bytes(data or b"")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(data) < 24 or data[12:16] != b"IHDR":
            return None
        return struct.unpack(">II", data[16:24])
    if data.startswith(b"\xff\xd8"):
        return _jpeg_size(data)
    if data[:6] in (b"GIF87a", b"GIF89a"):
        if len(data) < 10:
            return None
        return struct.unpack("<HH", data[6:10])
    if data.startswith(b"BM") and len(data) >= 26:
        header = struct.unpack("<I", data[14:18])[0]
        if header == 12:
            return struct.unpack("<HH", data[18:22])
        if header >= 40:
            width, height = struct.unpack("<ii", data[18:26])
            return abs(width), abs(height)
    return None


def svg_size(data) -> tuple[int, int] | None:
    """Tamanho padrão de um SVG, o mesmo que o leitor de imagens do Qt usa."""
    from PySide6.QtSvg import QSvgRenderer
    renderer = QSvgRenderer(QByteArray(bytes(data or b"")))
    if not renderer.isValid():
        return None
    size = renderer.defaultSize()
    return size.width(), size.height()


def _png_chunk(kind: bytes, payload: bytes) -> bytes:
    return (struct.pack(">I", len(payload)) + kind + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))


def encode_png(image: QImage, *, level: int = 6) -> bytes:
    """PNG (RGBA de 8 bits) de ``image``, sem passar por um ``QBuffer``."""
    if image.isNull():
        return b""
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height, stride = rgba.width(), rgba.height(), rgba.bytesPerLine()
    pixels = bytes(rgba.constBits())
    row = width * 4
    scanlines = b"".join(
        b"\x00" + pixels[y * stride:y * stride + row] for y in range(height)
    )
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", zlib.compress(scanlines, level))
            + _png_chunk(b"IEND", b""))
