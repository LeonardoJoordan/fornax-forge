"""Magnetismo do editor: guias, página e outros objetos (guias inteligentes).

As preferências valem para o programa todo (não vão para o modelo). Os alvos
são medidos uma vez por arraste; cada movimento só compara números.
"""
from dataclasses import dataclass, field

from PySide6.QtCore import QLineF, QPointF, QRectF
from PySide6.QtGui import QColor, QPen

SNAP_KINDS = ('text', 'image', 'shape', 'table', 'page', 'guides')
SNAP_MODES = ('edges', 'centers', 'spacing')
INDICATOR_COLOR = '#ff3d8b'
_SETTINGS_PREFIX = 'editor/snap/'


@dataclass
class SnapSettings:
    enabled: bool = True
    kinds: set = field(default_factory=lambda: set(SNAP_KINDS))
    modes: set = field(default_factory=lambda: set(SNAP_MODES))

    @property
    def objects(self):
        return bool(self.kinds & {'text', 'image', 'shape', 'table'})


CURRENT = SnapSettings()


def _as_list(value):
    if value is None:
        return None
    if isinstance(value, str):
        return [part for part in value.split(',') if part]
    return [str(part) for part in value]


def load_settings(settings):
    """Lê as preferências salvas; valores desconhecidos são ignorados."""
    enabled = settings.value(_SETTINGS_PREFIX + 'enabled', True)
    CURRENT.enabled = enabled if isinstance(enabled, bool) else str(enabled).lower() != 'false'
    for name, allowed in (('kinds', SNAP_KINDS), ('modes', SNAP_MODES)):
        saved = _as_list(settings.value(_SETTINGS_PREFIX + name, None))
        if saved is not None:
            setattr(CURRENT, name, {value for value in saved if value in allowed})
    return CURRENT


def save_settings(settings):
    settings.setValue(_SETTINGS_PREFIX + 'enabled', CURRENT.enabled)
    settings.setValue(_SETTINGS_PREFIX + 'kinds', ','.join(k for k in SNAP_KINDS if k in CURRENT.kinds))
    settings.setValue(_SETTINGS_PREFIX + 'modes', ','.join(m for m in SNAP_MODES if m in CURRENT.modes))


def item_kind(item):
    from .canvas_items import BackgroundItem, DesignerBox, ImageItem, RectangleItem, SignatureItem
    from .table_item import TableItem
    if isinstance(item, BackgroundItem) or getattr(item, 'is_document_background', False):
        return None
    if isinstance(item, DesignerBox):
        return 'text'
    if isinstance(item, RectangleItem):
        return 'shape'
    if isinstance(item, (ImageItem, SignatureItem)):
        return 'image'
    if isinstance(item, TableItem):
        return 'table'
    return None


def item_scene_rect(item):
    local = item.rect() if hasattr(item, 'rect') else item.boundingRect()
    return item.mapRectToScene(local)


class _Targets:
    __slots__ = ('guides_x', 'guides_y', 'lines_x', 'lines_y', 'rects')

    def __init__(self):
        self.guides_x, self.guides_y = [], []
        # (valor, 'edge' ou 'center', retângulo de origem ou None)
        self.lines_x, self.lines_y = [], []
        self.rects = []


def _excluded(scene):
    excluded = set()
    pending = list(scene.selectedItems()) + list(getattr(scene, '_drag_start_positions', {}) or {})
    while pending:
        item = pending.pop()
        if item in excluded:
            continue
        excluded.add(item)
        pending.extend(item.childItems())
    return excluded


def _build_targets(scene):
    from .canvas_items import Guideline, _document_rect
    targets = _Targets()
    settings = CURRENT
    if not settings.enabled:
        return targets
    edges, centers = 'edges' in settings.modes, 'centers' in settings.modes
    if 'page' in settings.kinds:
        page = _document_rect(scene)
        if not page.isEmpty():
            if edges:
                targets.lines_x += [(page.left(), 'edge', None), (page.right(), 'edge', None)]
                targets.lines_y += [(page.top(), 'edge', None), (page.bottom(), 'edge', None)]
            if centers:
                targets.lines_x.append((page.center().x(), 'center', None))
                targets.lines_y.append((page.center().y(), 'center', None))
    guides = 'guides' in settings.kinds
    excluded = _excluded(scene) if settings.objects else ()
    for item in scene.items():
        if isinstance(item, Guideline):
            if guides:
                (targets.guides_x if item.is_vertical else targets.guides_y).append(
                    item.x() if item.is_vertical else item.y())
            continue
        if not settings.objects or item.parentItem() is not None or item in excluded:
            continue
        if not item.isVisible():
            continue
        kind = item_kind(item)
        if kind is None or kind not in settings.kinds:
            continue
        rect = item_scene_rect(item)
        if rect.isEmpty() and rect.width() <= 0 and rect.height() <= 0:
            continue
        targets.rects.append(rect)
        if edges:
            targets.lines_x += [(rect.left(), 'edge', rect), (rect.right(), 'edge', rect)]
            targets.lines_y += [(rect.top(), 'edge', rect), (rect.bottom(), 'edge', rect)]
        if centers:
            targets.lines_x.append((rect.center().x(), 'center', rect))
            targets.lines_y.append((rect.center().y(), 'center', rect))
    return targets


def drag_targets(scene):
    """Alvos medidos no início do gesto (a vista zera o cache a cada clique)."""
    cached = getattr(scene, '_smart_snap_targets', None)
    owner = getattr(scene, '_drag_start_positions', None)
    if cached is None or getattr(scene, '_smart_snap_owner', None) is not owner:
        cached = scene._smart_snap_targets = _build_targets(scene)
        scene._smart_snap_owner = owner
    return cached


def reset(scene):
    scene._smart_snap_targets = None
    clear_indicators(scene)


def plain_targets(scene):
    """Listas simples (x, y) para o magnetismo do redimensionamento."""
    targets = drag_targets(scene)
    return (targets.guides_x + [value for value, kind, _ in targets.lines_x if kind == 'edge'],
            targets.guides_y + [value for value, kind, _ in targets.lines_y if kind == 'edge'])


def guide_targets(scene, vertical, exclude=None):
    """Onde uma guia arrastada gruda: página, objetos e outras guias.

    Segue o botão Magnetismo e as mesmas opções do arraste de objetos. Ao
    contrário dele, a seleção continua nos alvos: arrastar uma guia não move
    nenhum objeto. Devolve pares (posição, retângulo de origem ou None).
    """
    from .canvas_items import Guideline, _document_rect
    settings = CURRENT
    if not settings.enabled:
        return []
    edges, centers = 'edges' in settings.modes, 'centers' in settings.modes
    targets = []

    def add(rect):
        if vertical:
            low, mid, high = rect.left(), rect.center().x(), rect.right()
        else:
            low, mid, high = rect.top(), rect.center().y(), rect.bottom()
        if edges:
            targets.extend(((low, rect), (high, rect)))
        if centers:
            targets.append((mid, rect))

    if 'page' in settings.kinds:
        page = _document_rect(scene)
        if not page.isEmpty():
            add(page)
    for item in scene.items():
        if item is exclude:
            continue
        if isinstance(item, Guideline):
            if 'guides' in settings.kinds and item.is_vertical == vertical:
                targets.append((item.x() if vertical else item.y(), None))
            continue
        if item.parentItem() is not None or not item.isVisible():
            continue
        kind = item_kind(item)
        if kind is None or kind not in settings.kinds:
            continue
        rect = item_scene_rect(item)
        if rect.width() > 0 or rect.height() > 0:
            add(rect)
    return targets


def snap_guide(scene, value, targets, snap_distance, vertical):
    """Posição da guia depois do ímã, com a marca no objeto em que grudou."""
    best, best_distance = None, snap_distance
    for target, source in targets:
        distance = abs(value - target)
        if distance < best_distance:
            best, best_distance = (target, source), distance
    if best is None:
        clear_indicators(scene)
        return value
    target, source = best
    if source is None:
        clear_indicators(scene)
    elif vertical:
        set_indicators(scene, [QLineF(target, source.top(), target, source.bottom())])
    else:
        set_indicators(scene, [QLineF(source.left(), target, source.right(), target)])
    return target


def _spacing_options(rects, moving, horizontal):
    """Posições que repetem a distância entre dois vizinhos da mesma linha."""
    if horizontal:
        start, end, size = QRectF.left, QRectF.right, moving.width()
        overlaps = [r for r in rects if r.top() < moving.bottom() and r.bottom() > moving.top()]
    else:
        start, end, size = QRectF.top, QRectF.bottom, moving.height()
        overlaps = [r for r in rects if r.left() < moving.right() and r.right() > moving.left()]
    overlaps.sort(key=start)
    options = []
    for a, b in zip(overlaps, overlaps[1:]):
        gap = start(b) - end(a)
        if gap <= 0.5:
            continue
        # Depois de b ou antes de a, com a mesma distância entre a e b.
        options.append((end(b) + gap, ((end(a), start(b)), (end(b), end(b) + gap))))
        options.append((start(a) - gap - size, ((start(a) - gap, start(a)), (end(a), start(b)))))
        free = gap - size
        if free > 1:
            left = end(a) + free / 2
            options.append((left, ((end(a), left), (left + size, start(b)))))
    return options


def snap(scene, moving_rects, snap_distance):
    """Correção (dx, dy) e as marcas a desenhar para os retângulos em arraste."""
    settings = CURRENT
    if not settings.enabled or not moving_rects:
        set_indicators(scene, [])
        return 0.0, 0.0
    targets = drag_targets(scene)
    best = {'x': [snap_distance, 0.0, None], 'y': [snap_distance, 0.0, None]}

    def consider(axis, distance, delta, info):
        if distance < best[axis][0]:
            best[axis][:] = [distance, delta, info]

    for rect in moving_rects:
        for axis, guides, lines, low, mid, high in (
                ('x', targets.guides_x, targets.lines_x, rect.left(), rect.center().x(), rect.right()),
                ('y', targets.guides_y, targets.lines_y, rect.top(), rect.center().y(), rect.bottom())):
            for value in guides:
                for coordinate in (low, mid, high):
                    consider(axis, abs(coordinate - value), value - coordinate, None)
            for value, kind, source in lines:
                for coordinate in ((mid,) if kind == 'center' else (low, high)):
                    consider(axis, abs(coordinate - value), value - coordinate, ('line', value, source))

    union = QRectF(moving_rects[0])
    for rect in moving_rects[1:]:
        union = union.united(rect)
    if 'spacing' in settings.modes and targets.rects:
        for axis, horizontal, current in (('x', True, union.left()), ('y', False, union.top())):
            for position, gaps in _spacing_options(targets.rects, union, horizontal):
                consider(axis, abs(position - current), position - current, ('spacing', gaps))

    dx, dy = best['x'][1], best['y'][1]
    moved = union.translated(dx, dy)
    lines = []
    for axis in ('x', 'y'):
        info = best[axis][2]
        if info is None:
            continue
        if info[0] == 'line':
            _value, value, source = info
            reference = source if source is not None else moved
            if axis == 'x':
                top = min(reference.top(), moved.top())
                bottom = max(reference.bottom(), moved.bottom())
                lines.append(QLineF(value, top, value, bottom))
            else:
                left = min(reference.left(), moved.left())
                right = max(reference.right(), moved.right())
                lines.append(QLineF(left, value, right, value))
        else:
            # Distância repetida: um traço em cada vão igual (já na posição final).
            for first, second in info[1]:
                if axis == 'x':
                    y = moved.center().y()
                    lines.append(QLineF(first, y, second, y))
                else:
                    x = moved.center().x()
                    lines.append(QLineF(x, first, x, second))
    set_indicators(scene, lines)
    return dx, dy


def set_indicators(scene, lines):
    old = getattr(scene, '_snap_indicators', None) or []
    if not old and not lines:
        return
    scene._snap_indicators = lines
    area = QRectF()
    for line in list(old) + list(lines):
        area = area.united(QRectF(line.p1(), line.p2()).normalized())
    if not area.isNull():
        scene.update(area.adjusted(-40, -40, 40, 40))


def clear_indicators(scene):
    set_indicators(scene, [])


def paint_indicators(painter, scene):
    lines = getattr(scene, '_snap_indicators', None)
    if not lines:
        return
    pen = QPen(QColor(INDICATOR_COLOR), 1.5)
    pen.setCosmetic(True)
    painter.save()
    painter.setPen(pen)
    for line in lines:
        painter.drawLine(line)
        # Pequenas marcas nas pontas deixam claro o trecho medido.
        tick = 6 / max(0.001, abs(painter.transform().m11()))
        if line.dx() == 0:
            for point in (line.p1(), line.p2()):
                painter.drawLine(QPointF(point.x() - tick, point.y()), QPointF(point.x() + tick, point.y()))
        else:
            for point in (line.p1(), line.p2()):
                painter.drawLine(QPointF(point.x(), point.y() - tick), QPointF(point.x(), point.y() + tick))
    painter.restore()
