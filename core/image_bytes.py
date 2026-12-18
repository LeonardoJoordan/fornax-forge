"""Decodificação de imagens a partir de bytes, segura em várias threads.

``QImageReader`` sobre um ``QBuffer`` criado pelo Python trava a geração: o
Qt lê o buffer segurando uma trava interna dos leitores e gravadores de
imagem, e cada leitura do buffer volta ao Python, que precisa do GIL. Outra
thread que grava um PDF ou uma imagem segura o GIL e espera a mesma trava, e
as duas param para sempre. ``QImage.fromData`` usa um buffer interno do Qt,
sem passar pelo Python. Como ele não aplica a orientação EXIF das fotos JPEG,
ela é lida aqui, como o ``setAutoTransform(True)`` fazia.
"""
import struct

from PySide6.QtGui import QImage, QTransform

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
