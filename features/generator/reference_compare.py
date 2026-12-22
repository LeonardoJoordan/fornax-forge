"""Compara o modelo com a foto de um documento que se quer refazer.

A foto é endireitada pelos quatro cantos do papel e passa a ter as medidas da
folha: a régua em mm vale para as duas imagens. Além do desenho, cada camada é
procurada na foto, perto de onde está no modelo, e volta quanto falta andar.

As imagens são comparadas pelo contraste com o que está em volta, e não pela
cor: assim uma foto amarelada ou com sombra não atrapalha. Sem numpy, que não
faz parte do programa: as contas usam o Qt e somas sobre ``bytes``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from operator import mul
from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPen, QPolygonF, QTransform

from core.table_model import table_size

from .model_check import ModelCheck, _identity, _layer_transform
from .renderer import NativeRenderer

OVERLAY, SIDE_BY_SIDE, REFERENCE, PHOTO = "sobrepor", "lado-a-lado", "referencia", "foto"
MODES = (OVERLAY, SIDE_BY_SIDE, REFERENCE, PHOTO)
MAX_PHOTO_SIDE = 4500
WHOLE = ((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0))
PAPER_CELL, PAPER_REACH = 4, 7  # mm: de quanto em quanto e até onde se mede o tom do papel
FINE = 4  # pontos por mm na busca das camadas
SEARCH_MM = 10
MIN_SCORE, MIN_TEXT_SCORE, MIN_STAIN_SCORE, MIN_GAIN, MIN_SHIFT_MM = .45, .58, .5, .04, .4
SURE_SCORE = .75  # abaixo disto, tenta também outros tamanhos de letra
TEXT_FACTORS = (.6, .68, .76, .84, .92, 1.08, 1.17, 1.28, 1.4, 1.55)
MAX_LAYERS = 80


class PhotoError(Exception):
    pass


@dataclass
class Comparison:
    image: QImage
    area_mm: tuple
    pixels_per_mm: float | None
    layers: list = field(default_factory=list)
    unmatched: list = field(default_factory=list)
    colors: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def load_photo(path) -> QImage:
    """Foto pelo caminho do arquivo, já na posição em que se olha."""
    if Path(path).suffix.casefold() == ".pdf":
        raise PhotoError("A referência precisa ser uma imagem (PNG ou JPG). Converta a página do PDF em imagem.")
    if not Path(path).is_file():
        raise PhotoError(f"Imagem de referência não encontrada: {path}")
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and max(size.width(), size.height()) > MAX_PHOTO_SIDE:
        reader.setScaledSize(size.scaled(MAX_PHOTO_SIDE, MAX_PHOTO_SIDE, Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        raise PhotoError(f"Não foi possível abrir a imagem de referência: {reader.errorString()}")
    flat = QImage(image.size(), QImage.Format.Format_RGB32)
    flat.fill(Qt.GlobalColor.white)
    painter = QPainter(flat)
    painter.drawImage(0, 0, image)
    painter.end()
    return flat


def _side(first, second) -> float:
    return math.hypot(second.x() - first.x(), second.y() - first.y())


def _corner_points(photo, corners) -> QPolygonF:
    points = [QPointF(x / 100 * photo.width(), y / 100 * photo.height()) for x, y in corners]
    for index, point in enumerate(points):
        # Na ordem pedida, cada canto dobra para a direita; fora dela, a folha sairia cruzada.
        after, last = points[(index + 1) % 4], points[(index + 2) % 4]
        turn = (after.x() - point.x()) * (last.y() - after.y()) - (after.y() - point.y()) * (last.x() - after.x())
        if turn <= 1:
            raise PhotoError("Os cantos informados não formam um papel: a ordem é superior esquerdo, superior "
                             "direito, inferior direito e inferior esquerdo.")
    return QPolygonF(points)


def proportion_note(photo, corners, width_mm, height_mm) -> str | None:
    """Avisa quando o recorte da foto não tem a forma da folha."""
    points = _corner_points(photo, corners)
    across = (_side(points[0], points[1]) + _side(points[3], points[2])) / 2
    down = (_side(points[0], points[3]) + _side(points[1], points[2])) / 2
    ratio = (across / down) / (width_mm / height_mm)
    shapes = f"{across / down:.2f} e a folha do modelo, {width_mm / height_mm:.2f} (largura ÷ altura)"
    if tuple(corners) == WHOLE:
        if .96 <= ratio <= 1.04:
            return None
        return (f"A foto inteira tem a proporção {shapes}. Informe os cantos do papel na foto (o modo 'foto' mostra "
                "a régua para achá-los) ou acerte o tamanho do modelo; sem isso, as medidas saem deformadas.")
    if .85 <= ratio <= 1.18:
        return None  # a inclinação da foto já muda a proporção
    return (f"O papel marcado pelos cantos tem a proporção {shapes}. Confira os cantos e o tamanho do modelo; "
            "se um deles estiver errado, as medidas saem deformadas.")


def straighten(photo, corners, view, scale) -> QImage:
    """Pedaço ``view`` (mm a partir do canto da folha) da foto endireitada."""
    size = QSize(max(1, round(view.width() * scale)), max(1, round(view.height() * scale)))
    points = _corner_points(photo, corners)
    page = QRectF(-view.x() * scale, -view.y() * scale, view.page_width * scale, view.page_height * scale)
    # Reduzir muito de uma vez só perde linhas finas: antes, encolhe a foto inteira.
    factor = max(_side(points[0], points[1]) / page.width(), _side(points[0], points[3]) / page.height())
    if factor > 1.5:
        photo = photo.scaled(max(1, round(photo.width() / factor)), max(1, round(photo.height() / factor)),
                             Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        points = _corner_points(photo, corners)
    target = QPolygonF([page.topLeft(), page.topRight(), page.bottomRight(), page.bottomLeft()])
    transform = QTransform.quadToQuad(points, target)
    if not isinstance(transform, QTransform):
        raise PhotoError("Os cantos informados não formam um papel: confira a ordem e os valores.")
    image = QImage(size, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setTransform(transform)
    painter.drawImage(0, 0, photo)
    painter.end()
    return image


class View(QRectF):
    """Área mostrada, em mm, e o tamanho da folha inteira."""

    def __init__(self, area, page_width, page_height):
        super().__init__(area)
        self.page_width, self.page_height = page_width, page_height


# ---------------------------------------------------------------------------
# Contraste local ("tinta")
# ---------------------------------------------------------------------------

def _difference(image, other) -> None:
    painter = QPainter(image)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Difference)
    painter.drawImage(0, 0, other)
    painter.end()


def _paper(gray, scale) -> QImage:
    """Tom do papel em cada lugar: a mediana em volta, que ignora as letras."""
    per_mm = min(1.0, 700 / max(gray.width() / scale, gray.height() / scale))
    small = gray.scaled(max(1, round(gray.width() / scale * per_mm)), max(1, round(gray.height() / scale * per_mm)),
                        Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    small = small.convertToFormat(QImage.Format.Format_Grayscale8)
    width, height, stride, data = small.width(), small.height(), small.bytesPerLine(), bytes(small.constBits())
    across, down = max(1, math.ceil(width / PAPER_CELL)), max(1, math.ceil(height / PAPER_CELL))
    cells = QImage(across, down, QImage.Format.Format_RGB32)
    for row in range(down):
        center = (row + .5) * height / down
        lines = range(max(0, int(center) - PAPER_REACH), min(height, int(center) + PAPER_REACH + 1))
        for column in range(across):
            center = int((column + .5) * width / across)
            left, right = max(0, center - PAPER_REACH), min(width, center + PAPER_REACH + 1)
            values = sorted(b"".join(data[line * stride + left:line * stride + right] for line in lines))
            tone = values[len(values) // 2]
            cells.setPixel(column, row, 0xFF000000 | tone << 16 | tone << 8 | tone)
    return cells.scaled(gray.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def ink(image, scale) -> QImage:
    """O que contrasta com o papel em volta, claro sobre escuro ou o contrário."""
    gray = image.convertToFormat(QImage.Format.Format_Grayscale8)
    result = gray.convertToFormat(QImage.Format.Format_RGB32)
    _difference(result, _paper(gray, scale))
    return result


def _strengthen(image) -> QImage:
    result = image.copy()
    painter = QPainter(result)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    painter.drawImage(0, 0, image)
    painter.end()
    return result


def _tinted(image, color) -> QImage:
    result = image.copy()
    painter = QPainter(result)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
    painter.fillRect(result.rect(), color)
    painter.end()
    return result


def overlay(reference, model, scale) -> QImage:
    """Vermelho: só na foto. Azul: só no modelo. Escuro: os dois coincidem."""
    result = QImage(reference.size(), QImage.Format.Format_RGB32)
    result.fill(Qt.GlobalColor.white)
    _difference(result, _tinted(_strengthen(ink(reference, scale)), QColor(0, 255, 255)))
    _difference(result, _tinted(_strengthen(ink(model, scale)), QColor(255, 60, 0)))
    return result


class _Map:
    """Tinta como números: 0 é papel."""

    def __init__(self, image):
        gray = image.convertToFormat(QImage.Format.Format_Grayscale8)
        self.width, self.height, self.stride = gray.width(), gray.height(), gray.bytesPerLine()
        self.data = bytes(gray.constBits())

    def rows(self, left, right, top, bottom):
        left, right = max(0, left), min(self.width, right)
        return [sum(self.data[y * self.stride + left:y * self.stride + right])
                if 0 <= y < self.height and right > left else 0 for y in range(top, bottom)]

    def columns(self, left, right, top, bottom):
        top, bottom = max(0, top), min(self.height, bottom)
        return [sum(self.data[top * self.stride + x:bottom * self.stride:self.stride])
                if 0 <= x < self.width and bottom > top else 0 for x in range(left, right)]

    def window(self, left, top, width, height, step=1):
        """Pontos da janela em sequência; fora da imagem é papel."""
        parts = []
        for y in range(top, top + height, step):
            if not 0 <= y < self.height:
                parts.append(bytes(len(range(0, width, step))))
                continue
            row = self.data[y * self.stride:y * self.stride + self.width]
            if left < 0 or left + width > self.width:
                row = bytes(max(0, -left)) + row[max(0, left):max(0, left + width)]
                row = row[:width].ljust(width, b"\0")
                parts.append(row[::step])
            else:
                parts.append(row[left:left + width:step])
        return b"".join(parts)


def _likeness(first, second) -> float:
    """Correlação de -1 a 1 entre duas sequências do mesmo tamanho."""
    count = len(first)
    if count < 2:
        return 0.0
    total_a, total_b = sum(first), sum(second)
    spread_a = sum(map(mul, first, first)) - total_a * total_a / count
    spread_b = sum(map(mul, second, second)) - total_b * total_b / count
    if spread_a <= 1e-9 or spread_b <= 1e-9:
        return 0.0
    return (sum(map(mul, first, second)) - total_a * total_b / count) / math.sqrt(spread_a * spread_b)


# ---------------------------------------------------------------------------
# Comparação
# ---------------------------------------------------------------------------

class ReferenceCompare:
    def __init__(self, document, photo, *, corners=None, page_number=1, row=None, asset_provider=None,
                 model_dir=None, image_dir=""):
        plain, rich = row if row is not None else (None, None)
        self.check = ModelCheck(document, [plain] if plain is not None else None, [rich] if rich is not None else None,
                                asset_provider=asset_provider, model_dir=model_dir, image_dir=image_dir)
        self.plain, self.rich = plain, rich
        pages = [page for page in self.check.pages if page.id != "organogram"]
        if not 1 <= page_number <= len(pages):
            raise PhotoError(f"Página {page_number} inexistente; o modelo tem {len(pages)} página(s).")
        self.page = pages[page_number - 1]
        self.photo, self.corners = photo, tuple(corners or WHOLE)
        self.width_mm = self.page.width / self.page.units_mm
        self.height_mm = self.page.height / self.page.units_mm

    def _view(self, area=None) -> View:
        page = QRectF(0, 0, self.width_mm, self.height_mm)
        area = page if area is None else QRectF(*area).intersected(page)
        if area.width() < 2 or area.height() < 2:
            raise PhotoError("A área pedida fica fora da folha ou é pequena demais (mínimo de 2 mm).")
        return View(area, self.width_mm, self.height_mm)

    def _model(self, view, scale) -> QImage:
        """O modelo na mesma área e na mesma escala."""
        size = QSize(max(1, round(view.width() * scale)), max(1, round(view.height() * scale)))
        whole = max(self.page.width, self.page.height)
        side = min(whole, max(self.width_mm, self.height_mm) * scale)
        renderer = self.page.renderer
        if renderer.flow_box is not None and self.rich is not None:
            renderer = renderer.flow_page_renderers(self.rich, self.rich)[0]  # só a primeira folha
        image = renderer._render_page_preview(self.rich, max(1, round(side)), False)
        fx, fy = image.width() / self.width_mm, image.height() / self.height_mm
        crop = QRect(round(view.x() * fx), round(view.y() * fy), max(1, round(view.width() * fx)),
                     max(1, round(view.height() * fy)))
        image = image.convertToFormat(QImage.Format.Format_RGB32)
        if crop.size() != image.size():
            image = image.copy(crop)
        return image.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)

    def compare(self, mode=OVERLAY, *, area=None, max_side=1600, grid_mm=10.0, suggest=True) -> Comparison:
        notes = [note for note in (proportion_note(self.photo, self.corners, self.width_mm, self.height_mm),) if note]
        if mode == PHOTO:
            return Comparison(_photo_with_rulers(self.photo, self.corners, max_side), (), None, notes=notes)
        view = self._view(area)
        panels = 2 if mode == SIDE_BY_SIDE else 1
        # Lado a lado: a folha em pé fica ao lado; a deitada, embaixo.
        beside = view.height() >= view.width()
        across = view.width() * (panels if beside else 1)
        down = view.height() * (1 if beside else panels)
        scale = (max_side - panels * (RULER + EDGE)) / max(across, down)
        reference = straighten(self.photo, self.corners, view, scale)
        if mode == REFERENCE:
            images = [(reference, "")]
        elif mode == SIDE_BY_SIDE:
            images = [(reference, "Documento de referência"), (self._model(view, scale), "Modelo")]
        else:
            images = [(overlay(reference, self._model(view, scale), scale), "")]
        result = Comparison(_with_rulers(images, view, scale, grid_mm, beside),
                            tuple(round(value, 2) for value in (view.x(), view.y(), view.width(), view.height())),
                            round(scale, 2), notes=notes)
        result.colors = main_colors(reference)
        if suggest and mode != REFERENCE:
            result.layers, result.unmatched = self.suggestions()
        return result

    # -- quanto falta andar ---------------------------------------------------

    def _layers(self):
        page = self.page
        texts = {id(text.box): text for text in page.texts}
        for collection in ("boxes", "images", "shapes", "tables"):
            for item in page.template.get(collection, []):
                if not item.get("visible", True) or float(item.get("opacity", 1)) <= 0:
                    continue
                if item.get("is_document_background") or item.get("mask_shape_id"):
                    continue
                measured = None
                if collection == "boxes":
                    text = texts.get(id(item))
                    measured = self.check.ink(text, self.rich) if text is not None else None
                    if measured is None or measured.bounds.isEmpty():
                        continue
                    rect = measured.bounds
                else:
                    width, height = table_size(item) if collection == "tables" else (
                        float(item.get("width", 0) or 0), float(item.get("height", 0) or 0))
                    rect = _layer_transform(item, width, height).mapRect(QRectF(0, 0, width, height))
                rect = rect.intersected(page.rect)
                if rect.isEmpty() or rect.width() * rect.height() > page.width * page.height * .6:
                    continue  # molduras e fundos: servem mais ao olho do que à conta
                yield collection, item, rect, measured

    def _layer_ink(self, collection, item, region) -> QImage:
        """Só esta camada, com a folga que o contraste local precisa em volta."""
        template = {**self.page.template, "background_path": None,
                    **{key: [] for key in ("boxes", "images", "shapes", "tables", "signatures")}}
        template[collection] = [item]
        renderer = NativeRenderer(template, asset_provider=self.check.asset_provider)
        renderer.model_dir = self.page.renderer.model_dir
        renderer.dynamic_image_dir = self.page.renderer.dynamic_image_dir
        renderer._image_cache = self.page.renderer._image_cache
        scale = FINE / self.page.units_mm
        image = QImage(max(1, round(region.width() * scale)), max(1, round(region.height() * scale)),
                       QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        try:
            painter.scale(scale, scale)
            painter.translate(-region.topLeft())
            rich = self.rich if self.rich is not None else renderer._placeholder_row()
            renderer.paint_card(painter, self.plain if self.plain is not None else rich, rich)
        finally:
            painter.end()
        if collection == "images":
            flat = QImage(image.size(), QImage.Format.Format_RGB32)
            flat.fill(Qt.GlobalColor.white)
            painter = QPainter(flat)
            painter.drawImage(0, 0, image)
            painter.end()
            return ink(flat, FINE)
        # Texto branco sobre faixa escura também vale: conta onde há tinta, não a cor.
        painter = QPainter(image)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(image.rect(), Qt.GlobalColor.white)
        painter.end()
        flat = QImage(image.size(), QImage.Format.Format_RGB32)
        flat.fill(Qt.GlobalColor.black)
        painter = QPainter(flat)
        painter.drawImage(0, 0, image)
        painter.end()
        return ink(flat, FINE)

    def suggestions(self):
        page = self.page
        view = self._view()
        fine_image = ink(straighten(self.photo, self.corners, view, FINE), FINE)
        fine = _Map(fine_image)
        coarse = _Map(_shrunk(fine_image))
        stains = _Map(_stain(_shrunk(fine_image)))
        found, unmatched = [], []
        margin = (PAPER_REACH + PAPER_CELL) * page.units_mm
        for index, (collection, item, rect, measured) in enumerate(self._layers()):
            if index >= MAX_LAYERS:
                break
            region = rect.adjusted(-margin, -margin, margin, margin)
            patch = self._layer_ink(collection, item, region)
            entry = self._match(patch, rect, region, fine, coarse)
            line = collection == "boxes" and len(measured.polygons) == 1 and not item.get("rotation")
            guess = 1.0
            if line and (entry is None or entry[2] < SURE_SCORE):
                entry, guess = self._match_resized(patch, rect, region, fine, coarse, stains, entry)
            if line and entry is not None and entry[2] < MIN_TEXT_SCORE:
                entry = None  # na dúvida, melhor pedir que olhem a imagem do que sugerir errado
            name = self.check._layer_name(item, collection)
            if entry is None:
                unmatched.append({"camada": _identity(item), "nome": name})
                continue
            dx, dy, score, gain = entry
            result = {"camada": _identity(item), "nome": name, "coincidencia": round(score * 100)}
            size = self._text_size(patch, region, item, measured, fine, dx, dy, guess) if line else None
            if size is None and guess != 1.0:
                size = guess, dx + self._growth(item, measured, guess, "x")
            if size is not None:
                ratio, dx = size
                dy += self._growth(item, measured, ratio, "y")
                result["largura_na_foto_pct"] = round(ratio * 100)
                points = item.get("font_size")
                if isinstance(points, (int, float)) and points > 0:
                    result["_largura_mm"] = measured.width * ratio / page.units_mm
                    result["tamanho_sugerido_pt"] = round(points * ratio * 2) / 2
            if size is None and gain < MIN_GAIN:
                dx = dy = 0.0
            result["mover_x_mm"] = round(dx, 1) + 0.0 if abs(dx) >= MIN_SHIFT_MM else 0.0
            result["mover_y_mm"] = round(dy, 1) + 0.0 if abs(dy) >= MIN_SHIFT_MM else 0.0
            result["no_lugar"] = size is None and not result["mover_x_mm"] and not result["mover_y_mm"]
            found.append(result)
        return found, unmatched

    def _match_resized(self, patch, rect, region, fine, coarse, stains, entry):
        """Procura a linha de texto com a letra maior ou menor que a do modelo.

        Em outro tamanho as letras não se encaixam. Por isso a busca começa
        pela mancha do texto e só depois volta às letras, já na escala certa.
        """
        def attempt(factor, target, **options):
            image = patch if factor == 1 else patch.scaled(
                max(1, round(patch.width() * factor)), max(1, round(patch.height() * factor)),
                Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            return self._match(image, _grown(rect, factor), _grown(region, factor), fine, target, **options)

        tries = {factor: attempt(factor, stains, stain=True) for factor in (1.0, *TEXT_FACTORS)}
        tries = {factor: found for factor, found in tries.items() if found is not None}
        best, factor = entry, 1.0
        for near in sorted(tries, key=lambda factor: tries[factor][2], reverse=True)[:3]:
            for candidate in (near * .95, near * .975, near, near * 1.025, near * 1.05):
                found = attempt(candidate, coarse, around=tries[near][:2])
                if found is not None and (best is None or found[2] > best[2] + .02):
                    best, factor = found, candidate
        return best, factor

    @staticmethod
    def _growth(item, measured, ratio, axis) -> float:
        """Quanto o centro do texto anda sozinho ao mudar o tamanho da letra (mm, com o sinal trocado)."""
        bounds = measured.bounds
        if axis == "x":
            start, length, center = float(item.get("x", 0)), float(item.get("w", 0)), bounds.center().x()
            place = {"center": .5, "right": 1.0}.get(item.get("align", "left"), 0.0)
        else:
            start, length, center = float(item.get("y", 0)), float(item.get("h", 0)), bounds.center().y()
            place = {"center": .5, "bottom": 1.0}.get(item.get("vertical_align", "top"), 0.0)
        return -(center - (start + length * place)) * (ratio - 1) * 25.4 / 300

    def _match(self, patch_image, rect, region, fine, coarse, *, stain=False, around=None):
        """Deslocamento em mm até o melhor encaixe na foto, com a semelhança."""
        reach, middle = (SEARCH_MM, (0, 0)) if around is None else (3, (round(around[0]), round(around[1])))
        unit = self.page.units_mm
        left, top = rect.x() / unit, rect.y() / unit
        width, height = rect.width() / unit, rect.height() / unit
        inner_x, inner_y = (rect.x() - region.x()) / unit, (rect.y() - region.y()) / unit
        small = _shrunk(patch_image)
        small = _Map(_stain(small) if stain else small)
        # 1ª busca: 1 ponto por mm, em todas as direções.
        w, h = max(3, math.ceil(width) + 2), max(3, math.ceil(height) + 2)
        step = max(1, math.isqrt(max(1, w * h // 700)))
        base_x, base_y = round(left) - 1, round(top) - 1
        patch = small.window(round(inner_x) - 1, round(inner_y) - 1, w, h, step)
        scores = {}
        for dy in range(middle[1] - reach, middle[1] + reach + 1):
            for dx in range(middle[0] - reach, middle[0] + reach + 1):
                scores[dx, dy] = _likeness(patch, coarse.window(base_x + dx, base_y + dy, w, h, step))
        # Entre lugares parecidos, fica o mais perto.
        ranked = sorted(scores, key=lambda key: scores[key] - .004 * math.hypot(*key), reverse=True)
        places: list = []
        for key in ranked:
            if scores[key] < (MIN_STAIN_SCORE if stain else MIN_SCORE) or len(places) == (1 if stain else 4):
                break
            if all(math.dist(key, other) > 2 for other in places):
                places.append(key)
        whole = _Map(patch_image)
        found = [self._settle(whole, fine, place, (left, top, width, height), (inner_x, inner_y)) for place in places]
        if stain:
            return next(((dx, dy, scores[place], 1.0) for place, (dx, dy, _score) in zip(places, found)), None)
        # Um risco e uma palavra pequena se parecem de longe: decide quem casa também de perto.
        results = [(dx, dy, (scores[place] + score) / 2) for place, (dx, dy, score) in zip(places, found)]
        best = max(results, key=lambda entry: entry[2] - .004 * math.hypot(entry[0], entry[1]), default=None)
        if best is None or best[2] < MIN_SCORE:
            return None
        still = whole.window(round(inner_x * FINE), round(inner_y * FINE), *self._fine_size(width, height))
        here = fine.window(round(left * FINE), round(top * FINE), *self._fine_size(width, height))
        return *best, best[2] - (scores.get((0, 0), 0.0) + _likeness(still, here)) / 2

    @staticmethod
    def _fine_size(width, height):
        width, height = max(2, round(width * FINE)), max(2, round(height * FINE))
        return width, height, max(1, math.isqrt(max(1, width * height // 4000)))

    def _settle(self, whole, fine, place, rect, inner):
        """2ª busca: soma por linha e por coluna, com quatro vezes mais precisão."""
        left, top, width, height = rect
        inner_x, inner_y = inner
        shift_x, shift_y = place[0] * FINE, place[1] * FINE
        px, py = round(inner_x * FINE), round(inner_y * FINE)
        fx, fy = round(left * FINE), round(top * FINE)
        fw, fh = max(2, round(width * FINE)), max(2, round(height * FINE))
        pad = FINE
        own_rows = whole.rows(px, px + fw, py - pad, py + fh + pad)
        own_columns = whole.columns(px - pad, px + fw + pad, py, py + fh)
        for _ in range(2):
            shift_y = _refine(own_rows, lambda start, end: fine.rows(
                fx + round(shift_x), fx + round(shift_x) + fw, start, end), fy - pad, shift_y)
            shift_x = _refine(own_columns, lambda start, end: fine.columns(
                start, end, fy + round(shift_y), fy + round(shift_y) + fh), fx - pad, shift_x)
        score = _likeness(
            whole.window(px, py, *self._fine_size(width, height)),
            fine.window(fx + round(shift_x), fy + round(shift_y), *self._fine_size(width, height)))
        return shift_x / FINE, shift_y / FINE, score

    def _text_size(self, patch, region, item, measured, fine, dx, dy, guess):
        """Tamanho do texto na foto em relação ao do modelo; None quando são iguais."""
        unit = self.page.units_mm
        bounds = measured.bounds
        left, right = bounds.left() / unit, bounds.right() / unit
        # A letra do modelo é medida na imagem, como a da foto: a caixa do texto tem folgas que a tinta não tem.
        own_map, top = _Map(patch), (bounds.top() - region.y()) / unit
        own = _ink_span(own_map.columns(0, own_map.width, round(top * FINE),
                                        round((top + bounds.height() / unit) * FINE)), 0, FINE * own_map.width)
        if own is None:
            return None
        own_left, own_right = (region.x() / unit + value / FINE for value in own)
        gap = max(2.5, 1.5 * guess * measured.line_height / unit)
        expected = _grown(QRectF(left + dx, bounds.top() / unit + dy, right - left, bounds.height() / unit), guess)
        reach = max(SEARCH_MM, expected.width() * .25)
        start = round((expected.left() - reach) * FINE)
        columns = fine.columns(start, round((expected.right() + reach) * FINE), round(expected.top() * FINE),
                               round(expected.bottom() * FINE))
        span = _ink_span(columns, round(reach * FINE), gap * FINE)
        if span is None or span[0] == 0 or span[1] == len(columns):
            return None  # emenda com outra coisa: a largura não é a do texto
        found_left, found_right = ((start + value) / FINE for value in span)
        width = own_right - own_left
        ratio = (found_right - found_left) / max(.1, width)
        if guess != 1 and abs(ratio / guess - 1) > .1:
            return None  # mediu outra coisa junto ou só um pedaço: vale o tamanho em que as letras casaram
        if not .5 <= ratio <= 2 or abs(ratio - 1) < .03 or abs(ratio - 1) * width < 1:
            return None  # em textos curtos, a diferença é só o borrão da foto
        align = item.get("align", "left")
        if align == "center":
            return ratio, (found_left + found_right - own_left - own_right) / 2
        return ratio, found_right - own_right if align == "right" else found_left - own_left


def _ink_span(columns, margin, gap):
    """Começo e fim da tinta em volta do meio, sem pular vãos maiores que ``gap``."""
    inside = sorted(columns[margin:len(columns) - margin])
    if not inside:
        return None
    limit = max(inside[len(inside) * 3 // 4] * .35, 1)
    inked = [index for index, value in enumerate(columns) if value > limit]
    if not inked:
        return None
    first = last = min(range(len(inked)), key=lambda index: abs(inked[index] - len(columns) // 2))
    while first and inked[first] - inked[first - 1] <= gap:
        first -= 1
    while last + 1 < len(inked) and inked[last + 1] - inked[last] <= gap:
        last += 1
    return inked[first], inked[last] + 1


def _grown(rect, factor) -> QRectF:
    width, height = rect.width() * factor, rect.height() * factor
    return QRectF(rect.center().x() - width / 2, rect.center().y() - height / 2, width, height)


def _shrunk(image) -> QImage:
    return image.scaled(max(1, round(image.width() / FINE)), max(1, round(image.height() / FINE)),
                        Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _stain(image) -> QImage:
    """Borra as letras até sobrar a mancha de cada linha de texto."""
    small = image.scaled(max(1, round(image.width() / 3)), max(1, round(image.height() / 3)),
                         Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return small.scaled(image.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _refine(own, read, origin, shift) -> float:
    """Melhor encaixe de uma soma por linhas ou colunas, perto de ``shift``."""
    reach = round(1.5 * FINE)
    center = round(shift)
    other = read(origin + center - reach, origin + center + reach + len(own))
    scores = [_likeness(own, other[index:index + len(own)]) for index in range(2 * reach + 1)]
    best = max(range(len(scores)), key=scores.__getitem__)
    if scores[best] <= 0:
        return shift
    fraction = 0.0
    if 0 < best < len(scores) - 1:
        before, peak, after = scores[best - 1:best + 2]
        bend = before - 2 * peak + after
        fraction = (before - after) / (2 * bend) if bend < -1e-9 else 0.0
    return center + best - reach + fraction


def main_colors(image, count=6) -> list[dict]:
    """Cores mais presentes na foto, já juntas as parecidas."""
    small = image.scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    small = small.convertToFormat(QImage.Format.Format_RGB888)
    buckets: dict = {}
    data, stride = bytes(small.constBits()), small.bytesPerLine()
    for y in range(small.height()):
        row = data[y * stride:y * stride + small.width() * 3]
        for red, green, blue in zip(row[::3], row[1::3], row[2::3]):
            bucket = buckets.setdefault((red >> 5, green >> 5, blue >> 5), [0, 0, 0, 0])
            bucket[0] += 1
            bucket[1] += red
            bucket[2] += green
            bucket[3] += blue
    total = max(1, small.width() * small.height())
    colors: list[list] = []
    for amount, *sums in sorted(buckets.values(), reverse=True):
        color = [value / amount for value in sums]
        near = next((entry for entry in colors if max(abs(a - b) for a, b in zip(entry[1], color)) < 36), None)
        if near is not None:
            near[0] += amount
        else:
            colors.append([amount, color])
    colors.sort(key=lambda entry: entry[0], reverse=True)
    return [{"cor": "#" + "".join(f"{round(value):02x}" for value in color), "area_pct": round(100 * amount / total, 1)}
            for amount, color in colors[:count] if amount / total >= .002]


# ---------------------------------------------------------------------------
# Réguas
# ---------------------------------------------------------------------------

RULER = 34
EDGE = 16  # folga do outro lado, para o último número caber
_LINE = QColor(30, 110, 200, 70)
_TEXT = QColor("#1f3a5f")


def _ruler_font(painter):
    font = painter.font()
    font.setPixelSize(13)
    painter.setFont(font)


def _label_step(step, scale) -> int:
    """De quantas em quantas linhas escrever o número, sem encavalar."""
    return next((every for every in (1, 2, 5, 10, 20, 50) if every * step * scale >= 34), 100)


def _draw_scale(painter, rect, start_x, start_y, scale_x, scale_y, step, suffix):
    """Linhas de ``step`` em ``step`` e números em cima e à esquerda."""
    painter.setPen(QPen(_TEXT, 1))
    painter.drawText(QRectF(rect.x() - RULER, rect.y() - RULER, RULER - 5, 14),
                     Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, suffix)
    for horizontal, start, scale, length in ((True, start_x, scale_x, rect.width()),
                                             (False, start_y, scale_y, rect.height())):
        every = _label_step(step, scale)
        index = math.ceil(start / step - 1e-6)
        while (index * step - start) * scale <= length + .5:
            position = (index * step - start) * scale
            painter.setPen(QPen(_LINE, 1))
            if horizontal:
                painter.drawLine(QPointF(rect.x() + position, rect.y()), QPointF(rect.x() + position, rect.bottom()))
            else:
                painter.drawLine(QPointF(rect.x(), rect.y() + position), QPointF(rect.right(), rect.y() + position))
            if index % every == 0:
                painter.setPen(QPen(_TEXT, 1))
                label = f"{index * step:g}"
                if horizontal:
                    painter.drawText(QRectF(rect.x() + position - 24, rect.y() - 20, 48, 16),
                                     Qt.AlignmentFlag.AlignCenter, label)
                else:
                    painter.drawText(QRectF(rect.x() - RULER, rect.y() + position - 8, RULER - 5, 16),
                                     Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, label)
            index += 1


def _with_rulers(images, view, scale, grid_mm, beside) -> QImage:
    first = images[0][0]
    title = 20 if any(caption for _image, caption in images) else 0
    cell = QSize(first.width() + RULER + EDGE, first.height() + RULER + title + EDGE)
    canvas = QImage(cell.width() * (len(images) if beside else 1), cell.height() * (1 if beside else len(images)),
                    QImage.Format.Format_RGB32)
    canvas.fill(Qt.GlobalColor.white)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    _ruler_font(painter)
    for index, (image, caption) in enumerate(images):
        x = RULER + (index * cell.width() if beside else 0)
        y = RULER + title + (0 if beside else index * cell.height())
        painter.drawImage(x, y, image)
        painter.setPen(QPen(QColor("#8a94a3"), 1))
        painter.drawRect(QRect(x - 1, y - 1, image.width() + 1, image.height() + 1))
        rect = QRectF(x, y, image.width(), image.height())
        if caption:
            painter.setPen(_TEXT)
            painter.drawText(QRectF(x, y - RULER - title, image.width(), title), Qt.AlignmentFlag.AlignCenter, caption)
        if grid_mm:
            _draw_scale(painter, rect, view.x(), view.y(), scale, scale, grid_mm, "mm")
    painter.end()
    return canvas


def _photo_with_rulers(photo, corners, max_side) -> QImage:
    """A foto como está, com régua em % para achar os cantos do papel."""
    side = max_side - RULER - EDGE
    image = photo.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    canvas = QImage(image.width() + RULER + EDGE, image.height() + RULER + EDGE, QImage.Format.Format_RGB32)
    canvas.fill(Qt.GlobalColor.white)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    _ruler_font(painter)
    painter.drawImage(RULER, RULER, image)
    rect = QRectF(RULER, RULER, image.width(), image.height())
    _draw_scale(painter, rect, 0, 0, image.width() / 100, image.height() / 100, 5, "%")
    if tuple(corners) != WHOLE:
        painter.setPen(QPen(QColor("#e11d48"), 2))
        painter.drawPolygon(_corner_points(image, corners).translated(RULER, RULER))
    painter.end()
    return canvas
