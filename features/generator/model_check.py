"""Conferência de um modelo com os seus dados, antes de gerar.

Procura o que sairia errado no material: texto que não cabe, um texto em cima
do outro, foto de baixa resolução, objeto fora da folha, letra que some no
fundo, campo vazio... A mesma conferência serve à linha de comando e ao controle
do programa aberto. É uma ferramenta para a IA: a interface não a mostra.

As medidas vêm da mesma montagem de texto da geração (``build_document`` e
``text_geometry``) e do mesmo ``NativeRenderer``, então o que é apontado aqui é
o que sairia no arquivo.

O trabalho é dividido em passos (``steps``) para a janela continuar
respondendo em computadores antigos.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QFontDatabase, QImage, QImageIOHandler, QImageReader, QPainter, QPolygonF, QTextCursor, QTransform,
)

from core.dynamic_images import resolve_dynamic_image
from core.image_bytes import LOW_DPI
from core.i18n import tr
from core.model_document import adapt_model_page, normalize_model_document
from core.object_style import outline_margin
from core.table_layout import TableLayout
from core.table_model import table_fields, table_size
from core.text_effects import active_shadow
from core.text_layout import build_document, font_metrics, text_geometry, variables_in_html
from core.text_overflow import TOLERANCE
from core.text_units import FONT_SIZE_MIN, format_size, scale_html_points

from .job import model_print_size_mm
from .renderer import NativeRenderer, renderers_for_document, resolved_box_html, signature_is_visible

ERROR, WARNING, HINT = "erro", "aviso", "dica"
LEVELS = (ERROR, WARNING, HINT)

UNITS_PER_INCH = 300.0
POOR_DPI = 100  # abaixo disso, os quadradinhos aparecem a olho nu
EDGE_MM = 3.0  # as impressoras comuns não imprimem mais perto da borda que isso
STRETCH_LIMIT = 0.05
CROP_LIMIT = 0.40
FAINT_OPACITY = 0.35  # marcas-d'água podem ficar atrás de textos
MIN_CONTRAST = 1.6
LISTED_ROWS = 50
FIT_ROWS = 40  # linhas em que o tamanho de letra sugerido é conferido
_REGION_PIXELS = 120_000

# Erros que o Excel e o LibreOffice gravam no lugar do valor.
_SHEET_ERROR = re.compile(
    r"^(#(N/D|N/A|REF!|VALOR!|VALUE!|NOME\?|NAME\?|DIV/0!|N[UÚ]M!|NULO!|NULL!)|#{3,}|Err:\d+|nan|null|undefined)$",
    re.IGNORECASE)


@dataclass
class Problem:
    code: str
    level: str
    message: str
    layer: str | None = None
    layer_name: str | None = None
    page: str | None = None
    column: str | None = None
    rows: list[int] = field(default_factory=list)  # começam em 1, como na tabela
    details: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        result = {"codigo": self.code, "nivel": self.level, "mensagem": self.message}
        for key, value in (("camada", self.layer), ("nome_camada", self.layer_name),
                           ("pagina", self.page), ("campo", self.column)):
            if value:
                result[key] = value
        if self.rows:
            result["linhas"] = self.rows[:LISTED_ROWS]
            result["quantidade_de_linhas"] = len(self.rows)
        result.update(self.details)
        return result


@dataclass
class CheckReport:
    problems: list[Problem]
    row_count: int
    extra: dict = field(default_factory=dict)

    @property
    def approved(self) -> bool:
        """Sem erros nem avisos; dicas não reprovam."""
        return not any(problem.level in (ERROR, WARNING) for problem in self.problems)

    def count(self, level) -> int:
        return sum(problem.level == level for problem in self.problems)

    def as_dict(self) -> dict:
        return {
            "aprovado": self.approved,
            "resumo": {"erros": self.count(ERROR), "avisos": self.count(WARNING),
                       "dicas": self.count(HINT), "linhas_conferidas": self.row_count},
            "problemas": [problem.as_dict() for problem in self.problems],
            **self.extra,
        }


def rows_text(rows) -> str:
    """"3", "3 e 7" ou "3, 7, 9 e mais 12"."""
    shown = [str(row) for row in rows[:6]]
    if len(rows) > 6:
        return tr("{linhas} e mais {quantidade}").format(linhas=", ".join(shown), quantidade=len(rows) - 6)
    if len(shown) < 2:
        return "".join(shown)
    return tr("{linhas} e {ultima}").format(linhas=", ".join(shown[:-1]), ultima=shown[-1])


def _mm_text(value) -> str:
    return f"{value:.1f}".replace(".", ",")


# ---------------------------------------------------------------------------
# Medidas do texto
# ---------------------------------------------------------------------------

@dataclass
class _TextInk:
    """O texto de uma camada como sairia para uma linha da tabela."""

    height: float
    width: float
    length: float  # soma das linhas, para comparar registros
    polygons: list  # uma área por linha de texto, nas medidas da página
    bounds: QRectF
    line_height: float
    broken: bool = False  # uma palavra foi partida no meio por falta de largura


def _layer_transform(item, width, height) -> QTransform:
    transform = QTransform()
    transform.translate(float(item.get("x", 0) or 0) + width / 2, float(item.get("y", 0) or 0) + height / 2)
    transform.rotate(float(item.get("rotation", 0) or 0))
    transform.translate(-width / 2, -height / 2)
    return transform


def _line_cap_height(document, block, line, cache) -> float:
    """Altura das maiúsculas da maior letra da linha."""
    start = block.position() + line.textStart()
    end = start + line.textLength()
    best = 0.0
    iterator = block.begin()
    fonts = []
    while not iterator.atEnd():
        fragment = iterator.fragment()
        if fragment.isValid() and fragment.position() < end and fragment.position() + fragment.length() > start:
            fonts.append(fragment.charFormat().font().resolve(document.defaultFont()))
        iterator += 1
    if not fonts:
        cursor = QTextCursor(document)
        cursor.setPosition(start)
        fonts.append(cursor.charFormat().font().resolve(document.defaultFont()))
    for font in fonts:
        key = font.toString()
        if key not in cache:
            cache[key] = font_metrics(font).capHeight()
        best = max(best, cache[key])
    return best


def _polygons_bounds(polygons) -> QRectF:
    bounds = QRectF()
    for polygon in polygons:
        bounds = bounds.united(polygon.boundingRect())
    return bounds


def measure_box(box, html, cap_cache) -> _TextInk:
    document = build_document(box, html)
    width, height = float(box.get("w", 300)), float(box.get("h", 100))
    offset, _top, content = text_geometry(document, box)
    layout = document.documentLayout()
    transform = _layer_transform(box, width, height)
    margin = outline_margin(box)
    polygons, tallest, length, broken = [], 0.0, 0.0, False
    block = document.begin()
    while block.isValid():
        text = block.text()
        block_rect = layout.blockBoundingRect(block)
        for index in range(block.layout().lineCount()):
            line = block.layout().lineAt(index)
            end = line.textStart() + line.textLength()
            if not text[line.textStart():end].strip():
                continue
            if end < len(text) and text[end - 1].isalnum() and text[end].isalnum():
                broken = True
            cap = _line_cap_height(document, block, line, cap_cache)
            baseline = block_rect.y() + line.y() + line.ascent() + offset
            left = block_rect.x() + line.naturalTextRect().x()
            length += line.naturalTextWidth()
            # A geração corta o texto nos lados da caixa, nunca em cima ou embaixo.
            right = min(left + line.naturalTextWidth(), width + margin)
            left = max(left, -margin)
            tallest = max(tallest, cap)
            if right > left:
                polygons.append(transform.map(QPolygonF(QRectF(left, baseline - cap, right - left, cap))))
        block = block.next()
    return _TextInk(content, document.idealWidth(), length, polygons, _polygons_bounds(polygons), tallest,
                    broken)


def measure_table(table, layout) -> _TextInk:
    width, height = table_size(table)
    transform = _layer_transform(table, width, height)
    polygons, tallest = [], 0.0
    for cell in layout.cells:
        if not cell.document.toPlainText().strip():
            continue
        for _position, _length, x, y, line_width, line_height in cell.lines:
            if line_width <= 0:
                continue
            tallest = max(tallest, line_height * .6)
            polygons.append(transform.map(QPolygonF(QRectF(
                cell.inner.x() + x, cell.inner.y() + cell.offset_y + y + line_height * .2,
                line_width, line_height * .6))))
    return _TextInk(height, width, 0.0, polygons, _polygons_bounds(polygons), tallest)


def _touching(first: _TextInk, second: _TextInk, *, share=.25) -> bool:
    """Letras de verdade se encostam; caixas vazias que se cruzam não contam."""
    if not first.bounds.intersects(second.bounds):
        return False
    smallest = min(first.line_height, second.line_height) or 1.0
    for polygon in first.polygons:
        for other in second.polygons:
            if not polygon.boundingRect().intersects(other.boundingRect()):
                continue
            common = polygon.intersected(other).boundingRect()
            if min(common.width(), common.height()) >= share * smallest:
                return True
    return False


# ---------------------------------------------------------------------------
# Conferência
# ---------------------------------------------------------------------------

@dataclass(eq=False)
class _Text:
    """Uma caixa de texto a conferir; vale como chave pela identidade."""

    page: "_Page"
    box: dict
    name: str
    fields: tuple
    static: bool
    max_height: float
    max_width: float


class _Page:
    def __init__(self, page_id, label, template, renderer, scale=1.0):
        self.id, self.label = page_id, label
        self.template, self.renderer = template, renderer
        self.scale = scale  # quanto o cartão é ampliado no organograma
        canvas = template.get("canvas_size") or {}
        self.width, self.height = float(canvas.get("w") or 1), float(canvas.get("h") or 1)
        width_mm, height_mm = model_print_size_mm(template)
        self.units_mm = self.width / width_mm if width_mm else UNITS_PER_INCH / 25.4
        self.rect = QRectF(0, 0, self.width, self.height)
        self.bounded = True
        self.printed_edge = True  # a borda do cartão é a do papel
        self.texts: list[_Text] = []


class ModelCheck:
    """Confere um documento com as linhas da tabela (ou só o modelo, sem elas)."""

    def __init__(self, document, rows_plain=None, rows_rich=None, source_rows=None, *,
                 asset_provider=None, model_dir=None, image_dir="", export_mode=None,
                 missing_columns=(), ignored_columns=()):
        self.document = normalize_model_document(document)
        if document.get("__model_dir") or model_dir:
            self.document["__model_dir"] = str(model_dir or document["__model_dir"])
        self.asset_provider = asset_provider
        self.image_dir = str(image_dir or "")
        self.export_mode = export_mode
        self.missing_columns = tuple(missing_columns)
        self.ignored_columns = tuple(ignored_columns)
        self.rows = self._unique_rows(rows_plain, rows_rich, source_rows)
        self.blank_rows: set[int] = set()
        self.problems: list[Problem] = []
        self.extra: dict = {}
        self.usage: dict[int, float] = {}  # quanto cada linha aperta as caixas
        self.lengths: dict[int, float] = {}
        self._grouped: dict = {}
        self._cap_cache: dict = {}
        self._ink_cache: dict = {}
        self._table_cache: dict = {}
        self._photo_sizes: dict = {}
        self._signature_ink: dict = {}
        self._touch_cache: dict = {}
        self.pages = self._pages()

    # -- preparação -----------------------------------------------------------

    def _unique_rows(self, plain, rich, sources):
        """Uma vez por registro: as cópias saem iguais e não mudam o resultado."""
        from core.organogram import DISABLED_ROW_KEY
        rich = rich if rich is not None else plain
        seen, rows = set(), []
        for index, row in enumerate(plain or []):
            source = sources[index] if sources is not None else index
            if source in seen or row.get(DISABLED_ROW_KEY):
                continue
            seen.add(source)
            rows.append((source + 1, row, rich[index]))
        return rows

    def _pages(self):
        renderers = renderers_for_document(self.document, self.image_dir or None,
                                           asset_provider=self.asset_provider)
        board = self.document.get("organogram")
        scale = 1.0
        if board is not None and board.get("groups"):
            canvas = float(self.document["canvas_size"]["w"]) or 1.0
            scale = max(group["card_w"] for group in board["groups"]) / canvas
        labels = {"front": tr("frente"), "back": tr("verso")}
        pages = [_Page(renderer.page_id, labels.get(renderer.page_id, renderer.page_id),
                       renderer.tpl, renderer, scale) for renderer in renderers]
        for page in pages:
            page.printed_edge = board is None
        if board is not None:
            template = adapt_model_page(self.document)
            template["__page_id"] = "organogram"
            for key in ("boxes", "images", "shapes", "tables", "signatures", "layer_order"):
                template[key] = board.get(key, [])
            template["background_path"] = None
            page = _Page("organogram", tr("quadro"), template,
                         NativeRenderer(template, asset_provider=self.asset_provider))
            page.renderer.model_dir = renderers[0].model_dir if renderers else None
            page.bounded = False  # o quadro cresce com o que está nele
            pages.append(page)
        for page in pages:
            for box in page.template.get("boxes", []):
                if not box.get("visible", True) or float(box.get("opacity", 1)) <= 0 or box.get("flow"):
                    continue  # a caixa adaptativa continua em novas folhas
                fields = tuple(dict.fromkeys(variables_in_html(box.get("html", ""))))
                if page.id == "organogram":
                    fields = ()  # o quadro não recebe dados da tabela
                page.texts.append(self._text(page, box, fields))
        return pages

    def _text(self, page, box, fields) -> _Text:
        height, width = float(box.get("h", 100)), float(box.get("w", 300))
        if fields:
            # Um modelo cujo próprio marcador já passa da altura foi aceito por
            # quem o desenhou; só avisa quando os dados pioram a medida. Na
            # largura não há folga: o que passa da caixa é cortado.
            sample = self._measure(box, {name: "{" + name + "}" for name in fields})
            if sample is not None:
                height = max(height, sample.height)
        return _Text(page, box, self._layer_name(box, tr("texto")), fields, not fields,
                     height + TOLERANCE, width + TOLERANCE + outline_margin(box))

    @staticmethod
    def _layer_name(item, fallback) -> str:
        name = str(item.get("custom_name") or item.get("id") or "").strip() or fallback
        return name if len(name) <= 40 else name[:39].rstrip() + "…"

    # -- resultados -----------------------------------------------------------

    def _add(self, code, level, message, *, item=None, name=None, page=None, field=None, rows=(), **details):
        self.problems.append(Problem(
            code, level, message,
            layer=(item or {}).get("object_id") or (item or {}).get("signature_id"),
            layer_name=name, page=page.id if page is not None else None, column=field,
            rows=sorted(set(rows)), details=details))

    def _collect(self, key, row, value=None, **data):
        """Junta as linhas com o mesmo problema; guarda os dados da pior delas."""
        entry = self._grouped.setdefault(key, {"rows": [], "worst": None, "data": data})
        entry["rows"].append(row)
        if value is not None and (entry["worst"] is None or value > entry["worst"]):
            entry["worst"], entry["data"] = value, {**data, "row": row}
        return entry

    def _measure(self, box, values):
        """Texto da caixa com estes valores; None quando a caixa some."""
        key = (id(box), tuple(sorted(values.items())))
        if key in self._ink_cache:
            return self._ink_cache[key]
        html = resolved_box_html(box, values)
        ink = None if html is None else measure_box(box, html, self._cap_cache)
        if len(self._ink_cache) > 20_000:
            self._ink_cache.clear()
        self._ink_cache[key] = ink
        return ink

    def _values(self, text, row):
        return {name: str((row or {}).get(name, "") or "") for name in text.fields}

    def ink(self, text, row):
        if row is None:
            return self._measure(text.box, {name: "{" + name + "}" for name in text.fields})
        return self._measure(text.box, self._values(text, row))

    def run(self) -> CheckReport:
        for _progress in self.steps():
            pass
        return self.report()

    def report(self) -> CheckReport:
        order = {level: index for index, level in enumerate(LEVELS)}
        problems = sorted(self.problems, key=lambda problem: order[problem.level])
        return CheckReport(problems, len(self.rows), dict(self.extra))

    def steps(self):
        """Executa a conferência aos poucos; devolve (feito, total) a cada passo."""
        dynamic = [text for page in self.pages for text in page.texts if text.fields]
        total = len(self.rows) + sum(len(page.texts) for page in self.pages) + 3
        done = 0
        self._check_data()
        self._check_fonts()
        done += 1
        yield done, total
        for page in self.pages:
            self._check_images(page)
            self._check_static(page)
            yield done, total
        self._check_organogram()
        self._check_links()
        done += 1
        yield done, total
        for number, plain, rich in self.rows:
            self._check_row(number, plain, rich, dynamic)
            done += 1
            yield done, total
        self._flush_rows()
        for page in self.pages:
            if page.id == "organogram":
                continue
            for text in page.texts:
                self._check_visibility(page, text)
                done += 1
                yield done, total
        yield total, total

    # -- dados ----------------------------------------------------------------

    def _check_data(self):
        for name in self.missing_columns:
            self._add("coluna_ausente", WARNING,
                      tr("O campo {{{campo}}} não tem coluna nos dados: sai vazio em todas as linhas.")
                      .format(campo=name), field=name)
        for name in self.ignored_columns:
            self._add("coluna_ignorada", WARNING,
                      tr("A coluna “{coluna}” não existe no modelo e é ignorada.").format(coluna=name),
                      field=name)
        organogram = self.document.get("organogram") is not None
        fields = [name for name in self.document.get("placeholders", [])
                  if name not in self.missing_columns]
        blank, repeated, broken = [], {}, {}
        for number, plain, _rich in self.rows:
            values = tuple(str(plain.get(name, "") or "").strip() for name in fields)
            if not any(values):
                blank.append(number)
                continue
            repeated.setdefault(values, []).append(number)
            for name, value in zip(fields, values):
                if _SHEET_ERROR.match(value):
                    broken.setdefault(name, []).append(number)
        for name, rows in broken.items():
            self._add("valor_suspeito", WARNING,
                      tr("O campo {{{campo}}} tem um erro de planilha no lugar do valor{onde}.")
                      .format(campo=name, onde=self._where(rows)), field=name, rows=rows,
                      valores=self._written(rows, name))
        self.blank_rows = set(blank)
        if blank and fields and not organogram:
            # No organograma, uma linha vazia reserva a posição de propósito.
            self._add("linha_vazia", WARNING,
                      tr("Linhas sem nenhum dado também geram material: {linhas}.")
                      .format(linhas=rows_text(blank)), rows=blank)
        duplicates = [rows for rows in repeated.values() if len(rows) > 1]
        if duplicates and fields:
            rows = [row for group in duplicates for row in group]
            self._add("linhas_repetidas", HINT,
                      tr("Há linhas com os mesmos dados: {linhas}.").format(
                          linhas="; ".join(rows_text(group) for group in duplicates[:5])),
                      rows=rows, grupos=[group[:LISTED_ROWS] for group in duplicates[:20]])

    def _check_fonts(self):
        from core.ui_font import resolve_font_family
        installed = {name.casefold() for name in QFontDatabase.families()}
        missing = {}
        for page in self.pages:
            for box in page.template.get("boxes", []):
                families = {str(box.get("font_family") or "")}
                families.update(match.strip(" '\"") for match in
                                re.findall(r"font-family:\s*([^;\"]+)", box.get("html", "") or ""))
                for family in families:
                    first = family.split(",")[0].strip(" '\"&;")
                    if not first or first.casefold() in installed:
                        continue
                    if resolve_font_family(first).casefold() in installed:
                        continue
                    missing.setdefault(first, (page, box))
        for family, (page, box) in missing.items():
            self._add("fonte_ausente", WARNING,
                      tr("A fonte “{fonte}” não está instalada neste computador; o texto sai com outra.")
                      .format(fonte=family), item=box, name=self._layer_name(box, tr("texto")), page=page,
                      fonte=family)

    def _check_links(self):
        if self.export_mode not in ("png", "jpeg"):
            return
        from core.model_document import iter_page_link_items
        if any(True for _item in iter_page_link_items(self.document)):
            self._add("links_so_em_pdf", WARNING,
                      tr("O modelo tem links, que só funcionam em PDF; a saída escolhida é imagem."))

    # -- imagens ----------------------------------------------------------------

    def _dpi(self, page, natural, size) -> float:
        """Pontos por polegada da imagem no tamanho em que é impressa."""
        printed = (size[0] / page.units_mm / 25.4 * page.scale, size[1] / page.units_mm / 25.4 * page.scale)
        return min(natural[0] / max(printed[0], 1e-6), natural[1] / max(printed[1], 1e-6))

    def _check_images(self, page):
        for item in page.template.get("images", []):
            if not item.get("visible", True) or float(item.get("opacity", 1)) <= 0:
                continue
            width, height = float(item.get("width", 0) or 0), float(item.get("height", 0) or 0)
            if width <= 0 or height <= 0:
                continue
            name = self._layer_name(item, tr("imagem"))
            raw = item.get("path", "")
            source = page.renderer._get_image(
                raw if self.asset_provider is not None else page.renderer._resolve_asset_path(raw))
            if source.isNull():
                self._add("imagem_ilegivel", ERROR,
                          tr("A imagem “{nome}” não foi encontrada ou não pôde ser lida: sai em branco.")
                          .format(nome=name), item=item, name=name, page=page)
                continue
            natural = (source.width(), source.height())
            dpi = self._dpi(page, natural, (width, height))
            if dpi < LOW_DPI:
                self._add("imagem_baixa_resolucao", WARNING if dpi < POOR_DPI else HINT,
                          tr("A imagem “{nome}” tem {dpi} pontos por polegada neste tamanho; "
                             "para impressão, use pelo menos {minimo}.")
                          .format(nome=name, dpi=round(dpi), minimo=LOW_DPI),
                          item=item, name=name, page=page, dpi=round(dpi))
            stretch = (width / height) / (natural[0] / natural[1])
            if abs(math.log(stretch)) > math.log(1 + STRETCH_LIMIT):
                self._add("imagem_esticada", WARNING,
                          tr("A imagem “{nome}” está esticada: a proporção não é a do arquivo.")
                          .format(nome=name), item=item, name=name, page=page,
                          altura_proporcional_mm=round(
                              width * natural[1] / natural[0] / page.units_mm, 2))

    def _photo_size(self, path):
        key = str(path)
        if key not in self._photo_sizes:
            reader = QImageReader(key)
            size = reader.size()
            valid = size.isValid() and reader.canRead()
            value = (size.width(), size.height()) if valid else None
            if value and reader.transformation() & QImageIOHandler.Transformation.TransformationRotate90:
                value = (value[1], value[0])
            self._photo_sizes[key] = value
        return self._photo_sizes[key]

    def _check_photos(self, page, number, plain):
        for shape in page.template.get("shapes", []):
            name = str(shape.get("dynamic_image_field") or "").strip()
            if not name or not shape.get("visible", True) or name in self.missing_columns:
                continue
            result = resolve_dynamic_image(self.image_dir, plain.get(name, ""))
            key = (id(shape), page, name)
            if result.status == "empty":
                if number not in self.blank_rows:
                    self._collect(("foto_vazia", *key), number)
                continue
            size = self._photo_size(result.path) if result.path is not None else None
            if size is None:
                status = result.status if result.path is None else "invalid"
                self._collect((f"foto_{status}", *key), number)
                continue
            width, height = float(shape.get("width", 0) or 0), float(shape.get("height", 0) or 0)
            if width <= 0 or height <= 0:
                continue
            ratios = (width / size[0], height / size[1])
            contain = shape.get("dynamic_image_fit", "cover") == "contain"
            factor = min(ratios) if contain else max(ratios)
            dpi = page.units_mm * 25.4 / factor / page.scale
            if dpi < LOW_DPI:
                self._collect(("foto_baixa_resolucao", *key), number, -dpi)
            if not contain:
                cut = 1 - min(ratios) / max(ratios)
                if cut > CROP_LIMIT:
                    self._collect(("foto_cortada", *key), number, cut)

    # -- geometria ----------------------------------------------------------------

    def _rect_of(self, item, width, height) -> QRectF:
        return _layer_transform(item, width, height).mapRect(QRectF(0, 0, width, height))

    def _outside_mm(self, page, rect) -> float:
        """Quanto passa da folha, em mm (0 quando está dentro)."""
        over = max(page.rect.left() - rect.left(), rect.right() - page.rect.right(),
                   page.rect.top() - rect.top(), rect.bottom() - page.rect.bottom(), 0.0)
        return over / page.units_mm

    def _edge_mm(self, page, rect) -> float:
        near = min(rect.left() - page.rect.left(), page.rect.right() - rect.right(),
                   rect.top() - page.rect.top(), page.rect.bottom() - rect.bottom())
        return near / page.units_mm

    def _check_static(self, page):
        """O que não depende da tabela: posições, tabelas fixas e textos fixos."""
        if page.bounded:
            for kind, collection in ((tr("imagem"), "images"), (tr("forma"), "shapes"),
                                     (tr("tabela"), "tables"), (tr("assinatura"), "signatures")):
                for item in page.template.get(collection, []):
                    if (not item.get("visible", True) or item.get("is_document_background")
                            or item.get("mask_shape_id")):
                        continue
                    width, height = (table_size(item) if collection == "tables" else
                                     (float(item.get("width", 0) or 0), float(item.get("height", 0) or 0)))
                    rect = self._rect_of(item, width, height)
                    name = self._layer_name(item, kind)
                    if not rect.intersects(page.rect):
                        self._add("fora_da_folha", WARNING,
                                  tr("“{nome}” está inteiramente fora da folha e não aparece.").format(nome=name),
                                  item=item, name=name, page=page)
                    elif collection in ("tables", "signatures") and self._outside_mm(page, rect) > .1:
                        self._add("fora_da_folha", WARNING,
                                  tr("“{nome}” passa {mm} mm da borda da folha e sai cortado.").format(
                                      nome=name, mm=_mm_text(self._outside_mm(page, rect))),
                                  item=item, name=name, page=page,
                                  passa_mm=round(self._outside_mm(page, rect), 2))
        # Textos sem campos (ou todos, quando não há tabela) são conferidos uma vez.
        texts = [text for text in page.texts if text.static or not self.rows]
        for text in texts:
            ink = self.ink(text, None)
            if ink is None:
                continue
            if text.static:
                self._check_fit(text, ink, None)
            self._check_place(text, ink, None)
        for table in page.template.get("tables", []):
            if table.get("visible", True) and (not table_fields(table) or not self.rows):
                self._check_table(page, table, None, None)
        self._check_overlaps(page, None, None)
        self._check_strikes(page, None, None)

    def _check_fit(self, text, ink, number):
        """Texto que passa da caixa, na altura ou na largura."""
        # Com a mesma medida, a pior linha é a de texto mais longo.
        if ink.width > text.max_width:
            self._collect(("texto_cortado", text), number, (ink.width, ink.length), text=text, ink=ink)
        elif ink.height > text.max_height:
            self._collect(("texto_nao_cabe", text), number, (ink.height, ink.length), text=text, ink=ink)
        elif ink.broken:
            self._collect(("palavra_partida", text), number, ink.length, text=text, ink=ink)

    def _check_place(self, text, ink, number):
        page = text.page
        if not page.bounded or ink.bounds.isEmpty():
            return
        outside = self._outside_mm(page, ink.bounds)
        if outside > .1:
            self._collect(("texto_fora", text), number, outside, text=text, ink=ink)
        elif page.printed_edge and self._edge_mm(page, ink.bounds) < EDGE_MM:
            self._collect(("perto_da_borda", text), number, -self._edge_mm(page, ink.bounds), text=text, ink=ink)

    def _check_table(self, page, table, number, row):
        fields = table_fields(table)
        values = None if row is None else {name: row.get(name, "") for name in fields}
        key = (id(table), None if values is None else tuple(str(value) for value in values.values()))
        if key not in self._table_cache:
            layout = TableLayout(table, values if fields else {})
            self._table_cache[key] = (layout.warnings, measure_table(table, layout))
        warnings, ink = self._table_cache[key]
        for warning in warnings:
            cell = (warning["row"], warning["column"])
            self._collect(("tabela_nao_cabe", id(table), page, self._layer_name(table, tr("tabela")),
                           table["object_id"]), number, cell=cell)["data"].setdefault("cells", set()).add(cell)
        return ink

    def _obstacles(self, page, number, row):
        """Textos, tabelas e assinaturas que aparecem nesta linha."""
        found = []
        for text in page.texts:
            if float(text.box.get("opacity", 1)) < FAINT_OPACITY:
                continue
            ink = self.ink(text, row)
            if ink is not None and ink.polygons:
                values = tuple(self._values(text, row).values()) if row is not None else None
                found.append(("texto", text.box, text.name, ink, bool(text.fields), values))
        for table in page.template.get("tables", []):
            if not table.get("visible", True) or float(table.get("opacity", 1)) < FAINT_OPACITY:
                continue
            fields = table_fields(table)
            ink = self._check_table(page, table, number, row) if fields and row is not None else \
                self._table_ink(table)
            if ink.polygons:
                values = tuple(str(row.get(name, "")) for name in fields) if row is not None else None
                found.append(("tabela", table, self._layer_name(table, tr("tabela")), ink, bool(fields), values))
        for signature in page.template.get("signatures", []):
            if row is None and not signature.get("visible", True):
                continue
            if row is not None and not signature_is_visible(signature, row):
                continue
            ink = self._signature(page, signature)
            if ink is not None:
                found.append(("assinatura", signature, self._layer_name(signature, tr("assinatura")), ink,
                              False, None))
        return found

    def _table_ink(self, table):
        key = (id(table), None)
        if key not in self._table_cache:
            layout = TableLayout(table, None)
            self._table_cache[key] = (layout.warnings, measure_table(table, layout))
        return self._table_cache[key][1]

    def _signature(self, page, signature):
        """Área com traço da assinatura, sem a margem transparente ou branca."""
        key = id(signature)
        if key in self._signature_ink:
            return self._signature_ink[key]
        raw = signature.get("path", "")
        image = page.renderer._get_image(
            raw if self.asset_provider is not None else page.renderer._resolve_asset_path(raw))
        ink = None
        if not image.isNull():
            small = image.scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
            small = small.convertToFormat(QImage.Format.Format_ARGB32)
            data, stride = bytes(small.constBits()), small.bytesPerLine()
            columns, lines = [], []
            for y in range(small.height()):
                for x in range(small.width()):
                    offset = y * stride + x * 4
                    if data[offset + 3] > 40 and min(data[offset:offset + 3]) < 215:
                        columns.append(x)
                        lines.append(y)
            if columns:
                width, height = float(signature.get("width", 0)), float(signature.get("height", 0))
                fx, fy = width / small.width(), height / small.height()
                rect = QRectF(min(columns) * fx, min(lines) * fy,
                              (max(columns) - min(columns) + 1) * fx, (max(lines) - min(lines) + 1) * fy)
                polygon = _layer_transform(signature, width, height).map(QPolygonF(rect))
                ink = _TextInk(height, width, 0.0, [polygon], polygon.boundingRect(), rect.height())
        self._signature_ink[key] = ink
        return ink

    def _check_overlaps(self, page, number, row):
        entries = self._obstacles(page, number, row)
        for index, first in enumerate(entries):
            for second in entries[index + 1:]:
                if first[0] == second[0] != "texto":
                    continue
                varies = first[4] or second[4]
                if row is not None and not varies:
                    continue  # já conferido uma vez, sem depender da linha
                if row is None and varies and self.rows:
                    continue
                key = (id(first[1]), first[5], id(second[1]), second[5])
                touching = self._touch_cache.get(key)
                if touching is None:
                    touching = _touching(first[3], second[3])
                    self._touch_cache[key] = touching
                if touching:
                    self._collect(("sobreposicao", id(first[1]), id(second[1]), page, first[0], second[0],
                                   first[2], second[2], _identity(first[1]), _identity(second[1]),
                                   varies and row is None), number)

    def _check_strikes(self, page, number, row):
        """Linhas e barras finas que passam por cima das letras."""
        bars = []
        for shape in page.template.get("shapes", []):
            if (not shape.get("visible", True) or float(shape.get("opacity", 1)) < FAINT_OPACITY
                    or shape.get("is_document_background")):
                continue
            width, height = float(shape.get("width", 0) or 0), float(shape.get("height", 0) or 0)
            if min(width, height) <= 1.5 * page.units_mm and max(width, height) > 3 * page.units_mm:
                bars.append((shape, _layer_transform(shape, width, height).map(
                    QPolygonF(QRectF(0, 0, width, height)))))
        if not bars:
            return
        for text in page.texts:
            if row is None and text.fields and self.rows or row is not None and not text.fields:
                continue
            if float(text.box.get("opacity", 1)) < FAINT_OPACITY:
                continue
            ink = self.ink(text, row)
            if ink is None:
                continue
            for shape, polygon in bars:
                if not polygon.boundingRect().intersects(ink.bounds):
                    continue
                for line in ink.polygons:
                    core = _inner(line, .2)
                    common = polygon.intersected(core).boundingRect()
                    if max(common.width(), common.height()) > ink.line_height * .5:
                        self._collect(("texto_riscado", id(text.box), id(shape), page, text.name,
                                       self._layer_name(shape, tr("linha")), _identity(text.box),
                                       _identity(shape)), number)
                        break

    # -- linhas da tabela ----------------------------------------------------------

    def _check_row(self, number, plain, rich, dynamic):
        usage, length = 0.0, 0.0
        for text in dynamic:
            values = self._values(text, rich)
            ink = self._measure(text.box, values)
            if ink is None:
                empty = [name for name in text.fields if not _plain(values[name])]
                if number not in self.blank_rows and any(name not in self.missing_columns for name in empty):
                    self._collect(("campo_vazio", id(text.box), text.page, text.name, _identity(text.box),
                                   tuple(name for name in empty if name not in self.missing_columns)), number)
                continue
            usage = max(usage, ink.height / text.max_height, ink.width / text.max_width)
            length += ink.length
            self._check_fit(text, ink, number)
            self._check_place(text, ink, number)
        self.usage[number], self.lengths[number] = usage, length
        for page in self.pages:
            if page.id == "organogram":
                continue
            self._check_photos(page, number, plain)
            self._check_overlaps(page, number, rich)
            self._check_strikes(page, number, rich)
        renderer = self.pages[0].renderer
        if renderer.flow_box is not None:
            sheets = renderer.flow_page_count(plain, rich)
            self.extra.setdefault("folhas", []).append({"linha": number, "folhas": sheets})

    def _flush_rows(self):
        """Transforma os achados por linha em um problema por camada."""
        for key, entry in self._grouped.items():
            rows = [row for row in entry["rows"] if row is not None]
            handler = getattr(self, "_report_" + key[0], None)
            if handler is not None:
                handler(key, rows, entry)
        self._grouped.clear()

    @staticmethod
    def _where(rows) -> str:
        """Complemento " (linhas 3 e 7)" das mensagens que dependem da tabela."""
        if not rows:
            return ""
        unique = sorted(set(rows))
        if len(unique) == 1:
            return tr(" (linha {linha})").format(linha=unique[0])
        return tr(" (linhas {linhas})").format(linhas=rows_text(unique))

    def _fitting_size(self, text, worst, others) -> float | None:
        """Maior tamanho de fonte com que o texto cabe, em meio ponto.

        Sai da pior linha e é conferido nas outras mais longas: um texto menor
        pode quebrar em lugares piores e pedir uma letra ainda menor.
        """
        if not text.fields:
            return self._row_size(text, {}, 1.0)
        size = float(text.box.get("font_size", 12) or 12)
        values = {number: self._values(text, rich) for number, _plain_row, rich in self.rows if number in others}
        order = sorted(values, key=lambda number: sum(map(len, values[number].values())), reverse=True)
        fitting = self._row_size(text, values[worst], 1.0)
        for number in order[:FIT_ROWS]:
            if fitting is None:
                break
            fitting = self._row_size(text, values[number], fitting / size)
        return fitting

    def _row_size(self, text, values, limit) -> float | None:
        """O mesmo para um texto só; ``limit`` é a maior fração do tamanho atual."""
        size = float(text.box.get("font_size", 12) or 12)

        def fits(factor):
            box = {**text.box, "font_size": max(FONT_SIZE_MIN, size * factor),
                   "html": scale_html_points(text.box.get("html", ""), factor)}
            html = resolved_box_html(box, values)
            if html is None:
                return True
            ink = measure_box(box, html, self._cap_cache)
            return ink.height <= text.max_height and ink.width <= text.max_width and not ink.broken

        if limit < 1 and fits(limit):
            return round(size * limit, 2)
        low, high = min(.2, limit), limit
        if not fits(low):
            return None
        for _step in range(8):
            middle = (low + high) / 2
            low, high = (middle, high) if fits(middle) else (low, middle)
        fitting = math.floor(size * low * 2) / 2
        return fitting if fitting >= 1 else None

    def _report_fit(self, rows, entry, code, level, message):
        data = entry["data"]
        text, ink, worst = data["text"], data["ink"], data.get("row")
        units = text.page.units_mm
        size = self._fitting_size(text, worst, set(rows))
        details = {"largura_necessaria_mm": round(ink.width / units, 2),
                   "altura_necessaria_mm": round(ink.height / units, 2),
                   "largura_mm": round(float(text.box.get("w", 0)) / units, 2),
                   "altura_mm": round(float(text.box.get("h", 0)) / units, 2),
                   "tamanho_atual_pt": text.box.get("font_size")}
        if worst is not None:
            details["pior_linha"] = worst
        if size:
            details["tamanho_que_cabe_pt"] = size
            message += " " + tr("Com {tamanho} pt, cabe.").format(tamanho=format_size(size))
        self._add(code, level, message, item=text.box, name=text.name, page=text.page,
                  field=text.fields[0] if len(text.fields) == 1 else None, rows=rows, **details)

    def _report_texto_nao_cabe(self, key, rows, entry):
        text, ink = entry["data"]["text"], entry["data"]["ink"]
        missing = (ink.height - float(text.box.get("h", 0))) / text.page.units_mm
        # Na altura nada é cortado: o que sobra desce (ou sobe) além da caixa. Se
        # encostar em algo ou sair da folha, isso é apontado à parte, como erro.
        self._report_fit(rows, entry, "texto_nao_cabe", HINT if text.static else WARNING,
                         tr("O texto “{nome}” não cabe na caixa: passa {mm} mm da altura{onde}.").format(
                             nome=text.name, mm=_mm_text(missing), onde=self._where(rows)))

    def _report_texto_cortado(self, key, rows, entry):
        text, ink = entry["data"]["text"], entry["data"]["ink"]
        missing = (ink.width - float(text.box.get("w", 0))) / text.page.units_mm
        self._report_fit(rows, entry, "texto_cortado", ERROR,
                         tr("O texto “{nome}” sai cortado: uma palavra passa {mm} mm da largura da caixa{onde}.")
                         .format(nome=text.name, mm=_mm_text(missing), onde=self._where(rows)))

    def _report_palavra_partida(self, key, rows, entry):
        self._report_fit(rows, entry, "palavra_partida", WARNING,
                         tr("No texto “{nome}”, uma palavra é partida no meio por falta de largura{onde}.")
                         .format(nome=entry["data"]["text"].name, onde=self._where(rows)))

    def _report_texto_fora(self, key, rows, entry):
        text, outside = entry["data"]["text"], entry["worst"]
        self._add("fora_da_folha", ERROR,
                  tr("O texto “{nome}” passa {mm} mm da borda da folha{onde}.").format(
                      nome=text.name, mm=_mm_text(outside), onde=self._where(rows)),
                  item=text.box, name=text.name, page=text.page, rows=rows, passa_mm=round(outside, 2))

    def _report_perto_da_borda(self, key, rows, entry):
        text = entry["data"]["text"]
        self._add("perto_da_borda", HINT,
                  tr("O texto “{nome}” fica a {mm} mm da borda{onde}: algumas impressoras não chegam lá, "
                     "e o corte pode pegar as letras.").format(
                      nome=text.name, mm=_mm_text(-entry["worst"]), onde=self._where(rows)),
                  item=text.box, name=text.name, page=text.page, rows=rows,
                  distancia_mm=round(-entry["worst"], 2))

    def _report_tabela_nao_cabe(self, key, rows, entry):
        _code, _id, page, name, object_id = key
        cells = sorted(entry["data"].get("cells", ()))
        listed = ", ".join(tr("linha {linha}, coluna {coluna}").format(linha=row, coluna=column)
                           for row, column in cells[:4])
        if len(cells) > 4:
            listed += "…"
        self._add("tabela_nao_cabe", ERROR,
                  tr("Na tabela “{nome}”, o texto não cabe na célula ({celulas}){onde}.").format(
                      nome=name, celulas=listed, onde=self._where(rows)),
                  item={"object_id": object_id}, name=name, page=page, rows=rows,
                  celulas=[[row, column] for row, column in cells])

    def _report_sobreposicao(self, key, rows, entry):
        (_code, _a, _b, page, kind, other_kind, name, other, identity, other_identity, only_sample) = key
        signature = "assinatura" in (kind, other_kind)
        # Sem dados, os marcadores {campo} podem ser maiores que os valores.
        level = WARNING if signature or only_sample else ERROR
        message = (tr("O texto “{nome}” está em cima da assinatura “{outro}”{onde}.") if signature else
                   tr("Os textos “{nome}” e “{outro}” ficam um em cima do outro{onde}."))
        if kind == "assinatura":
            name, other, identity, other_identity = other, name, other_identity, identity
        self._add("sobreposicao", level, message.format(nome=name, outro=other, onde=self._where(rows)),
                  item={"object_id": identity}, name=name, page=page, rows=rows,
                  outra_camada=other_identity, nome_outra_camada=other)

    def _report_texto_riscado(self, key, rows, entry):
        _code, _text, _shape, page, name, other, identity, other_identity = key
        self._add("texto_riscado", WARNING,
                  tr("A linha “{outro}” passa por cima do texto “{nome}”{onde}.").format(
                      nome=name, outro=other, onde=self._where(rows)),
                  item={"object_id": identity}, name=name, page=page, rows=rows,
                  outra_camada=other_identity, nome_outra_camada=other)

    def _report_campo_vazio(self, key, rows, entry):
        _code, _id, page, name, identity, fields = key
        self._add("campo_vazio", WARNING,
                  (tr("O texto “{nome}” não aparece porque o campo {campos} está vazio{onde}.")
                   if len(fields) == 1 else
                   tr("O texto “{nome}” não aparece porque os campos {campos} estão vazios{onde}.")).format(
                      nome=name, campos=", ".join("{" + value + "}" for value in fields), onde=self._where(rows)),
                  item={"object_id": identity}, name=name, page=page, field=fields[0], rows=rows)

    def _written(self, rows, name) -> list[str]:
        """O que está escrito na tabela nestas linhas, sem repetir."""
        wanted = set(rows[:LISTED_ROWS])
        return list(dict.fromkeys(str(plain.get(name, "") or "").strip()
                                  for number, plain, _rich in self.rows if number in wanted))

    def _report_photo(self, key, rows, code, level, message, **details):
        _code, _id, page, name = key
        shape = next((item for item in page.template.get("shapes", []) if id(item) == key[1]), {})
        self._add(code, level, message.format(campo=name, onde=self._where(rows), **details), item=shape,
                  name=self._layer_name(shape, tr("forma")), page=page, field=name, rows=rows, **details)

    def _report_foto_vazia(self, key, rows, entry):
        self._report_photo(key, rows, "foto_vazia", WARNING,
                           tr("Sem foto no campo {{{campo}}}{onde}: a forma sai sem imagem."))

    def _report_foto_directory_missing(self, key, rows, entry):
        self._report_photo(key, rows, "pasta_de_fotos_ausente", ERROR,
                           tr("Escolha a pasta de imagens: as fotos do campo {{{campo}}} não podem ser "
                              "encontradas sem ela{onde}."))

    def _report_foto_not_found(self, key, rows, entry):
        self._report_photo(key, rows, "foto_nao_encontrada", ERROR,
                           tr("A foto do campo {{{campo}}} não foi encontrada na pasta de imagens{onde}."),
                           valores=self._written(rows, key[3]))

    def _report_foto_ambiguous(self, key, rows, entry):
        self._report_photo(key, rows, "foto_ambigua", ERROR,
                           tr("Há mais de um arquivo com o nome da foto do campo {{{campo}}}{onde}: "
                              "escreva também a extensão."), valores=self._written(rows, key[3]))

    def _report_foto_invalid(self, key, rows, entry):
        self._report_photo(key, rows, "foto_ilegivel", ERROR,
                           tr("A foto do campo {{{campo}}} não pôde ser lida{onde}."), valores=self._written(rows, key[3]))

    def _report_foto_baixa_resolucao(self, key, rows, entry):
        self._report_photo(key, rows, "foto_baixa_resolucao", WARNING if -entry["worst"] < POOR_DPI else HINT,
                           tr("A foto do campo {{{campo}}} chega a só {dpi} pontos por polegada neste "
                              "tamanho{onde}; para impressão, use pelo menos {minimo}."),
                           dpi=round(-entry["worst"]), minimo=LOW_DPI)

    def _report_foto_cortada(self, key, rows, entry):
        self._report_photo(key, rows, "foto_cortada", HINT,
                           tr("A foto do campo {{{campo}}} perde até {corte}% para caber na forma{onde}."),
                           corte=round(entry["worst"] * 100))

    # -- organograma ----------------------------------------------------------------

    def _check_organogram(self):
        board = self.document.get("organogram")
        if board is None:
            return
        from core.board_borders import bordered_group_bounds
        from core.organogram import assignment_plan, group_rect
        groups = board.get("groups", [])
        if not groups:
            self._add("sem_blocos", WARNING, tr("O organograma ainda não tem blocos: nada será gerado."))
        bounds = [(group, bordered_group_bounds(group)) for group in groups]
        for index, (group, rect) in enumerate(bounds):
            for other, other_rect in bounds[index + 1:]:
                common = rect.intersected(other_rect)
                if min(common.width(), common.height()) > 1:
                    self._add("blocos_sobrepostos", WARNING,
                              tr("Os blocos “{nome}” e “{outro}” ficam um em cima do outro.").format(
                                  nome=group["name"], outro=other["name"]),
                              name=group["name"], outro_bloco=other["name"])
        page = self.pages[-1]
        for text in page.texts:
            ink = self.ink(text, None)
            for group in groups:
                if ink is not None and any(polygon.boundingRect().intersects(group_rect(group))
                                           for polygon in ink.polygons):
                    self._add("sobreposicao", WARNING,
                              tr("O texto “{nome}” do quadro está em cima do bloco “{outro}”.").format(
                                  nome=text.name, outro=group["name"]),
                              item=text.box, name=text.name, page=page, outro_bloco=group["name"])
        occupied = {}
        if self.rows:
            slots, issues = assignment_plan(self.document, [plain for _n, plain, _r in self.rows],
                                            [rich for _n, _p, rich in self.rows], self.image_dir)
            for slot in slots:
                occupied[slot[0]] = occupied.get(slot[0], 0) + 1
            numbers = [number for number, _plain_row, _rich in self.rows]
            messages = {
                "missing": ("pessoa_sem_bloco", tr("Preencha a coluna Bloco{onde}: sem ela, a pessoa não aparece.")),
                "unknown": ("bloco_desconhecido", tr("O bloco escrito na tabela não existe no modelo{onde}.")),
                "overflow": ("bloco_cheio", tr("O bloco não tem posições para todas as pessoas{onde}.")),
                "unassigned": ("pessoa_sem_bloco", tr("Há pessoas fora dos intervalos e filtros dos blocos{onde}.")),
            }
            for reason, (code, message) in messages.items():
                rows = [numbers[issue["row"]] for issue in issues if issue["reason"] == reason]
                if rows:
                    self._add(code, ERROR, message.format(onde=self._where(rows)), field="Bloco", rows=rows)
        self.extra["blocos"] = [
            {"nome": group["name"], "posicoes": group["columns"] * group["rows"],
             **({"ocupadas": occupied.get(group["id"], 0)} if self.rows else {})} for group in groups]

    # -- o texto aparece? -------------------------------------------------------------

    def _check_visibility(self, page, text):
        """Compara a folha com e sem o texto: escondido ou sem contraste."""
        flow = page.renderer.flow_box is not None
        plain = rich = None
        ink = None
        if self.rows and not flow:
            for _number, plain, rich in self.rows[:20]:
                ink = self.ink(text, rich)
                if ink is not None:
                    break
        if ink is None:
            if self.rows and not flow and text.fields:
                return  # sempre vazio: já apontado como campo vazio
            plain = rich = page.renderer._placeholder_row()
            ink = self.ink(text, None)
        if ink is None:
            return
        region = ink.bounds.intersected(page.rect) if page.bounded else ink.bounds
        if region.width() < 2 or region.height() < 2:
            return
        scale = min(1.0, 24 / max(ink.line_height, 1), math.sqrt(_REGION_PIXELS / (region.width() * region.height())))
        # Os outros textos ficam de fora: letras sobre letras são outra conferência.
        with_text = self._region(page, [text.box], region, scale, plain, rich, everything=True)
        without = self._region(page, [], region, scale, plain, rich, everything=True)
        alone = self._region(page, [{**text.box, "shadow": {}}], region, scale, plain, rich, everything=False)
        hidden, low, median = _compare_text(with_text, without, alone, float(text.box.get("opacity", 1)))
        if hidden is None:
            return
        struck = any(problem.code == "texto_riscado" and problem.layer == _identity(text.box)
                     for problem in self.problems)
        if hidden > (.5 if struck else .08):
            self._add("texto_escondido", ERROR,
                      (tr("O texto “{nome}” fica escondido atrás de outro objeto.") if hidden > .6 else
                       tr("Parte do texto “{nome}” fica escondida atrás de outro objeto.")).format(nome=text.name),
                      item=text.box, name=text.name, page=page, parte_escondida=round(hidden * 100))
        elif outline_margin(text.box) <= 0 and not active_shadow(text.box) and (
                median < MIN_CONTRAST or low > .15):
            self._add("contraste_baixo", WARNING,
                      (tr("O texto “{nome}” quase não aparece: a cor é parecida com a do fundo.")
                       if median < MIN_CONTRAST else
                       tr("Parte do texto “{nome}” some no fundo: a cor é parecida.")).format(nome=text.name),
                      item=text.box, name=text.name, page=page, contraste=round(median, 2))

    def _region(self, page, boxes, region, scale, plain, rich, *, everything):
        """Desenha só um pedaço da folha, com as camadas pedidas."""
        template = {**page.template, "boxes": boxes}
        if not everything:
            for collection in ("images", "shapes", "tables", "signatures"):
                template[collection] = []
            template["background_path"] = None
        renderer = NativeRenderer(template, asset_provider=self.asset_provider)
        renderer.model_dir = page.renderer.model_dir
        renderer.dynamic_image_dir = page.renderer.dynamic_image_dir
        renderer._image_cache = page.renderer._image_cache
        image = QImage(max(1, round(region.width() * scale)), max(1, round(region.height() * scale)),
                       QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.white if everything else Qt.GlobalColor.transparent)
        painter = QPainter(image)
        try:
            painter.scale(scale, scale)
            painter.translate(-region.topLeft())
            painter.setClipRect(region)
            renderer.paint_card(painter, plain, rich)
        finally:
            painter.end()
        return image


def _plain(value) -> str:
    return re.sub(r"<[^>]+>", "", str(value or "")).strip()


def _identity(item):
    return item.get("object_id") or item.get("signature_id")


def _inner(polygon, share) -> QPolygonF:
    """O miolo de uma linha de texto: sublinhados encostados embaixo não contam."""
    points = [polygon.at(index) for index in range(4)]
    top_left, top_right, bottom_right, bottom_left = points

    def between(start, end, amount):
        return QPointF(start.x() + (end.x() - start.x()) * amount, start.y() + (end.y() - start.y()) * amount)

    return QPolygonF([between(top_left, bottom_left, share), between(top_right, bottom_right, share),
                      between(top_right, bottom_right, 1 - share), between(top_left, bottom_left, 1 - share),
                      between(top_left, bottom_left, share)])


_LINEAR = tuple((value / 255 / 12.92) if value / 255 <= .04045 else ((value / 255 + .055) / 1.055) ** 2.4
                for value in range(256))


def _luminance(red, green, blue) -> float:
    return .2126 * _LINEAR[red] + .7152 * _LINEAR[green] + .0722 * _LINEAR[blue]


def _compare_text(with_text, without, alone, opacity):
    """Partes do texto escondidas e sem contraste, e o contraste mais comum.

    Compara três desenhos do mesmo pedaço da folha: completo, sem o texto e só
    o texto. Devolve ``(None, ...)`` quando o texto não tem pixels a conferir.
    """
    full, base, ink = (bytes(image.constBits()) for image in (with_text, without, alone))
    alpha = ink[3::4]
    strong = max(alpha, default=0)
    if strong < 20:
        return None, 0.0, 21.0
    limit = strong * .6
    pixels = [index for index, value in enumerate(alpha) if value >= limit]
    pixels = pixels[::max(1, len(pixels) // 4000)]
    contrasts, hidden, comparable = [], 0, 0
    opacity = max(.01, min(1.0, opacity))
    for index in pixels:
        start = index * 4
        blue, green, red = ink[start:start + 3]
        back_blue, back_green, back_red = base[start:start + 3]
        mixed = [min(255, max(0, round(color * opacity + back * (1 - opacity))))
                 for color, back in ((red, back_red), (green, back_green), (blue, back_blue))]
        light, dark = _luminance(*mixed), _luminance(back_red, back_green, back_blue)
        contrasts.append((max(light, dark) + .05) / (min(light, dark) + .05))
        expected = (abs(red - back_red) + abs(green - back_green) + abs(blue - back_blue)) * alpha[index] / 255
        if expected > 60:
            comparable += 1
            changed = sum(abs(full[start + channel] - base[start + channel]) for channel in range(3))
            if changed < expected * .25:
                hidden += 1
    contrasts.sort()
    low = sum(value < MIN_CONTRAST for value in contrasts) / len(contrasts)
    share = hidden / comparable if comparable > len(pixels) * .1 else 0.0
    return share, low, contrasts[len(contrasts) // 2]


def check_document(document, rows_plain=None, rows_rich=None, source_rows=None, **options) -> CheckReport:
    """Atalho para quem não precisa dividir o trabalho em passos."""
    return ModelCheck(document, rows_plain, rows_rich, source_rows, **options).run()
