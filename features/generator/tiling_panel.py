"""Configuração de folhas e ladrilhamento com uma prévia interativa compartilhada."""
from copy import deepcopy
from PySide6.QtCore import Qt, QRectF, QPointF, Signal, QSignalBlocker, QTimer, QSize, QRect, QLocale
from PySide6.QtGui import QPainter, QPixmap, QImage, QColor, QPen, QPainterPath
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
                              QLabel, QComboBox, QCheckBox, QGroupBox, QPushButton,
                              QScrollArea, QButtonGroup, QSizePolicy)

from core.backlight import install_backlight
from core.control_sizes import FIELD
from core.custom_widgets import MathDoubleSpinBox
from core.i18n import current_locale, decimal_text, tr
from core.label_sheets import measure_text
from core.resources import action_icon_path, object_icon_path
from core.theme_icons import themed_svg_icon
from core.themes import TOGGLE_STYLE, graphite_sheet, themed_style, sheet_color, paint_paper_shadow
from core.tiling import (build_tile_plan, tile_sheet_rect, tile_crop_mark_segments, UNITS_PER_MM,
                        BLEED_MARGIN_MM, sheet_margins, reserved_margin_mm)
from .imposition import DPI
from .label_controls import LabelControls, option_button
from .label_layout import paint_label_shapes
from .output_layout import resolve_output_layout


class TileMap(QWidget):
    tileClicked = Signal(int)
    dragged = Signal(float, float)
    dragFinished = Signal()

    def __init__(self, bounds, parent=None):
        super().__init__(parent)
        self.bounds = QRectF(bounds)
        self.image = None
        self.error = QLabel()
        self.error.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.error.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        themed_style(self.error, 'background: transparent; color: @warning@; font-size: 14px; font-weight: 600;')
        notice = QVBoxLayout(self)
        notice.setContentsMargins(24, 20, 24, 20)
        notice.addWidget(self.error)
        self.plan = None
        self.assembler = None
        self.selected = 0
        self.sheet = False
        self.bleed_mm = 0
        self._drag_position = None
        self._drag_scene = None
        self._moved = False
        self._translation = QPointF()
        self._reduced = None
        self.setMinimumSize(280, 300)
        self.set_movable(True)

    def set_movable(self, movable):
        """Só em Ladrilhos o desenho muda de lugar; nos itens por folha, fica no centro."""
        self.movable = movable
        self.setToolTip(tr("Arraste o desenho para ajustar sua posição nas folhas.") if movable else '')

    @property
    def message(self):
        return self.error.text()

    def scene_bounds(self):
        if self._drag_scene is not None:
            return self._drag_scene
        if not self.has_layout or self.sheet:
            return self.bounds
        drawing = self.drawing_bounds()
        result = QRectF(drawing)
        for rect, _ in self.paper_rects():
            result = result.united(rect)
        # Após soltar, o desenho volta ao centro, sem deslocar as folhas no arraste.
        center = drawing.center()
        half_w = max(center.x() - result.left(), result.right() - center.x())
        half_h = max(center.y() - result.top(), result.bottom() - center.y())
        return QRectF(center.x() - half_w, center.y() - half_h, half_w * 2, half_h * 2)

    @property
    def has_layout(self):
        return self.plan is not None or self.assembler is not None

    def drawing_rects(self):
        if self.assembler:
            a = self.assembler
            return [QRectF((a.margin_left_mm + col * a.target_w_mm) * UNITS_PER_MM,
                           (a.margin_top_mm + row * a.target_h_mm) * UNITS_PER_MM,
                           a.target_w_mm * UNITS_PER_MM, a.target_h_mm * UNITS_PER_MM)
                    for row in range(a.rows) for col in range(a.cols)]
        return [self.plan.drawing_bounds] if self.plan else [self.bounds]

    @property
    def labels(self):
        """A montagem em etiquetas, quando é esse o modo."""
        return self.assembler if getattr(self.assembler, 'labels', None) else None

    def drawing_bounds(self):
        if self.labels:
            return self.paper_rects()[0][0]
        if self.assembler:
            a = self.assembler
            return QRectF(a.margin_left_mm * UNITS_PER_MM, a.margin_top_mm * UNITS_PER_MM,
                          a.cols * a.target_w_mm * UNITS_PER_MM, a.rows * a.target_h_mm * UNITS_PER_MM)
        return self.plan.drawing_bounds if self.plan else self.bounds

    def paper_rects(self):
        if self.assembler:
            return [(QRectF(0, 0, self.assembler.sheet_w_mm * UNITS_PER_MM,
                           self.assembler.sheet_h_mm * UNITS_PER_MM), 'A1')]
        return [(self.sheet_rect(tile), tile.name) for tile in self.plan.tiles] if self.plan else []

    def sheet_rect(self, tile):
        return tile_sheet_rect(self.plan, tile)

    def image_rect(self):
        area = QRectF(self.rect()).adjusted(14, 14, -14, -14)
        scene = self.scene_bounds()
        ratio = self.image.width() / self.image.height() if self.sheet and self.image else scene.width() / scene.height()
        width = min(area.width(), area.height() * ratio)
        height = width / ratio
        return QRectF(area.center().x() - width / 2, area.center().y() - height / 2, width, height)

    def map_rect(self, rect):
        target, scene = self.image_rect(), self.scene_bounds()
        return QRectF(target.left() + (rect.left() - scene.left()) * target.width() / scene.width(),
                      target.top() + (rect.top() - scene.top()) * target.height() / scene.height(),
                      rect.width() * target.width() / scene.width(),
                      rect.height() * target.height() / scene.height())

    def tile_rect(self, tile):
        return self.map_rect(self.sheet_rect(tile))

    def content_rects(self):
        if self.has_layout:
            reserve = self.assembler.edge_reserve_mm if self.assembler else self.plan.margin_mm
            inset = reserve * UNITS_PER_MM
            # During dragging the sheets stay fixed. A tile's region is trimmed
            # to the original artwork extent, so it cannot delimit blank paper
            # that the moving artwork may now occupy.
            return [paper.adjusted(inset, inset, -inset, -inset) for paper, _ in self.paper_rects()]
        return [self.bounds]

    def _paint_bleed(self, painter):
        # É uma indicação de segurança da prévia, nunca parte da arte exportada.
        if not self.bleed_mm or not self.has_layout:
            return
        if self.sheet:
            paper_w = self.assembler.sheet_w_mm if self.assembler else self.plan.paper[0]
            paper_h = self.assembler.sheet_h_mm if self.assembler else self.plan.paper[1]
            outer = self.image_rect()
            dx, dy = outer.width() * self.bleed_mm / paper_w, outer.height() * self.bleed_mm / paper_h
            rings = [(outer, outer.adjusted(dx, dy, -dx, -dy))]
        else:
            inset = self.bleed_mm * UNITS_PER_MM
            rings = [(self.map_rect(paper), self.map_rect(paper.adjusted(inset, inset, -inset, -inset)))
                     for paper, _ in self.paper_rects()]
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        for outer, inner in rings:
            path.addRect(outer)
            cutout = QPainterPath()
            cutout.addRect(inner)
            path.addPath(cutout.toReversed())
        color = QColor('#ff0000')
        color.setAlphaF(.30)
        painter.fillPath(path, color)

    def _reduced_art(self, size):
        """A arte já reduzida com suavização: na etiqueta pequena, o texto virava pontos soltos."""
        target = (size * self.devicePixelRatioF()).toSize().expandedTo(QSize(1, 1))
        if target.width() >= self.image.width():
            return self.image
        key = (self.image.cacheKey(), target.width(), target.height())
        if self._reduced is None or self._reduced[0] != key:
            self._reduced = key, self.image.scaled(target, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                   Qt.TransformationMode.SmoothTransformation)
        return self._reduced[1]

    def _paint_labels(self, painter):
        """A arte em cada etiqueta e o contorno delas, que existe só na prévia."""
        labels = self.labels
        def place(rect):
            return self.map_rect(QRectF(rect.x() * UNITS_PER_MM, rect.y() * UNITS_PER_MM,
                                        rect.width() * UNITS_PER_MM, rect.height() * UNITS_PER_MM))
        size = place(QRectF(0, 0, labels.art_w_mm, labels.art_h_mm))
        art = QRectF(-size.width() / 2, -size.height() / 2, size.width(), size.height())
        paper = place(QRectF(0, 0, labels.sheet_w_mm, labels.sheet_h_mm))
        picture = self._reduced_art(art.size())
        for slot in range(labels.blank_slots, labels.capacity):
            box = place(labels.art_box_mm(slot))
            painter.save()
            painter.setClipRect(box.intersected(paper))
            painter.translate(box.center())
            painter.rotate(90 if labels.rotated else 0)
            painter.drawPixmap(art, picture, QRectF(picture.rect()))
            painter.restore()
        paint_label_shapes(painter, labels, place, used=labels.blank_slots)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(sheet_color('panel')))
        if self.message:
            return
        if self.image is None:
            painter.setPen(QColor(sheet_color('muted')))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Carregando prévia…"))
            return
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.sheet or not self.has_layout:
            paint_paper_shadow(painter, self.image_rect(), QRectF(event.rect()))
            painter.drawPixmap(self.image_rect(), self.image, QRectF(self.image.rect()))
            self._paint_bleed(painter)
            return
        if self.assembler:
            paint_paper_shadow(painter, self.map_rect(self.paper_rects()[0][0]), QRectF(event.rect()))
        for rect, _ in self.paper_rects():
            painter.fillRect(self.map_rect(rect), QColor('white'))
        if self.labels:
            self._paint_labels(painter)
        painter.save()
        content = QPainterPath()
        content.setFillRule(Qt.FillRule.WindingFill)
        for rect in self.content_rects():
            content.addRect(self.map_rect(rect))
        painter.setClipPath(content)
        for rect in () if self.labels else self.drawing_rects():
            painter.drawPixmap(self.map_rect(rect.translated(self._translation)), self.image, QRectF(self.image.rect()))
        painter.restore()
        self._paint_bleed(painter)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.assembler and self.assembler.crop_marks:
            # A mesma geometria da geração.
            target, scene = self.image_rect(), self.scene_bounds()
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            painter.setClipRect(self.map_rect(self.paper_rects()[0][0]))
            painter.translate(target.topLeft())
            painter.scale(target.width() / scene.width(), target.height() / scene.height())
            painter.translate(-scene.left(), -scene.top())
            self.assembler._draw_crop_marks(painter, self.assembler.cols, self.assembler.rows, preview=True)
            painter.restore()
        elif self.plan and self.plan.crop_marks:
            pen = QPen(QColor('black'), 1)
            pen.setCosmetic(True)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            painter.setPen(pen)
            drawing = self.plan.drawing_bounds.translated(self._translation)
            for tile in self.plan.tiles:
                for x1, y1, x2, y2 in tile_crop_mark_segments(self.plan, tile, drawing_bounds=drawing):
                    start = self.map_rect(QRectF(x1, y1, 0, 0)).topLeft()
                    end = self.map_rect(QRectF(x2, y2, 0, 0)).topLeft()
                    painter.drawLine(start, end)
            painter.restore()
        for index, (paper, name) in enumerate(self.paper_rects()):
            rect = self.map_rect(paper)
            pen = QPen(QColor(sheet_color('accent' if index == self.selected else 'border_strong')), 1)
            pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawRect(rect)
            # Na folha única, o rótulo A1 poderia cobrir as marcas de corte.
            if not self.assembler and not self.plan.crop_marks and rect.width() >= 22 and rect.height() >= 20:
                label = QRectF(rect.left() + 3, rect.top() + 3,
                               min(rect.width() - 6, painter.fontMetrics().horizontalAdvance(name) + 10), 20)
                painter.fillRect(label, QColor('#ffffff'))
                painter.setPen(QColor('#20242a'))
                painter.drawText(label, Qt.AlignmentFlag.AlignCenter, name)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.has_layout and not self.sheet and self.image:
            if self.movable and self.map_rect(self.drawing_bounds()).contains(event.position()):
                self._drag_scene = self.scene_bounds()
                self._drag_position = event.position()
                self._moved = False
                self._translation = QPointF()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
            self.select_at(event.position())
        super().mousePressEvent(event)

    def select_at(self, point):
        if self.plan:
            for index, tile in enumerate(self.plan.tiles):
                if self.tile_rect(tile).contains(point):
                    self.tileClicked.emit(index)
                    break

    def mouseMoveEvent(self, event):
        if self._drag_position is not None:
            if not event.buttons() & Qt.MouseButton.LeftButton:
                self.end_drag()
                return
            delta = event.position() - self._drag_position
            self._drag_position = event.position()
            target = self.image_rect()
            scene = self.scene_bounds()
            self._moved = self._moved or delta.manhattanLength() > 0
            self.dragged.emit(delta.x() * scene.width() / target.width(),
                              delta.y() * scene.height() / target.height())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_position is not None:
            if not self._moved:
                self.select_at(event.position())
            self.end_drag()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def end_drag(self):
        dragging = self._drag_position is not None
        self._drag_position = None
        self._drag_scene = None
        self._translation = QPointF()
        self.unsetCursor()
        if dragging:
            self.dragFinished.emit()
        self.update()

    def focusOutEvent(self, event):
        self.end_drag()
        super().focusOutEvent(event)


class _PageDimensions(QWidget):
    """Mostra a proporção da página original e suas cotas, sem renderizar o modelo."""

    def __init__(self, bounds):
        super().__init__()
        self.page_size = bounds.size()
        self.setFixedSize(360, 236)

    def paintEvent(self, event):
        size = self.page_size.scaled(300, 180, Qt.AspectRatioMode.KeepAspectRatio)
        page = QRectF(0, 0, size.width(), size.height())
        page.moveCenter(QPointF(self.width() / 2 + 20, self.height() / 2 + 17))
        with QPainter(self) as painter:
            painter.setPen(QColor(sheet_color('border_strong')))
            painter.setBrush(QColor(sheet_color('button')))
            painter.drawRect(page)
            painter.translate(page.topLeft())
            self._dimension(painter, page.width(), self.page_size.width())
            painter.translate(0, page.height())
            painter.rotate(-90)
            self._dimension(painter, page.height(), self.page_size.height())

    @staticmethod
    def _dimension(painter, length, units):
        value = f'{units / UNITS_PER_MM:.2f}'.rstrip('0').rstrip('.')
        label = value.replace('.', QLocale(current_locale()).decimalPoint()) + ' mm'
        painter.setPen(QColor(sheet_color('border_strong')))
        painter.drawLine(QPointF(0, -12), QPointF(length, -12))
        for x in (0, length):
            painter.drawLine(QPointF(x, -17), QPointF(x, -7))
        painter.setPen(QColor(sheet_color('text')))
        painter.drawText(QRectF(length / 2 - 80, -41, 160, 22), Qt.AlignmentFlag.AlignCenter, label)


class _ModeButton(QPushButton):
    """As cores dos outros botões de ligar, maior e com um visto no modo ativo."""

    def __init__(self, text, mode):
        super().__init__(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        glyph = (object_icon_path('label-sheet') if mode == 'labels' else
                 object_icon_path('table') if mode == 'imposition' else action_icon_path('split-cells'))
        self.setIcon(themed_svg_icon(glyph))
        self.setIconSize(QSize(20, 20))
        self.check = themed_svg_icon(action_icon_path('confirm'), 'text')
        themed_style(self, graphite_sheet(TOGGLE_STYLE + """
            QPushButton { font-size: 14px; font-weight: 600; border-radius: 7px; padding: 0 30px;
                min-height: 42px; max-height: 42px; }
        """))
        install_backlight(self, radius=7)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isChecked():
            with QPainter(self) as painter:
                self.check.paint(painter, QRect(self.width() - 36, (self.height() - 22) // 2, 22, 22))


def _dimension_pair(first, second, first_name, second_name):
    from features.editor.frontend import compact
    row = QHBoxLayout()
    row.setSpacing(8)
    for label, spin in ((first_name, first), (second_name, second)):
        row.addWidget(compact(label, spin, width=None, height=FIELD), 1)
    return row


_PANEL_STYLE = """
QWidget#printControls, QWidget#valueField, QWidget#scrubStrip { background: transparent; }
QFrame#compact { background: @field@; border: 1px solid @border@; border-radius: 7px; }
QFrame#compact:hover { border-color: @border_strong@; }
QFrame#compact[focused="true"] { border-color: @accent@; }
QFrame#compact QAbstractSpinBox, QFrame#compact QLineEdit {
    border: none; background: transparent; padding: 0; min-height: 0; color: @text@; font-size: 12px;
}
QFrame#compact QLabel { color: @muted@; font-size: 11px; }
QFrame#compact QAbstractSpinBox:disabled, QFrame#compact QLineEdit:disabled { color: @muted@; }
QGroupBox { border: none; border-top: 1px solid @border@; border-radius: 0; margin-top: 10px;
    padding-top: 12px; font-size: 13px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 0; padding: 0 8px 0 0;
    background: @surface@; color: @text@; font-size: 14px; font-weight: 600; }
QLabel#labelTitle { color: @text@; font-size: 12px; }
QLabel#originalMessage { color: @muted@; font-size: 14px; }
QLabel#originalSize { color: @muted@; font-size: 13px; }
"""


class TilingPanel(QWidget):
    changed = Signal()
    def __init__(self, renderer, parent=None, *, initial=None, imposition_settings=None, automatic=False):
        super().__init__(parent)
        self.renderer = renderer
        self.automatic = automatic
        self.repeat = renderer.document.get('organogram') is None
        self.assembler = None
        self.output_layout = None
        self._loading = False
        settings = initial or {}
        self._mode = self._configuration_mode(settings)
        self._mode_settings = deepcopy(settings.get('mode_settings', {}))
        self._positioned = self._movable() and bool(settings.get(
            'positioned', settings.get('tiling', False) and settings.get('layout_mode') != 'auto'))
        self.plan = None
        self._base_image = None
        self._closing = False
        self._preview_error = ''
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(80)
        self._preview_timer.timeout.connect(self._render_preview)
        initial, presets = initial or {}, imposition_settings or {}
        outer = QVBoxLayout(self)
        # Os 8 da esquerda ficam dentro de cada parte: a coluna rolável corta o
        # que sai dela, e a luz dos botões precisa desse espaço.
        outer.setContentsMargins(0, 8, 8, 0)
        outer.setSpacing(10)
        themed_style(self, graphite_sheet(_PANEL_STYLE))
        self.tiling = QCheckBox(tr("Dividir em ladrilhos"))
        self.tiling.setChecked(bool(initial.get('enabled', initial.get("tiling", False))))
        if automatic:
            self.mode_buttons = QButtonGroup(self)
            mode_row = QHBoxLayout()
            mode_row.setContentsMargins(8, 0, 0, 0)
            mode_row.setSpacing(14)
            self.items_button = self._mode_button(tr('Itens por folha'), 'imposition')
            self.labels_button = self._mode_button(tr('Etiquetas'), 'labels')
            self.tiles_button = self._mode_button(tr('Ladrilhos'), 'tiles')
            for button in (self.items_button, self.labels_button, self.tiles_button):
                mode_row.addWidget(button, 1)
            # O organograma é um desenho só: não há o que repetir em etiquetas.
            self.labels_button.setVisible(self.repeat)
            outer.addLayout(mode_row)
            self.tiling.hide()
            self._check_mode_button()
        else:
            tiling_row = QHBoxLayout()
            tiling_row.setContentsMargins(8, 0, 0, 0)
            tiling_row.addWidget(self.tiling)
            outer.addLayout(tiling_row)
        self.details = QWidget()
        body = QHBoxLayout(self.details)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)
        outer.addWidget(self.details, 1)
        controls = QWidget(objectName='printControls')
        settings_layout = QVBoxLayout(controls)
        settings_layout.setContentsMargins(8, 0, 8, 0)
        settings_layout.setSpacing(9)
        scroll = QScrollArea()
        scroll.setMinimumWidth(400)
        scroll.setMaximumWidth(424)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(controls)
        body.addWidget(scroll, 2)
        size = renderer.bounds
        # Os controles de um item na folha dão lugar aos das etiquetas.
        self.page_controls = QWidget()
        page_layout = QVBoxLayout(self.page_controls)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(9)
        size_label = QLabel(tr("Original: {largura} × {altura} mm").format(
            largura=decimal_text(size.width() / UNITS_PER_MM), altura=decimal_text(size.height() / UNITS_PER_MM),
            quantidade=len(renderer.slots)), objectName='originalSize')
        size_label.setWordWrap(True)
        settings_layout.addWidget(size_label)
        settings_layout.addWidget(self.page_controls)
        self.target_width, self.target_height = self.measure(1, 50000), self.measure(1, 50000)
        target_width = initial.get("target_size_mm", [size.width() / UNITS_PER_MM, size.height() / UNITS_PER_MM])[0]
        self.target_width.setValue(target_width)
        self.target_height.setValue(target_width * size.height() / size.width())
        page_layout.addLayout(_dimension_pair(self.target_width, self.target_height,
                                                   tr("Largura final"), tr("Altura final")))
        self.restore_size = QPushButton(tr("Restaurar tamanho original"))
        self.restore_size.setIcon(themed_svg_icon(action_icon_path('undo')))
        self.restore_size.clicked.connect(self._restore_original_size)
        page_layout.addWidget(self.restore_size)
        self.paper_group = QGroupBox(tr("Folha de saída"))
        form = self.paper_form = QFormLayout(self.paper_group)
        form.setContentsMargins(0, 8, 0, 0)
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.paper = QComboBox()
        for name, size in (('A4', (210, 297)), ('A3', (297, 420)), ('A5', (148, 210)),
                           ('Carta', (215.9, 279.4)), ('Personalizado', None)):
            self.paper.addItem(tr(name), size)
        preset_paper = presets.get('sheet_w_mm', 210), presets.get('sheet_h_mm', 297)
        default_index = next((index for index in range(4)
                              if tuple(sorted(self.paper.itemData(index))) == tuple(sorted(preset_paper))), 4)
        self.paper.setCurrentIndex(max(0, min(4, int(initial.get('paper_index', default_index)))))
        self.orientation = QComboBox()
        self.orientation.addItems([tr('Retrato'), tr('Paisagem'), tr('Automática — menos folhas')])
        self.orientation.setCurrentIndex(2 if initial.get('auto_orientation', True) else int(bool(initial.get('landscape', preset_paper[0] > preset_paper[1]))))
        self.width, self.height = self.measure(10, 5000), self.measure(10, 5000)
        self.width.setValue(initial.get('paper', preset_paper)[0])
        self.height.setValue(initial.get('paper', preset_paper)[1])
        form.addRow(tr('Papel'), self.paper)
        form.addRow(tr('Orientação'), self.orientation)
        form.addRow(_dimension_pair(self.width, self.height, tr('Largura'), tr('Altura')))
        self.margin_enabled = option_button(tr('Margem de sangria')) if automatic else QCheckBox(tr('Habilitar margem na folha'))
        self.margin_enabled.setChecked(initial.get('margin_enabled', presets.get('bleed_margin', False)))
        self.margin = self.measure(0, 2000)
        self.margin.setValue(BLEED_MARGIN_MM if automatic else initial.get('margin_value', 5))
        if automatic:
            self.margin.hide()
        else:
            form.addRow(self.margin_enabled)
            form.addRow(tr('Margem da folha'), self.margin)
        self.margin_enabled.setToolTip(tr('Reserva 5 mm em cada lado da folha. A faixa vermelha é mostrada apenas na prévia.'))
        self.crop_marks = option_button(tr('Marcas de corte')) if automatic else QCheckBox(tr('Habilitar marcas de corte'))
        self.crop_marks.setChecked(initial.get('crop_marks', presets.get('crop_marks', False)))
        self.crop_marks.setToolTip(tr('Reserva mais 5 mm em cada lado: marcas de 3 mm, separadas do item por 2 mm.'))
        if automatic:
            options = QHBoxLayout()
            options.setSpacing(8)
            options.addWidget(self.margin_enabled, 1)
            options.addWidget(self.crop_marks, 1)
            form.addRow(options)
        else:
            form.addRow(self.crop_marks)
        # Older standalone settings may contain repeated artwork for assembly.
        # The current UI uses only each sheet's own margin, without extra overlap.
        self._legacy_overlap_mm = initial.get('overlap_mm', 0)
        self.offset_x, self.offset_y = self.measure(0, 5000), self.measure(0, 5000)
        self.offset_x.setValue(initial.get('offset_mm', [0, 0])[0])
        self.offset_y.setValue(initial.get('offset_mm', [0, 0])[1])
        # Keep the saved displacement and drag state, without numeric position
        # controls in the interface. Placement is adjusted directly on the map.
        self.offset_x.hide()
        self.offset_y.hide()
        self.optimize = QPushButton(tr('Otimizar disposição'))
        self.optimize.setIcon(themed_svg_icon(action_icon_path('zoom-fit')))
        self.optimize.clicked.connect(self._optimize)
        form.addRow(self.optimize)
        page_layout.addWidget(self.paper_group)
        if automatic:
            # A luz sai no painel, porque o grupo termina rente aos botões.
            for button in (self.margin_enabled, self.crop_marks):
                install_backlight(button, radius=6, host=controls)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setContentsMargins(8, 0, 0, 0)
        themed_style(self.summary, 'color: @text@; font-size: 14px; font-weight: 600; min-height: 17px;')
        outer.insertWidget(1, self.summary)
        self.original = QWidget()
        self.original.setContentsMargins(8, 0, 0, 0)
        original = QVBoxLayout(self.original)
        original.setSpacing(10)
        dimensions = _PageDimensions(renderer.bounds)
        dimensions.setAccessibleName(size_label.text())
        original.addStretch()
        original.addWidget(dimensions, 0, Qt.AlignmentFlag.AlignCenter)
        self.original_message = QLabel(tr('Um item por página, no tamanho original do modelo.'),
                                       objectName='originalMessage')
        self.original_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.original_message.setWordWrap(True)
        original.addWidget(self.original_message)
        original.addStretch()
        outer.addWidget(self.original, 1)
        self.hint = QLabel(tr('O tamanho final é preservado: itens menores são distribuídos na folha; '
                             'desenhos maiores são divididos em ladrilhos A1, B1, A2… '
                             'Arraste o desenho sobre as folhas para ajustar a posição. '
                             'Depois de gerar, imprima os arquivos em tamanho real (100%).'))
        self.hint.setWordWrap(True)
        themed_style(self.hint, 'color: @muted@;')
        page_layout.addWidget(self.hint)
        self.label_controls = LabelControls((renderer.bounds.width() / UNITS_PER_MM,
                                             renderer.bounds.height() / UNITS_PER_MM))
        self.label_controls.apply(initial.get('labels'))
        for button in self.label_controls.buttons():
            install_backlight(button, radius=6, host=controls)
        self.label_controls.hide()
        settings_layout.addWidget(self.label_controls)
        settings_layout.addStretch(1)
        right = QVBoxLayout()
        body.addLayout(right, 3)
        self.view_mode = QComboBox()
        self.view_mode.addItems([tr('Mapa das folhas'), tr('Folha selecionada')])
        navigation = QHBoxLayout()
        navigation.addWidget(self.view_mode, 1)
        right.addLayout(navigation)
        self.preview = TileMap(renderer.bounds)
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        right.addWidget(self.preview, 1)
        self.position = QComboBox()
        self.position.setMaxVisibleItems(12)
        self.position.setMinimumWidth(92)
        navigation.addWidget(self.position)
        # O aviso ocupa a própria prévia sem deslocar os campos durante a edição.
        self.error = self.preview.error
        self.paper.currentIndexChanged.connect(self._paper_changed)
        self.orientation.currentIndexChanged.connect(self._orientation_changed)
        for widget in (self.width, self.height, self.margin, self.offset_x, self.offset_y):
            widget.valueChanged.connect(self.refresh_plan)
        for widget in (self.tiling, self.margin_enabled, self.crop_marks):
            widget.toggled.connect(self.refresh_plan)
        self.label_controls.changed.connect(self.refresh_plan)
        self.label_controls.sheets_shown.connect(lambda bar=scroll.verticalScrollBar(): bar.setValue(0))
        self.target_width.valueChanged.connect(self._target_width_changed)
        self.target_height.valueChanged.connect(self._target_height_changed)
        self.preview.dragged.connect(self._move_drawing)
        self.preview.dragFinished.connect(self._finish_drag)
        self.position.currentIndexChanged.connect(self._select_tile)
        self.view_mode.currentIndexChanged.connect(self._view_changed)
        self.preview.tileClicked.connect(self.position.setCurrentIndex)
        self._paper_changed()

    def _configuration_mode(self, settings):
        if settings.get('mode') in ('imposition', 'tiles') or (settings.get('mode') == 'labels' and self.repeat):
            return settings['mode']
        if settings.get('tiling') and settings.get('layout_mode') != 'auto':
            return 'tiles'
        if settings.get('layout_mode') == 'auto' and settings.get('enabled'):
            try:
                layout = resolve_output_layout(settings, self.renderer.bounds, repeat=self.repeat)
                return 'imposition' if layout.assembler else 'tiles'
            except ValueError:
                pass
        return 'tiles' if not self.repeat else 'imposition'

    def _movable(self):
        return not self.automatic or self._mode == 'tiles'

    def _mode_button(self, text, mode):
        button = _ModeButton(text, mode)
        self.mode_buttons.addButton(button)
        button.clicked.connect(lambda: self._switch_mode(mode))
        return button

    def _check_mode_button(self):
        if not self.automatic:
            return
        self.mode_buttons.setExclusive(False)
        self.items_button.setChecked(self.tiling.isChecked() and self._mode == 'imposition')
        self.labels_button.setChecked(self.tiling.isChecked() and self._mode == 'labels')
        self.tiles_button.setChecked(self.tiling.isChecked() and self._mode == 'tiles')
        self.mode_buttons.setExclusive(True)

    def _switch_mode(self, mode):
        if self._mode != mode:
            current = self.configuration(include_modes=False)
            self._mode_settings[self._mode] = current
            next_settings = deepcopy(self._mode_settings.get(mode, current))
            next_settings.update(mode=mode, enabled=True, tiling=mode == 'tiles')
            if mode != 'labels':
                next_settings.pop('labels', None)
            if mode not in self._mode_settings:
                next_settings.update(positioned=False, offset_mm=[0, 0], overlap_mm=0)
            self.apply_configuration(next_settings, keep_modes=True)
        else:
            self.tiling.setChecked(True)
            self._check_mode_button()
            self.refresh_plan()

    def _mode_controls(self):
        if not self.automatic:
            return
        tiled = self._mode == 'tiles'
        self.page_controls.setVisible(self._mode != 'labels')
        self.label_controls.setVisible(self._mode == 'labels')
        self.optimize.setVisible(tiled)
        self.margin.setEnabled(self.margin_enabled.isChecked())
        self.orientation.setItemText(2, tr('Automática — menos folhas') if tiled else tr('Automática — melhor aproveitamento'))
        self.position.setVisible(tiled)
        self.view_mode.setVisible(tiled)
        self.hint.setText(tr('Divida o desenho em folhas A1, B1, A2… Arraste para ajustar a posição. '
                             'Imprima os arquivos em tamanho real (100%).') if tiled else
                          tr('Distribua os itens na folha sem alterar a proporção. '
                             'As marcas de corte podem ser usadas com ou sem margem de sangria.'))

    @staticmethod
    def measure(minimum, maximum):
        widget = MathDoubleSpinBox()
        widget.setRange(minimum, maximum)
        widget.setDecimals(2)
        widget.setSuffix(' mm')
        widget.setKeyboardTracking(False)
        return widget

    def _paper_changed(self, *_):
        paper = self.paper.currentData()
        self.width.setEnabled(paper is None)
        self.height.setEnabled(paper is None)
        if paper is not None:
            if self.orientation.currentIndex() == 1:
                paper = tuple(reversed(paper))
            with QSignalBlocker(self.width), QSignalBlocker(self.height):
                self.width.setValue(paper[0])
                self.height.setValue(paper[1])
        self.refresh_plan()

    def _orientation_changed(self, *_):
        if self.paper.currentData() is None and self.orientation.currentIndex() != 2:
            width, height = sorted((self.width.value(), self.height.value()), reverse=self.orientation.currentIndex() == 1)
            with QSignalBlocker(self.width), QSignalBlocker(self.height):
                self.width.setValue(width)
                self.height.setValue(height)
        self._paper_changed()

    def configuration(self, *, include_modes=True):
        settings = dict(tiling=self.tiling.isChecked(), auto_orientation=self.orientation.currentIndex() == 2,
                    target_size_mm=list(self._target_size_mm()),
                    offset_mm=[self.offset_x.value(), self.offset_y.value()], paper_index=self.paper.currentIndex(),
                    landscape=self.orientation.currentIndex() == 1, paper=[self.width.value(), self.height.value()],
                    margin_enabled=self.margin_enabled.isChecked(), margin_value=self.margin.value(),
                    crop_marks=self.crop_marks.isChecked(),
                    overlap_mm=0 if self.automatic else self._legacy_overlap_mm, dpi=DPI)
        if self.automatic:
            settings.update(layout_mode='auto', enabled=self.tiling.isChecked(), positioned=self._positioned)
            settings.update(margin_policy='separate', margin_value=BLEED_MARGIN_MM)
            settings.update(mode=self._mode, tiling=self.tiling.isChecked() and self._mode == 'tiles')
            if self._mode == 'labels':
                settings['labels'] = self.label_controls.configuration()
            if include_modes:
                settings['mode_settings'] = deepcopy(self._mode_settings)
                settings['mode_settings'][self._mode] = self.configuration(include_modes=False)
        return settings

    def apply_configuration(self, settings, *, keep_modes=False):
        self._loading = True
        try:
            self._mode = self._configuration_mode(settings)
            if not keep_modes:
                self._mode_settings = deepcopy(settings.get('mode_settings', {}))
            self._positioned = self._movable() and bool(settings.get('positioned', False))
            self.tiling.setChecked(bool(settings.get('enabled', settings.get('tiling', False))))
            self.paper.setCurrentIndex(settings.get('paper_index', 4))
            self.orientation.setCurrentIndex(2 if settings.get('auto_orientation', True)
                                             else int(bool(settings.get('landscape'))))
            paper = settings.get('paper', (210, 297))
            self.width.setValue(paper[0])
            self.height.setValue(paper[1])
            target = settings.get('target_size_mm', (self.renderer.bounds.width() / UNITS_PER_MM,))
            with QSignalBlocker(self.target_width), QSignalBlocker(self.target_height):
                self.target_width.setValue(target[0])
                self.target_height.setValue(target[0] * self.renderer.bounds.height() / self.renderer.bounds.width())
            self.margin_enabled.setChecked(settings.get('margin_enabled', False))
            self.margin.setValue(BLEED_MARGIN_MM if self.automatic else settings.get('margin_value', 5))
            self.crop_marks.setChecked(settings.get('crop_marks', False))
            self._legacy_overlap_mm = settings.get('overlap_mm', 0)
            offset = settings.get('offset_mm', (0, 0))
            self.offset_x.setValue(offset[0])
            self.offset_y.setValue(offset[1])
            if self._mode == 'labels':
                self.label_controls.apply(settings.get('labels'))
            self._check_mode_button()
        finally:
            self._loading = False
        self._paper_changed()

    def tiling_options(self):
        if not self.tiling.isChecked():
            return None
        return dict(paper=(self.width.value(), self.height.value()),
                    margin_mm=reserved_margin_mm(self.configuration()),
                    overlap_mm=self.configuration()['overlap_mm'], crop_marks=self.crop_marks.isChecked(),
                    target_size_mm=self._target_size_mm(),
                    offset_mm=(self.offset_x.value(), self.offset_y.value()),
                    auto_orientation=self.orientation.currentIndex() == 2)

    def refresh_plan(self, *_):
        if self._loading or self._closing:
            return
        if self.sender() in (self.offset_x, self.offset_y):
            self._positioned = self._movable()
        self._mode_controls()
        self.preview.set_movable(self._movable())
        self.details.setVisible(self.tiling.isChecked())
        self.original.setVisible(not self.tiling.isChecked())

        self.margin.setEnabled(self.margin_enabled.isChecked())
        self.view_mode.setEnabled(self.tiling.isChecked())
        self.position.setEnabled(self.tiling.isChecked())
        self.plan = None
        self.assembler = None
        self.output_layout = None
        error = ''
        previous = self.position.currentText()
        try:
            if self.tiling.isChecked():
                if self.automatic:
                    self.output_layout = resolve_output_layout(self.configuration(), self.renderer.bounds, repeat=self.repeat)
                    self.plan, self.assembler = self.output_layout.plan, self.output_layout.assembler
                else:
                    self.plan = build_tile_plan(self.renderer.bounds, **self.tiling_options())
                paper = self.plan.paper if self.plan else (self.assembler.sheet_w_mm, self.assembler.sheet_h_mm)
                labels = self.automatic and self._mode == 'labels'
                if self.orientation.currentIndex() == 2 and not labels:
                    with QSignalBlocker(self.width), QSignalBlocker(self.height):
                        self.width.setValue(paper[0])
                        self.height.setValue(paper[1])
                if labels:
                    self.summary.setText(self._labels_summary())
                elif self.assembler:
                    self.summary.setText(tr('Até {itens} itens por folha ({colunas} × {linhas})').format(
                        itens=self.assembler.capacity, colunas=self.assembler.cols, linhas=self.assembler.rows))
                else:
                    self.summary.setText(tr('{colunas} colunas × {linhas} linhas — {folhas} folhas').format(
                        colunas=self.plan.columns, linhas=self.plan.rows, folhas=len(self.plan.tiles)))
                if self.automatic and not self._positioned and not labels:
                    offset = ((self.assembler.margin_left_mm - self.assembler.edge_reserve_mm,
                               self.assembler.margin_top_mm - self.assembler.edge_reserve_mm)
                              if self.assembler else self.plan.offset_mm)
                    with QSignalBlocker(self.offset_x), QSignalBlocker(self.offset_y):
                        self.offset_x.setValue(offset[0])
                        self.offset_y.setValue(offset[1])
            else:
                self.summary.setText(self.original_message.text())
        except ValueError as problem:
            error = str(problem)
            self.summary.clear()
        self.summary.setVisible(self.tiling.isChecked())
        self.error.setText(error or self._preview_error)
        self.error.setVisible(bool(self.error.text()))
        self._plan_error = error
        self.changed.emit()
        with QSignalBlocker(self.position):
            self.position.clear()
            if self.plan:
                self.position.addItems([tile.name for tile in self.plan.tiles])
                self.position.setCurrentIndex(max(0, self.position.findText(previous)))
        self.preview.plan = self.plan
        self.preview.assembler = self.assembler
        self.preview.bleed_mm = sheet_margins(self.configuration())[0]
        if self.assembler:
            with QSignalBlocker(self.position):
                self.position.addItem('A1')
        self.preview.selected = max(0, self.position.currentIndex())
        self.preview.update()
        self._request_preview()

    def _labels_summary(self):
        a = self.assembler
        size = (a.art_h_mm, a.art_w_mm) if a.rotated else (a.art_w_mm, a.art_h_mm)
        box = a.art_box_mm(0)
        text = (tr('{quantidade} etiquetas redondas por folha ({colunas} × {linhas}) — arte com {largura} × {altura} mm')
                if a.labels.shape == 'round' else
                tr('{quantidade} etiquetas por folha ({colunas} × {linhas}) — arte com {largura} × {altura} mm'))
        return text.format(
            quantidade=a.capacity, colunas=a.cols, linhas=a.rows,
            largura=measure_text(min(size[0], box.width())), altura=measure_text(min(size[1], box.height())))

    def _select_tile(self, *_):
        self.preview.selected = max(0, self.position.currentIndex())
        self.preview.update()
        self._request_preview()

    def _view_changed(self, *_):
        self._request_preview()

    def _request_preview(self, *_):
        if self._closing or not self.tiling.isChecked():
            self._preview_timer.stop()
            return
        if self._plan_error or self._preview_error:
            # Não substituir uma folha inválida pelo cartão isolado: isso faria
            # o cartão parecer ser a folha, escondendo a falta de margem.
            self._preview_timer.stop()
            self.preview.image = None
            self.preview.update()
            return
        sheet = bool((self.plan or self.assembler) and self.tiling.isChecked() and self._mode != 'labels' and self.view_mode.currentIndex())
        self.preview.sheet = sheet
        if self._base_image is not None and not sheet:
            self._preview_timer.stop()
            self.preview.image = self._base_image
            self.preview.update()
            return
        self.preview.image = None
        self.preview.update()
        self._preview_timer.start()

    def _render_preview(self):
        # A prévia mantém documentos de texto e widgets no contexto da interface.
        # O mapa é pintado uma vez; mudanças rápidas usam somente a última escolha.
        if self._closing or self._plan_error or self._preview_error or not self.tiling.isChecked():
            return
        try:
            if self._base_image is None:
                self._base_image = QPixmap.fromImage(self.renderer.preview(max_side=1000))
            if self.preview.sheet and self.assembler:
                a = self.assembler
                scale = 900 / max(a.sheet_w, a.sheet_h)
                image = QImage(max(1, round(a.sheet_w * scale)), max(1, round(a.sheet_h * scale)), QImage.Format.Format_ARGB32)
                image.fill(Qt.GlobalColor.white)
                painter = QPainter(image)
                try:
                    painter.scale(scale, scale)
                    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                    for rect in self.preview.drawing_rects():
                        painter.drawPixmap(rect, self._base_image, QRectF(self._base_image.rect()))
                    if a.crop_marks:
                        a._draw_crop_marks(painter, a.cols, a.rows)
                finally:
                    painter.end()
                self.preview.image = QPixmap.fromImage(image)
            elif self.preview.sheet and self.plan:
                tile = self.plan.tiles[max(0, self.position.currentIndex())]
                scale = 900 / (max(self.plan.paper) * UNITS_PER_MM)
                image = self.renderer.tile_image(self.plan, tile, scale=scale)
                self.preview.image = QPixmap.fromImage(image)
            else:
                self.preview.image = self._base_image
            self.preview.update()
        except Exception as error:
            self._preview_error = tr('Não foi possível gerar a prévia: {erro}').format(erro=error)
            self.error.setText(self._preview_error)
            self.error.show()
            self._request_preview()
            self.changed.emit()

    @property
    def valid(self):
        return not self.tiling.isChecked() or (bool(self.plan or self.assembler) and not self._plan_error and not self._preview_error)

    def interpret_controls(self):
        for control in (self.width, self.height, self.margin,
                        self.target_width, self.target_height, self.offset_x, self.offset_y):
            control.interpretText()
        self.label_controls.interpret_text()
        self.refresh_plan()

    def stop_preview(self):
        self._closing = True
        self._preview_timer.stop()
        self.preview.end_drag()

    def _target_width_changed(self):
        with QSignalBlocker(self.target_height):
            self.target_height.setValue(self.target_width.value() * self.renderer.bounds.height() / self.renderer.bounds.width())
        self.refresh_plan()

    def _target_size_mm(self):
        original = (self.renderer.bounds.width() / UNITS_PER_MM,
                    self.renderer.bounds.height() / UNITS_PER_MM)
        current = (self.target_width.value(), self.target_height.value())
        # Os campos mostram duas casas; a restauração mantém a escala exata.
        if current == tuple(round(value, 2) for value in original):
            return original
        return current[0], current[0] * self.renderer.bounds.height() / self.renderer.bounds.width()

    def _restore_original_size(self):
        with QSignalBlocker(self.target_width), QSignalBlocker(self.target_height):
            self.target_width.setValue(self.renderer.bounds.width() / UNITS_PER_MM)
            self.target_height.setValue(self.renderer.bounds.height() / UNITS_PER_MM)
        self.refresh_plan()

    def _target_height_changed(self):
        with QSignalBlocker(self.target_width):
            self.target_width.setValue(self.target_height.value() * self.renderer.bounds.width() / self.renderer.bounds.height())
        self.refresh_plan()

    def _move_drawing(self, dx, dy):
        old_x, old_y = self.offset_x.value(), self.offset_y.value()
        with QSignalBlocker(self.offset_x), QSignalBlocker(self.offset_y):
            self.offset_x.setValue(max(0, self.offset_x.value() + dx / UNITS_PER_MM))
            self.offset_y.setValue(max(0, self.offset_y.value() + dy / UNITS_PER_MM))
        self._positioned = True
        if self.preview._drag_position is not None:
            self.preview._translation += QPointF((self.offset_x.value() - old_x) * UNITS_PER_MM,
                                                 (self.offset_y.value() - old_y) * UNITS_PER_MM)
            self.preview.update()
        else:
            self.refresh_plan()

    def _finish_drag(self):
        if not self._closing:
            self.refresh_plan()

    def _optimize(self):
        self._positioned = False
        with QSignalBlocker(self.orientation), QSignalBlocker(self.offset_x), QSignalBlocker(self.offset_y):
            self.orientation.setCurrentIndex(2)
            self.offset_x.setValue(0)
            self.offset_y.setValue(0)
        self._paper_changed()
