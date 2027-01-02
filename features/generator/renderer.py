from PySide6.QtGui import QAbstractTextDocumentLayout, QFont, QImage, QImageReader, QPaintEngine, QPainter, QPixmap
from PySide6.QtCore import Qt, QPointF, QRectF
from html import unescape
import math
import re
from pathlib import Path
from core.image_bytes import decode_image_bytes
from core.render_cache import get_background_proxy_path, infer_model_dir
from core.model_document import (
    adapt_model_page, normalize_model_document, validate_raster_dimensions, validate_canvas_dimensions, MAX_STATIC_BASE_PIXELS,
)
from core.performance import allocation_failure_message, set_physical_density
from core.document_layers import layer_entries
from core.object_style import draw_shape, outline_margin, rounded_rect_path
from core.text_layout import PLACEHOLDER_PATTERN, build_document, text_geometry, resolve_rich_text
from core.text_flow import (
    FlowPage, document_lines, first_ink_offset, flow_box_of, flow_document, flow_geometry, flow_roles,
    page_clip, plan_text_flow,
)
from core.text_effects import active_shadow, paint_text_shadow, new_shadow_cache, paint_image_shadow
from core.dynamic_images import resolve_dynamic_image
from core.i18n import tr
from core.image_memory_cache import ImageMemoryCache
from core.table_model import table_fields, validate_table
from core.table_layout import TableLayout
from core.table_paint import paint_table
from .png_output import save_png
from .image_output import save_image


def signature_is_visible(signature: dict, row_data: dict | None) -> bool:
    """Resolve a visibilidade sem misturar as assinaturas de uma linha.

    O mapa por ``signature_id`` é o formato atual. O campo booleano antigo
    continua aceito somente quando esse mapa não existe, preservando modelos e
    chamadas de geração anteriores à separação das colunas.
    """
    values = row_data or {}
    visibility = values.get("__signature_visibility__")
    if isinstance(visibility, dict):
        signature_id = signature.get("signature_id")
        if signature_id in visibility:
            return bool(visibility[signature_id])
        return bool(signature.get("visible", True))

    legacy_visibility = values.get("__use_signature__")
    if legacy_visibility is not None:
        return bool(legacy_visibility)
    return bool(signature.get("visible", True))


def _placeholder_is_empty(row_rich, var_name: str) -> bool:
    """Sem conteúdo útil na linha atual, depois de tirar as marcas HTML."""
    val = (row_rich or {}).get(var_name, "")
    clean_val = re.sub(r"<[^>]+>", "", str(val)).strip()
    return not clean_val


def process_optional_blocks(html_text: str, row_rich) -> str:
    """
    Processa blocos opcionais usando pipe, mas somente quando o conteúdo
    entre os pipes possui pelo menos um placeholder.

    Bloco opcional válido:
        |texto com {placeholder}|

    Trecho comum ignorado:
        | texto sem placeholder |
    """

    def replace_optional_block(match):
        block_content = match.group(1)
        for var in re.findall(PLACEHOLDER_PATTERN, block_content):
            if _placeholder_is_empty(row_rich, var):
                return ""
        return block_content

    optional_block_pattern = r"\|([^|]*\{[\w]+\}[^|]*)\|"
    return re.sub(optional_block_pattern, replace_optional_block, html_text)


def resolved_box_html(box: dict, row_rich) -> str | None:
    """O HTML que a geração desenha na caixa, ou None quando ela some."""
    row_rich = row_rich or {}
    if box.get("rich_text_version") == 1:
        return resolve_rich_text(box, row_rich)
    processed = process_optional_blocks(box.get("html", ""), row_rich)
    if any(_placeholder_is_empty(row_rich, var) for var in re.findall(PLACEHOLDER_PATTERN, processed)):
        return None
    return resolve_rich_text({**box, "html": processed}, row_rich)


def row_page_renderers(renderers, row_plain, row_rich) -> list:
    """As folhas de um registro: as páginas do modelo ou as do texto corrido."""
    if len(renderers) == 1 and getattr(renderers[0], "flow_box", None) is not None:
        return renderers[0].flow_page_renderers(row_plain, row_rich)
    return list(renderers)


# Chave interna da linha de dados: qual folha do texto corrido desenhar. Na
# imposição e na prévia das folhas, cada folha de um registro vira um item.
FLOW_PAGE_KEY = "\x00flow_page"


def flow_page_items(renderers, items, *, plain_index, rich_index):
    """Repete cada item uma vez por folha do texto corrido.

    ``items`` são tuplas com os dados da linha nas posições indicadas. Fora
    do texto corrido, a lista volta como está.
    """
    if len(renderers) != 1 or getattr(renderers[0], "flow_box", None) is None:
        return list(items)
    renderer = renderers[0]
    expanded = []
    for item in items:
        row_plain, row_rich = item[plain_index], item[rich_index]
        for page in range(renderer.flow_page_count(row_plain, row_rich)):
            entry = list(item)
            entry[plain_index] = {**row_plain, FLOW_PAGE_KEY: page}
            expanded.append(tuple(entry))
    return expanded


def draw_document_lines(painter, doc, first, last):
    """Desenha só as linhas ``first`` a ``last``, na contagem de :func:`document_lines`.

    Limitar o desenho do documento a uma faixa não basta: num parágrafo partido
    entre duas folhas, o Qt escreve também a linha logo acima da faixa.
    """
    layout = doc.documentLayout()
    context = QAbstractTextDocumentLayout.PaintContext()  # a cor usada quando o texto não traz a dele
    painter.setPen(context.palette.text().color())
    number = 0
    block = doc.begin()
    while block.isValid() and number <= last:
        text_layout = block.layout()
        origin = layout.blockBoundingRect(block).topLeft() - text_layout.boundingRect().topLeft()
        for index in range(text_layout.lineCount()):
            if first <= number <= last:
                text_layout.lineAt(index).draw(painter, origin)
            number += 1
        block = block.next()


def renderers_for_document(
    document: dict, dynamic_image_dir=None, asset_provider=None,
) -> list["NativeRenderer"]:
    """Cria o mesmo renderizador de prancheta para cada página do documento."""
    normalized = normalize_model_document(document)
    templates = [adapt_model_page(normalized, page["page_id"]) for page in normalized["pages"]]
    from core.model_types import model_type, allows_text_flow
    if len(templates) == 1 and allows_text_flow(model_type(normalized)):
        # Texto corrido só existe nos textos longos, de uma página: as folhas
        # extras repetem o fundo dela.
        templates[0]["__flow_enabled"] = True
    renderers = [NativeRenderer(template, asset_provider=asset_provider) for template in templates]
    directory = dynamic_image_dir or document.get("__dynamic_image_dir")
    image_cache = ImageMemoryCache()
    shadow_cache = new_shadow_cache()
    for renderer in renderers:
        renderer._image_cache = image_cache.fork()
        renderer._text_shadow_cache = shadow_cache.fork()
        renderer.set_dynamic_image_directory(directory)
    return renderers

class NativeRenderer:
    def __init__(self, template_data: dict, asset_provider=None):
        if isinstance(template_data.get("pages"), list):
            raise ValueError(
                tr("NativeRenderer recebe uma única página. Use renderers_for_document().")
            )
        self.tpl = template_data
        for table in self.tpl.get("tables", []):
            validate_table(table)
        canvas = self.tpl.get("canvas_size", {})
        validate_canvas_dimensions(canvas.get("w"), canvas.get("h"))
        self._export_performance = None
        self._output_size = None
        self.page_id = self.tpl.get("__page_id", "front")
        self.model_dir = infer_model_dir(self.tpl)
        self._image_cache = ImageMemoryCache()
        self._static_base_cache = None
        self._pixmap_cache = {}
        self._text_shadow_cache = new_shadow_cache()
        self.dynamic_image_dir = self.tpl.get("__dynamic_image_dir")
        self.asset_provider = asset_provider
        self.render_warnings = []
        self._static_table_warnings = []
        self.flow_box = (
            flow_box_of(self.tpl)
            if self.tpl.get("__flow_enabled") and not self.tpl.get("__flow_page") else None
        )

    def _flow_plan(self, row_rich):
        box = self.flow_box
        html = resolved_box_html(box, row_rich)
        if html is None:
            return None, None
        roles, block_height = flow_roles(self.tpl, box)
        return roles, plan_text_flow(box, html, flow_geometry(self.tpl, box, block_height))

    def flow_page_count(self, row_plain, row_rich) -> int:
        """Quantas folhas o registro ocupa, sem montar as folhas."""
        if self.flow_box is None:
            return 1
        _roles, plan = self._flow_plan(row_rich)
        return 1 if plan is None else len(plan.pages)

    def flow_page_renderers(self, row_plain, row_rich) -> list:
        """Uma folha por renderizador, com o texto corrido já distribuído."""
        if self.flow_box is None:
            return [self]
        box = self.flow_box
        roles, plan = self._flow_plan(row_rich)
        if plan is None:
            return [self]
        box_bottom = float(box.get("y", 0) or 0) + float(box.get("h", 0) or 0)
        block_shift = plan.text_end - box_bottom
        total = len(plan.pages)
        return [self._flow_page(roles, box, plan, index, block_shift) for index in range(total)]

    def _flow_page(self, roles, box, plan, index, block_shift):
        first = index == 0
        last = index == len(plan.pages) - 1
        page = plan.pages[index]
        keep = {"background", "flow"}
        if first:
            keep.add("header")
        if last:
            keep.add("block")
        template = {key: value for key, value in self.tpl.items() if key not in ("__flow_enabled",)}
        kept_ids = set()
        for group in ("boxes", "images", "signatures", "shapes", "tables"):
            items = []
            for item in self.tpl.get(group, []):
                role = roles.get(id(item), "header")
                if role not in keep:
                    continue
                if role == "flow":
                    item = {**item, "__flow_slice": {
                        "first_line": page.first_line, "last_line": page.last_line,
                        "body_top": page.body_top, "line_height": plan.line_height,
                        "paragraph_spacing": plan.paragraph_spacing,
                    }}
                elif role == "block" and not item.get("mask_shape_id"):
                    # Imagens dentro de uma máscara são posicionadas pela forma.
                    item = {**item, "y": float(item.get("y", 0) or 0) + block_shift}
                items.append(item)
                if item.get("object_id"):
                    kept_ids.add(item["object_id"])
            if group in self.tpl or items:
                template[group] = items
        if "layer_order" in self.tpl:
            template["layer_order"] = [key for key in self.tpl["layer_order"] if key in kept_ids]
        template["__flow_page"] = True
        template["__flow_page_index"] = index
        template["__flow_page_count"] = len(plan.pages)
        renderer = NativeRenderer(template, asset_provider=self.asset_provider)
        renderer.model_dir = self.model_dir
        renderer.dynamic_image_dir = self.dynamic_image_dir
        renderer._image_cache = self._image_cache
        renderer._text_shadow_cache = self._text_shadow_cache
        renderer._export_performance = self._export_performance
        renderer._output_size = self._output_size
        return renderer

    def set_dynamic_image_directory(self, directory):
        self.dynamic_image_dir = str(directory) if directory else None
        self._static_base_cache = None
        return self

    def fork(self):
        """Isola estado de pintura e compartilha o cache LRU protegido por lock."""
        renderer = NativeRenderer(self.tpl, asset_provider=self.asset_provider)
        renderer.model_dir = self.model_dir
        renderer.dynamic_image_dir = self.dynamic_image_dir
        renderer._image_cache = self._image_cache.fork()
        renderer._text_shadow_cache = self._text_shadow_cache.fork()
        renderer._export_performance = self._export_performance
        renderer._output_size = self._output_size
        if self._static_base_cache is not None:
            renderer._static_base_cache = QImage(self._static_base_cache)
            renderer._static_table_warnings = [dict(warning) for warning in self._static_table_warnings]
        return renderer

    def configure_export(self, performance, width_mm, height_mm):
        size = performance.dimensions(width_mm, height_mm)
        canvas_size = validate_canvas_dimensions(self.tpl['canvas_size']['w'], self.tpl['canvas_size']['h'])
        if performance.dpi == 300 and all(abs(a - b) <= 1 for a, b in zip(canvas_size, size)):
            # Arquivos existentes arredondavam o canvas para baixo. Na saída
            # nativa, preserve seus pixels; a densidade e o PDF continuam
            # sendo calculados pelas medidas físicas efetivas.
            size = canvas_size
        performance.validate(*size)
        self._export_performance = performance
        self._output_size = size
        self._static_base_cache = None
        return self

    def output_dimensions(self):
        if self._output_size is not None:
            return self._output_size
        return validate_raster_dimensions(self.tpl['canvas_size']['w'], self.tpl['canvas_size']['h'])

    def _scale_output_painter(self, painter, width, height):
        canvas = self.tpl['canvas_size']
        painter.scale(width / canvas['w'], height / canvas['h'])

    def paint_card(self, painter, row_plain, row_rich, out_links=None):
        """Pinta em um dispositivo existente, mantendo textos e formas vetoriais."""
        self._paint_card(painter, row_rich, out_links, row_plain=row_plain)

    def _get_image(self, path, *, external=False) -> QImage:
        path_str = str(path)
        cache_key = f"external:{path_str}" if external else path_str
        cached = self._image_cache.get(cache_key)
        if cached is not None:
            return cached

        img = QImage()
        if self.asset_provider is not None and not external:
            try:
                # Sem QBuffer do Python: nas threads da geração, ele trava
                # com quem grava PDF ou imagem (ver core/image_bytes.py).
                img = decode_image_bytes(self.asset_provider(path_str))
            except Exception:
                img = QImage()
        else:
            reader = QImageReader(path_str)
            reader.setAutoTransform(True)
            img = reader.read()
            if img.isNull():
                img = QImage(path_str)
            
        self._image_cache[cache_key] = img
        return img

    def _draw_image_item(self, painter: QPainter, img: QImage, x, y, w, h, rotation=0, opacity=1.0,
                         *, shadow=None) -> QRectF:
        painter.save()
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.setOpacity(opacity)
            if rotation:
                center_x = float(x) + (w / 2)
                center_y = float(y) + (h / 2)
                painter.translate(center_x, center_y)
                painter.rotate(rotation)
                target_rect = QRectF(-w / 2, -h / 2, w, h)
                paint_image_shadow(painter, img, target_rect, shadow, self._text_shadow_cache)
                painter.drawImage(target_rect, img, QRectF(img.rect()))
                return painter.transform().mapRect(target_rect)

            target_rect = QRectF(float(x), float(y), w, h)
            paint_image_shadow(painter, img, target_rect, shadow, self._text_shadow_cache)
            painter.drawImage(target_rect, img, QRectF(img.rect()))
            return painter.transform().mapRect(target_rect)
        finally:
            painter.restore()

    def pre_render_static_base(self):
        w, h = self.output_dimensions()
        
        self._static_base_cache = None
        self._static_table_warnings = []
        if self.flow_box is not None:
            # Cada folha do texto corrido tem objetos próprios e é pintada inteira.
            return
        if w * h > MAX_STATIC_BASE_PIXELS:
            # Documento grande: pintar uma única saída, sem duplicar o papel
            # inteiro no cache. As métricas e a resolução permanecem iguais.
            return
        self._static_base_cache = QImage(w, h, QImage.Format_ARGB32)
        if self._static_base_cache.isNull():
            raise MemoryError(allocation_failure_message())
        self._static_base_cache.setDotsPerMeterX(3780)
        self._static_base_cache.setDotsPerMeterY(3780)
        self._static_base_cache.fill(Qt.GlobalColor.white)

        painter = QPainter(self._static_base_cache)
        try:
            self._scale_output_painter(painter, w, h)
            self._paint_card(painter, {}, out_links=None, static_only=True)
        finally:
            painter.end()
        self._static_table_warnings = [dict(warning) for warning in self.render_warnings]

    def render_row(self, row_plain: dict, row_rich: dict, out_path: Path, out_links: list = None,
                   target_w_mm=None, target_h_mm=None, *, intermediate_png=False, export_format="PNG"):
        image = self.render_to_qimage(row_plain, row_rich, out_links=out_links)
        # Metadados físicos após pintar: caixas legadas usam 96 DPI; células
        # têm seu próprio dispositivo fixo de 300 DPI para pontos físicos.
        w_mm = target_w_mm or self.tpl.get("target_w_mm") or image.width() * 25.4 / 300
        h_mm = target_h_mm or self.tpl.get("target_h_mm") or image.height() * 25.4 / 300
        set_physical_density(image, w_mm, h_mm)
        saved = (save_png(image, out_path, intermediate=intermediate_png) if export_format == "PNG"
                 else save_image(image, out_path, export_format))
        if not saved:
            raise OSError(tr("Não foi possível gravar {arquivo}.").format(arquivo=out_path))

    
    def render_to_pixmap(self, row_rich: dict = None, max_side: int = None, transparent=False) -> QPixmap:
        return QPixmap.fromImage(self.render_preview_image(row_rich, max_side, transparent))

    def _placeholder_row(self):
        placeholders = self.tpl.get("placeholders", [])
        if self.tpl.get("tables"):
            placeholders = list(dict.fromkeys([*placeholders,
                *(field for table in self.tpl["tables"] for field in table_fields(table))]))
        return {p: f"{{{p}}}" for p in placeholders}

    def _flow_preview_image(self, row_rich, max_side, transparent) -> QImage:
        """Todas as folhas do texto corrido lado a lado, em até quatro colunas."""
        # Cada folha passa direto ao desenho de página. Sem texto para correr,
        # a lista devolve este mesmo renderizador, e voltar a
        # render_preview_image repetia esta função sem fim.
        pages = self.flow_page_renderers(row_rich, row_rich)
        if len(pages) == 1:
            return pages[0]._render_page_preview(row_rich, max_side, transparent)
        columns = min(len(pages), 4)
        rows = math.ceil(len(pages) / columns)
        side = max(200, int((max_side or 1600) / max(columns, rows)))
        images = [page._render_page_preview(row_rich, side, transparent) for page in pages]
        page_w, page_h = images[0].width(), images[0].height()
        gap = max(4, round(min(page_w, page_h) * 0.04))
        sheet = QImage(columns * page_w + (columns - 1) * gap, rows * page_h + (rows - 1) * gap,
                       QImage.Format_ARGB32)
        if sheet.isNull():
            raise MemoryError(tr("Não foi possível reservar memória para a imagem."))
        sheet.setDotsPerMeterX(3780)
        sheet.setDotsPerMeterY(3780)
        sheet.fill(Qt.GlobalColor.transparent)
        painter = QPainter(sheet)
        try:
            for index, image in enumerate(images):
                row, column = divmod(index, columns)
                painter.drawImage(column * (page_w + gap), row * (page_h + gap), image)
        finally:
            painter.end()
        return sheet

    def render_preview_image(self, row_rich=None, max_side=None, transparent=False) -> QImage:
        """Prévia em QImage, utilizável em workers sem criar QPixmap."""
        if self.flow_box is not None and row_rich is not None:
            # Sem registro, a prévia mostra o modelo como foi desenhado.
            return self._flow_preview_image(row_rich, max_side, transparent)
        return self._render_page_preview(row_rich, max_side, transparent)

    def _render_page_preview(self, row_rich, max_side, transparent) -> QImage:
        w, h = validate_canvas_dimensions(self.tpl["canvas_size"]["w"], self.tpl["canvas_size"]["h"])
        if max_side is None and w * h > MAX_STATIC_BASE_PIXELS:
            max_side = 1600

        scale = 1.0
        if max_side and max(w, h) > max_side:
            scale = max_side / max(w, h)
            render_w = max(1, int(round(w * scale)))
            render_h = max(1, int(round(h * scale)))
        else:
            render_w = w
            render_h = h

        validate_raster_dimensions(render_w, render_h, label=tr('prévia'))
        
        image = QImage(render_w, render_h, QImage.Format_ARGB32)
        if image.isNull():
            raise MemoryError(tr("Não foi possível reservar memória para a imagem."))
        image.setDotsPerMeterX(3780) # Trava o Gerador em exatos 96 DPI
        image.setDotsPerMeterY(3780)
        image.fill(Qt.GlobalColor.transparent if transparent else Qt.GlobalColor.white)

        painter = QPainter(image)
        try:
            if scale != 1.0:
                painter.scale(scale, scale)
            if row_rich is None:
                row_rich = self._placeholder_row()
            self._paint_card(painter, row_rich)
        finally:
            painter.end()
        
        return image
    

    def render_to_qimage(self, row_plain: dict, row_rich: dict, out_links: list = None) -> QImage:
        if row_plain and FLOW_PAGE_KEY in row_plain:
            row_plain = dict(row_plain)
            index = row_plain.pop(FLOW_PAGE_KEY)
            if self.flow_box is not None:
                pages = self.flow_page_renderers(row_plain, row_rich)
                page = pages[min(max(0, index), len(pages) - 1)]
                return page.render_to_qimage(row_plain, row_rich, out_links=out_links)
        if self._static_base_cache is not None:
            image = self._static_base_cache.copy()
        else:
            w, h = self.output_dimensions()
            image = QImage(w, h, QImage.Format_ARGB32)
            image.setDotsPerMeterX(3780)
            image.setDotsPerMeterY(3780)
            image.fill(Qt.GlobalColor.white)

        if image.isNull():
            raise MemoryError(allocation_failure_message())

        painter = QPainter(image)
        local_links = [] if out_links is not None else None
        try:
            self._scale_output_painter(painter, image.width(), image.height())
            inverse, invertible = painter.transform().inverted()
            is_dynamic = (self._static_base_cache is not None)
            self._paint_card(painter, row_rich, local_links, dynamic_only=is_dynamic, row_plain=row_plain)
            if out_links is not None and invertible:
                # O contrato dos links continua no canvas lógico, independente
                # do DPI escolhido; PDF e imposição já convertem estas medidas.
                out_links.extend({**link, 'rect': inverse.mapRect(link['rect'])} for link in local_links)
        finally:
            painter.end()
        return image
    

    def resolve_html(self, html: str, row_rich: dict) -> str:
        def repl(match):
            key = match.group(1)
            return str(row_rich.get(key, ""))
        return re.sub(PLACEHOLDER_PATTERN, repl, html)
    

    @staticmethod
    def _normalize_link_url(raw_url) -> str:
        if raw_url is None:
            return ""

        url = re.sub(r"<[^>]+>", "", str(raw_url))
        url = unescape(url).strip()
        if url and not url.startswith(("http://", "https://", "mailto:", "tel:")):
            url = "https://" + url
        return url

    def _resolve_link_url(self, link_key: str, row_rich: dict, row_plain: dict = None) -> str:
        values = row_plain if row_plain is not None and link_key in row_plain else row_rich
        return self._normalize_link_url(values.get(link_key, ""))

    def _paint_card(self, painter, row_rich, out_links=None, static_only=False, dynamic_only=False, row_plain=None):
        self.render_warnings = [dict(warning) for warning in self._static_table_warnings] if dynamic_only else []
        if "layer_order" not in self.tpl and not self.tpl.get("shapes") and not self.tpl.get("tables"):
            return self._paint_card_legacy(painter, row_rich, out_links, static_only, dynamic_only, row_plain)
        entries = layer_entries(self.tpl)
        masked_images = {
            image.get('object_id'): image
            for image in self.tpl.get('images', [])
            if image.get('mask_shape_id')
        }
        images_by_mask = {}
        for image in masked_images.values():
            images_by_mask.setdefault(image.get('mask_shape_id'), []).append(image)
        prefix = 0
        for _, kind, item in entries:
            if kind == "table" and not table_fields(item):
                prefix += 1
                continue
            if kind == "shape" and item.get("dynamic_image_field"):
                break
            if kind not in ("image", "shape") or (item.get("has_link") and item.get("link_key")):
                break
            prefix += 1
        for index, (_, kind, item) in enumerate(entries):
            if static_only and index >= prefix:
                break
            if dynamic_only and index < prefix:
                continue
            if kind == "table":
                if item.get("visible", True) and item.get("opacity", 1) > 0:
                    # Layouts/documents Qt têm vida somente nesta chamada. O
                    # fork transporta apenas dados/cache raster, nunca texto Qt.
                    values = None if row_rich is None and row_plain is None else {**(row_plain or {}), **(row_rich or {})}
                    layout = TableLayout(item, values)
                    paint_table(painter, layout, self._text_shadow_cache)
                    self.render_warnings.extend({**warning, "page_id": self.page_id} for warning in layout.warnings)
                continue
            if kind == "shape":
                children = sorted(images_by_mask.get(item.get('object_id'), []),
                                  key=lambda value: value.get('mask_order', 0))
                rect = (
                    self._draw_dynamic_image_shape(
                        painter, item, row_rich, row_plain
                    )
                    if item.get("dynamic_image_field") else
                    self._draw_mask_group(
                        painter, item, children, row_rich, row_plain, out_links
                    )
                    if children else draw_shape(painter, item, self._text_shadow_cache)
                )
                if rect is not None and item.get("has_link") and item.get("link_key") and out_links is not None:
                    url = self._resolve_link_url(item["link_key"], row_rich, row_plain)
                    if url:
                        out_links.append({"url": url, "rect": rect})
                continue
            if kind == 'image' and item.get('object_id') in masked_images:
                continue
            # A child view avoids mutating a renderer shared by batch workers.
            layer = {**self.tpl, "images": [], "boxes": [], "signatures": [], "tables": [], "background_path": None}
            layer.pop("layer_order", None)
            layer[{"image": "images", "text": "boxes", "signature": "signatures"}[kind]] = [item]
            child = NativeRenderer(layer, asset_provider=self.asset_provider)
            child.model_dir = self.model_dir
            child._image_cache = self._image_cache
            child._text_shadow_cache = self._text_shadow_cache
            child._paint_card_legacy(painter, row_rich, out_links, row_plain=row_plain)

    def _draw_dynamic_image_shape(self, painter, shape, row_rich, row_plain):
        """Desenha a forma e, quando disponível, a imagem externa do registro."""
        if not shape.get("visible", True):
            return None
        field = shape.get("dynamic_image_field")
        values = row_plain if row_plain is not None and field in row_plain else row_rich
        result = resolve_dynamic_image(self.dynamic_image_dir, (values or {}).get(field, ""))
        if result.path is None:
            return draw_shape(painter, shape, self._text_shadow_cache)
        # Imagens dinâmicas vêm da pasta vinculada à planilha, fora do
        # pacote do modelo, e precisam continuar usando o sistema de arquivos.
        source = self._get_image(result.path, external=True)
        if source.isNull():
            return draw_shape(painter, shape, self._text_shadow_cache)

        w = float(shape.get("width", 0))
        h = float(shape.get("height", 0))
        if w <= 0 or h <= 0:
            return draw_shape(painter, shape, self._text_shadow_cache)
        sw, sh = float(source.width()), float(source.height())
        if sw <= 0 or sh <= 0:
            return draw_shape(painter, shape, self._text_shadow_cache)

        if shape.get('dynamic_image_fit', 'cover') == 'contain':
            factor = min(w / sw, h / sh)
            iw, ih = sw * factor, sh * factor
            image_data = dict(x=(w-iw)/2, y=(h-ih)/2, width=iw, height=ih)
        else:
            factor = max(w / sw, h / sh)
            iw, ih = w / factor, h / factor
            image_data = dict(width=w, height=h,
                              source_rect=QRectF((sw-iw)/2, (sh-ih)/2, iw, ih))
        body_shape = self._shape_content_shadow(painter, shape, [(source, image_data)])
        rect = draw_shape(painter, body_shape, self._text_shadow_cache)

        painter.save()
        try:
            painter.translate(float(shape.get("x", 0)) + w / 2,
                              float(shape.get("y", 0)) + h / 2)
            painter.rotate(float(shape.get("rotation", 0)))
            painter.translate(-w / 2, -h / 2)
            painter.setClipPath(self._mask_local_path(shape), Qt.ClipOperation.IntersectClip)
            painter.setOpacity(float(shape.get("opacity", 1.0)))
            if shape.get("dynamic_image_fit", "cover") == "contain":
                scale = min(w / sw, h / sh)
                target_w, target_h = sw * scale, sh * scale
                target = QRectF((w - target_w) / 2, (h - target_h) / 2,
                                target_w, target_h)
                painter.drawImage(target, source, QRectF(source.rect()))
            else:
                scale = max(w / sw, h / sh)
                source_w, source_h = w / scale, h / scale
                source_rect = QRectF((sw - source_w) / 2, (sh - source_h) / 2,
                                     source_w, source_h)
                painter.drawImage(QRectF(0, 0, w, h), source, source_rect)
        finally:
            painter.restore()
        if shape.get("outline_enabled"):
            overlay = dict(shape)
            overlay.pop('shadow', None)
            overlay["fill_opacity"] = 0.0
            draw_shape(painter, overlay, self._text_shadow_cache)
        return rect

    def _resolve_asset_path(self, raw_path):
        path = Path(raw_path or '')
        if not path.is_absolute() and self.model_dir:
            path = self.model_dir / path
        if path.exists():
            return path
        try:
            from core.template_manager import slugify_model_name
            from core.paths import get_models_dir
            if 'name' in self.tpl:
                candidate = get_models_dir() / slugify_model_name(self.tpl['name']) / str(raw_path or '')
                if candidate.exists():
                    return candidate
        except ImportError:
            pass
        return path

    @staticmethod
    def _mask_local_path(shape):
        w = float(shape.get('width', 0))
        h = float(shape.get('height', 0))
        bounds = QRectF(0, 0, w, h)
        if shape.get('shape_type') in ('ellipse', 'circle'):
            from PySide6.QtGui import QPainterPath
            path = QPainterPath()
            path.addEllipse(bounds)
            return path
        radii = dict(shape.get('corner_radii') or {})
        radii.setdefault('all', max(0.0, float(shape.get('corner_radius', 0))))
        return rounded_rect_path(bounds, radii)

    def _shape_content_shadow(self, painter, shape, images):
        if not active_shadow(shape):
            return shape
        from core.object_style import paint_shape_shadow
        w, h = shape['width'], shape['height']
        painter.save()
        try:
            painter.setOpacity(shape.get('opacity', 1))
            painter.translate(shape.get('x', 0)+w/2, shape.get('y', 0)+h/2)
            painter.rotate(shape.get('rotation', 0))
            painter.translate(-w/2, -h/2)
            paint_shape_shadow(painter, self._mask_local_path(shape), shape, self._text_shadow_cache, images)
        finally:
            painter.restore()
        return {**shape, 'shadow': {}}

    def _draw_mask_group(self, painter, shape, images, row_rich, row_plain, out_links):
        if not shape.get('visible', True):
            return None
        shadow_images = []
        if active_shadow(shape):
            for image in images:
                if not image.get('visible', True) or image.get('width', 0) <= 0 or image.get('height', 0) <= 0:
                    continue
                raw_path = image.get('path', '')
                path = raw_path if self.asset_provider is not None else self._resolve_asset_path(raw_path)
                if self.asset_provider is None and not path.exists():
                    continue
                source = self._get_image(path)
                if not source.isNull():
                    shadow_images.append((source, image))
        body_shape = self._shape_content_shadow(painter, shape, shadow_images)
        rect = draw_shape(painter, body_shape, self._text_shadow_cache)
        w = float(shape.get('width', 0))
        h = float(shape.get('height', 0))
        painter.save()
        try:
            painter.translate(float(shape.get('x', 0)) + w / 2,
                              float(shape.get('y', 0)) + h / 2)
            painter.rotate(float(shape.get('rotation', 0)))
            painter.translate(-w / 2, -h / 2)
            painter.setClipPath(self._mask_local_path(shape), Qt.ClipOperation.IntersectClip)
            for image in images:
                if not image.get('visible', True):
                    continue
                raw_path = image.get('path', '')
                path = raw_path if self.asset_provider is not None else self._resolve_asset_path(raw_path)
                if self.asset_provider is None and not path.exists():
                    continue
                source = self._get_image(path)
                iw = float(image.get('width', 0))
                ih = float(image.get('height', 0))
                if source.isNull() or iw <= 0 or ih <= 0:
                    continue
                image_rect = self._draw_image_item(
                    painter, source,
                    float(image.get('x', 0)), float(image.get('y', 0)),
                    iw, ih, image.get('rotation', 0),
                    float(image.get('opacity', 1.0)) * float(shape.get('opacity', 1.0)),
                    shadow=image.get('shadow'),
                )
        finally:
            painter.restore()
        if shape.get('outline_enabled'):
            overlay = dict(shape)
            overlay.pop('shadow', None)
            overlay['fill_opacity'] = 0.0
            draw_shape(painter, overlay)
        return rect

    def _paint_card_legacy(self, painter: QPainter, row_rich: dict, out_links: list = None, static_only: bool = False, dynamic_only: bool = False, row_plain: dict = None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        
        # Criamos uma fonte base com estratégia de outline para evitar o "hinting" (ajuste de pixel da tela)
        # Isso garante que o glifo seja desenhado exatamente onde as coordenadas flutuantes mandam.
        base_font = QFont()
        base_font.setStyleStrategy(QFont.StyleStrategy.ForceOutline)
        painter.setFont(base_font)

        if not dynamic_only and self.tpl.get("background_path"):
            bg_props = self.tpl.get("bg_props", {})
            if bg_props.get("visible", True):
                proxy_path = None if self.asset_provider is not None else get_background_proxy_path(self.model_dir, self.tpl)
                proxy_drawn = False
                if proxy_path:
                    bg = self._get_image(proxy_path)
                    if not bg.isNull():
                        painter.drawImage(
                            QRectF(0, 0, self.tpl["canvas_size"]["w"], self.tpl["canvas_size"]["h"]),
                            bg,
                            QRectF(bg.rect()),
                        )
                        proxy_drawn = True
                if not proxy_drawn:
                    bg_path = self.tpl["background_path"]
                    if self.asset_provider is None:
                        bg_path = Path(bg_path)
                        if not bg_path.is_absolute() and self.model_dir:
                            bg_path = self.model_dir / bg_path
                    bg = self._get_image(bg_path)
                    if not bg.isNull():
                        w = bg_props.get("w", self.tpl["canvas_size"]["w"])
                        h = bg_props.get("h", self.tpl["canvas_size"]["h"])
                        x = bg_props.get("x", 0)
                        y = bg_props.get("y", 0)
                        
                        painter.setOpacity(bg_props.get("opacity", 1.0))
                        painter.drawImage(QRectF(float(x), float(y), w, h), bg, QRectF(bg.rect()))
                        painter.setOpacity(1.0)

        for img in self.tpl.get("images", []):
            if not img.get("visible", True):
                continue

            is_linked = bool(img.get("has_link") and img.get("link_key"))
            if static_only and is_linked: continue
            if dynamic_only and not is_linked: continue
            
            raw_path = img.get("path", "")
            if self.asset_provider is not None:
                pix = self._get_image(raw_path)
                w, h = img.get("width", 0), img.get("height", 0)
                if not pix.isNull() and w > 0 and h > 0:
                    rect = self._draw_image_item(
                        painter, pix, float(img.get("x", 0)), float(img.get("y", 0)),
                        w, h, img.get("rotation", 0), img.get("opacity", 1.0),
                    )
                    if img.get("has_link") and img.get("link_key"):
                        url = self._resolve_link_url(img["link_key"], row_rich, row_plain)
                        if url and out_links is not None:
                            out_links.append({"url": url, "rect": rect})
                continue
            img_path = Path(raw_path)
            if not img_path.is_absolute() and self.model_dir:
                img_path = self.model_dir / img_path
            
            # Fallback de resolução de caminho (resolve assets relativos quando acionado via gerador)
            if not img_path.exists():
                # 1. Tenta achar matematicamente pelo nome do modelo (Pareto)
                try:
                    from core.template_manager import slugify_model_name
                    from core.paths import get_models_dir
                    if "name" in self.tpl:
                        alt_path = get_models_dir() / slugify_model_name(self.tpl["name"]) / raw_path
                        if alt_path.exists(): 
                            img_path = alt_path
                except ImportError:
                    pass
                
                # 2. Hack antigo via background (mantido como segurança extra)
                if not img_path.exists() and self.tpl.get("background_path"):
                    bg_path = Path(self.tpl["background_path"])
                    if bg_path.is_absolute():
                        alt_path = bg_path.parent.parent / raw_path
                        if alt_path.exists(): 
                            img_path = alt_path

            if img_path.exists():
                pix = self._get_image(img_path)
                w, h = img.get("width", 0), img.get("height", 0)
                
                # Blindagem contra corrompimento de QImage/QPixmap ou dimensões ausentes
                if not pix.isNull() and w > 0 and h > 0:
                    rect = self._draw_image_item(
                        painter,
                        pix,
                        float(img.get("x", 0)),
                        float(img.get("y", 0)),
                        w,
                        h,
                        img.get("rotation", 0),
                        img.get("opacity", 1.0),
                        shadow=img.get('shadow'),
                    )

                    if img.get("has_link") and img.get("link_key"):
                        url = self._resolve_link_url(img["link_key"], row_rich, row_plain)
                        if url and out_links is not None:
                            out_links.append({"url": url, "rect": rect})

        def _is_empty_placeholder_value(var_name: str) -> bool:
            return _placeholder_is_empty(row_rich, var_name)

        def _process_optional_blocks(html_text: str) -> str:
            return process_optional_blocks(html_text, row_rich)
        
        if static_only:
            return  # Caixas de texto e assinaturas são exclusivamente dinâmicas

        for box in self.tpl.get("boxes", []):
            if not box.get("visible", True):
                continue

            html_original = box["html"]
            if box.get("rich_text_version") == 1:
                resolved = resolve_rich_text(box, row_rich)
                if resolved is not None:
                    painter.setOpacity(box.get("opacity", 1.0))
                    self._draw_html_box(painter, box, resolved, row_rich, out_links, row_plain)
                    painter.setOpacity(1.0)
                continue

            # 1. Primeiro resolve os blocos opcionais | ... |
            html_processado = _process_optional_blocks(html_original)

            # 2. Depois mantém a regra antiga:
            # se ainda sobrou placeholder vazio fora dos blocos opcionais,
            # a caixa inteira continua sumindo.
            needed_vars = re.findall(PLACEHOLDER_PATTERN, html_processado)
            should_skip = False

            for var in needed_vars:
                if _is_empty_placeholder_value(var):
                    should_skip = True
                    break
            
            if should_skip:
                continue

            try:
                # Modelos legados também precisam herdar a formatação do
                # placeholder, sem inserir o estilo padrão da célula sobre ela.
                html_resolved = resolve_rich_text({**box, 'html': html_processado}, row_rich)
                if html_resolved is None:
                    continue
                painter.setOpacity(box.get("opacity", 1.0))
                self._draw_html_box(painter, box, html_resolved, row_rich, out_links, row_plain)
                painter.setOpacity(1.0)
            except MemoryError:
                raise
            except Exception as e:
                print(f"[WARN] Erro ao desenhar caixa de texto: {e}")
                continue

        for sig in self.tpl.get("signatures", []):
            # Assinaturas dependem da linha e nunca podem ser incorporadas à
            # base estática, pois cada coluna pode ligá-las separadamente.
            if static_only or not signature_is_visible(sig, row_rich):
                continue

            raw_sig = sig["path"]
            if self.asset_provider is not None:
                pix = self._get_image(raw_sig)
                if not pix.isNull():
                    self._draw_image_item(
                        painter, pix, float(sig.get("x", 0)), float(sig.get("y", 0)),
                        sig["width"], sig["height"], sig.get("rotation", 0),
                        sig.get("opacity", 1.0),
                    )
                continue
            sig_path = Path(raw_sig)
            if not sig_path.is_absolute() and self.model_dir:
                sig_path = self.model_dir / sig_path

            if not sig_path.exists():
                try:
                    from core.template_manager import slugify_model_name
                    from core.paths import get_models_dir
                    if "name" in self.tpl:
                        alt_path = get_models_dir() / slugify_model_name(self.tpl["name"]) / raw_sig
                        if alt_path.exists():
                            sig_path = alt_path
                except ImportError:
                    pass

                if not sig_path.exists() and self.tpl.get("background_path"):
                    bg_path = Path(self.tpl["background_path"])
                    if bg_path.is_absolute():
                        alt_path = bg_path.parent.parent / raw_sig
                        if alt_path.exists():
                            sig_path = alt_path

            if sig_path.exists():
                pix = self._get_image(sig_path)
                if not pix.isNull():
                    self._draw_image_item(
                        painter,
                        pix,
                        float(sig.get("x", 0)),
                        float(sig.get("y", 0)),
                        sig["width"],
                        sig["height"],
                        sig.get("rotation", 0),
                        sig.get("opacity", 1.0),
                    )
    
    
    def _draw_flow_slice(self, painter, box_data, html_text):
        """Desenha só as linhas desta folha, medidas no texto inteiro."""
        flow = box_data["__flow_slice"]
        doc = flow_document(box_data, html_text, flow["line_height"], flow["paragraph_spacing"])
        lines = document_lines(doc)
        if not lines:
            return
        first = min(flow["first_line"], len(lines) - 1)
        last = min(flow["last_line"], len(lines) - 1)
        clip_top, clip_bottom = page_clip(lines, FlowPage(first, last, 0.0))
        offset = flow["body_top"] - first_ink_offset(doc) - lines[first].top
        w = box_data.get("w", 300)
        margin = outline_margin(box_data)
        painter.translate(float(box_data.get("x", 0)), offset)
        # O corte vertical separa as folhas; o horizontal é largo para a sombra.
        clip = QRectF(-margin - w, clip_top, 3 * w + 2 * margin, clip_bottom - clip_top)
        painter.setClipRect(clip, Qt.ClipOperation.IntersectClip)
        if active_shadow(box_data):
            paint_text_shadow(painter, doc, box_data, self._text_shadow_cache)
        if painter.paintEngine().type() == QPaintEngine.Type.Pdf:
            # Num PDF com textos, o corte só esconde: as linhas das outras folhas ficariam
            # por trás desta, e apareceriam ao editar ou copiar. Aqui elas nem são escritas.
            draw_document_lines(painter, doc, first, last)
        else:
            doc.drawContents(painter)

    def _draw_html_box(self, painter, box_data, html_text, row_rich=None, out_links=None, row_plain=None):
        if box_data.get("__flow_slice"):
            painter.save()
            try:
                self._draw_flow_slice(painter, box_data, html_text)
            except MemoryError:
                raise
            except Exception as e:
                print(f"[WARN] Falha no texto corrido: {e}")
            finally:
                painter.restore()
            return
        painter.save()
        try:
            doc = build_document(box_data, html_text)
            w, h = box_data.get("w", 300), box_data.get("h", 100)
            rotation = box_data.get("rotation", 0)
            align_str = box_data.get("align", "left")
            y_offset, real_top, content_h = text_geometry(doc, box_data)

            center_x = box_data.get("x", 0) + (w / 2)
            center_y = box_data.get("y", 0) + (h / 2)
            
            painter.translate(center_x, center_y)
            painter.rotate(rotation)
            painter.translate(-w / 2, -h / 2)
            
            if active_shadow(box_data):
                painter.save()
                try:
                    painter.translate(0, y_offset)
                    paint_text_shadow(painter, doc, box_data, self._text_shadow_cache)
                finally:
                    painter.restore()

            margin = outline_margin(box_data)
            painter.setClipRect(QRectF(-margin, -10000, w+2*margin, 20000), Qt.ClipOperation.IntersectClip)
            painter.translate(0, y_offset)
            doc.drawContents(painter)
            
            # Mapeamento do Hiperlink isolado
            if box_data.get("has_link") and box_data.get("link_key") and out_links is not None:
                url = self._resolve_link_url(box_data["link_key"], row_rich or {}, row_plain)
                if url:
                    ideal_w = min(doc.idealWidth(), w)
                    # Calcula x_start baseado no alinhamento horizontal
                    if align_str == "center":
                        x_start = (w - ideal_w) / 2
                    elif align_str == "right":
                        x_start = w - ideal_w
                    else:
                        x_start = 0
                    # real_top é o topo da tinta no espaço local do doc (antes do y_offset)
                    # y_offset desloca o doc inteiro; o topo real no espaço da caixa é real_top + y_offset
                    local_rect = QRectF(x_start, real_top, ideal_w, content_h)
                    mapped_rect = painter.transform().mapRect(local_rect)
                    out_links.append({"url": url, "rect": mapped_rect})

        except MemoryError:
            raise
        except Exception as e:
            print(f"[WARN] Falha interna no layout do texto: {e}")
        finally:
            # ESTA LINHA É A CURA DO EFEITO CASCATA. Sempre será executada!
            painter.restore()
