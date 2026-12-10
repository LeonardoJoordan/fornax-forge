"""Réguas leves em coordenadas de documento, sem alterar a cena ao arrastar."""
import math
from PySide6.QtCore import Qt, QEvent, QPoint, QPointF, QRect
from PySide6.QtGui import QColor, QPainter, QFont
from PySide6.QtWidgets import QWidget, QGridLayout, QLabel, QRubberBand
from .canvas_items import mm_to_px, _get_dynamic_snap_distance
from . import smart_guides
from core.themes import theme_color, themed_style, theme_manager
from core.i18n import tr


class Ruler(QWidget):
    def __init__(self, window, horizontal, parent):
        super().__init__(parent)
        self.window = window
        self.horizontal = horizontal
        theme_manager().changed.connect(self.update)
        self.dragging = False
        self._snap_targets = []
        self.preview = QRubberBand(QRubberBand.Shape.Line, window.view.viewport())
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.SplitVCursor if horizontal else Qt.CursorShape.SplitHCursor)
        self.setToolTip(tr('Arraste para criar uma guia horizontal') if horizontal else tr('Arraste para criar uma guia vertical'))
        if horizontal:
            self.setFixedHeight(26)
        else:
            self.setFixedWidth(26)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(theme_color('panel')))
        font = QFont(self.font())
        font.setPointSize(8)
        painter.setFont(font)
        view = self.window.view
        doc = self.window._get_document_rect()
        transform = view.viewportTransform()
        scale = abs(transform.m11() if self.horizontal else transform.m22())
        if scale <= 0:
            return
        offset = self.mapFromGlobal(view.viewport().mapToGlobal(QPoint(0, 0)))
        origin = transform.map(doc.topLeft())
        zero = (origin.x() + offset.x()) if self.horizontal else (origin.y() + offset.y())
        pixels_per_mm = mm_to_px(1) * scale
        # 1/2/5 intervals keep labels readable at every zoom level.
        target = 60 / pixels_per_mm
        decade = 10 ** math.floor(math.log10(target))
        major = next(n * decade for n in (1, 2, 5, 10) if n * decade >= target)
        minor = major / 5
        step = minor * pixels_per_mm
        length = self.width() if self.horizontal else self.height()
        start = math.floor(-zero / step)
        end = math.ceil((length - zero) / step)
        for index in range(start, end + 1):
            position = round(zero + index * step)
            large = index % 5 == 0
            painter.setPen(QColor(theme_color('muted' if large else 'border_strong')))
            tick = 9 if large else 4
            if self.horizontal:
                painter.drawLine(position, 26 - tick, position, 25)
            else:
                painter.drawLine(26 - tick, position, 25, position)
            if large:
                label = f'{index * minor:g}'
                if self.horizontal:
                    painter.drawText(position + 3, 12, label)
                else:
                    painter.save()
                    painter.translate(11, position - 3)
                    painter.rotate(-90)
                    painter.drawText(0, 0, label)
                    painter.restore()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = True
            # A guia nova já nasce com o Magnetismo: alvos medidos uma vez.
            self._snap_targets = smart_guides.guide_targets(self.window.scene, not self.horizontal)
            self.setFocus()
            event.accept()

    def _snapped_position(self, event):
        """Posição da guia na cena (com ímã), ou None fora da área do editor."""
        view = self.window.view
        point = view.viewport().mapFromGlobal(event.globalPosition().toPoint())
        if not view.viewport().rect().contains(point):
            smart_guides.clear_indicators(self.window.scene)
            return None
        position = view.mapToScene(point)
        value = position.y() if self.horizontal else position.x()
        scene = self.window.scene
        return smart_guides.snap_guide(scene, value, self._snap_targets,
                                       _get_dynamic_snap_distance(scene), not self.horizontal)

    def mouseMoveEvent(self, event):
        if self.dragging:
            value = self._snapped_position(event)
            if value is None:
                self.preview.hide()
                return
            viewport = self.window.view.viewport()
            if self.horizontal:
                y = self.window.view.mapFromScene(QPointF(0, value)).y()
                self.preview.setGeometry(QRect(0, y, viewport.width(), 1))
            else:
                x = self.window.view.mapFromScene(QPointF(value, 0)).x()
                self.preview.setGeometry(QRect(x, 0, 1, viewport.height()))
            self.preview.show()

    def _end_drag(self):
        self.dragging = False
        self.preview.hide()
        smart_guides.clear_indicators(self.window.scene)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.dragging:
            value = self._snapped_position(event)
            self._end_drag()
            if value is not None:
                self.window.add_guide(not self.horizontal, value)
            self.window.view.setFocus()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._end_drag()
            event.accept()
        else:
            super().keyPressEvent(event)


class RulerWorkspace(QWidget):
    def __init__(self, window):
        super().__init__()
        self._window = window
        self._last_paint_inputs = None
        self.top = Ruler(window, True, self)
        self.left = Ruler(window, False, self)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        corner = QLabel('mm')
        corner.setFixedSize(26, 26)
        corner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        themed_style(corner, 'background: @panel@; color: @disabled@; font-size: 9px;')
        layout.addWidget(corner, 0, 0)
        layout.addWidget(self.top, 0, 1)
        layout.addWidget(self.left, 1, 0)
        layout.addWidget(window.view, 1, 1)
        layout.setColumnStretch(1, 1)
        layout.setRowStretch(1, 1)
        window.view.viewport().installEventFilter(self)
        for bar in (window.view.horizontalScrollBar(), window.view.verticalScrollBar()):
            bar.valueChanged.connect(self.refresh)

    def refresh(self, *_):
        viewport = self._window.view.viewport()
        origin = viewport.mapToGlobal(QPoint())
        inputs = (self._window.view.viewportTransform(), self._window._get_document_rect(),
                  viewport.size(), self.top.size(), self.left.size(),
                  self.top.mapFromGlobal(origin), self.left.mapFromGlobal(origin),
                  self.top.logicalDpiX(), self.top.logicalDpiY(), self.top.devicePixelRatioF(),
                  self.left.logicalDpiX(), self.left.logicalDpiY(), self.left.devicePixelRatioF())
        if inputs == self._last_paint_inputs:
            return
        self._last_paint_inputs = inputs
        self.top.update()
        self.left.update()

    def eventFilter(self, source, event):
        if event.type() in (QEvent.Type.Paint, QEvent.Type.Resize):
            self.refresh()
        return False
