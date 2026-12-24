import math
import weakref
from contextlib import contextmanager
from shiboken6 import isValid
from uuid import uuid4
from pathlib import Path
from PySide6.QtWidgets import (QGraphicsLineItem, QGraphicsRectItem, QGraphicsTextItem,
                               QGraphicsItem, QInputDialog, QLineEdit, QGraphicsPixmapItem,
                               QStyle, QStyleOptionGraphicsItem)
from PySide6.QtCore import Qt, QPointF, QRectF, QLineF, QSize
from PySide6.QtGui import (QPen, QBrush, QColor, QTextCursor, QGuiApplication,
                           QPixmap, QPainterPathStroker,
                           QImageReader, QPainterPath, QPainter,
                           QImageIOHandler)
from core.i18n import tr
from core.image_bytes import LOW_DPI, decode_image_bytes
from core.long_text_field import (
    FIELD as LONG_TEXT_FIELD, MARKER as LONG_TEXT_MARKER, OTHER_HTML_KEY, field_html,
    restore_own_text, sample_text, use_field)
from core.text_layout import (
    build_document, configure_text_document, resolve_rich_text, text_geometry, variables_in_html)
from core.text_state import TextState
from .rotation_drag import (
    CORNERS as _ROTATION_CORNERS, RotationZone, init_rotation_zones, place_rotation_zones,
    set_rotation_zones_visible,
)
from core.text_effects import (active_shadow, normalize_shadow, shadow_bounds, paint_text_shadow,
    new_shadow_cache, object_shadow_bounds, paint_image_shadow)

DPI = 300

def mm_to_px(mm):
    return (mm * DPI) / 25.4

def px_to_mm(px):
    return (px * 25.4) / DPI

def _reader_logical_size(reader, raw_size):
    transform = reader.transformation()
    if transform & QImageIOHandler.Transformation.TransformationRotate90:
        return QSize(raw_size.height(), raw_size.width())
    return QSize(raw_size.width(), raw_size.height())

def image_below_recommended(item):
    """A imagem está grande demais para os pontos que o arquivo tem?"""
    if not isinstance(item, (ImageItem, SignatureItem)) or isinstance(item, RectangleItem):
        return False
    scale = max(item._current_w / max(item._logical_w, 1), item._current_h / max(item._logical_h, 1))
    return DPI / max(scale, 1e-6) < LOW_DPI


def _load_proxy_pixmap(path):
    """
    Carrega a imagem gerando um proxy leve na RAM se o lado maior ultrapassar 2048px.
    Retorna: (pixmap, logical_w, logical_h, proxy_scale)
    """
    if not path:
        # Formas vetoriais também usam este proxy. Um buffer vazio por aplicação
        # evita reservar 4 MB por forma, mantendo dimensões e escala históricas.
        app = QGuiApplication.instance()
        pix = getattr(app, '_fornax_empty_proxy', None)
        if pix is None:
            pix = QPixmap(1000, 1000)
            pix.fill(Qt.GlobalColor.transparent)
            app._fornax_empty_proxy = pix
        # QPixmap desanexa seus pixels na escrita: um item não modifica os demais.
        return QPixmap(pix), 1000.0, 1000.0, 1.0

    reader = QImageReader(path)
    reader.setAutoTransform(True)
    raw_size = reader.size()
    
    if raw_size.isEmpty():
        img = reader.read() if reader.canRead() else None
        pix = QPixmap.fromImage(img) if img is not None and not img.isNull() else QPixmap(path)
        return pix, float(pix.width()), float(pix.height()), 1.0

    logical_size = _reader_logical_size(reader, raw_size)
    logical_w = float(logical_size.width())
    logical_h = float(logical_size.height())
    
    MAX_SIDE = 2048.0
    longest_side = max(logical_w, logical_h)
    
    if longest_side <= MAX_SIDE:
        img = reader.read() if reader.canRead() else None
        pix = QPixmap.fromImage(img) if img is not None and not img.isNull() else QPixmap(path)
        if not pix.isNull():
            logical_w = float(pix.width())
            logical_h = float(pix.height())
        return pix, logical_w, logical_h, 1.0
        
    proxy_scale = MAX_SIDE / longest_side
    new_w = int(raw_size.width() * proxy_scale)
    new_h = int(raw_size.height() * proxy_scale)
    
    reader.setScaledSize(QSize(new_w, new_h))
    img = reader.read()
    pix = QPixmap.fromImage(img) if not img.isNull() else QPixmap(path)
    
    return pix, logical_w, logical_h, proxy_scale


def _load_proxy_pixmap_bytes(data):
    """Decodifica um asset autorizado sem materializá-lo no sistema de arquivos."""
    # Sem QBuffer do Python: com uma geração rodando, ele pode travar a
    # janela (ver core/image_bytes.py). A imagem já vem na orientação do EXIF.
    image = decode_image_bytes(data)
    if image.isNull():
        return _load_proxy_pixmap(None)
    logical_w = float(image.width())
    logical_h = float(image.height())
    longest = max(logical_w, logical_h)
    proxy_scale = min(1.0, 2048.0 / longest) if longest > 0 else 1.0
    if proxy_scale < 1.0:
        image = image.scaled(
            max(1, round(logical_w * proxy_scale)),
            max(1, round(logical_h * proxy_scale)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    return QPixmap.fromImage(image), logical_w, logical_h, proxy_scale


def _rotated_point(position, origin, angle, point):
    rad = math.radians(angle)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    dx = point.x() - origin.x()
    dy = point.y() - origin.y()
    return QPointF(
        position.x() + origin.x() + (dx * cos_a - dy * sin_a),
        position.y() + origin.y() + (dx * sin_a + dy * cos_a),
    )


def _rotated_vector(point, angle):
    rad = math.radians(angle)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    return QPointF(
        point.x() * cos_a - point.y() * sin_a,
        point.x() * sin_a + point.y() * cos_a,
    )


def _unrotated_vector(point, angle):
    return _rotated_vector(point, -angle)


def _item_pos_for_local_scene_point(item, local_point, scene_point):
    # ``setPos`` sempre recebe coordenadas do pai. Para itens de nível raiz,
    # esse sistema coincide com a cena; imagens dentro de máscaras, porém,
    # usam o sistema local da forma. Converter o ponto fixo antes do cálculo
    # evita que a posição da forma seja somada novamente no primeiro resize.
    parent = item.parentItem()
    target_point = (
        parent.mapFromScene(scene_point)
        if parent is not None
        else QPointF(scene_point)
    )
    origin = item.transformOriginPoint()
    local_from_origin = QPointF(local_point.x() - origin.x(), local_point.y() - origin.y())
    rotated_from_origin = _rotated_vector(local_from_origin, item.rotation())
    return QPointF(
        target_point.x() - origin.x() - rotated_from_origin.x(),
        target_point.y() - origin.y() - rotated_from_origin.y(),
    )


def _document_rect(scene):
    rect = getattr(scene, "_document_rect", None)
    if rect is not None:
        return QRectF(rect)
    return scene.sceneRect()


def _paint_with_document_fade(item, painter, draw_content, outside_opacity=0.25):
    """Pinta conteúdo fora da página atenuado, sem afetar filhos/alças.

    A opacidade do painter já inclui a opacidade própria e a dos pais do item;
    multiplicá-la mantém o comportamento cumulativo esperado.
    """
    scene = item.scene()
    if scene is None:
        draw_content()
        return

    document = _document_rect(scene)
    scene_bounds = item.sceneBoundingRect()
    if document.contains(scene_bounds):
        draw_content()
        return
    if not document.intersects(scene_bounds):
        painter.save()
        painter.setOpacity(painter.opacity() * outside_opacity)
        draw_content()
        painter.restore()
        return

    document_path = QPainterPath()
    document_path.addRect(document)
    local_document = item.mapFromScene(document_path)

    outside = QPainterPath()
    outside.addRect(item.boundingRect())
    outside = outside.subtracted(local_document)

    painter.save()
    painter.setClipPath(outside, Qt.ClipOperation.IntersectClip)
    painter.setOpacity(painter.opacity() * outside_opacity)
    draw_content()
    painter.restore()

    painter.save()
    painter.setClipPath(local_document, Qt.ClipOperation.IntersectClip)
    draw_content()
    painter.restore()


def _paint_with_mask_edit_fade(item, painter, draw_content, outside_opacity=0.25):
    """Exibe o excedente da imagem somente durante a edição da máscara."""
    parent = item.parentItem()
    if not isinstance(parent, RectangleItem) or not getattr(parent, '_mask_editing', False):
        draw_content()
        return
    mask_path = item.mapFromItem(parent, parent.drawing_path())
    outside = QPainterPath()
    outside.addRect(item.boundingRect())
    outside = outside.subtracted(mask_path)

    painter.save()
    painter.setClipPath(outside, Qt.ClipOperation.IntersectClip)
    painter.setOpacity(painter.opacity() * outside_opacity)
    draw_content()
    painter.restore()

    painter.save()
    painter.setClipPath(mask_path, Qt.ClipOperation.IntersectClip)
    draw_content()
    painter.restore()


def _paint_with_mask_clip(item, painter, draw_content):
    parent = item.parentItem()
    if not isinstance(parent, RectangleItem):
        draw_content()
        return
    painter.save()
    painter.setClipPath(item.mapFromItem(parent, parent.drawing_path()),
                        Qt.ClipOperation.IntersectClip)
    draw_content()
    painter.restore()


def _snap_targets(scene):
    """Alvos do redimensionamento: guias, página e bordas de outros objetos."""
    from . import smart_guides
    return smart_guides.plain_targets(scene)

def _get_dynamic_snap_distance(scene):
    if not scene: 
        return 15.0
    
    rect = _document_rect(scene)
    media_lados = (rect.width() + rect.height()) / 2.0
    base_dist = max(5.0, media_lados * 0.008)
    
    zoom = 1.0
    if scene.views():
        zoom = max(0.001, scene.views()[0].transform().m11())
        
    return base_dist / math.sqrt(zoom)


def _queue_selection_frame_refresh(item):
    scene = item.scene()
    if not scene or not scene.views():
        return
    window = scene.views()[0].window()
    if hasattr(window, '_queue_selection_frame_refresh'):
        window._queue_selection_frame_refresh()


def _board_item_center(item):
    return item.mapToScene(item.rect().center())


def _board_snap_step(scene, items):
    return scene._board_grid / 2 if items and all(isinstance(i, DesignerBox) for i in items) else scene._board_grid


def _snap_board_position(item, new_pos):
    scene = item.scene()
    if (not scene or not getattr(scene, '_board_grid', 0) or item.parentItem()
            or getattr(scene, '_board_snap_suspended', False)):
        return new_pos
    if scene.views() and getattr(scene.views()[0].window(), '_loading_board', False):
        return new_pos
    if getattr(item, '_resizing_from_handle', False):
        return new_pos
    starts = getattr(scene, '_drag_start_positions', {})
    moving = [i for i in scene.selectedItems() if i in starts and not i.parentItem() and hasattr(i, 'rect')]
    if len(moving) > 1 and item in moving and any(getattr(i, '_is_mouse_dragging', False) for i in moving):
        # Uma correção comum mantém as distâncias entre elementos de tamanhos diferentes.
        raw_delta = new_pos - starts[item]
        anchor = getattr(scene, '_board_drag_anchor', None)
        if anchor is None:
            bounds = QRectF()
            for member in moving:
                rect = member.mapRectToScene(member.rect()).translated(starts[member] - member.pos())
                bounds = bounds.united(rect)
            anchor = scene._board_drag_anchor = bounds.center()
        step = _board_snap_step(scene, moving)
        requested = anchor + raw_delta
        delta = QPointF(round(requested.x() / step) * step, round(requested.y() / step) * step) - anchor
        return starts[item] + delta
    center_offset = _board_item_center(item) - item.pos()
    step = _board_snap_step(scene, [item])
    center = new_pos + center_offset
    return QPointF(round(center.x() / step) * step, round(center.y() / step) * step) - center_offset


def _snap_position_to_guides(item, new_pos, w, h):
    scene = item.scene()
    if not scene:
        return new_pos
    grid = getattr(scene, '_board_grid', 0)
    if grid and not item.parentItem() and not getattr(item, 'is_document_background', False):
        return _snap_board_position(item, new_pos)

    sel = scene.selectedItems()
    leader = next((i for i in sel if getattr(i, '_is_mouse_dragging', False)), None)
    
    # Validação rigorosa: Só atua se houver arrastre e o estado coletivo estiver inicializado
    if not leader or not hasattr(scene, '_drag_start_positions') or item not in scene._drag_start_positions:
        return new_pos

    start_pos = scene._drag_start_positions[item]
    abs_delta = new_pos - start_pos

    # Hit de Cache: Garante que todos os itens leiam o exato mesmo vetor matemático no quadro atual
    cached_delta = getattr(scene, '_group_raw_delta', None)
    if cached_delta and abs(cached_delta.x() - abs_delta.x()) < 0.001 and abs(cached_delta.y() - abs_delta.y()) < 0.001:
        return new_pos + QPointF(getattr(scene, '_group_snap_dx', 0), getattr(scene, '_group_snap_dy', 0))

    dynamic_snap = _get_dynamic_snap_distance(scene)
    moving_rects = []

    # Batch Scan: mede todos os itens selecionados na posição pedida.
    for sel_item in sel:
        if sel_item not in scene._drag_start_positions:
            continue

        if hasattr(sel_item, 'rect'):
            iw, ih = sel_item.rect().width(), sel_item.rect().height()
        elif hasattr(sel_item, 'pixmap'):
            iw, ih = sel_item.pixmap().width(), sel_item.pixmap().height()
        else:
            continue

        cand_pos = scene._drag_start_positions[sel_item] + abs_delta

        local_points = [QPointF(0, 0), QPointF(iw, 0), QPointF(iw, ih), QPointF(0, ih)]
        parent = sel_item.parentItem()
        if parent is None:
            current_anchor = sel_item.pos()
            candidate_anchor = cand_pos
        else:
            # A posição de um item mascarado está no sistema local da forma,
            # enquanto guias e limites do documento usam coordenadas da cena.
            current_anchor = parent.mapToScene(sel_item.pos())
            candidate_anchor = parent.mapToScene(cand_pos)
        scene_shift = candidate_anchor - current_anchor
        scene_points = [sel_item.mapToScene(point) + scene_shift for point in local_points]
        xs = [p.x() for p in scene_points]
        ys = [p.y() for p in scene_points]
        moving_rects.append(QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys))))

    from . import smart_guides
    best_dx, best_dy = smart_guides.snap(scene, moving_rects, dynamic_snap)

    # Atualiza o cache do quadro
    scene._group_raw_delta = abs_delta
    scene._group_snap_dx = best_dx
    scene._group_snap_dy = best_dy

    scene_correction = QPointF(best_dx, best_dy)
    parent = item.parentItem()
    if parent is not None:
        inverse, invertible = parent.sceneTransform().inverted()
        if invertible:
            scene_correction = inverse.map(scene_correction) - inverse.map(QPointF(0, 0))
    return new_pos + scene_correction


class ResizeHandle(QGraphicsRectItem):
    MIN_WIDTH = 40
    MIN_HEIGHT = 30

    def __init__(self, parent, name, x_dir, y_dir, cursor):
        # Começamos com um tamanho padrão, mas ele será atualizado dinamicamente
        super().__init__(-6, -6, 12, 12, parent)
        self.name = name
        self.x_dir = x_dir
        self.y_dir = y_dir
        from core.themes import theme_color
        self.setBrush(QBrush(QColor(theme_color('handle'))))
        self.setPen(QPen(Qt.GlobalColor.white, 2))
        self.setAcceptHoverEvents(True)
        self.setCursor(cursor)
        self.setZValue(1000)
        self._is_resizing = False
        self._anchor_scene = None
        self._initial_w = 1.0
        self._initial_h = 1.0
        self.initial_ratio = 1.0

    def _anchor_local_point(self, w, h):
        if self.x_dir < 0:
            anchor_x = w
        elif self.x_dir > 0:
            anchor_x = 0
        else:
            anchor_x = w / 2

        if self.y_dir < 0:
            anchor_y = h
        elif self.y_dir > 0:
            anchor_y = 0
        else:
            anchor_y = h / 2

        return QPointF(anchor_x, anchor_y)

    def _resize_from_local_delta(self, local_delta):
        ratio = self.initial_ratio if self.initial_ratio > 0 else 1.0
        keep_proportion = self._keep_proportion()

        if self.x_dir and self.y_dir:
            raw_w = local_delta.x() * self.x_dir
            raw_h = local_delta.y() * self.y_dir
            if keep_proportion:
                diagonal = QPointF(1.0, 1.0 / ratio)
                diagonal_len_sq = diagonal.x() ** 2 + diagonal.y() ** 2
                projected_w = (
                    (raw_w * diagonal.x() + raw_h * diagonal.y())
                    / diagonal_len_sq
                )
                min_w = max(self.MIN_WIDTH, self.MIN_HEIGHT * ratio)
                new_w = max(min_w, projected_w)
                new_h = new_w / ratio
            else:
                new_w = max(self.MIN_WIDTH, raw_w)
                new_h = max(self.MIN_HEIGHT, raw_h)

        elif self.x_dir:
            raw_w = local_delta.x() * self.x_dir
            if keep_proportion:
                min_w = max(self.MIN_WIDTH, self.MIN_HEIGHT * ratio)
                new_w = max(min_w, raw_w)
                new_h = new_w / ratio
            else:
                new_w = max(self.MIN_WIDTH, raw_w)
                new_h = self._initial_h

        elif self.y_dir:
            raw_h = local_delta.y() * self.y_dir
            if keep_proportion:
                min_h = max(self.MIN_HEIGHT, self.MIN_WIDTH / ratio)
                new_h = max(min_h, raw_h)
                new_w = new_h * ratio
            else:
                new_w = self._initial_w
                new_h = max(self.MIN_HEIGHT, raw_h)

        else:
            new_w = self._initial_w
            new_h = self._initial_h

        return new_w, new_h

    def _active_point_factors(self):
        if self.x_dir and self.y_dir:
            fx = 1.0 if self.x_dir > 0 else 0.0
            fy = 1.0 if self.y_dir > 0 else 0.0
            return [(fx, fy)]

        if self.x_dir:
            fx = 1.0 if self.x_dir > 0 else 0.0
            return [(fx, 0.5)]

        if self.y_dir:
            fy = 1.0 if self.y_dir > 0 else 0.0
            return [(0.5, fy)]

        return []

    def _scene_point_from_factors(self, parent, anchor_scene, w, h, fx, fy):
        anchor_local = self._anchor_local_point(w, h)
        local_point = QPointF(w * fx, h * fy)
        local_delta = QPointF(
            local_point.x() - anchor_local.x(),
            local_point.y() - anchor_local.y(),
        )
        rotated_delta = _rotated_vector(local_delta, parent.rotation())
        return QPointF(
            anchor_scene.x() + rotated_delta.x(),
            anchor_scene.y() + rotated_delta.y(),
        )

    def _size_for_control(self, control_axis, control_value, base_w, base_h):
        ratio = self.initial_ratio if self.initial_ratio > 0 else 1.0
        keep_proportion = self._keep_proportion()

        if keep_proportion:
            if control_axis == "w":
                min_w = max(self.MIN_WIDTH, self.MIN_HEIGHT * ratio)
                w = max(min_w, control_value)
                return w, w / ratio

            min_h = max(self.MIN_HEIGHT, self.MIN_WIDTH / ratio)
            h = max(min_h, control_value)
            return h * ratio, h

        if control_axis == "w":
            return max(self.MIN_WIDTH, control_value), base_h
        return base_w, max(self.MIN_HEIGHT, control_value)

    def _control_axis_for_snap(self, is_vertical_guide):
        if self.x_dir and self.y_dir:
            return "w" if is_vertical_guide else "h"
        if self.x_dir:
            return "w"
        if self.y_dir:
            return "h"
        return None

    def _solve_snap_size(self, parent, anchor_scene, base_w, base_h, factors, target, coord_axis, control_axis):
        fx, fy = factors
        base_point = self._scene_point_from_factors(parent, anchor_scene, base_w, base_h, fx, fy)
        base_coord = base_point.x() if coord_axis == "x" else base_point.y()
        base_control = base_w if control_axis == "w" else base_h
        epsilon = max(1.0, abs(base_control) * 0.001)

        test_w, test_h = self._size_for_control(control_axis, base_control + epsilon, base_w, base_h)
        test_point = self._scene_point_from_factors(parent, anchor_scene, test_w, test_h, fx, fy)
        test_coord = test_point.x() if coord_axis == "x" else test_point.y()
        coefficient = (test_coord - base_coord) / epsilon
        if abs(coefficient) < 1e-6:
            return None

        snapped_control = base_control + (target - base_coord) / coefficient
        snapped_w, snapped_h = self._size_for_control(control_axis, snapped_control, base_w, base_h)
        snapped_point = self._scene_point_from_factors(parent, anchor_scene, snapped_w, snapped_h, fx, fy)
        snapped_coord = snapped_point.x() if coord_axis == "x" else snapped_point.y()
        final_distance = abs(snapped_coord - target)

        return {
            "axis": control_axis,
            "w": snapped_w,
            "h": snapped_h,
            "final_distance": final_distance,
        }

    def _solve_corner_snap_size(self, parent, anchor_scene, base_w, base_h, width_option, height_option):
        if not (self.x_dir and self.y_dir):
            return None

        factors = width_option["factors"]
        if factors != height_option["factors"]:
            return None

        base_point = self._scene_point_from_factors(parent, anchor_scene, base_w, base_h, *factors)
        epsilon_w = max(1.0, abs(base_w) * 0.001)
        epsilon_h = max(1.0, abs(base_h) * 0.001)

        point_w = self._scene_point_from_factors(
            parent,
            anchor_scene,
            base_w + epsilon_w,
            base_h,
            *factors,
        )
        point_h = self._scene_point_from_factors(
            parent,
            anchor_scene,
            base_w,
            base_h + epsilon_h,
            *factors,
        )

        dx_dw = (point_w.x() - base_point.x()) / epsilon_w
        dx_dh = (point_h.x() - base_point.x()) / epsilon_h
        dy_dw = (point_w.y() - base_point.y()) / epsilon_w
        dy_dh = (point_h.y() - base_point.y()) / epsilon_h
        determinant = dx_dw * dy_dh - dx_dh * dy_dw
        if abs(determinant) < 1e-6:
            return None

        target_x = width_option["target"]
        target_y = height_option["target"]
        rhs_x = target_x - base_point.x()
        rhs_y = target_y - base_point.y()

        delta_w = (rhs_x * dy_dh - dx_dh * rhs_y) / determinant
        delta_h = (dx_dw * rhs_y - rhs_x * dy_dw) / determinant
        snapped_w = max(self.MIN_WIDTH, base_w + delta_w)
        snapped_h = max(self.MIN_HEIGHT, base_h + delta_h)

        snapped_point = self._scene_point_from_factors(
            parent,
            anchor_scene,
            snapped_w,
            snapped_h,
            *factors,
        )
        
        snap_distance = _get_dynamic_snap_distance(parent.scene())
        if abs(snapped_point.x() - target_x) >= snap_distance:
            return None
        if abs(snapped_point.y() - target_y) >= snap_distance:
            return None

        return snapped_w, snapped_h

    def _snap_size_to_guides(self, parent, anchor_scene, w, h):
        scene = parent.scene()
        if not scene:
            return w, h

        snap_distance = _get_dynamic_snap_distance(scene)
        keep_proportion = self._keep_proportion()
        active_points = self._active_point_factors()
        best = None
        best_w = None
        best_h = None

        vertical_targets, horizontal_targets = _snap_targets(scene)
        targets = [(True, target) for target in vertical_targets]
        targets.extend((False, target) for target in horizontal_targets)

        for is_vertical, target in targets:
            coord_axis = "x" if is_vertical else "y"
            control_axis = self._control_axis_for_snap(is_vertical)
            if control_axis is None:
                continue

            for factors in active_points:
                scene_point = self._scene_point_from_factors(parent, anchor_scene, w, h, *factors)
                coord = scene_point.x() if coord_axis == "x" else scene_point.y()
                distance = abs(coord - target)
                if distance >= snap_distance:
                    continue

                solved = self._solve_snap_size(
                    parent,
                    anchor_scene,
                    w,
                    h,
                    factors,
                    target,
                    coord_axis,
                    control_axis,
                )
                if not solved or solved["final_distance"] >= snap_distance:
                    continue

                option = {
                    "distance": distance,
                    "factors": factors,
                    "target": target,
                    "coord_axis": coord_axis,
                    **solved,
                }
                if keep_proportion:
                    if best is None or option["distance"] < best["distance"]:
                        best = option
                elif control_axis == "w":
                    if best_w is None or option["distance"] < best_w["distance"]:
                        best_w = option
                elif best_h is None or option["distance"] < best_h["distance"]:
                    best_h = option

        if keep_proportion:
            if best:
                return best["w"], best["h"]
            return w, h

        if best_w and best_h:
            solved_corner = self._solve_corner_snap_size(parent, anchor_scene, w, h, best_w, best_h)
            if solved_corner:
                return solved_corner

        snapped_w = best_w["w"] if best_w else w
        snapped_h = best_h["h"] if best_h else h
        return snapped_w, snapped_h
    
    def update_handle_size(self):
        scene = self.scene()
        if not scene:
            return
            
        # Usamos a nossa inteligência de magnetismo para definir o tamanho da "pegada"
        size = _get_dynamic_snap_distance(scene)
        # Limitamos para a alça não ficar bizarramente gigante ou invisível
        handle_size = max(8.0, min(25.0, size))
        half = handle_size / 2.0
        
        self.setRect(-half, -half, handle_size, handle_size)

    def _keep_proportion(self):
        parent = self.parentItem()
        group_id = getattr(parent, 'group_id', None)
        grouped = False
        scene = parent.scene() if parent is not None else None
        if group_id is not None and scene is not None:
            members = [
                item for item in scene.items()
                if getattr(item, 'group_id', None) == group_id
                and item.parentItem() is None
                and not getattr(item, 'is_document_background', False)
                and item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            ]
            selected = set(scene.selectedItems())
            grouped = len(members) >= 2 and all(item in selected for item in members)
        return (
            grouped
            or getattr(parent, 'keep_proportion', True)
            or getattr(self, '_shift_proportion', False)
        )

    def paint(self, painter, option, widget=None):
        self.update_handle_size()
        super().paint(painter, option, widget)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._is_resizing = True
            parent = self.parentItem()
            if parent:
                if hasattr(parent, 'begin_resize_from_handle'):
                    parent.begin_resize_from_handle()
                self._shift_proportion = False
                self._initial_w, self._initial_h = _item_size(parent)
                self.initial_ratio = self._initial_w / self._initial_h if self._initial_h > 0 else 1.0
                anchor_local = self._anchor_local_point(self._initial_w, self._initial_h)
                self._anchor_scene = parent.mapToScene(anchor_local)
                if getattr(parent, 'shape_type', '') == 'line':
                    self._anchor_scene = parent.mapToScene(QPointF(self._initial_w if self.x_dir < 0 else 0, self._initial_h/2))
                scene = parent.scene()
                if scene and scene.views():
                    window = scene.views()[0].window()
                    if hasattr(window, 'begin_group_resize'):
                        window.begin_group_resize(
                            parent, self._anchor_scene, self._initial_w, self._initial_h
                        )
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._is_resizing:
            parent = self.parentItem()
            if parent:
                self._shift_proportion = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier) and isinstance(parent, RectangleItem)
                anchor_scene = self._anchor_scene or parent.mapToScene(
                    self._anchor_local_point(self._initial_w, self._initial_h)
                )
                scene_delta = QPointF(
                    event.scenePos().x() - anchor_scene.x(),
                    event.scenePos().y() - anchor_scene.y(),
                )
                if getattr(parent, 'shape_type', '') == 'line':
                    length = max(1, math.hypot(scene_delta.x(), scene_delta.y()))
                    angle = math.atan2(scene_delta.y(), scene_delta.x())
                    window = None
                    if parent.scene() and parent.scene().views():
                        window = parent.scene().views()[0].window()
                    group_session = getattr(window, '_group_resize_session', None)
                    if group_session and group_session.get('leader') is parent:
                        fixed_rotation = float(group_session['rotation'])
                        angle = math.radians(
                            fixed_rotation - (180 if self.x_dir < 0 else 0)
                        )
                        direction = QPointF(math.cos(angle), math.sin(angle))
                        length = max(
                            1,
                            scene_delta.x() * direction.x()
                            + scene_delta.y() * direction.y(),
                        )
                    if self._shift_proportion:
                        # Shift prende de 15° em 15°, como o giro pelo canto.
                        angle = round(angle / (math.pi / 12)) * math.pi / 12
                    endpoint = anchor_scene + QPointF(length * math.cos(angle), length * math.sin(angle))
                    center = (anchor_scene + endpoint) / 2
                    parent.resize_custom(length, self._initial_h)
                    parent.setRotation(math.degrees(angle) + (180 if self.x_dir < 0 else 0))
                    parent._resizing_from_handle = True
                    try:
                        parent.setPos(center.x()-length/2, center.y()-self._initial_h/2)
                    finally:
                        parent._resizing_from_handle = False
                    if window is not None and hasattr(window, 'update_group_resize'):
                        window.update_group_resize(parent, length, self._initial_h)
                    event.accept()
                    return
                local_delta = _unrotated_vector(scene_delta, parent.rotation())
                new_w, new_h = self._resize_from_local_delta(local_delta)
                new_w, new_h = self._snap_size_to_guides(parent, anchor_scene, new_w, new_h)

                if hasattr(parent, 'resize_from_handle'):
                    if parent.resize_from_handle(new_w, new_h) is False:
                        event.accept()
                        return
                    new_anchor_local = self._anchor_local_point(new_w, new_h)
                    new_pos = _item_pos_for_local_scene_point(parent, new_anchor_local, anchor_scene)
                    parent._resizing_from_handle = True
                    try:
                        parent.setPos(new_pos)
                    finally:
                        parent._resizing_from_handle = False
                    if parent.scene() and parent.scene().views():
                        window = parent.scene().views()[0].window()
                        if hasattr(window, 'update_group_resize'):
                            window.update_group_resize(parent, new_w, new_h)
                
                if parent.scene():
                    parent.scene().update() 
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._is_resizing:
            self._is_resizing = False
            self._shift_proportion = False
            self._anchor_scene = None
            # Gatilho do Undo/Redo
            if self.scene() and self.scene().views():
                win = self.scene().views()[0].window()
                if hasattr(win, 'save_snapshot'):
                    win.save_snapshot()
                if hasattr(win, 'end_group_resize'):
                    win.end_group_resize()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class SelectionResizeHandle(QGraphicsRectItem):
    """Alça da moldura temporária criada por uma seleção múltipla."""

    def __init__(self, frame, x_dir, y_dir, cursor):
        super().__init__(-6, -6, 12, 12, frame)
        from core.themes import theme_color
        self.x_dir = x_dir
        self.y_dir = y_dir
        self._frame = frame
        self._active = False
        self.setBrush(QBrush(QColor("#ffffff")))
        self.setPen(QPen(QColor(theme_color('canvas_selection')), 2))
        self.setCursor(cursor)
        self.setZValue(2)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        rect = QRectF(self._frame.rect())
        anchor_x = rect.right() if self.x_dir < 0 else rect.left() if self.x_dir > 0 else rect.center().x()
        anchor_y = rect.bottom() if self.y_dir < 0 else rect.top() if self.y_dir > 0 else rect.center().y()
        self._anchor = QPointF(anchor_x, anchor_y)
        self._initial_rect = rect
        self._pointer_offset = event.scenePos() - self.scenePos()
        self._active = self._frame.window.begin_multi_selection_resize(
            self._anchor, rect
        )
        event.accept()

    def mouseMoveEvent(self, event):
        if not self._active:
            super().mouseMoveEvent(event)
            return
        delta = event.scenePos() - self._pointer_offset - self._anchor
        width = max(self._initial_rect.width(), 0.001)
        height = max(self._initial_rect.height(), 0.001)
        if self.x_dir and self.y_dir:
            base = QPointF(width * self.x_dir, height * self.y_dir)
            scale = (delta.x() * base.x() + delta.y() * base.y()) / (
                base.x() ** 2 + base.y() ** 2
            )
        elif self.x_dir:
            scale = (delta.x() * self.x_dir) / width
        else:
            scale = (delta.y() * self.y_dir) / height
        self._frame.window.update_multi_selection_resize(max(0.02, scale))
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._active:
            self._active = False
            self._frame.window.end_multi_selection_resize()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class SelectionTransformFrame(QGraphicsRectItem):
    """Moldura única da seleção múltipla, sem entrar no modelo salvo."""

    HANDLE_SPECS = (
        (-1, -1, Qt.CursorShape.SizeFDiagCursor),
        (0, -1, Qt.CursorShape.SizeVerCursor),
        (1, -1, Qt.CursorShape.SizeBDiagCursor),
        (1, 0, Qt.CursorShape.SizeHorCursor),
        (1, 1, Qt.CursorShape.SizeFDiagCursor),
        (0, 1, Qt.CursorShape.SizeVerCursor),
        (-1, 1, Qt.CursorShape.SizeBDiagCursor),
        (-1, 0, Qt.CursorShape.SizeHorCursor),
    )

    def __init__(self, window):
        super().__init__()
        from core.themes import theme_color
        self.window = window
        self._is_selection_overlay = True
        pen = QPen(QColor(theme_color('canvas_selection')), 1.5, Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        self.setPen(pen)
        self.setBrush(Qt.BrushStyle.NoBrush)
        self.setZValue(10_000_000)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.handles = [
            SelectionResizeHandle(self, x_dir, y_dir, cursor)
            for x_dir, y_dir, cursor in self.HANDLE_SPECS
        ]
        # Fora dos cantos da moldura, arrastar gira a seleção inteira.
        self.rotation_zones = [
            RotationZone(self, x_dir, y_dir, screen_space=True)
            for x_dir, y_dir in _ROTATION_CORNERS
        ]
        self.hide()

    def update_bounds(self, bounds):
        bounds = QRectF(bounds)
        if self.rect() != bounds:
            self.setRect(bounds)
        left, right = bounds.left(), bounds.right()
        top, bottom = bounds.top(), bounds.bottom()
        cx, cy = bounds.center().x(), bounds.center().y()
        positions = (
            QPointF(left, top), QPointF(cx, top), QPointF(right, top),
            QPointF(right, cy), QPointF(right, bottom), QPointF(cx, bottom),
            QPointF(left, bottom), QPointF(left, cy),
        )
        for zone in self.rotation_zones:
            zone.setPos(QPointF(right if zone.x_dir > 0 else left,
                                bottom if zone.y_dir > 0 else top))
        for handle, position in zip(self.handles, positions):
            if handle.pos() == position and self.isVisible():
                continue
            # Essas alças ignoram o zoom: sua extensão em pixels precisa
            # entrar na região suja antiga e nova, incluindo antialiasing.
            scene = self.scene()
            views = scene.views() if scene else []
            previous = [(view, handle.deviceTransform(view.viewportTransform()).mapRect(handle.boundingRect())
                         if handle.isVisible() else None) for view in views]
            handle.setPos(position)
            for view, old_rect in previous:
                new_rect = handle.deviceTransform(view.viewportTransform()).mapRect(handle.boundingRect())
                for rect in ((new_rect,) if old_rect is None else (old_rect, new_rect)):
                    dirty = view.mapToScene(rect.adjusted(-2, -2, 2, 2).toAlignedRect()).boundingRect()
                    scene.update(dirty)


RESIZE_HANDLE_SPECS = (
    ("top_left", -1, -1, Qt.CursorShape.SizeFDiagCursor),
    ("top", 0, -1, Qt.CursorShape.SizeVerCursor),
    ("top_right", 1, -1, Qt.CursorShape.SizeBDiagCursor),
    ("right", 1, 0, Qt.CursorShape.SizeHorCursor),
    ("bottom_right", 1, 1, Qt.CursorShape.SizeFDiagCursor),
    ("bottom", 0, 1, Qt.CursorShape.SizeVerCursor),
    ("bottom_left", -1, 1, Qt.CursorShape.SizeBDiagCursor),
    ("left", -1, 0, Qt.CursorShape.SizeHorCursor),
)


def _item_size(item):
    if hasattr(item, 'rect'):
        rect = item.rect()
    else:
        rect = item.pixmap().rect()
    return float(rect.width()), float(rect.height())


def _handle_position(name, w, h):
    positions = {
        "top_left": QPointF(0, 0),
        "top": QPointF(w / 2, 0),
        "top_right": QPointF(w, 0),
        "right": QPointF(w, h / 2),
        "bottom_right": QPointF(w, h),
        "bottom": QPointF(w / 2, h),
        "bottom_left": QPointF(0, h),
        "left": QPointF(0, h / 2),
    }
    return positions[name]


def _init_resize_handles(item):
    item.resize_handles = {}
    for name, x_dir, y_dir, cursor in RESIZE_HANDLE_SPECS:
        handle = ResizeHandle(item, name, x_dir, y_dir, cursor)
        handle.hide()
        item.resize_handles[name] = handle
    item.handle_br = item.resize_handles["bottom_right"]
    init_rotation_zones(item)
    _update_resize_handles(item)


# Mudanças de transformação que movem as alças junto com o objeto.
_HANDLE_TRANSFORM_CHANGES = frozenset((
    QGraphicsItem.GraphicsItemChange.ItemRotationChange,
    QGraphicsItem.GraphicsItemChange.ItemScaleChange,
    QGraphicsItem.GraphicsItemChange.ItemTransformChange,
    QGraphicsItem.GraphicsItemChange.ItemTransformOriginPointChange,
))


def _invalidate_resize_handle_areas(item):
    """Inclui as alças antigas antes de mover ou girar um item selecionado.

    As alças ficam metade para fora do objeto. Quando o pai gira ou anda, o Qt
    nem sempre repinta a posição antiga delas: num giro rápido (arraste
    acelerado da rotação, botões de 90°) elas pulam mais que o próprio tamanho
    e deixavam rastros fora do objeto. Também cobre as alças de um item filho,
    como a imagem dentro de uma máscara.
    """
    scene = item.scene()
    if scene is None:
        return
    pending = [item]
    while pending:
        current = pending.pop()
        for handle in getattr(current, 'resize_handles', {}).values():
            if handle.isVisible():
                scene.update(handle.sceneBoundingRect())
        pending.extend(child for child in current.childItems() if hasattr(child, 'resize_handles'))


def _update_resize_handles(item):
    if not hasattr(item, 'resize_handles'):
        return
    w, h = _item_size(item)
    for name, handle in item.resize_handles.items():
        handle.update_handle_size()
        handle.setPos(_handle_position(name, w, h))
    place_rotation_zones(item, w, h)


def _set_resize_handles_visible(item, visible):
    if not hasattr(item, 'resize_handles'):
        return
    visible = bool(visible and getattr(item, 'overlays_enabled', True))
    scene = item.scene()
    if visible and scene:
        roots = {
            selected.parentItem()
            if isinstance(selected.parentItem(), RectangleItem)
            else selected
            for selected in scene.selectedItems()
            if hasattr(selected, 'resize_handles')
        }
        if len(roots) >= 2:
            visible = False
    for handle in item.resize_handles.values():
        handle.setVisible(visible)
    set_rotation_zones_visible(item, visible)


class Guideline(QGraphicsLineItem):
    def __init__(self, position_px, is_vertical=True):
        super().__init__()
        self.is_vertical = is_vertical
        self._is_mouse_dragging = False
        self._snap_targets = []
        
        if is_vertical:
            self.setPos(position_px, 0)
        else:
            self.setPos(0, position_px)

        from core.themes import theme_color
        pen = QPen(QColor(theme_color('guide')), 1, Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        self.setPen(pen)

        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | 
                      QGraphicsItem.GraphicsItemFlag.ItemIsSelectable |
                      QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setZValue(10)

    def update_workspace_extent(self, rect=None):
        """Estende a guia à área navegável, sem alterar sua posição ou o snap."""
        scene = self.scene()
        if scene is None:
            return
        rect = scene.sceneRect() if rect is None else rect
        if self.is_vertical:
            start = QPointF(self.x(), rect.top())
            end = QPointF(self.x(), rect.bottom())
        else:
            start = QPointF(rect.left(), self.y())
            end = QPointF(rect.right(), self.y())
        line = QLineF(self.mapFromScene(start), self.mapFromScene(end))
        if line != self.line():
            self.setLine(line)

    def shape(self):
        path = super().shape()
        stroker = QPainterPathStroker()
        
        hitbox_width = 15.0
        if self.scene():
            # Aproveitamos a nossa inteligência de zoom/escala para a espessura do clique
            hitbox_width = _get_dynamic_snap_distance(self.scene())
            # Limitamos para não ficar nem impossível de clicar, nem cobrir a tela toda
            hitbox_width = max(10.0, min(40.0, hitbox_width))
            
        stroker.setWidth(hitbox_width) 
        return stroker.createStroke(path)
    
    def paint(self, painter, option, widget=None):
        option.state &= ~QStyle.StateFlag.State_Selected
        super().paint(painter, option, widget)
    
    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemSceneHasChanged:
            # Também cobre criação, carregamento e restauração pelo histórico.
            self.update_workspace_extent()
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and self.scene():
            new_pos = value
            
            value = new_pos.x() if self.is_vertical else new_pos.y()
            if self._is_mouse_dragging:
                from . import smart_guides
                scene = self.scene()
                value = smart_guides.snap_guide(scene, value, self._snap_targets,
                                                _get_dynamic_snap_distance(scene), self.is_vertical)
            return QPointF(value, 0) if self.is_vertical else QPointF(0, value)
            
        # --- Feedback visual: Muda apenas a cor quando selecionada ---
        if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            is_selected = bool(value)
            from core.themes import theme_color
            color = theme_color('warning' if is_selected else 'guide')
            
            pen = QPen(QColor(color), 1, Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            self.setPen(pen)
                
        return super().itemChange(change, value)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            from . import smart_guides
            # Medidos uma vez por arraste, como no arraste de objetos.
            self._snap_targets = smart_guides.guide_targets(self.scene(), self.is_vertical, exclude=self)
            self._is_mouse_dragging = True
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._is_mouse_dragging = False
            if self.scene():
                from . import smart_guides
                smart_guides.clear_indicators(self.scene())
        super().mouseReleaseEvent(event)
        # Salva snapshot após mover a guia, igual aos outros itens
        scene = self.scene()
        if scene and scene.views():
            win = scene.views()[0].window()
            rulers = getattr(win, 'ruler_workspace', None)
            if (event.button() == Qt.MouseButton.LeftButton and rulers
                    and self.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable):
                ruler = rulers.left if self.is_vertical else rulers.top
                if ruler.rect().contains(ruler.mapFromGlobal(event.screenPos())):
                    scene.removeItem(self)
            if hasattr(win, 'save_snapshot'):
                win.save_snapshot()


def _item_shadow_cache(item):
    owner = item.scene() or item
    if not hasattr(owner, '_text_shadow_cache'):
        owner._text_shadow_cache = new_shadow_cache()
    return owner._text_shadow_cache


class ImageItem(QGraphicsPixmapItem):
    SNAP_DISTANCE = 15

    def __init__(self, pixmap_path=None, parent=None, *, pixmap_data=None, asset_reference=None,
                 loaded_proxy=None):
        pixmap, logical_w, logical_h, proxy_scale = loaded_proxy if loaded_proxy is not None else (
            _load_proxy_pixmap_bytes(pixmap_data)
            if pixmap_data is not None else _load_proxy_pixmap(pixmap_path)
        )
            
        super().__init__(pixmap)
        self.shadow = {}
        self._original_path = asset_reference or pixmap_path or ""
        self._logical_w = logical_w
        self._logical_h = logical_h
        self._current_w = logical_w
        self._current_h = logical_h
        self._proxy_scale = proxy_scale
        
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable |
            QGraphicsItem.GraphicsItemFlag.ItemIsSelectable |
            QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self._proxy_pixmap = pixmap
        self.setZValue(1)
        
        self.keep_proportion = True
        self.has_link = False
        self.link_key = ""
        self.mask_shape_id = None
        self.mask_order = 0
        _init_resize_handles(self)
        self.update_center()

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            parent = self.parentItem()
            mask_allows_edit = not isinstance(parent, RectangleItem) or bool(
                getattr(parent, '_mask_editing', False)
            )
            can_resize = mask_allows_edit and self.isSelected() and bool(
                self.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            )
            _set_resize_handles_visible(self, can_resize)

        if change in _HANDLE_TRANSFORM_CHANGES and self.scene():
            _invalidate_resize_handle_areas(self)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and self.scene():
            _invalidate_resize_handle_areas(self)
            new_pos = value
            w, h = self._current_w, self._current_h
            return _snap_position_to_guides(self, new_pos, w, h)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            _queue_selection_frame_refresh(self)
        if change in (QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemRotationHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemOpacityHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemVisibleHasChanged):
            self._update_parent_shadow()
        return super().itemChange(change, value)

    def _update_parent_shadow(self):
        parent = self.parentItem()
        if isinstance(parent, RectangleItem) and active_shadow({'shadow': parent.shadow}):
            parent.update()

    def rect(self):
        return QRectF(0, 0, self._current_w, self._current_h)
        
    def boundingRect(self):
        return object_shadow_bounds(self.rect(), getattr(self, 'shadow', {}))

    def set_shadow(self, value):
        self.prepareGeometryChange()
        self.shadow = normalize_shadow(value)
        self.update()

    def shape(self):
        path = QPainterPath()
        path.addRect(self.rect())
        parent = self.parentItem()
        if isinstance(parent, RectangleItem) and not getattr(parent, '_mask_editing', False):
            path = path.intersected(self.mapFromItem(parent, parent.drawing_path()))
        return path

    def contains(self, point):
        return self.shape().contains(point)
        
    def paint(self, painter, option, widget=None):
        def draw_content():
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if active_shadow({'shadow': self.shadow}):
                paint_image_shadow(painter, self.pixmap().toImage(), self.rect(), self.shadow,
                                   _item_shadow_cache(self))
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(self.rect(), self.pixmap(), QRectF(self.pixmap().rect()))
        parent = self.parentItem()
        if isinstance(parent, RectangleItem) and getattr(parent, '_mask_editing', False):
            _paint_with_mask_edit_fade(
                self, painter,
                lambda: _paint_with_document_fade(self, painter, draw_content),
            )
        elif isinstance(parent, RectangleItem):
            _paint_with_mask_clip(
                self, painter,
                lambda: _paint_with_document_fade(self, painter, draw_content),
            )
        else:
            _paint_with_document_fade(self, painter, draw_content)

    def update_center(self):
        r = self.rect()
        self.setTransformOriginPoint(r.width() / 2, r.height() / 2)

    def resize_by_longest_side(self, size_px):
        w = self._logical_w
        h = self._logical_h
        if w > h:
            new_w = size_px
            new_h = (h * size_px) / w
        else:
            new_h = size_px
            new_w = (w * size_px) / h
        self.resize_custom(new_w, new_h)

    def resize_custom(self, w, h):
        if w <= 0 or h <= 0: return
        self.prepareGeometryChange()
        self._current_w = w
        self._current_h = h
        if hasattr(self, 'handle_br'):
            _update_resize_handles(self)
        self.update_center()
        self._update_parent_shadow()

    def resize_from_handle(self, w, h):
        self.resize_custom(w, h)

    def hide_resize_handles(self):
        _set_resize_handles_visible(self, False)

    def mousePressEvent(self, event):
        scene = self.scene()
        pre_selected = scene.selectedItems() if scene else []

        super().mousePressEvent(event)

        if event.button() == Qt.MouseButton.LeftButton:
            self._is_mouse_dragging = True
            if scene:
                post_selected = scene.selectedItems()
                drag_items = pre_selected if self in pre_selected else post_selected
                if self not in drag_items:
                    drag_items.append(self)
                scene._drag_start_positions = {i: i.pos() for i in drag_items}
                scene._group_raw_delta = None
                scene._board_drag_anchor = None

    def mouseReleaseEvent(self, event):
        self._is_mouse_dragging = False
        scene = self.scene()
        has_moved = False
        if scene and hasattr(scene, '_drag_start_positions'):
            start_pos = scene._drag_start_positions.get(self)
            if start_pos is not None and start_pos != self.pos():
                has_moved = True
            scene._group_raw_delta = None
            scene._board_drag_anchor = None
        
        super().mouseReleaseEvent(event)
        
        if has_moved and scene and scene.views():
            win = scene.views()[0].window()
            if hasattr(win, 'save_snapshot'):
                win.save_snapshot()

class RectangleItem(ImageItem):
    """Retângulo vetorial editável com as alças dos demais objetos."""
    def __init__(self, width, height, color='#ffffff'):
        super().__init__(None)
        self.fill_color = color
        self.shape_type = 'rectangle'
        self.line_body = True
        self.outline_enabled = False
        self.outline_color = '#000000'
        self.outline_width = mm_to_px(0.2)
        self.outline_position = 'inside'
        self.outline_join = 'miter'
        self.corner_radius = 0.0
        self.corner_radii = {
            'top_left': 0.0, 'top_right': 0.0,
            'bottom_right': 0.0, 'bottom_left': 0.0,
        }
        self.corner_radii_linked = True
        self.fill_opacity = 1.0
        self.outline_opacity = 1.0
        self.custom_name = tr('Plano de fundo')
        self.keep_proportion = False
        self._mask_editing = False
        self._mask_overlay = None
        self.mask_group_id = None
        self.dynamic_image_field = ""
        self.dynamic_image_fit = "cover"
        self.resize_custom(width, height)

    def masked_images(self):
        return sorted(
            (
                child for child in self.childItems()
                if isinstance(child, ImageItem) and not isinstance(child, RectangleItem)
            ),
            key=lambda child: getattr(child, 'mask_order', 0),
        )

    def refresh_mask_structure(self):
        children = self.masked_images()
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemClipsChildrenToShape, False)
        if not self._mask_editing:
            # Fora do modo de enquadramento, a imagem é conteúdo da máscara:
            # pode ser selecionada pela lista de camadas, mas não intercepta
            # cliques nem pode ser arrastada diretamente sobre o canvas.
            for child in children:
                child.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                child.hide_resize_handles()
        if children:
            if self._mask_overlay is None:
                self._mask_overlay = MaskOutlineOverlay(self)
            self._mask_overlay.setVisible(bool(self.outline_enabled))
            self._mask_overlay.update()
        elif self._mask_overlay is not None:
            self._mask_overlay.setVisible(False)
        self.update()

    def paint(self, painter, option, widget=None):
        if getattr(self, 'is_document_background', False):
            painter.setClipRect(self.rect())
        from core.object_style import paint_shape_path, paint_shape_shadow
        def draw_content():
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if active_shadow({'shadow': self.shadow}) and not getattr(self, 'is_document_background', False):
                images = [(child.pixmap().toImage(), dict(x=child.x(), y=child.y(),
                            width=child.rect().width(), height=child.rect().height(),
                            rotation=child.rotation(), opacity=child.opacity()))
                          for child in self.masked_images() if child.isVisible()]
                paint_shape_shadow(painter, self.drawing_path(), self.style_data(), _item_shadow_cache(self), images)
            paint_shape_path(painter, self.drawing_path(), self.style_data())
        if getattr(self, 'is_document_background', False):
            draw_content()
        else:
            _paint_with_document_fade(self, painter, draw_content)

    def style_data(self):
        return {key: getattr(self, key) for key in (
            'shape_type', 'line_body', 'fill_color', 'fill_opacity', 'outline_enabled',
            'outline_color', 'outline_opacity', 'outline_width',
            'outline_position', 'outline_join', 'corner_radius',
            'corner_radii', 'corner_radii_linked', 'dynamic_image_field',
            'dynamic_image_fit', 'shadow')}

    def drawing_path(self):
        path = QPainterPath()
        if getattr(self, 'shape_type', 'rectangle') == 'line':
            radius = min(max(0, self.corner_radius), self.rect().width() / 2, self.rect().height() / 2)
            path.addRoundedRect(self.rect(), radius, radius)
        elif getattr(self, 'shape_type', 'rectangle') in ('ellipse', 'circle'):
            path.addEllipse(self.rect())
        else:
            from core.object_style import rounded_rect_path
            radii = dict(getattr(self, 'corner_radii', {}) or {})
            radii.setdefault('all', getattr(self, 'corner_radius', 0))
            path = rounded_rect_path(self.rect(), radii)
        return path

    def contains(self, point):
        return self.shape().contains(point)

    def shape(self):
        path = self.drawing_path()
        if getattr(self, 'shape_type', '') == 'line':
            stroker = QPainterPathStroker()
            stroker.setWidth(max(self.outline_width, 10))
            return path.united(stroker.createStroke(path))
        return path

    def boundingRect(self):
        from core.object_style import outline_margin
        if not hasattr(self, 'outline_enabled') or getattr(self, 'is_document_background', False):
            return self.rect()
        margin = outline_margin(self.style_data())
        if self.shape_type == 'line':
            margin = max(5, margin)
        return object_shadow_bounds(self.rect().adjusted(-margin, -margin, margin, margin), self.shadow)

    def resize_custom(self, w, h):
        if getattr(self, 'is_document_background', False) and not getattr(self, '_syncing_document', False):
            return
        old_w = getattr(self, '_current_w', 0.0)
        old_h = getattr(self, '_current_h', 0.0)
        children = self.masked_images() if hasattr(self, '_mask_editing') else []
        if self._mask_overlay is not None:
            self._mask_overlay.prepareGeometryChange()
        super().resize_custom(w, h)
        if children and old_w > 0 and old_h > 0 and not self._mask_editing:
            scale_x = w / old_w
            scale_y = h / old_h
            for child in children:
                child.setPos(child.x() * scale_x, child.y() * scale_y)
                child.resize_custom(child.rect().width() * scale_x,
                                    child.rect().height() * scale_y)
        if self._mask_overlay is not None:
            self._mask_overlay.update()

    def itemChange(self, change, value):
        if getattr(self, 'is_document_background', False):
            if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange:
                return QPointF(0, 0)
            if change == QGraphicsItem.GraphicsItemChange.ItemRotationChange:
                return 0.0
            if change == QGraphicsItem.GraphicsItemChange.ItemZValueChange:
                return -100.0
            if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
                _set_resize_handles_visible(self, False)
                return value
        return super().itemChange(change, value)

    def bind_document(self, rect):
        self.is_document_background = True
        self.outline_position = 'inside'
        self._syncing_document = True
        self.resize_custom(rect.width(), rect.height())
        self._syncing_document = False
        self.setPos(0, 0)
        self.setRotation(0)
        self.setZValue(-100)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, False)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        _set_resize_handles_visible(self, False)


class MaskOutlineOverlay(QGraphicsItem):
    """Contorno não interativo desenhado acima do conteúdo de uma máscara."""

    def __init__(self, shape):
        super().__init__(shape)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setZValue(1_000_000)

    def boundingRect(self):
        parent = self.parentItem()
        return parent.boundingRect() if parent else QRectF()

    def paint(self, painter, option, widget=None):
        parent = self.parentItem()
        if not isinstance(parent, RectangleItem) or not parent.outline_enabled:
            return
        from core.object_style import paint_shape_path
        data = parent.style_data()
        data['fill_opacity'] = 0.0
        paint_shape_path(painter, parent.drawing_path(), data)


class BackgroundItem(ImageItem):
    """
    Herdando de ImageItem, o fundo atua como um PowerClip (Máscara de Corte).
    Ele ganha alças de redimensionamento e vira uma camada livre (Z-Value -100), 
    mas é renderizado estritamente dentro da área da prancheta.
    """
    def __init__(self, pixmap_path=None, parent=None, *, pixmap_data=None, asset_reference=None,
                 loaded_proxy=None):
        super().__init__(
            pixmap_path, parent, pixmap_data=pixmap_data,
            asset_reference=asset_reference, loaded_proxy=loaded_proxy,
        )
        self.setZValue(-100)

    def paint(self, painter, option, widget=None):
        """MÁGICA VISUAL: Corta a pintura da imagem nas bordas exatas do documento."""
        if self.scene():
            path = QPainterPath()
            path.addRect(_document_rect(self.scene()))
            local_path = self.mapFromScene(path) # Traduz as coordenadas do documento para as da imagem
            
            # Aplica a máscara (PowerClip)
            painter.setClipPath(local_path)
            
        super().paint(painter, option, widget)

    def shape(self):
        path = QPainterPath()
        path.addRect(self.rect())
        return path
    
class SignatureItem(QGraphicsPixmapItem):
    SNAP_DISTANCE = 15

    def __init__(self, pixmap_path=None, parent=None, *, pixmap_data=None, asset_reference=None,
                 loaded_proxy=None):
        pixmap, logical_w, logical_h, proxy_scale = loaded_proxy if loaded_proxy is not None else (
            _load_proxy_pixmap_bytes(pixmap_data)
            if pixmap_data is not None else _load_proxy_pixmap(pixmap_path)
        )
        
        super().__init__(pixmap)
        self._original_path = asset_reference or pixmap_path or ""
        self._logical_w = logical_w
        self._logical_h = logical_h
        self._current_w = logical_w
        self._current_h = logical_h
        self._proxy_scale = proxy_scale
        self.signature_id = f"sig-{uuid4().hex}"
        
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable |
            QGraphicsItem.GraphicsItemFlag.ItemIsSelectable |
            QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self._proxy_pixmap = pixmap
        self.setZValue(201)
        
        self.keep_proportion = True
        _init_resize_handles(self)
        self.update_center()

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            can_resize = self.isSelected() and bool(
                self.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            )
            _set_resize_handles_visible(self, can_resize)

        if change in _HANDLE_TRANSFORM_CHANGES and self.scene():
            _invalidate_resize_handle_areas(self)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and self.scene():
            _invalidate_resize_handle_areas(self)
            new_pos = value
            w, h = self._current_w, self._current_h
            return _snap_position_to_guides(self, new_pos, w, h)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            _queue_selection_frame_refresh(self)
        return super().itemChange(change, value)

    def rect(self):
        return QRectF(0, 0, self._current_w, self._current_h)
        
    def boundingRect(self):
        return self.rect()

    def shape(self):
        path = QPainterPath()
        path.addRect(self.rect())
        return path

    def contains(self, point):
        return self.rect().contains(point)
        
    def paint(self, painter, option, widget=None):
        def draw_content():
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(self.rect(), self.pixmap(), QRectF(self.pixmap().rect()))
        _paint_with_document_fade(self, painter, draw_content)

    def update_center(self):
        r = self.rect()
        self.setTransformOriginPoint(r.width() / 2, r.height() / 2)

    def resize_by_longest_side(self, size_px):
        w = self._logical_w
        h = self._logical_h
        if w > h:
            new_w = size_px
            new_h = (h * size_px) / w
        else:
            new_h = size_px
            new_w = (w * size_px) / h
        self.resize_custom(new_w, new_h)

    def resize_custom(self, w, h):
        if w <= 0 or h <= 0: return
        self.prepareGeometryChange()
        self._current_w = w
        self._current_h = h
        if hasattr(self, 'handle_br'):
            _update_resize_handles(self)
        self.update_center()

    def resize_from_handle(self, w, h):
        self.resize_custom(w, h)

    def hide_resize_handles(self):
        _set_resize_handles_visible(self, False)

    def mousePressEvent(self, event):
        scene = self.scene()
        pre_selected = scene.selectedItems() if scene else []

        super().mousePressEvent(event)

        if event.button() == Qt.MouseButton.LeftButton:
            self._is_mouse_dragging = True
            if scene:
                post_selected = scene.selectedItems()
                drag_items = pre_selected if self in pre_selected else post_selected
                if self not in drag_items:
                    drag_items.append(self)
                scene._drag_start_positions = {i: i.pos() for i in drag_items}
                scene._group_raw_delta = None
                scene._board_drag_anchor = None

    def mouseReleaseEvent(self, event):
        self._is_mouse_dragging = False
        scene = self.scene()
        has_moved = False
        if scene and hasattr(scene, '_drag_start_positions'):
            start_pos = scene._drag_start_positions.get(self)
            if start_pos is not None and start_pos != self.pos():
                has_moved = True
            scene._group_raw_delta = None
            scene._board_drag_anchor = None
        
        super().mouseReleaseEvent(event)
        
        if has_moved and scene and scene.views():
            win = scene.views()[0].window()
            if hasattr(win, 'save_snapshot'):
                win.save_snapshot()


class BleedTextItem(QGraphicsTextItem):
    """Subclasse para evitar o corte visual de letras massivas que vazam a caixa lógica (ex: perna do j)."""
    # Texto de exemplo (caixa de texto longo): quantas vezes ele se repete para
    # preencher a caixa e onde termina a última linha que cabe nela.
    sample_repeats = 1
    sample_bottom = None

    def paint(self, painter, option, widget=None):
        if self.sample_bottom is not None:
            # Só linhas inteiras: o pé da caixa é o fim do texto que se vê.
            area = self.boundingRect()
            area.setBottom(self.sample_bottom)
            painter.setClipRect(area, Qt.ClipOperation.IntersectClip)
        # Retira somente a moldura de foco do item, preservando cursor e seleção
        # de caracteres desenhados pelo documento de texto.
        clean_option = QStyleOptionGraphicsItem(option)
        clean_option.state &= ~QStyle.StateFlag.State_HasFocus
        def draw_content():
            parent = self.parentItem()
            if parent is not None and active_shadow(vars(parent.state)):
                owner = self.scene() if self.scene() is not None else self
                if not hasattr(owner, '_text_shadow_cache'):
                    owner._text_shadow_cache = new_shadow_cache()
                paint_text_shadow(painter, self.document(), vars(parent.state), owner._text_shadow_cache)
            super(BleedTextItem, self).paint(painter, clean_option, widget)
        _paint_with_document_fade(self, painter, draw_content)

    def boundingRect(self):
        rect = super().boundingRect()
        # Expande a área de repintura em 200px para cima e para baixo. 
        # Isso afeta apenas o motor de vídeo da tela, não altera posições ou exportações.
        rect.adjust(0, -200, 0, 200)
        parent = self.parentItem()
        if parent is not None and active_shadow(vars(parent.state)):
            bounds, _, _ = shadow_bounds(self.document(), normalize_shadow(parent.state.shadow))
            rect = rect.united(bounds)
        return rect

    def mouseDoubleClickEvent(self, event):
        if self.textInteractionFlags() & Qt.TextInteractionFlag.TextEditable:
            if self.document().documentLayout().hitTest(event.pos(), Qt.HitTestAccuracy.ExactHit) < 0 or not self.toPlainText():
                cursor = self.textCursor()
                cursor.movePosition(QTextCursor.MoveOperation.End)
                self.setTextCursor(cursor)
                self.setFocus()
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.scene().views()[0].window().canvas_edit.finish()
            event.accept()
            return
        super().keyPressEvent(event)


def _board_text_destroyed(owner):
    window = owner()
    if (window is not None and isValid(window) and isValid(window.scene)
            and getattr(window, '_active_page_id', None) == 'organogram'):
        window._invalidate_board_cutouts()


def _invalidate_board_text_cutouts(item, *, layout_only=False):
    scene = item.scene()
    window = None
    if scene and getattr(scene, '_board_grid', 0) and scene.views():
        window = scene.views()[0].window()
        previous = getattr(item, '_board_cutout_owner', None)
        if previous is None or previous() is not window:
            owner = item._board_cutout_owner = weakref.ref(window)
            text = getattr(item, 'text_item', None)
            if text is not None and isValid(text):
                # A destruição C++ não garante itemChange no retângulo pai.
                # O filho QObject avisa sem acessar o wrapper do pai destruído.
                text.destroyed.connect(lambda _=None, ref=owner: _board_text_destroyed(ref))
    else:
        reference = getattr(item, '_board_cutout_owner', None)
        window = reference() if reference else None
    if window is not None and isValid(window) and getattr(window, '_active_page_id', None) == 'organogram':
        window._board_workspace_dirty = True
        if not layout_only:
            window._invalidate_board_cutouts()


# Limite para uma letra minúscula numa caixa enorme não encher o documento.
SAMPLE_MAX_REPEATS = 12


class DesignerBox(QGraphicsRectItem):
    SNAP_DISTANCE = 15

    def mouseDoubleClickEvent(self, event):
        if self.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable:
            self.scene().views()[0].window().canvas_edit.begin(self)
            if self.state.flow:
                event.accept()  # O exemplo não se edita; begin() já avisou.
                return
            cursor = self.text_item.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            self.text_item.setTextCursor(cursor)
            self.text_item.setFocus()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def __init__(self, x=0, y=0, w=300, h=60, text="Placeholder"):
        super().__init__(0, 0, w, h)
        self.setPos(x, y)
        
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable | 
            QGraphicsItem.GraphicsItemFlag.ItemIsSelectable |
            QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        
        self.setPen(QPen(Qt.GlobalColor.red, 2, Qt.PenStyle.DashLine))
        self.setBrush(QBrush(QColor(255, 255, 255, 50)))
        self.setZValue(101)

        self._text_layout_depth = 0
        self._text_layout_pending = False
        self.state = TextState(html_content=text)
        
        self.text_item = BleedTextItem("", self)
        self.text_item.setDefaultTextColor(Qt.GlobalColor.black)
        
        # CORREÇÃO CRÍTICA: Zera a margem fantasma nativa do Editor para equiparar ao Gerador
        self.text_item.document().setDocumentMargin(0)
        
        self.text_item.document().contentsChanged.connect(self.recalculate_text_position)

        with self._text_layout_batch():
            self.text_item.setTextWidth(w)
            self.text_item.setPos(0, 0)
            self.apply_state()
        self.update_center()
        
        # --- Instanciar Alças de Redimensionamento ---
        self.keep_proportion = True
        _init_resize_handles(self)

    def setRect(self, *args):
        super().setRect(*args)
        _invalidate_board_text_cutouts(self)
        if hasattr(self, 'handle_br'):
            _update_resize_handles(self)

    def itemChange(self, change, value):
        if change in (QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemRotationHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemScaleHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemTransformHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemTransformOriginPointHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemVisibleHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemOpacityHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemParentHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemSceneChange,
                      QGraphicsItem.GraphicsItemChange.ItemSceneHasChanged):
            _invalidate_board_text_cutouts(self)
        if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            can_resize = self.isSelected() and bool(
                self.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            )
            _set_resize_handles_visible(self, can_resize)

        if change in _HANDLE_TRANSFORM_CHANGES and self.scene():
            _invalidate_resize_handle_areas(self)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and self.scene():
            _invalidate_resize_handle_areas(self)
            new_pos = value
            rect = self.rect()
            w, h = rect.width(), rect.height()
            return _snap_position_to_guides(self, new_pos, w, h)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            _queue_selection_frame_refresh(self)
        return super().itemChange(change, value)
    
    def paint(self, painter, option, widget=None):
        multi_selection = bool(
            self.scene() and getattr(self.scene(), '_multi_selection_active', False)
        )
        if self.isSelected() and not multi_selection:
            from core.themes import theme_color
            self.setPen(QPen(QColor(theme_color('canvas_selection')), 2, Qt.PenStyle.DashLine))
            self.setBrush(QBrush(QColor(0, 100, 255, 30)))
        else:
            from core.themes import theme_color
            self.setPen(QPen(QColor(theme_color('canvas_outline')), 1, Qt.PenStyle.DotLine))
            self.setBrush(QBrush(QColor(255, 255, 255, 10)))
        # O preenchimento rápido de drawRect pode variar alguns pixels entre
        # recortes de repintura quando o quadro está girado e semitransparente.
        # O caminho mantém a mesma geometria e os estilos, com pintura estável,
        # usando a moldura de seleção definida pelas cores do tema.
        path = QPainterPath()
        path.addRect(self.rect())
        painter.setPen(self.pen())
        painter.setBrush(self.brush())
        painter.drawPath(path)
        if self.state.flow:
            self._paint_flow_marker(painter)

    def _paint_flow_marker(self, painter):
        """Setas no pé da caixa: o texto continua nas folhas seguintes."""
        from core.themes import theme_color
        rect = self.rect()
        size = max(6.0, min(rect.width(), rect.height()) * 0.06, mm_to_px(2.2))
        pen = QPen(QColor(theme_color('canvas_selection')), max(1.5, size * 0.14))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.save()
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        cx = rect.right() - size * 1.2
        bottom = rect.bottom() - size * 0.35
        for step in (0, 1):
            y = bottom - size * 0.55 * (1 - step) - size * 0.2
            path = QPainterPath()
            path.moveTo(cx - size * 0.45, y - size * 0.3)
            path.lineTo(cx, y + size * 0.15)
            path.lineTo(cx + size * 0.45, y - size * 0.3)
            painter.drawPath(path)
        painter.restore()

    
    def resize_from_handle(self, w, h):
        self.setRect(0, 0, w, h)
        self.recalculate_text_position()
        self.update_center()

    def hide_resize_handles(self):
        _set_resize_handles_visible(self, False)
    
    def set_alignment(self, align_str):
        self.state.align = align_str
        self.apply_state()

    def set_vertical_alignment(self, align_str):
        self.state.vertical_align = align_str
        self.apply_state()

    def set_shadow(self, value):
        self.text_item.prepareGeometryChange()
        self.state.shadow = normalize_shadow(value)
        self.text_item.update()

    def set_block_format(self, indent=None, line_height=None, letter_spacing=None, paragraph_spacing=None):
        if indent is not None: self.state.indent_px = indent
        if line_height is not None: self.state.line_height = line_height
        if letter_spacing is not None: self.state.letter_spacing = float(letter_spacing)
        if paragraph_spacing is not None: self.state.paragraph_spacing = max(0.0, float(paragraph_spacing))
        self.apply_state()

    def get_placeholders(self):
        return variables_in_html(self.state.html_content)

    def own_text(self):
        """O texto que vai para o modelo; o de exemplo existe só na tela."""
        return LONG_TEXT_MARKER if self.state.flow else self.text_item.toPlainText()

    def set_text_flow(self, enabled):
        """Marca ou desmarca a caixa como texto longo, sem perder o que estava nela."""
        self.state.flow = bool(enabled)
        box = {"html": self.state.html_content, "id": self.state.html_content,
               "rich_text_version": getattr(self.state, 'rich_text_version', 0),
               OTHER_HTML_KEY: self.state.flow_other_html}
        if use_field(box) if enabled else restore_own_text(box):
            self.state.html_content = box["html"]
            self.state.rich_text_version = box["rich_text_version"]
            self.state.flow_other_html = box.get(OTHER_HTML_KEY, "")
        self.apply_state()
        self.update()

    def format_field(self, char_format):
        """Muda a letra do texto longo: vale para o campo, e o exemplo acompanha."""
        document = build_document(self.text_layout_data(), self.state.html_content, layout=False)
        cursor = QTextCursor(document)
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.mergeCharFormat(char_format)
        self.state.rich_text_version = 1
        # Só a letra: recuo, entrelinha e espaços continuam sendo da caixa.
        self.state.html_content = field_html(document.toHtml())
        self.apply_state()

    def _displayed_html(self):
        if not self.state.flow:
            return self.state.html_content
        sample = {LONG_TEXT_FIELD: sample_text(self.text_item.sample_repeats)}
        box = {**self.text_layout_data(), "html": self.state.html_content}
        return resolve_rich_text(box, sample) or self.state.html_content

    def _fit_sample(self, offset):
        """Mostra só as linhas do exemplo que cabem na caixa.

        O começo da caixa é fixo e o pé marca a distância até o que vem embaixo
        (decisão do usuário): o exemplo termina junto do pé, sem passar por cima
        da data ou da assinatura. Devolve quantas repetições faltam para chegar lá.
        """
        text = self.text_item
        height = self.rect().height() - offset + 1
        layout = text.document().documentLayout()
        shown = bottom = None
        block = text.document().begin()
        while block.isValid():
            top = layout.blockBoundingRect(block).y()
            for index in range(block.layout().lineCount()):
                line = block.layout().lineAt(index)
                bottom = top + line.y() + line.height()
                if shown is None or bottom <= height:
                    shown = bottom
            block = block.next()
        if text.sample_bottom != shown:
            text.sample_bottom = shown
            text.update()
        if not bottom or bottom >= height:
            return text.sample_repeats
        return min(SAMPLE_MAX_REPEATS, math.ceil(text.sample_repeats * height / bottom))

    @contextmanager
    def _text_layout_batch(self):
        """Consolida só o reposicionamento; sinais e conteúdo continuam imediatos."""
        self._text_layout_depth += 1
        try:
            yield
        finally:
            self._text_layout_depth -= 1
            if not self._text_layout_depth and self._text_layout_pending:
                self._text_layout_pending = False
                self.recalculate_text_position()

    def apply_state(self):
        """Reconstrói o documento e mede somente sua configuração final."""
        editing = bool(self.text_item.textInteractionFlags() & Qt.TextInteractionFlag.TextEditorInteraction)
        if editing:
            # Recuo, entrelinha e espaçamentos reconstroem o documento; durante
            # a edição, a seleção da pessoa precisa continuar onde estava.
            old_cursor = self.text_item.textCursor()
            anchor, position = old_cursor.anchor(), old_cursor.position()
        with self._text_layout_batch():
            blocked = self.text_item.blockSignals(True)
            try:
                doc = configure_text_document(
                    self.text_item.document(), self.text_layout_data(), self._displayed_html(),
                )
                self.text_item.setFont(doc.defaultFont())
                self.text_item.setDefaultTextColor(QColor(self.state.font_color))
            finally:
                self.text_item.blockSignals(blocked)
            self.recalculate_text_position()
        if editing:
            cursor = QTextCursor(self.text_item.document())
            last = max(0, self.text_item.document().characterCount() - 1)
            cursor.setPosition(min(anchor, last))
            cursor.setPosition(min(position, last), QTextCursor.MoveMode.KeepAnchor)
            self.text_item.setTextCursor(cursor)

    def text_layout_data(self):
        data = {**vars(self.state), "w": self.rect().width(), "h": self.rect().height()}
        if self.state.flow:
            data["vertical_align"] = "top"  # O texto longo sempre começa no topo da caixa.
        return data

    def recalculate_text_position(self):
        if self._text_layout_depth:
            self._text_layout_pending = True
            return
        self._recalculate_text_geometry()

    def _recalculate_text_geometry(self):
        # setTextWidth pode notificar o documento. A medida feita após essa
        # chamada já considera a largura final, sem recursão intermediária.
        repeats = 0
        self._text_layout_depth += 1
        try:
            self.text_item.setTextWidth(self.rect().width())
            y, _top, _height = text_geometry(self.text_item.document(), self.text_layout_data())
            self.text_item.setPos(0, y)
            if self.state.flow:
                repeats = self._fit_sample(y)
            else:
                self.text_item.sample_bottom = None
            _invalidate_board_text_cutouts(self, layout_only=True)
        finally:
            self._text_layout_depth -= 1
            self._text_layout_pending = False
        if repeats > self.text_item.sample_repeats:
            self.text_item.sample_repeats = repeats
            self.apply_state()

    def update_center(self):
        rect = self.rect()
        self.setTransformOriginPoint(rect.center())

    def mousePressEvent(self, event):
        scene = self.scene()
        pre_selected = scene.selectedItems() if scene else []

        super().mousePressEvent(event)

        if event.button() == Qt.MouseButton.LeftButton:
            self._is_mouse_dragging = True
            if scene:
                post_selected = scene.selectedItems()
                drag_items = pre_selected if self in pre_selected else post_selected
                if self not in drag_items:
                    drag_items.append(self)
                scene._drag_start_positions = {i: i.pos() for i in drag_items}
                scene._group_raw_delta = None
                scene._board_drag_anchor = None

    def mouseReleaseEvent(self, event):
        self._is_mouse_dragging = False
        scene = self.scene()
        has_moved = False
        if scene and hasattr(scene, '_drag_start_positions'):
            start_pos = scene._drag_start_positions.get(self)
            if start_pos is not None and start_pos != self.pos():
                has_moved = True
            scene._group_raw_delta = None
            scene._board_drag_anchor = None
        
        super().mouseReleaseEvent(event)
        
        if has_moved and scene and scene.views():
            win = scene.views()[0].window()
            if hasattr(win, 'save_snapshot'):
                win.save_snapshot()
