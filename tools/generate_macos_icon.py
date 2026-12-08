"""Gera o ícone do FORNAX Forge no formato próprio do macOS.

No macOS (11 em diante) os ícones de aplicativo seguem uma grade fixa: numa
tela de 1024 px o desenho ocupa o quadrado central de 824 px, com cantos
contínuos (superelipse) e uma sombra suave embaixo. O ícone das outras
plataformas ocupa a tela inteira; usado no Dock, ele aparece bem maior que os
ícones vizinhos. Este script parte do mesmo desenho vetorial
(assets/icons/fornax-forge.svg) e grava:

- assets/icons/fornax-forge-macos_1024.png: ícone do Dock quando o programa
  roda pelo código (definido em core/resources.py);
- assets/icons/fornax-forge.icns: ícone do pacote .app (script_nuitka.py),
  com todos os tamanhos, inclusive os de tela Retina.

Uso: python tools/generate_macos_icon.py
"""
from __future__ import annotations

import math
import os
import struct
import sys
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / 'assets' / 'icons'
SOURCE = ICONS / 'fornax-forge.svg'
DOCK_PNG = ICONS / 'fornax-forge-macos_1024.png'
ICNS = ICONS / 'fornax-forge.icns'

CANVAS = 1024
BODY = 824                      # quadrado do desenho na grade da Apple
EXPONENT = 5.0                  # superelipse próxima dos cantos do macOS
SHADOW_OFFSET = 10              # px, para baixo
SHADOW_BLUR = 2                 # passes de desfoque na escala reduzida
SHADOW_ALPHA = 0.30
BACKGROUND = QColor('#0b1a33')  # fundo azul do desenho, sob o recorte
RIM = QColor(109, 142, 175, round(255 * 0.32))  # mesma borda do SVG

# Blocos do .icns: tipo e tamanho em pixels (todos em PNG).
ICNS_BLOCKS = (
    (b'icp4', 16), (b'icp5', 32), (b'icp6', 64),
    (b'ic07', 128), (b'ic08', 256), (b'ic09', 512), (b'ic10', 1024),
    (b'ic11', 32), (b'ic12', 64), (b'ic13', 256), (b'ic14', 512),
)


def squircle(rect: QRectF, exponent: float = EXPONENT, steps: int = 720) -> QPainterPath:
    cx, cy = rect.center().x(), rect.center().y()
    rx, ry = rect.width() / 2, rect.height() / 2
    path = QPainterPath()
    for index in range(steps):
        angle = 2 * math.pi * index / steps
        c, s = math.cos(angle), math.sin(angle)
        x = cx + rx * math.copysign(abs(c) ** (2 / exponent), c)
        y = cy + ry * math.copysign(abs(s) ** (2 / exponent), s)
        if index == 0:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)
    path.closeSubpath()
    return path


def _box_blur_alpha(image: QImage, passes: int) -> QImage:
    """Desfoque simples do canal alfa (aplicado numa imagem pequena)."""
    width, height = image.width(), image.height()
    alpha = [[image.pixelColor(x, y).alpha() for x in range(width)] for y in range(height)]
    for _ in range(passes):
        for horizontal in (True, False):
            result = [[0] * width for _ in range(height)]
            for y in range(height):
                for x in range(width):
                    total = count = 0
                    for delta in (-1, 0, 1):
                        nx, ny = (x + delta, y) if horizontal else (x, y + delta)
                        if 0 <= nx < width and 0 <= ny < height:
                            total += alpha[ny][nx]
                            count += 1
                    result[y][x] = total // count
            alpha = result
    blurred = QImage(width, height, QImage.Format.Format_ARGB32)
    for y in range(height):
        for x in range(width):
            blurred.setPixelColor(x, y, QColor(0, 0, 0, alpha[y][x]))
    return blurred


def render_icon(size: int = CANVAS) -> QImage:
    """Desenha o ícone em 1024 px e reduz, se preciso, para ``size``."""
    margin = (CANVAS - BODY) / 2
    body = QRectF(margin, margin, BODY, BODY)
    shape = squircle(body)

    # Sombra: forma preenchida, reduzida, desfocada e ampliada de volta.
    scale = 8
    small = QImage(CANVAS // scale, CANVAS // scale, QImage.Format.Format_ARGB32_Premultiplied)
    small.fill(Qt.GlobalColor.transparent)
    painter = QPainter(small)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(1 / scale, 1 / scale)
    painter.translate(0, SHADOW_OFFSET)
    painter.fillPath(shape, QColor(0, 0, 0, round(255 * SHADOW_ALPHA)))
    painter.end()
    shadow = _box_blur_alpha(small, SHADOW_BLUR).scaled(
        CANVAS, CANVAS, Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation)

    image = QImage(CANVAS, CANVAS, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing
                           | QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawImage(0, 0, shadow)
    painter.save()
    painter.setClipPath(shape)
    painter.fillPath(shape, BACKGROUND)
    # O SVG tem cantos próprios; ampliar um pouco faz o recorte da Apple
    # cair sempre dentro do desenho, sem deixar cantos do fundo à mostra.
    bleed = BODY * 0.02
    QSvgRenderer(str(SOURCE)).render(painter, body.adjusted(-bleed, -bleed, bleed, bleed))
    painter.restore()
    rim_width = BODY * 0.12 / 24
    painter.setPen(QPen(RIM, rim_width))
    inset = rim_width / 2
    painter.drawPath(squircle(body.adjusted(inset, inset, -inset, -inset)))
    painter.end()

    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    if size != CANVAS:
        image = image.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    return image


def png_bytes(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, 'PNG')
    buffer.close()
    return bytes(data)


def icns_bytes(master: QImage) -> bytes:
    blocks = b''
    cache: dict[int, bytes] = {}
    for kind, size in ICNS_BLOCKS:
        if size not in cache:
            image = master if size == CANVAS else master.scaled(
                size, size, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            cache[size] = png_bytes(image)
        payload = cache[size]
        blocks += kind + struct.pack('>I', len(payload) + 8) + payload
    return b'icns' + struct.pack('>I', len(blocks) + 8) + blocks


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    master = render_icon()
    DOCK_PNG.write_bytes(png_bytes(master))
    ICNS.write_bytes(icns_bytes(master))
    print(f'Gerados: {DOCK_PNG.relative_to(ROOT)} e {ICNS.relative_to(ROOT)}')
    del app
    return 0


if __name__ == '__main__':
    sys.exit(main())
