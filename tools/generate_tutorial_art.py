"""Desenha as artes das fases do tutorial (assets/templates/tutorial).

São ilustrações próprias, sem material de terceiros. As pessoas não existem. Não
há texto nas artes, para servirem nos três idiomas do programa. A do convite de
aniversário (fase 1) não sai daqui.

As artes de fundo saem maiores que a folha, a 300 DPI (``backdrop``): no tutorial,
a pessoa sempre diminui a imagem. Esticar uma pequena ensinaria a fazer um
trabalho com a resolução abaixo da recomendada.

Uso: python tools/generate_tutorial_art.py [pasta de saída]
"""
import math
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPolygonF, QRadialGradient)

OUT = Path(__file__).resolve().parents[1] / "assets" / "templates" / "tutorial"
NONE = Qt.PenStyle.NoPen
# Quanto a arte de fundo passa da folha, em cada medida.
SPARE = 1.15


def canvas(width, height, color=None, size=None):
    """Área de desenho de ``width`` × ``height``; ``size`` é o tamanho da imagem, em pixels."""
    size = size or (width, height)
    image = QImage(*size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(color) if color else Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.scale(size[0] / width, size[1] / height)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setPen(NONE)
    return image, painter


def backdrop(width, height, sheet, color=None):
    """Arte de fundo para uma folha de ``sheet`` milímetros, com sobra a 300 DPI."""
    return canvas(width, height, color, tuple(round(side / 25.4 * 300 * SPARE) for side in sheet))


def save(image, painter, name, quality=88):
    painter.end()
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if name.endswith(".jpg"):
        image = image.convertToFormat(QImage.Format.Format_RGB32)
    if not image.save(str(path), quality=quality if name.endswith(".jpg") else -1):
        raise SystemExit(f"Não foi possível gravar {path}")
    print(name, f"{path.stat().st_size / 1024:.0f} KB")


def vertical(painter, rect, *stops):
    gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    for position, color in stops:
        gradient.setColorAt(position, QColor(color))
    painter.fillRect(rect, gradient)


def glow(painter, x, y, radius, color, alpha=120):
    gradient = QRadialGradient(x, y, radius)
    inner, outer = QColor(color), QColor(color)
    inner.setAlpha(alpha)
    outer.setAlpha(0)
    gradient.setColorAt(0, inner)
    gradient.setColorAt(1, outer)
    painter.setBrush(gradient)
    painter.drawEllipse(QPointF(x, y), radius, radius)


def wave(painter, width, height, base, size, color, *, phase=0.0, turns=1.5, top=False):
    path = QPainterPath(QPointF(0, 0 if top else height))
    for step in range(81):
        x = width * step / 80
        path.lineTo(x, base + math.sin(phase + step / 80 * math.tau * turns) * size)
    path.lineTo(width, 0 if top else height)
    path.closeSubpath()
    painter.fillPath(path, QColor(color))


def star(painter, x, y, radius, color, points=5, inner=0.45, turn=-90):
    shape = QPolygonF()
    for index in range(points * 2):
        reach = radius if index % 2 == 0 else radius * inner
        angle = math.radians(turn + index * 180 / points)
        shape.append(QPointF(x + math.cos(angle) * reach, y + math.sin(angle) * reach))
    painter.setBrush(QColor(color))
    painter.drawPolygon(shape)


# --- Natal --------------------------------------------------------------------

def tree(painter, x, base, height, color, snow="#F4FAFF"):
    width = height * 0.62
    painter.setBrush(QColor("#5B3A2A"))
    painter.drawRect(QRectF(x - height * 0.04, base - height * 0.12, height * 0.08, height * 0.12))
    for level in range(3):
        bottom = base - height * (0.10 + 0.24 * level)
        top, half = bottom - height * 0.42, width * (0.5 - 0.12 * level)
        painter.setBrush(QColor(color).lighter(100 + level * 10))
        painter.drawPolygon(QPolygonF([QPointF(x, top), QPointF(x + half, bottom), QPointF(x - half, bottom)]))
        painter.setBrush(QColor(snow))
        painter.drawPolygon(QPolygonF([QPointF(x, top), QPointF(x + half * 0.42, top + height * 0.175),
                                       QPointF(x + half * 0.14, top + height * 0.135),
                                       QPointF(x - half * 0.12, top + height * 0.18),
                                       QPointF(x - half * 0.42, top + height * 0.165)]))


def christmas():
    w, h = 1654, 1166
    image, p = backdrop(w, h, (210, 148))
    vertical(p, QRectF(0, 0, w, h), (0, "#0B1F3F"), (0.55, "#1E4470"), (1, "#5F8DB5"))
    rng = random.Random(7)
    glow(p, 1370, 210, 330, "#FFF3C9", 110)
    p.setBrush(QColor("#FFF6DA"))
    p.drawEllipse(QPointF(1370, 210), 82, 82)
    for _ in range(90):
        star(p, rng.uniform(0, w), rng.uniform(0, h * 0.5), rng.uniform(1.5, 4.5), "#FFFFFF", 4, 0.3)
    wave(p, w, h, 850, 55, "#A9C7DF", phase=0.8, turns=1.2)
    for x, base, size in ((120, 905, 330), (330, 880, 230), (1545, 900, 360), (1330, 875, 240), (1180, 868, 170)):
        tree(p, x, base, size, "#1F5B49")
    wave(p, w, h, 935, 46, "#D9E9F5", phase=2.6, turns=1.0)
    # A casa, com a janela acesa.
    p.setBrush(QColor("#8C3B2E"))
    p.drawRect(QRectF(560, 800, 230, 170))
    p.setBrush(QColor("#F7FBFF"))
    p.drawPolygon(QPolygonF([QPointF(525, 812), QPointF(675, 690), QPointF(825, 812)]))
    p.setBrush(QColor("#6B2A20"))
    p.drawPolygon(QPolygonF([QPointF(562, 806), QPointF(675, 716), QPointF(788, 806)]))
    glow(p, 640, 880, 120, "#FFD777", 130)
    p.setBrush(QColor("#FFDD86"))
    p.drawRect(QRectF(600, 845, 62, 62))
    p.setBrush(QColor("#4A2118"))
    p.drawRect(QRectF(705, 870, 52, 100))
    p.setPen(QPen(QColor("#6B2A20"), 6))
    p.drawLine(QPointF(631, 845), QPointF(631, 907))
    p.drawLine(QPointF(600, 876), QPointF(662, 876))
    p.setPen(NONE)
    wave(p, w, h, 1020, 40, "#F6FBFF", phase=4.4, turns=1.3)
    # O boneco de neve.
    p.setBrush(QColor("#FFFFFF"))
    for y, radius in ((1010, 88), (890, 62), (802, 44)):
        p.setBrush(QColor("#DCEAF5"))
        p.drawEllipse(QPointF(1005, y + 5), radius, radius)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(1000, y), radius, radius)
    p.setBrush(QColor("#22303F"))
    for x, y, radius in ((986, 792, 6), (1014, 792, 6), (1000, 875, 6), (1000, 905, 6)):
        p.drawEllipse(QPointF(x, y), radius, radius)
    p.drawRoundedRect(QRectF(960, 752, 80, 12), 5, 5)
    p.drawRoundedRect(QRectF(974, 700, 52, 56), 6, 6)
    p.setBrush(QColor("#E8762D"))
    p.drawPolygon(QPolygonF([QPointF(1000, 802), QPointF(1046, 812), QPointF(1000, 815)]))
    p.setBrush(QColor("#C93A3A"))
    p.drawRoundedRect(QRectF(958, 832, 86, 18), 8, 8)
    p.drawRoundedRect(QRectF(1022, 838, 18, 62), 8, 8)
    for _ in range(170):
        radius = rng.uniform(2, 8)
        p.setBrush(QColor(255, 255, 255, int(rng.uniform(110, 230))))
        p.drawEllipse(QPointF(rng.uniform(0, w), rng.uniform(0, h)), radius, radius)
    save(image, p, "natal/fundo-natal.jpg")


# --- pessoas ------------------------------------------------------------------

PEOPLE = {
    "ana": ("#F2C6A0", "#5A2E1C", "long", "#2F6FA7", "#DCEBF7", ""),
    "bruno": ("#8D5A3B", "#1D1512", "short", "#3E7D5A", "#E1F0E6", "beard"),
    "carla": ("#D9A074", "#241814", "curly", "#A8405C", "#F8E3E8", ""),
    "diego": ("#F0C49C", "#8A5A2B", "short", "#59607C", "#E6E8F1", "glasses"),
    "elisa": ("#6F4327", "#17100D", "bun", "#C9822B", "#FAEBD5", ""),
    "felipe": ("#E5B085", "#2B1D16", "side", "#7A3F8F", "#F0E4F5", ""),
    "gabriela": ("#F6D3B4", "#B5642A", "long", "#2B8A8A", "#DDF1F1", "glasses"),
    "heitor": ("#B87C52", "#2A1A13", "bald", "#34507A", "#E0E7F2", "beard"),
    "isabela": ("#E8B78E", "#1F1714", "bob", "#B84A34", "#F9E4DE", ""),
    "joao": ("#F3C9A5", "#C9C9C9", "short", "#4B6B3C", "#E6EFDF", "glasses"),
}


def person(p, x, y, size, skin, hair, style, shirt, extra="", *, cap=False):
    """Retrato simples: ``x`` e ``y`` são o centro do rosto; ``size``, a altura dele."""
    s = size / 100
    skin, hair, shirt = QColor(skin), QColor(hair), QColor(shirt)
    if style == "long":
        p.setBrush(hair)
        p.drawRoundedRect(QRectF(x - 50 * s, y - 48 * s, 100 * s, 138 * s), 48 * s, 44 * s)
    elif style == "bob":
        p.setBrush(hair)
        p.drawRoundedRect(QRectF(x - 50 * s, y - 50 * s, 100 * s, 102 * s), 44 * s, 38 * s)
    elif style == "curly":
        p.setBrush(hair)
        for angle in range(0, 360, 24):
            turn = math.radians(angle)
            p.drawEllipse(QPointF(x + math.cos(turn) * 40 * s, y - 8 * s + math.sin(turn) * 40 * s), 20 * s, 20 * s)
    elif style == "bun":
        p.setBrush(hair)
        p.drawEllipse(QPointF(x, y - 62 * s), 21 * s, 19 * s)
    # Ombros, gola e pescoço.
    body = QPainterPath(QPointF(x - 92 * s, y + 320 * s))
    body.lineTo(x - 92 * s, y + 175 * s)
    body.cubicTo(x - 92 * s, y + 88 * s, x - 48 * s, y + 80 * s, x, y + 80 * s)
    body.cubicTo(x + 48 * s, y + 80 * s, x + 92 * s, y + 88 * s, x + 92 * s, y + 175 * s)
    body.lineTo(x + 92 * s, y + 320 * s)
    body.closeSubpath()
    p.fillPath(body, shirt)
    p.setBrush(skin.darker(112))
    p.drawRoundedRect(QRectF(x - 16 * s, y + 34 * s, 32 * s, 56 * s), 14 * s, 14 * s)
    p.setBrush(shirt.darker(118))
    p.drawPolygon(QPolygonF([QPointF(x - 30 * s, y + 78 * s), QPointF(x - 4 * s, y + 104 * s),
                             QPointF(x - 22 * s, y + 112 * s)]))
    p.drawPolygon(QPolygonF([QPointF(x + 30 * s, y + 78 * s), QPointF(x + 4 * s, y + 104 * s),
                             QPointF(x + 22 * s, y + 112 * s)]))
    # Rosto.
    p.setBrush(skin.darker(106))
    for side in (-1, 1):
        p.drawEllipse(QPointF(x + side * 41 * s, y + 6 * s), 8 * s, 11 * s)
    p.setBrush(skin)
    p.drawRoundedRect(QRectF(x - 41 * s, y - 46 * s, 82 * s, 100 * s), 40 * s, 44 * s)
    if extra == "beard":
        beard = QPainterPath()
        beard.addRoundedRect(QRectF(x - 41 * s, y - 46 * s, 82 * s, 100 * s), 40 * s, 44 * s)
        lower = QPainterPath()
        lower.addRect(QRectF(x - 45 * s, y + 14 * s, 90 * s, 45 * s))
        mouth = QPainterPath()
        mouth.addEllipse(QPointF(x, y + 26 * s), 17 * s, 10 * s)
        p.fillPath(beard.intersected(lower).subtracted(mouth), hair)
    # Cabelo da frente.
    front = QPainterPath()
    if style in ("short", "side", "bun", "long", "bob"):
        front.moveTo(x - 43 * s, y - 4 * s)
        front.cubicTo(x - 50 * s, y - 66 * s, x + 50 * s, y - 66 * s, x + 43 * s, y - 4 * s)
        if style == "side":
            front.cubicTo(x + 34 * s, y - 32 * s, x + 6 * s, y - 30 * s, x - 26 * s, y - 26 * s)
            front.cubicTo(x - 36 * s, y - 22 * s, x - 40 * s, y - 12 * s, x - 43 * s, y - 4 * s)
        elif style in ("long", "bob"):
            front.cubicTo(x + 38 * s, y - 28 * s, x + 14 * s, y - 34 * s, x - 6 * s, y - 38 * s)
            front.cubicTo(x - 26 * s, y - 34 * s, x - 38 * s, y - 24 * s, x - 43 * s, y - 4 * s)
        else:
            front.cubicTo(x + 34 * s, y - 30 * s, x - 34 * s, y - 30 * s, x - 43 * s, y - 4 * s)
        p.fillPath(front, hair)
    # Olhos, sobrancelhas, nariz e sorriso.
    p.setBrush(QColor("#2A2320"))
    for side in (-1, 1):
        p.drawEllipse(QPointF(x + side * 16 * s, y + 2 * s), 4.4 * s, 5.2 * s)
    line = QPen(hair.darker(115) if style != "bald" else QColor("#2A1A13"), 3.6 * s)
    line.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(line)
    for side in (-1, 1):
        p.drawLine(QPointF(x + side * 9 * s, y - 12 * s), QPointF(x + side * 23 * s, y - 11 * s))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(skin.darker(135), 3 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(x, y + 6 * s), QPointF(x - 3 * s, y + 13 * s))
    p.setPen(QPen(QColor("#9C3B3B"), 3.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(QRectF(x - 14 * s, y + 13 * s, 28 * s, 18 * s), 200 * 16, 140 * 16)
    if extra == "glasses":
        p.setPen(QPen(QColor("#30343E"), 3 * s))
        for side in (-1, 1):
            p.drawRoundedRect(QRectF(x + side * 16 * s - 12 * s, y - 8 * s, 24 * s, 21 * s), 7 * s, 7 * s)
        p.drawLine(QPointF(x - 4 * s, y + 1 * s), QPointF(x + 4 * s, y + 1 * s))
    p.setPen(NONE)
    if cap:
        p.setBrush(QColor("#1B2238"))
        p.drawRoundedRect(QRectF(x - 40 * s, y - 56 * s, 80 * s, 26 * s), 8 * s, 8 * s)
        p.drawPolygon(QPolygonF([QPointF(x, y - 92 * s), QPointF(x + 72 * s, y - 62 * s),
                                 QPointF(x, y - 34 * s), QPointF(x - 72 * s, y - 62 * s)]))
        p.setPen(QPen(QColor("#E3B655"), 4 * s))
        p.drawLine(QPointF(x, y - 62 * s), QPointF(x + 52 * s, y - 54 * s))
        p.drawLine(QPointF(x + 52 * s, y - 54 * s), QPointF(x + 52 * s, y - 22 * s))
        p.setPen(NONE)
        p.setBrush(QColor("#E3B655"))
        p.drawRoundedRect(QRectF(x + 46 * s, y - 24 * s, 12 * s, 20 * s), 4 * s, 4 * s)


def portraits():
    for name, (skin, hair, style, shirt, back, extra) in PEOPLE.items():
        image, p = canvas(420, 520, back)
        glow(p, 210, 210, 320, "#FFFFFF", 150)
        person(p, 210, 235, 205, skin, hair, style, shirt, extra)
        save(image, p, f"cracha/fotos/{name}.jpg", 86)


# --- formatura ----------------------------------------------------------------

def confetti(p, rng, area, amount, colors):
    for _ in range(amount):
        p.save()
        p.translate(rng.uniform(area.left(), area.right()), rng.uniform(area.top(), area.bottom()))
        p.rotate(rng.uniform(0, 180))
        size = rng.uniform(5, 13)
        p.setBrush(QColor(rng.choice(colors)))
        if rng.random() < 0.4:
            p.drawEllipse(QPointF(0, 0), size * 0.5, size * 0.5)
        else:
            p.drawRect(QRectF(-size / 2, -size / 5, size, size / 2.5))
        p.restore()


def graduation():
    w, h = 709, 1260
    image, p = backdrop(w, h, (90, 160))
    vertical(p, QRectF(0, 0, w, h), (0, "#141B34"), (0.6, "#22315C"), (1, "#101629"))
    glow(p, w / 2, 330, 470, "#5B77C9", 120)
    confetti(p, random.Random(12), QRectF(0, 0, w, h * 0.55), 130, ("#E3B655", "#F4DDA0", "#C9D6F7", "#7F9BE8"))
    wave(p, w, h, 1125, 26, "#E3B655", phase=0.4, turns=0.9)
    wave(p, w, h, 1142, 26, "#0C1122", phase=0.4, turns=0.9)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#E3B655"), 3))
    p.drawRoundedRect(QRectF(26, 26, w - 52, h - 52), 20, 20)
    p.setPen(NONE)
    save(image, p, "digital/fundo-formatura.jpg")

    w, h = 1100, 820
    image, p = canvas(w, h)
    vertical(p, QRectF(0, 0, w, h), (0, "#9CC6E8"), (0.62, "#DCEEF8"), (0.63, "#86B07A"), (1, "#5F8D57"))
    p.setBrush(QColor("#C9B79A"))
    p.drawRect(QRectF(180, 210, 740, 330))
    p.setBrush(QColor("#A5906F"))
    p.drawPolygon(QPolygonF([QPointF(140, 215), QPointF(550, 80), QPointF(960, 215)]))
    p.setBrush(QColor("#EFE6D3"))
    for x in range(225, 900, 105):
        p.drawRect(QRectF(x, 235, 38, 300))
    gown = "#24305A"
    for x, y, size, name in ((250, 430, 165, "carla"), (850, 430, 165, "bruno"), (430, 395, 175, "felipe"),
                             (690, 395, 175, "gabriela"), (560, 480, 200, "ana")):
        skin, hair, style, _shirt, _back, extra = PEOPLE[name]
        person(p, x, y, size, skin, hair, style, gown, extra, cap=True)
    confetti(p, random.Random(3), QRectF(0, 0, w, 330), 90, ("#E3B655", "#FFFFFF", "#C9506A", "#3E6FB8"))
    save(image, p, "digital/foto-formandos.jpg")


def map_button():
    image, p = canvas(560, 560)
    p.setBrush(QColor("#E3B655"))
    p.drawRoundedRect(QRectF(20, 20, 520, 520), 110, 110)
    p.setClipRect(QRectF(0, 0, 560, 560))
    sheet = QPainterPath()
    sheet.addRoundedRect(QRectF(60, 60, 440, 440), 60, 60)
    p.fillPath(sheet, QColor("#EAF3E4"))
    p.save()
    p.setClipPath(sheet)
    p.setBrush(QColor("#A9D3EE"))
    p.drawEllipse(QPointF(470, 460), 170, 130)
    p.setBrush(QColor("#BBDCA9"))
    p.drawRoundedRect(QRectF(80, 90, 130, 110), 18, 18)
    p.setPen(QPen(QColor("#FFFFFF"), 30))
    p.drawLine(QPointF(40, 260), QPointF(520, 200))
    p.drawLine(QPointF(250, 40), QPointF(310, 520))
    p.drawLine(QPointF(40, 420), QPointF(300, 400))
    p.restore()
    p.setPen(NONE)
    pin = QPainterPath(QPointF(285, 440))
    pin.cubicTo(255, 350, 185, 310, 185, 230)
    pin.cubicTo(185, 95, 385, 95, 385, 230)
    pin.cubicTo(385, 310, 315, 350, 285, 440)
    p.fillPath(pin, QColor("#D8433B"))
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(QPointF(285, 225), 40, 40)
    save(image, p, "digital/mapa.png")


# --- crachá -------------------------------------------------------------------

def hexagon(p, x, y, radius, color):
    star(p, x, y, radius, color, points=3, inner=1.0, turn=-90)


def badges():
    w, h = 510, 812
    image, p = backdrop(w, h, (54, 86), "#FFFFFF")
    vertical(p, QRectF(0, 0, w, 370), (0, "#0E3A5D"), (1, "#1D6E95"))
    wave(p, w, h, 318, 26, "#58B7C9", phase=0.3, turns=0.9)
    wave(p, w, h, 338, 26, "#FFFFFF", phase=0.3, turns=0.9)
    p.setBrush(QColor(255, 255, 255, 18))
    for x, y, radius in ((70, 60, 90), (450, 150, 120), (260, 20, 60)):
        hexagon(p, x, y, radius, QColor(255, 255, 255, 20))
    p.setBrush(QColor("#0A2A44"))
    p.drawRoundedRect(QRectF(w / 2 - 42, 22, 84, 16), 8, 8)  # o furo do cordão
    vertical(p, QRectF(0, h - 60, w, 60), (0, "#1D6E95"), (1, "#0E3A5D"))
    p.setBrush(QColor("#58B7C9"))
    p.drawRect(QRectF(0, h - 68, w, 8))
    save(image, p, "cracha/fundo-cracha.jpg")

    image, p = backdrop(w, h, (54, 86))
    vertical(p, QRectF(0, 0, w, h), (0, "#0E3A5D"), (1, "#1D6E95"))
    for x, y, radius in ((60, 90, 130), (470, 250, 170), (120, 640, 200), (430, 720, 110)):
        hexagon(p, x, y, radius, QColor(255, 255, 255, 16))
    p.setBrush(QColor("#0A2A44"))
    p.drawRoundedRect(QRectF(w / 2 - 42, 22, 84, 16), 8, 8)
    p.setBrush(QColor(255, 255, 255, 235))
    p.drawRoundedRect(QRectF(48, 250, w - 96, 330), 26, 26)
    p.setBrush(QColor("#58B7C9"))
    p.drawRect(QRectF(0, h - 40, w, 8))
    save(image, p, "impressao/verso-cracha.jpg")

    image, p = backdrop(709, 1024, (90, 130), "#FFFFFF")
    vertical(p, QRectF(0, 0, 709, 1024), (0, "#F3F7FB"), (1, "#FFFFFF"))
    vertical(p, QRectF(0, 0, 709, 380), (0, "#143A5A"), (1, "#28708F"))
    wave(p, 709, 1024, 352, 20, "#F3F7FB", phase=0.2, turns=1)
    p.setBrush(QColor("#E3B655"))
    p.drawRect(QRectF(0, 1000, 709, 24))
    save(image, p, "organograma/fundo-cartao.jpg")


# --- certificado --------------------------------------------------------------

def certificate():
    w, h = 1754, 1240
    image, p = backdrop(w, h, (297, 210), "#FBF8F0")
    glow(p, w / 2, h / 2, 900, "#FFFFFF", 200)
    # Cantos em duas cores.
    for flip_x, flip_y in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        p.save()
        p.translate(0 if flip_x > 0 else w, 0 if flip_y > 0 else h)
        p.scale(flip_x, flip_y)
        if flip_x == flip_y:
            for size, color in ((430, "#1E3F66"), (350, "#C79A3F"), (322, "#264F80")):
                p.setBrush(QColor(color))
                p.drawPolygon(QPolygonF([QPointF(0, 0), QPointF(size, 0), QPointF(0, size * 0.78)]))
        p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#C79A3F"), 5))
    p.drawRect(QRectF(58, 58, w - 116, h - 116))
    p.setPen(QPen(QColor("#1E3F66"), 2))
    p.drawRect(QRectF(74, 74, w - 148, h - 148))
    p.setPen(NONE)
    # A medalha, à direita, e a linha da assinatura.
    x, y = 1440, 960
    p.setBrush(QColor("#1E3F66"))
    p.drawPolygon(QPolygonF([QPointF(x - 55, y), QPointF(x - 85, y + 170), QPointF(x - 40, y + 140),
                             QPointF(x - 8, y + 172), QPointF(x, y)]))
    p.drawPolygon(QPolygonF([QPointF(x + 55, y), QPointF(x + 85, y + 170), QPointF(x + 40, y + 140),
                             QPointF(x + 8, y + 172), QPointF(x, y)]))
    star(p, x, y, 106, "#C79A3F", points=22, inner=0.88)
    p.setBrush(QColor("#E9C877"))
    p.drawEllipse(QPointF(x, y), 78, 78)
    star(p, x, y, 48, "#A9791F")
    p.setPen(QPen(QColor("#3B4658"), 3))
    p.drawLine(QPointF(w / 2 - 250, 1040), QPointF(w / 2 + 250, 1040))
    p.setPen(NONE)
    save(image, p, "certificado/fundo-certificado.jpg")

    image, p = canvas(900, 300)
    ink = QPen(QColor("#1C2F6B"), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(ink)
    line = QPainterPath(QPointF(80, 210))
    line.cubicTo(150, 40, 230, 10, 215, 120)
    line.cubicTo(205, 220, 120, 250, 165, 150)
    line.cubicTo(205, 75, 300, 95, 262, 175)
    line.cubicTo(240, 225, 320, 215, 345, 140)
    line.cubicTo(345, 200, 385, 215, 405, 145)
    line.cubicTo(400, 215, 450, 205, 470, 150)
    line.cubicTo(480, 60, 560, 20, 530, 110)
    line.cubicTo(510, 200, 560, 215, 600, 150)
    line.cubicTo(620, 120, 660, 130, 640, 175)
    line.cubicTo(640, 215, 720, 190, 820, 110)
    p.drawPath(line)
    p.setPen(QPen(QColor("#1C2F6B"), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    sweep = QPainterPath(QPointF(130, 262))
    sweep.cubicTo(330, 225, 560, 235, 780, 215)
    p.drawPath(sweep)
    save(image, p, "certificado/assinatura.png")


# --- boletim e papel timbrado -------------------------------------------------

def report_card():
    w, h = 1166, 1654
    image, p = backdrop(w, h, (148, 210), "#FFFFFF")
    vertical(p, QRectF(0, 0, w, 330), (0, "#2F6B4F"), (1, "#3F8C66"))
    wave(p, w, h, 292, 18, "#F3C64E", phase=0, turns=2)
    wave(p, w, h, 306, 18, "#FFFFFF", phase=0, turns=2)
    # Livros empilhados e uma maçã.
    for index, (color, x, width) in enumerate((("#C9506A", 830, 230), ("#3E6FB8", 850, 205), ("#F3C64E", 836, 220))):
        top = 215 - index * 44
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(x, top, width, 40), 8, 8)
        p.setBrush(QColor("#FFFDF5"))
        p.drawRect(QRectF(x + 26, top + 9, width - 34, 22))
    p.setBrush(QColor("#D8433B"))
    p.drawEllipse(QPointF(925, 98), 26, 28)
    p.drawEllipse(QPointF(955, 98), 26, 28)
    p.setPen(QPen(QColor("#5B3A2A"), 6))
    p.drawLine(QPointF(940, 78), QPointF(946, 56))
    p.setPen(NONE)
    vertical(p, QRectF(0, h - 70, w, 70), (0, "#3F8C66"), (1, "#2F6B4F"))
    p.setBrush(QColor("#F3C64E"))
    p.drawRect(QRectF(0, h - 78, w, 8))
    save(image, p, "boletim/fundo-boletim.jpg")


def letterhead():
    w, h = 1240, 1754
    image, p = backdrop(w, h, (210, 297), "#FFFFFF")
    p.setBrush(QColor("#16324F"))
    p.drawRect(QRectF(0, 0, w, 26))
    p.setBrush(QColor("#C79A3F"))
    p.drawRect(QRectF(0, 26, w, 7))
    # Brasão inventado.
    x, y = w / 2, 128
    shield = QPainterPath(QPointF(x - 46, y - 56))
    shield.lineTo(x + 46, y - 56)
    shield.lineTo(x + 46, y + 8)
    shield.cubicTo(x + 46, y + 46, x + 16, y + 60, x, y + 70)
    shield.cubicTo(x - 16, y + 60, x - 46, y + 46, x - 46, y + 8)
    shield.closeSubpath()
    p.fillPath(shield, QColor("#16324F"))
    star(p, x, y - 4, 30, "#E3B655")
    p.setPen(QPen(QColor("#C79A3F"), 3))
    p.drawLine(QPointF(150, y), QPointF(x - 90, y))
    p.drawLine(QPointF(x + 90, y), QPointF(w - 150, y))
    p.setPen(QPen(QColor("#B9C2CE"), 2))
    p.drawLine(QPointF(150, h - 96), QPointF(w - 150, h - 96))
    p.setPen(NONE)
    p.setBrush(QColor("#16324F"))
    p.drawRect(QRectF(0, h - 26, w, 26))
    save(image, p, "texto-longo/papel-timbrado.jpg")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        OUT = Path(sys.argv[1])
    application = QGuiApplication([])
    for draw in (christmas, graduation, map_button, portraits, badges, certificate, report_card, letterhead):
        draw()
