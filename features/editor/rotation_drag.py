"""Girar pelo canto: área fora dos cantos do objeto selecionado.

Perto de um canto, mas do lado de fora, o cursor vira uma seta curva; arrastar
dali gira o objeto (ou a seleção inteira) em volta do centro. A sessão do giro
fica na janela do editor (``begin_rotation_drag`` e afins); aqui estão as peças
que não dependem dela: a área sensível, o cursor, o cálculo do ângulo e a
etiqueta discreta com o valor.
"""
import math

from PySide6.QtCore import QLocale, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPen,
    QPixmap, QPolygonF, QTransform,
)
from PySide6.QtWidgets import QGraphicsItem, QLabel

# Medidas na tela, em pixels, contadas a partir da borda da alça do canto
# (as alças dos objetos crescem com o zoom; a área de giro começa onde elas
# terminam, para nunca ficar escondida debaixo delas).
ZONE_OUTSIDE_PX = 16.0   # quanto a área avança para fora da alça
ZONE_ALONG_PX = 8.0      # quanto ela acompanha as bordas, ainda do lado de fora
FRAME_HANDLE_HALF_PX = 6.0  # metade da alça da moldura da seleção múltipla
SHIFT_STEP = 15.0        # Shift prende o giro de 15° em 15°
MAGNET_ANGLES = 90.0     # com Magnetismo, o giro gruda em 0°, 90°, 180° e 270°
MAGNET_RANGE = 2.0       # distância, em graus, em que o giro gruda
CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))


def resolve_angle(raw, *, shift=False, magnet=False):
    """Ângulo final do giro, em [0, 360), a partir do ângulo bruto do mouse."""
    if shift:
        return (round(raw / SHIFT_STEP) * SHIFT_STEP) % 360.0
    if magnet:
        nearest = round(raw / MAGNET_ANGLES) * MAGNET_ANGLES
        if abs(raw - nearest) <= MAGNET_RANGE:
            return nearest % 360.0
    # Giro livre. Duas casas são as do campo de rotação: o objeto fica com o
    # mesmo valor que o campo mostra.
    return round(raw % 360.0, 2) % 360.0


def format_angle(value):
    """Texto curto do ângulo, com a vírgula ou o ponto do idioma ("37,5°")."""
    text = QLocale().toString(float(value), 'f', 2)
    point = QLocale().decimalPoint()
    if point in text:
        text = text.rstrip('0').rstrip(point)
    return text + '°'


def local_rect(item):
    if hasattr(item, 'rect'):
        return QRectF(item.rect())
    return QRectF(item.pixmap().rect())


def scene_center(item):
    return item.mapToScene(local_rect(item).center())


def can_rotate_from_corner(item):
    """Fundo do documento e linhas não giram pelo canto (linhas giram pelas pontas)."""
    return (not getattr(item, 'is_document_background', False)
            and getattr(item, 'shape_type', '') != 'line')


_CURSORS = {}
CURSOR_STEP = 5.0  # um desenho a cada 5°: a seta acompanha o objeto sem saltos


def rotation_cursor(direction):
    """Seta curva em volta de um canto voltado para ``direction``.

    Em graus na tela, y para baixo. As pontas seguem as duas bordas do canto:
    no superior direito (-45°), uma aponta para a esquerda e a outra para baixo.
    """
    bucket = int(round(direction / CURSOR_STEP)) % round(360 / CURSOR_STEP)
    screen = QGuiApplication.primaryScreen()
    ratio = screen.devicePixelRatio() if screen else 1.0
    key = (bucket, ratio)
    cursor = _CURSORS.get(key)
    if cursor is not None:
        return cursor
    size = 32
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(size / 2, size / 2)
    painter.rotate(bucket * CURSOR_STEP)
    radius, center = 9.5, QPointF(-5.5, 0.0)
    box = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
    arc = QPainterPath()
    arc.arcMoveTo(box, -45)
    arc.arcTo(box, -45, 90)
    heads = []
    for angle, sign in ((45, 1), (-45, -1)):
        a = math.radians(angle)
        end = center + QPointF(radius * math.cos(a), -radius * math.sin(a))
        tangent = QPointF(-math.sin(a), -math.cos(a)) * sign
        normal = QPointF(-tangent.y(), tangent.x())
        heads.append(QPolygonF([end + tangent * 4.2, end + normal * 3.6 - tangent * 0.8,
                                end - normal * 3.6 - tangent * 0.8]))
    for color, width in ((QColor('#ffffff'), 4.6), (QColor('#111111'), 1.7)):
        painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(color)
        painter.drawPath(arc)
        for head in heads:
            painter.drawPolygon(head)
    painter.end()
    cursor = _CURSORS[key] = QCursor(pixmap)
    return cursor


class RotationZone(QGraphicsItem):
    """Área invisível fora de um canto, que inicia o giro.

    Nos objetos, é filha do item e gira com ele; na moldura da seleção
    múltipla, ignora o zoom como as alças da moldura. Como filha, ela ficaria
    debaixo de um objeto vizinho mais à frente; por isso quem decide o cursor
    e o clique é o editor (``rotation_zone_at``), antes dos objetos. As alças
    verdes continuam com prioridade: em cima delas é redimensionar.
    """

    def __init__(self, parent, x_dir, y_dir, *, screen_space=False):
        super().__init__(parent)
        self.x_dir, self.y_dir = x_dir, y_dir
        self._screen_space = screen_space
        self._path = QPainterPath()
        self._bounds = QRectF()
        # Recebe o mouse só durante o giro, quando o editor a torna o alvo.
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setZValue(1 if screen_space else 999)
        if screen_space:
            self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.refresh_geometry()

    def _pixel_scale(self):
        if self._screen_space:
            return 1.0
        scene = self.scene()
        views = scene.views() if scene else []
        zoom = views[0].transform().m11() if views else 1.0
        return 1.0 / max(abs(zoom), 0.001)

    def _handle_half(self):
        """Metade da alça do canto, na mesma unidade da área."""
        if self._screen_space:
            return FRAME_HANDLE_HALF_PX
        from .canvas_items import _get_dynamic_snap_distance
        # Mesma conta de ResizeHandle.update_handle_size.
        return max(8.0, min(25.0, _get_dynamic_snap_distance(self.scene()))) / 2.0

    def refresh_geometry(self):
        scale = self._pixel_scale()
        handle = self._handle_half()
        outside = handle + ZONE_OUTSIDE_PX * scale
        along = handle + ZONE_ALONG_PX * scale
        # Desenho do canto superior esquerdo (objeto em +x, +y), espelhado para os outros.
        path = QPainterPath()
        path.addRect(QRectF(-outside, -outside, outside + along, outside + along))
        inside = QPainterPath()
        inside.addRect(QRectF(0, 0, along, along))
        path = QTransform.fromScale(-self.x_dir, -self.y_dir).map(path.subtracted(inside))
        if path.boundingRect() != self._bounds:
            self.prepareGeometryChange()
            self._bounds = path.boundingRect()
        self._path = path

    def boundingRect(self):
        return self._bounds

    def shape(self):
        return self._path

    def paint(self, painter, option, widget=None):
        pass  # só o cursor indica a área

    def direction(self):
        """Para onde o canto aponta na tela: a diagonal dele, com o giro do objeto.

        Não depende da largura nem da altura. Medida a partir do centro, numa
        caixa larga os quatro cantos apontariam só para os lados.
        """
        turned = self.parentItem().sceneTransform()
        return (math.degrees(math.atan2(self.y_dir, self.x_dir))
                + math.degrees(math.atan2(turned.m12(), turned.m11())))

    def contains_view_point(self, view, point):
        transform, invertible = self.deviceTransform(view.viewportTransform()).inverted()
        return invertible and self._path.contains(transform.map(QPointF(point)))

    def _window(self):
        scene = self.scene()
        views = scene.views() if scene else []
        return views[0].window() if views else None

    def mousePressEvent(self, event):
        # O editor já iniciou o giro e passou o mouse para esta área.
        window = self._window()
        if getattr(window, '_rotation_session', None):
            event.accept()
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        window = self._window()
        if window is not None and hasattr(window, 'update_rotation_drag'):
            window.update_rotation_drag(
                event.scenePos(), bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        event.accept()

    def mouseReleaseEvent(self, event):
        window = self._window()
        if event.button() == Qt.MouseButton.LeftButton and window is not None:
            if hasattr(window, 'end_rotation_drag'):
                window.end_rotation_drag()
        event.accept()


def rotation_zone_at(view, point, zones, handle_types):
    """Área de giro sob ``point`` (pixels do viewport), ou None.

    Uma alça visível no mesmo ponto tem prioridade.
    """
    zones = [zone for zone in zones if zone.isVisible()]
    if not zones:
        return None
    hit = next((zone for zone in zones if zone.contains_view_point(view, point)), None)
    if hit is None:
        return None
    if any(isinstance(item, handle_types) and item.isVisible() for item in view.items(point)):
        return None
    return hit


def init_rotation_zones(item):
    item.rotation_zones = [RotationZone(item, x_dir, y_dir) for x_dir, y_dir in CORNERS]
    for zone in item.rotation_zones:
        zone.hide()


def place_rotation_zones(item, width, height):
    for zone in getattr(item, 'rotation_zones', ()):
        zone.setPos(QPointF(width if zone.x_dir > 0 else 0.0, height if zone.y_dir > 0 else 0.0))


def set_rotation_zones_visible(item, visible):
    zones = getattr(item, 'rotation_zones', ())
    visible = bool(visible) and can_rotate_from_corner(item)
    for zone in zones:
        if visible and not zone.isVisible():
            zone.refresh_geometry()
        zone.setVisible(visible)


class RotationAngleLabel(QLabel):
    """Ângulo ao lado do cursor durante o giro: pequeno e sem receber cliques."""

    OFFSET = QPointF(18, 20)

    def __init__(self, viewport):
        super().__init__(viewport)
        self.setObjectName('rotationAngleLabel')
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()

    def _apply_theme(self):
        from core.themes import theme_color
        panel = QColor(theme_color('panel'))
        self.setStyleSheet(
            'QLabel#rotationAngleLabel { '
            f'background: rgba({panel.red()}, {panel.green()}, {panel.blue()}, 215); '
            f'color: {theme_color("text")}; border: 1px solid {theme_color("border")}; '
            'border-radius: 4px; padding: 1px 5px; font-size: 11px; }')

    def show_angle(self, value, viewport_pos):
        if self.isHidden():
            self._apply_theme()
        self.setText(format_angle(value))
        self.adjustSize()
        area = self.parentWidget().rect()
        x = viewport_pos.x() + self.OFFSET.x()
        y = viewport_pos.y() + self.OFFSET.y()
        if x + self.width() > area.right():
            x = viewport_pos.x() - self.OFFSET.x() - self.width()
        if y + self.height() > area.bottom():
            y = viewport_pos.y() - self.OFFSET.y() - self.height()
        x = min(max(0, x), max(0, area.width() - self.width()))
        y = min(max(0, y), max(0, area.height() - self.height()))
        self.move(round(x), round(y))
        if self.isHidden():
            self.show()
            self.raise_()
