"""Montagem das folhas de etiquetas, com as medidas de ``core.label_sheets``."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPageLayout, QPainter, QPainterPath, QPen, QTransform

from core.label_sheets import LabelSheet, first_label, place_art, printer_shift, sheet_from_settings
from core.performance import ExportPerformance
from core.tiling import UNITS_PER_MM
from .imposition import DPI, SheetAssembler


ROUNDED_CORNER_MM = 2.0


def label_path(rect, shape, units_per_mm):
    """O contorno da etiqueta dentro do retângulo dela."""
    path = QPainterPath()
    if shape == 'round':
        path.addEllipse(rect)
    elif shape == 'rounded':
        radius = min(ROUNDED_CORNER_MM * units_per_mm, rect.width() / 4, rect.height() / 4)
        path.addRoundedRect(rect, radius, radius)
    else:
        path.addRect(rect)
    return path


def paint_label_shapes(painter, sheet, place, *, used=0, back_face=False, line=1):
    """O formato das etiquetas por cima da arte. Existe só nas prévias.

    A arte é impressa no retângulo inteiro; o que cai fora do contorno fica
    esmaecido, para a pessoa ver o que não aparece na etiqueta. ``place`` leva um
    retângulo em mm para a tela, e ``used`` é a quantidade de etiquetas já gastas.
    """
    pen = QPen(QColor('#8a929c'), line)
    pen.setCosmetic(True)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    for slot in range(sheet.capacity):
        area = place(sheet.label_rect_mm(slot, back_face=back_face))
        # No meio do pixel, as linhas retas ficam nítidas.
        rect = QRectF(round(area.x()) + .5, round(area.y()) + .5, round(area.width()), round(area.height()))
        shape = label_path(rect, sheet.labels.shape, rect.width() / sheet.labels.label_w)
        outside = QPainterPath(shape)
        outside.addRect(rect)  # preenchimento par e ímpar: só o que sobra do retângulo
        painter.fillPath(outside, QColor(255, 255, 255, 170))
        if slot < used:
            painter.fillPath(shape, QColor('#e3e6ea'))
            painter.fillPath(shape, QBrush(QColor('#aab1ba'), Qt.BrushStyle.BDiagPattern))
        painter.strokePath(shape, pen)
    painter.restore()


def label_imposition(labels, bounds):
    """Configuração de geração das etiquetas escolhidas em Configurar saída.

    ``target_w_mm`` e ``target_h_mm`` são os da arte antes de girar: ela já é
    desenhada no tamanho final, sem ser ampliada depois.
    """
    sheet = sheet_from_settings(labels)
    fit = labels.get('fit', 'contain')
    border = labels.get('border_mm', 0)
    art = place_art(sheet, (bounds.width() / UNITS_PER_MM, bounds.height() / UNITS_PER_MM),
                    fit=fit, rotation=labels.get('rotation', 'auto'), border_mm=border)
    return dict(enabled=True, target_w_mm=art.width, target_h_mm=art.height,
                sheet_w_mm=sheet.page_w, sheet_h_mm=sheet.page_h, crop_marks=False, bleed_margin=False,
                margin_mm=0, auto_rotate=False,
                labels=dict(sheet=sheet.as_dict(), rotated=art.rotated, border_mm=border,
                            start=first_label(labels, sheet), shift_mm=list(printer_shift(labels))))


class LabelSheetAssembler(SheetAssembler):
    """Cada arte no centro da própria etiqueta, cortada no retângulo em volta dela.

    Nas redondas também: a arte passa da curva, e um desvio não deixa linha branca.
    """

    @classmethod
    def from_settings(cls, settings, *, validate_output=True):
        return cls(settings['labels'], settings['target_w_mm'], settings['target_h_mm'],
                   performance=ExportPerformance() if 'export_dpi' in settings else None,
                   validate_output=validate_output)

    def __init__(self, labels, art_w_mm, art_h_mm, *, performance=None, validate_output=True):
        self.labels = sheet = LabelSheet(**labels['sheet'])
        self.performance = performance
        self.rotated = bool(labels.get('rotated'))
        self.border_mm = labels.get('border_mm', 0)
        self.blank_slots = labels.get('start', 1) - 1
        self.shift_mm = tuple(labels.get('shift_mm') or (0, 0))
        self.art_w_mm, self.art_h_mm = art_w_mm, art_h_mm
        self.target_w_mm, self.target_h_mm = sheet.label_w, sheet.label_h
        self.sheet_w_mm, self.sheet_h_mm = sheet.page_w, sheet.page_h
        self.cols, self.rows, self.capacity = sheet.columns, sheet.rows, sheet.capacity
        self.margin_left_mm, self.margin_top_mm = sheet.left, sheet.top
        self.crop_marks = self.bleed_margin = False
        self.positioned = True
        self.edge_reserve_mm = self.mark_gap_mm = self.mark_len_mm = 0.0
        self.orientation = (QPageLayout.Orientation.Landscape if sheet.page_w > sheet.page_h
                            else QPageLayout.Orientation.Portrait)
        self.configure_dpi(performance.dpi if performance else DPI)
        if validate_output:
            self.validate_output()

    def configure_dpi(self, dpi):
        super().configure_dpi(dpi)
        # Quem desenha a arte usa estas medidas; a etiqueta é só o lugar dela.
        self.card_w_px, self.card_h_px = self.mm_to_px(self.art_w_mm), self.mm_to_px(self.art_h_mm)

    def label_rect_mm(self, slot, *, back_face=False):
        """A etiqueta na folha. O verso espelha a grade, como a folha virada."""
        row, column = divmod(slot, self.cols)
        x, y = self.labels.position(column, row)
        if back_face and self.orientation == QPageLayout.Orientation.Landscape:
            y += self.labels.bottom - self.labels.top
        elif back_face:
            x += self.labels.right - self.labels.left
        return QRectF(x, y, self.target_w_mm, self.target_h_mm)

    def art_box_mm(self, slot, *, back_face=False):
        """Onde a arte pode aparecer: a etiqueta sem a borda, com o ajuste da impressora."""
        border = self.border_mm
        return self.label_rect_mm(slot, back_face=back_face).adjusted(
            border, border, -border, -border).translated(*self.shift_mm)

    def _art_angle(self, back_face, rotate_cards_180):
        angle = 90 if self.rotated else 0
        # Ao virar a folha de lado, a arte girada aponta para o outro lado.
        return angle + 180 if rotate_cards_180 != (back_face and self.rotated) else angle

    def render_sheet(self, cards, *, preserve_slots=False, card_links=None, canvas_size=None,
                     out_links=None, rotate_cards_180=False, back_face=False):
        sheet = self._blank_sheet()
        angle = self._art_angle(back_face, rotate_cards_180)
        painter = QPainter(sheet)
        try:
            for slot, art in enumerate(cards[:self.capacity]):
                if art is None:
                    continue
                # Uma diferença de 1 px vem só do arredondamento: reduzir a arte
                # inteira por isso borraria o texto.
                if abs(art.width() - self.card_w_px) > 1 or abs(art.height() - self.card_h_px) > 1:
                    art = art.scaled(max(1, self.card_w_px), max(1, self.card_h_px),
                                     Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
                box_mm = self.art_box_mm(slot, back_face=back_face)
                box = QRectF(self.mm_to_px(box_mm.x()), self.mm_to_px(box_mm.y()),
                             self.mm_to_px(box_mm.width()), self.mm_to_px(box_mm.height()))
                turned = art.transformed(QTransform().rotate(angle)) if angle else art
                x = round(box.x() + (box.width() - turned.width()) / 2)
                y = round(box.y() + (box.height() - turned.height()) / 2)
                painter.setClipRect(box)
                painter.drawImage(x, y, turned)
                if out_links is not None and card_links and slot < len(card_links):
                    canvas_w, canvas_h = canvas_size or (art.width(), art.height())
                    place = QTransform.fromScale(art.width() / max(1, canvas_w), art.height() / max(1, canvas_h))
                    place *= QImage.trueMatrix(QTransform().rotate(angle), art.width(), art.height())
                    place *= QTransform.fromTranslate(x, y)
                    for link in card_links[slot] or []:
                        rect = link.get('rect')
                        visible = place.mapRect(QRectF(rect)).intersected(box) if rect is not None else QRectF()
                        if not visible.isEmpty():
                            out_links.append({'url': link.get('url', ''), 'rect': visible})
        finally:
            painter.end()
        return sheet
