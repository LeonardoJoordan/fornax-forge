"""Geração sequencial das folhas de prévia fora da thread da interface."""

from pathlib import Path

from PySide6.QtCore import QRectF, QThread, Signal, Qt
from PySide6.QtGui import QPageLayout, QPainter

from features.generator.label_layout import LabelSheetAssembler, paint_label_shapes
from features.generator.production_plan import build_imposition_plan
from features.generator.renderer import NativeRenderer, flow_page_items, renderers_for_document

from core.i18n import tr


def _draw_labels(image, sheet, *, used, back_face):
    """O contorno das etiquetas na folha da prévia. A geração não passa por aqui."""
    across, down = image.width() / sheet.sheet_w_mm, image.height() / sheet.sheet_h_mm
    painter = QPainter(image)
    try:
        paint_label_shapes(
            painter, sheet,
            lambda rect: QRectF(rect.x() * across, rect.y() * down, rect.width() * across, rect.height() * down),
            used=used, back_face=back_face, line=max(1, round(max(image.width(), image.height()) / 800)))
    finally:
        painter.end()


class SheetPreviewWorker(QThread):
    # O terceiro argumento pode ser um caminho público ou uma QImage mantida
    # somente em memória quando o modelo contém conteúdo protegido.
    pageReady = Signal(int, int, object, int)
    pageFailed = Signal(int, int, str, int)

    def __init__(self, template, rows, settings, output_dir, generation,
                 first_page=0, first_face=0, cache_limit=12, parent=None,
                 asset_provider=None, memory_only=False, authorized_snapshot=None):
        super().__init__(parent)
        self.template = template
        self.rows = rows
        self.settings = settings
        self.output_dir = Path(output_dir) if output_dir else None
        self.generation = generation
        self.first_page = first_page
        self.first_face = first_face
        self.cache_limit = max(1, cache_limit)
        self.asset_provider = asset_provider
        self.memory_only = bool(memory_only)
        self.authorized_snapshot = authorized_snapshot
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        try:
            # A prévia tem seu próprio buffer pequeno, independente do perfil
            # e do tamanho lógico dos cartões. O layout continua em milímetros.
            settings = dict(self.settings)
            settings.pop('export_dpi', None)
            preview_dpi = max(1, min(300, int(1800 * 25.4 / max(
                settings.get('sheet_w_mm', 210), settings.get('sheet_h_mm', 297)))))
            if "pages" in self.template:
                renderers = renderers_for_document(
                    self.template, asset_provider=self.asset_provider,
                )
            else:
                renderers = [NativeRenderer(
                    self.template, asset_provider=self.asset_provider,
                )]
            # Texto corrido: cada folha do registro ocupa um lugar na folha
            # de impressão, como na geração.
            rows = flow_page_items(renderers, self.rows, plain_index=0, rich_index=1)
            plan = build_imposition_plan(rows, settings, validate_output=False)
            if not plan.sheets:
                return
            # Configure a malha após planejá-la: a orientação/capacidade são
            # físicas, e não dependem da densidade raster.
            a = plan.assembler
            a.configure_dpi(preview_dpi)
            for renderer in renderers:
                renderer._output_size = (max(1, a.card_w_px), max(1, a.card_h_px))
                renderer._static_base_cache = None
            from features.generator.manager import _bounded_worker_count
            _bounded_worker_count(1, renderers, sheet=plan.assembler,
                                  capacity=plan.capacity, duplex=plan.duplex)
            for renderer in renderers:
                renderer.pre_render_static_base()
            first = min(max(0, self.first_page), len(plan.sheets) - 1)
            first_face = min(max(0, self.first_face), len(renderers) - 1)
            tasks = [(first, first_face)]
            tasks.extend(
                (sheet_index, face_index)
                for sheet_index in range(len(plan.sheets))
                for face_index in range(len(renderers))
                if (sheet_index, face_index) != (first, first_face)
            )
            tasks = tasks[:self.cache_limit]

            if not self.memory_only:
                self.output_dir.mkdir(parents=True, exist_ok=True)
            for page_index, face_index in tasks:
                if not self._running or self.isInterruptionRequested():
                    return
                sheet = plan.sheets[page_index]
                slots = sheet.front if face_index == 0 else sheet.back
                if slots is None:
                    continue
                renderer = renderers[face_index]
                cards = []
                for entry in slots:
                    if entry is None:
                        cards.append(None)
                    else:
                        row_plain, row_rich = entry
                        cards.append(renderer.render_to_qimage(row_plain, row_rich))
                if not self._running or self.isInterruptionRequested():
                    return
                image = plan.assembler.render_sheet(
                    cards,
                    preserve_slots=plan.duplex,
                    back_face=plan.duplex and face_index == 1,
                    rotate_cards_180=(
                        plan.duplex
                        and face_index == 1
                        and plan.assembler.orientation == QPageLayout.Orientation.Landscape
                    ),
                )
                if isinstance(plan.assembler, LabelSheetAssembler):
                    _draw_labels(image, plan.assembler, back_face=plan.duplex and face_index == 1,
                                 used=plan.assembler.blank_slots if page_index == 0 else 0)
                if max(image.width(), image.height()) > 1800:
                    image = image.scaled(
                        1800, 1800,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                if self.memory_only:
                    self.pageReady.emit(page_index, face_index, image, self.generation)
                else:
                    path = self.output_dir / f"sheet_{page_index:05d}_face_{face_index}.png"
                    if not image.save(str(path), "PNG"):
                        raise OSError(tr("Não foi possível gravar {arquivo}").format(arquivo=path.name))
                    self.pageReady.emit(page_index, face_index, str(path), self.generation)
        except Exception as exc:
            self.pageFailed.emit(self.first_page, self.first_face, str(exc), self.generation)
        finally:
            if self.authorized_snapshot is not None:
                self.authorized_snapshot.close()
                self.authorized_snapshot = None
            self.asset_provider = None
            self.template = None
            self.rows = []
