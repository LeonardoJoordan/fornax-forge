"""Prévia e exportação do quadro sem um bitmap gigante intermediário."""
from copy import deepcopy
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt, QRectF, QThread, Signal, QMarginsF, QPointF
from PySide6.QtGui import QPainter, QImage, QPen, QColor, QPdfWriter, QPageLayout, QFont

from core.model_document import adapt_model_page, normalize_model_document, validate_raster_dimensions
from core.organogram import assignment_plan, assignment_issue_text, board_bounds, slot_rect, UNITS_PER_MM
from core.text_layout import variables_in_html
from core.board_connectors import connector_style, connector_pen, connector_paths, text_cutouts, connector_clip
from core.board_borders import paint_group_borders, card_clip_path
from core.i18n import tr
from core.performance import EXPORT_DPI, allocation_failure_message, set_physical_density
from core.naming_engine import confined_output_path
from core.tiling import build_tile_plan, tile_crop_mark_segments
from .renderer import NativeRenderer
from .workers import physical_page, pdf_painter
from .pdf_links import inject_pdf_links
from .pdf_naming import grouped_pdf_name
from .image_output import raster_format, image_extension, save_image


class OrganogramRenderer:
    def validate_output_size(self, width, height):
        performance = getattr(self, 'performance', None)
        if performance is not None:
            return performance.validate(width, height)
        return validate_raster_dimensions(width, height, label=tr('quadro raster'))

    def __init__(self, document, rows_plain, rows_rich=None, *, asset_provider=None, dynamic_image_dir=None,
                 layout_preview=False, fixed_layout=False):
        self.document = normalize_model_document(document)
        self.board = self.document["organogram"]
        self.paths = connector_paths(self.board)
        self.card = NativeRenderer(adapt_model_page(self.document), asset_provider=asset_provider)
        self.card.set_dynamic_image_directory(dynamic_image_dir)
        self.layout_preview = layout_preview
        self.layout_values = {name: f"{{{name}}}" for name in self.card.tpl.get("placeholders", [])}
        if layout_preview:
            # Mostra o desenho sem inventar registros nem alterar a distribuição da exportação.
            for box in self.board.get("boxes", []):
                for name in variables_in_html(box.get("html", "")):
                    self.layout_values[name] = f"{{{name}}}"
            from core.table_model import table_fields
            for table in self.board.get('tables', []):
                for name in table_fields(table):
                    self.layout_values[name] = f'{{{name}}}'
            self.slots = [(group["id"], index, slot_rect(group, index), self.layout_values, self.layout_values)
                          for group in self.board["groups"]
                          for index in range(group["rows"] * group["columns"])]
            self.assignment_issues = []
        else:
            self.slots, self.assignment_issues = assignment_plan(self.document, rows_plain, rows_rich, dynamic_image_dir)
        self.group_slots = {}
        for slot in self.slots:
            self.group_slots.setdefault(slot[0], []).append(slot)
        self.bounds = board_bounds(self.board, visible_slots=None if fixed_layout else self.slots)
        # O desenho complementar pode ultrapassar a página 1, mas não aloca raster.
        artwork = adapt_model_page(self.document)
        artwork['__page_id'] = 'organogram'
        for key in ("boxes", "images", "shapes", "signatures", "tables", "layer_order", "background_path"):
            artwork[key] = deepcopy(self.board.get(key, [] if key != 'background_path' else None))
        # Máscara e imagens contidas nela pertencem ao mesmo plano.
        mask_positions = {entry.get("object_id"): entry.get("board_behind", False)
                          for entry in artwork.get("shapes", [])}
        self.artwork_planes = {}
        for behind in (True, False):
            plane = deepcopy(artwork)
            identifiers = set()
            for collection in ("boxes", "images", "shapes", "tables"):
                plane[collection] = [entry for entry in plane.get(collection, [])
                                     if mask_positions.get(entry.get("mask_shape_id"),
                                                           entry.get("board_behind", False)) == behind]
                identifiers.update(entry.get("object_id") for entry in plane[collection])
            plane["layer_order"] = [key for key in (plane.get("layer_order") or []) if key in identifiers]
            self.artwork_planes[behind] = NativeRenderer(plane, asset_provider=asset_provider)
        self.render_warnings = []
        self.warning_callback = None

    def paint(self, painter, *, region=None, stop=None, out_links=None):
        self.render_warnings = []
        region = region or self.bounds
        painter.save()
        try:
            painter.setClipRect(region, Qt.ClipOperation.IntersectClip)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            artwork_values = self.layout_values if self.layout_preview else {}
            self.artwork_planes[True].paint_card(painter, artwork_values, artwork_values, out_links)
            self.render_warnings.extend(self.artwork_planes[True].render_warnings)
            visible = {slot[0] for slot in self.slots}
            painter.save()
            try:
                foreground_text = [box for box in self.board.get("boxes", []) if not box.get("board_behind", False)]
                from core.table_model import table_size
                foreground_text.extend({**table, 'w':table_size(table)[0], 'h':table_size(table)[1]}
                                       for table in self.board.get('tables', []) if not table.get('board_behind',False))
                painter.setClipPath(connector_clip(region, text_cutouts(foreground_text)), Qt.ClipOperation.IntersectClip)
                for edge in self.board["connections"]:
                    if edge["source"] in visible and edge["target"] in visible:
                        style = connector_style(edge, self.board)
                        painter.setPen(connector_pen(style))
                        painter.drawPath(self.paths[(edge["source"], edge["target"])])
            finally:
                painter.restore()
            canvas = self.document["canvas_size"]
            # Mantém a mesma ordem de sobreposição dos conjuntos no editor.
            for group in self.board["groups"]:
                slots = self.group_slots.get(group["id"], [])
                for _group_id, _index, rect, plain, rich in slots:
                    if stop and stop():
                        raise InterruptedError(tr("Geração cancelada."))
                    if not region.intersects(rect):
                        continue
                    painter.save()
                    try:
                        painter.setClipPath(card_clip_path(group, rect), Qt.ClipOperation.IntersectClip)
                        painter.translate(rect.topLeft())
                        painter.scale(rect.width() / canvas["w"], rect.height() / canvas["h"])
                        self.card.paint_card(painter, plain, rich, out_links)
                        self.render_warnings.extend({**warning,'block':group['name'],'slot':_index+1}
                                                    for warning in self.card.render_warnings)
                    finally:
                        painter.restore()
                # Vagas não ganham bordas; conjuntos totalmente vazios ficam ocultos.
                if slots:
                    paint_group_borders(painter, group, (slot[2] for slot in slots))
            self.artwork_planes[False].paint_card(painter, artwork_values, artwork_values, out_links)
            self.render_warnings.extend(self.artwork_planes[False].render_warnings)
        finally:
            painter.restore()

        if self.warning_callback is not None:
            self.warning_callback(self.render_warnings)

    def preview(self, max_side=1600, stop=None):
        scale = max_side / max(self.bounds.width(), self.bounds.height())
        width = max(1, round(self.bounds.width() * scale))
        height = max(1, round(self.bounds.height() * scale))
        image = QImage(width, height, QImage.Format.Format_ARGB32)
        image.setDotsPerMeterX(3780)
        image.setDotsPerMeterY(3780)
        image.fill(Qt.GlobalColor.white)
        painter = QPainter(image)
        try:
            painter.scale(scale, scale)
            painter.translate(-self.bounds.left(), -self.bounds.top())
            self.paint(painter, stop=stop)
        finally:
            painter.end()
        return image

    def export_png(self, path, dpi=EXPORT_DPI, stop=None):
        self.export_image(path, dpi=dpi, stop=stop)

    def export_image(self, path, dpi=EXPORT_DPI, stop=None, *, export_format="PNG"):
        scale = dpi / 300
        width = max(1, math.ceil(self.bounds.width() * scale))
        height = max(1, math.ceil(self.bounds.height() * scale))
        if getattr(self, 'performance', None) is not None:
            width, height = self.performance.dimensions(self.bounds.width() / UNITS_PER_MM,
                                                       self.bounds.height() / UNITS_PER_MM)
        try:
            self.validate_output_size(width, height)
        except ValueError as error:
            if getattr(self, 'performance', None) is not None:
                raise
            raise ValueError(tr("O quadro excede o tamanho seguro para imagem nessa resolução. Escolha PDF ou divida em ladrilhos.")) from error
        image = QImage(width, height, QImage.Format.Format_ARGB32)
        if image.isNull():
            raise MemoryError(allocation_failure_message())
        image.setDotsPerMeterX(3780)
        image.setDotsPerMeterY(3780)
        image.fill(Qt.GlobalColor.white)
        painter = QPainter(image)
        try:
            painter.scale(width / self.bounds.width(), height / self.bounds.height())
            painter.translate(-self.bounds.left(), -self.bounds.top())
            self.paint(painter, stop=stop)
        finally:
            painter.end()
        set_physical_density(image, self.bounds.width() / UNITS_PER_MM, self.bounds.height() / UNITS_PER_MM)
        if not save_image(image, path, export_format):
            raise OSError(tr("Não foi possível gravar a imagem."))

    def mosaic_regions(self, paper=(210, 297), *, margin_mm=10, overlap_mm=5):
        plan = build_tile_plan(self.bounds, paper, margin_mm=margin_mm, overlap_mm=overlap_mm)
        return [(tile.column, tile.row, tile.region) for tile in plan.tiles]

    def paint_tile(self, painter, plan, tile, *, stop=None):
        """Pinta no tamanho físico da folha; chamador define somente o DPI."""
        margin = plan.margin_mm * UNITS_PER_MM
        painter.save()
        try:
            painter.translate(margin - tile.region.left(), margin - tile.region.top())
            painter.translate(plan.drawing_bounds.topLeft())
            painter.scale(plan.scale, plan.scale)
            painter.translate(-plan.source_bounds.left(), -plan.source_bounds.top())
            source_region = QRectF(
                plan.source_bounds.left() + (tile.region.left() - plan.drawing_bounds.left()) / plan.scale,
                plan.source_bounds.top() + (tile.region.top() - plan.drawing_bounds.top()) / plan.scale,
                tile.region.width() / plan.scale, tile.region.height() / plan.scale)
            links = []
            painter.setClipRect(source_region, Qt.ClipOperation.IntersectClip)
            visible = source_region.intersected(self.bounds)
            if not visible.isEmpty():
                self.paint(painter, region=visible, stop=stop, out_links=links)
            clip = painter.transform().mapRect(source_region)
            links = [{**link, 'rect': link['rect'].intersected(clip)}
                     for link in links if link['rect'].intersects(clip)]
        finally:
            painter.restore()
        if plan.crop_marks:
            painter.save()
            try:
                painter.setPen(QPen(QColor('#000000'), 0.2 * UNITS_PER_MM))
                origin = QPointF(margin - tile.region.left(), margin - tile.region.top())
                for x1, y1, x2, y2 in tile_crop_mark_segments(plan, tile):
                    painter.drawLine(QPointF(x1, y1) + origin, QPointF(x2, y2) + origin)
                # Identificação acompanha as marcas, sempre na margem, fora da arte.
                font = QFont()
                font.setPixelSize(round(2.5 * UNITS_PER_MM))
                painter.setFont(font)
                label_rect = QRectF(margin, (plan.paper[1] - plan.margin_mm) * UNITS_PER_MM,
                                    (plan.paper[0] - 2 * plan.margin_mm) * UNITS_PER_MM, margin)
                painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, tile.name)
            finally:
                painter.restore()
        return links

    def tile_image(self, plan, tile, *, scale, stop=None):
        width = max(1, math.ceil(plan.paper[0] * UNITS_PER_MM * scale))
        height = max(1, math.ceil(plan.paper[1] * UNITS_PER_MM * scale))
        if getattr(self, 'performance', None) is not None:
            width = max(1, round(plan.paper[0] * UNITS_PER_MM * scale))
            height = max(1, round(plan.paper[1] * UNITS_PER_MM * scale))
        self.validate_output_size(width, height)
        image = QImage(width, height, QImage.Format.Format_ARGB32)
        if image.isNull():
            raise MemoryError(allocation_failure_message())
        image.setDotsPerMeterX(3780)
        image.setDotsPerMeterY(3780)
        image.fill(Qt.GlobalColor.white)
        painter = QPainter(image)
        try:
            painter.scale(width / (plan.paper[0] * UNITS_PER_MM), height / (plan.paper[1] * UNITS_PER_MM))
            self.paint_tile(painter, plan, tile, stop=stop)
        finally:
            painter.end()
        return image

    def export_tile_png(self, path, plan, tile, *, dpi=EXPORT_DPI, stop=None):
        self.export_tile_image(path, plan, tile, dpi=dpi, stop=stop)

    def export_tile_image(self, path, plan, tile, *, dpi=EXPORT_DPI, stop=None, export_format="PNG"):
        image = self.tile_image(plan, tile, scale=dpi / 300, stop=stop)
        set_physical_density(image, *plan.paper)
        if not save_image(image, path, export_format):
            raise OSError(tr("Não foi possível gravar a imagem."))

    def export_pdf(self, path, *, paper=None, plan=None, tiles=None, stop=None, progress=None):
        w_mm, h_mm = self.bounds.width() / UNITS_PER_MM, self.bounds.height() / UNITS_PER_MM
        if paper is None and plan is None and max(w_mm, h_mm) > 5000:
            raise ValueError(tr("Para quadros maiores que 5 m, divida o PDF em ladrilhos."))
        writer = QPdfWriter(str(path))
        # O destino não muda as métricas: caixas/células usam seus dispositivos
        # lógicos, iguais aos da prévia (96/300 DPI respectivamente).
        writer.setResolution(96)
        writer.setTitle(tr("Quadro de pessoas — FORNAX Forge"))
        if plan is None and paper is not None:
            plan = build_tile_plan(self.bounds, paper, margin_mm=10, overlap_mm=5)
        page_w, page_h = plan.paper if plan is not None else (w_mm, h_mm)
        writer.setPageLayout(QPageLayout(physical_page(page_w, page_h),
                                        QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)))
        pages = tuple(tiles) if tiles is not None else plan.tiles if plan is not None else (None,)
        links_by_page = {}
        painter = pdf_painter(writer)
        try:
            for index, tile in enumerate(pages):
                if stop and stop():
                    raise InterruptedError(tr("Geração cancelada."))
                if index and not writer.newPage():
                    raise OSError(tr("Não foi possível adicionar uma folha ao PDF."))
                painter.save()
                try:
                    painter.scale(96 / 300, 96 / 300)
                    if tile is not None:
                        links_by_page[index] = self.paint_tile(painter, plan, tile, stop=stop)
                    else:
                        painter.translate(-self.bounds.left(), -self.bounds.top())
                        links = []
                        self.paint(painter, stop=stop, out_links=links)
                        clip = painter.transform().mapRect(self.bounds)
                        links_by_page[index] = [{**link, 'rect': link['rect'].intersected(clip)}
                                                for link in links if link['rect'].intersects(clip)]
                finally:
                    painter.restore()
                if progress:
                    progress(index + 1, len(pages))
        finally:
            painter.end()
        del writer
        inject_pdf_links(path, links_by_page, page_w * 96 / 25.4,
                         page_h * 96 / 25.4, memory_only=True, page_size_mm=(page_w, page_h),
                         page_labels=[tile.name for tile in pages] if plan is not None else None)


class OrganogramWorker(QThread):
    progress_updated = Signal(int)
    log_updated = Signal(str)
    error_occurred = Signal(str)
    finished_process = Signal()

    def __init__(self, document, rows_plain, rows_rich, output_dir, mode, *, dpi=EXPORT_DPI,
                 asset_provider=None, dynamic_image_dir=None, authorized_snapshot=None, parent=None,
                 tiling_options=None, separate_files=False, performance=None):
        super().__init__(parent)
        self.args = (deepcopy(document), deepcopy(rows_plain), deepcopy(rows_rich))
        self.output_dir = Path(output_dir)
        # Mantém o argumento legado, mas a saída final não aceita DPI variável.
        self.mode, self.dpi = mode, EXPORT_DPI
        self.performance = performance
        self.asset_provider, self.dynamic_image_dir = asset_provider, dynamic_image_dir
        self.tiling_options = deepcopy(tiling_options)
        self.separate_files = separate_files
        self.authorized_snapshot = authorized_snapshot
        self._is_running = True

    def stop(self):
        self.requestInterruption()
        self.wait()

    def run(self):
        bitmap_format = raster_format(self.mode)
        extension = image_extension(bitmap_format) if bitmap_format else "pdf"
        published = []
        try:
            renderer = OrganogramRenderer(*self.args, asset_provider=self.asset_provider,
                                         dynamic_image_dir=self.dynamic_image_dir,
                                         fixed_layout=self.tiling_options is not None or self.mode in ('a4', 'a3'))
            renderer.performance = self.performance
            from core.table_warnings import table_warning_messages
            warned = set()
            def report_warnings(warnings):
                for message in table_warning_messages(warnings):
                    if message not in warned:
                        warned.add(message)
                        self.log_updated.emit(message)
            renderer.warning_callback = report_warnings
            if renderer.assignment_issues:
                raise ValueError(tr("Corrija a distribuição dos registros antes de gerar:\n{pendencias}").format(
                    pendencias=assignment_issue_text(renderer.assignment_issues)))
            if not renderer.slots:
                raise ValueError(tr("Não há cartões com informações válidas nos blocos do quadro."))
            options = self.tiling_options
            if options is None and self.mode in ('a4', 'a3'):
                options = {'paper': (210, 297) if self.mode == 'a4' else (297, 420),
                           'margin_mm': 10, 'overlap_mm': 5, 'crop_marks': True}
            plan = build_tile_plan(renderer.bounds, **options) if options is not None else None
            separate = plan is not None and (self.separate_files or bitmap_format is not None)
            filenames = ([f'organograma_{tile.name}.{extension}' for tile in plan.tiles] if separate
                         else [grouped_pdf_name(self.output_dir) if extension == 'pdf' else f'organograma.{extension}'])
            finals = [confined_output_path(self.output_dir, name) for name in filenames]
            if any(path.exists() for path in finals):
                raise FileExistsError(tr("Já existe um arquivo com o mesmo nome na pasta de saída."))
            with TemporaryDirectory(prefix='.organograma-', dir=self.output_dir) as staging:
                temporary = [confined_output_path(staging, name) for name in filenames]
                if separate:
                    for index, (tile, path) in enumerate(zip(plan.tiles, temporary)):
                        if self.isInterruptionRequested():
                            raise InterruptedError(tr("Geração cancelada."))
                        if self.mode == 'png':
                            renderer.export_tile_png(path, plan, tile, dpi=self.dpi, stop=self.isInterruptionRequested)
                        elif bitmap_format:
                            renderer.export_tile_image(path, plan, tile, dpi=self.dpi, stop=self.isInterruptionRequested,
                                                       export_format=bitmap_format)
                        else:
                            renderer.export_pdf(path, plan=plan, tiles=(tile,), stop=self.isInterruptionRequested)
                        self.progress_updated.emit(round(95 * (index + 1) / len(plan.tiles)))
                elif self.mode == 'png':
                    renderer.export_png(temporary[0], self.dpi, self.isInterruptionRequested)
                elif bitmap_format:
                    renderer.export_image(temporary[0], self.dpi, self.isInterruptionRequested,
                                          export_format=bitmap_format)
                else:
                    renderer.export_pdf(temporary[0], plan=plan, stop=self.isInterruptionRequested,
                                        progress=lambda done, total: self.progress_updated.emit(round(95 * done / total)))
                for source, target in zip(temporary, finals):
                    if self.isInterruptionRequested():
                        raise InterruptedError(tr("Geração cancelada."))
                    source.replace(target)
                    published.append(target)
            self.progress_updated.emit(100)
            self.log_updated.emit(tr("Quadro gerado: {arquivos} arquivo(s), {folhas} folha(s), {quantidade} cartões.").format(
                arquivos=len(finals), folhas=len(plan.tiles) if plan else 1, quantidade=len(renderer.slots)))
        except Exception as error:
            for path in published:
                path.unlink(missing_ok=True)
            self.error_occurred.emit(str(error))
        finally:
            if self.authorized_snapshot is not None:
                self.authorized_snapshot.close()
            self._is_running = False
            self.finished_process.emit()
