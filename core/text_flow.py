"""Texto corrido: uma caixa adaptativa que continua em novas folhas.

O modelo tem uma página só. Uma caixa de texto marcada como adaptativa
recebe o texto longo; ele começa onde a caixa está na primeira folha e
continua nas folhas seguintes, que repetem só o fundo, entre as margens de
cima e de baixo definidas na caixa. O que estiver abaixo da caixa no modelo
(data, assinatura, imagens, formas) forma um bloco que acompanha o fim do
texto, mantendo as distâncias desenhadas.

A última folha nunca fica só com o bloco: precisa de pelo menos
``MIN_LAST_LINES`` linhas do texto. Quando isso não acontece naturalmente,
três ajustes são aplicados juntos e em pouca quantidade cada um: folhas com
menos linhas (o corpo encolhe por igual em cima e embaixo), entrelinha um
pouco maior e mais espaço entre parágrafos. Apertar a entrelinha só é usado
quando esticar pesaria bem mais.

O texto é medido uma vez, com as quebras de linha prontas, e cada folha
desenha a faixa de linhas que lhe cabe. Assim a continuação de um parágrafo
sai exatamente como a linha de baixo: sem recuo e, no justificado, ainda
justificada.

O fundo das folhas é marcado por uma régua na lista de camadas: a camada
indicada em ``SHEET_BACKGROUND_KEY`` e tudo o que está abaixo dela se repete
em todas as folhas, no mesmo lugar. Modelos sem a régua seguem a regra
antiga (o plano de fundo e o que cobre a página inteira, abaixo da caixa).
"""
from dataclasses import dataclass
import math

from PySide6.QtGui import QTextBlockFormat, QTextCursor

from core.document_layers import layer_entries
from core.text_layout import (
    build_document, line_reference_ink_bounds, paragraph_margin, paragraph_spacing_lines, text_line_unit,
)

MIN_LAST_LINES = 2
DEFAULT_MARGIN_MM = 20.0
MAX_MARGIN_MM = 500.0
CANVAS_DPI = 300.0

# Faixa de cada ajuste ao esticar. A intensidade vai de 0 a 1 e move os três
# ao mesmo tempo, para nenhum aparecer sozinho.
STRETCH_LINE_HEIGHT = 0.10   # entrelinha até 10% maior
STRETCH_PARAGRAPH = 0.5      # até meia linha a mais entre parágrafos
STRETCH_REMOVED_LINES = 3    # até 3 linhas a menos por folha
# Apertar fica restrito à entrelinha e a no máximo 10%.
COMPRESS_LINE_HEIGHT = 0.10
# Aperto só quando esticar passaria da metade da faixa e apertar ficaria
# abaixo da metade da sua.
STRETCH_PREFERRED = 0.5
COMPRESS_ACCEPTED = 0.5
STEPS = 20
_EPSILON = 0.01


@dataclass(frozen=True)
class FlowLine:
    top: float
    height: float

    @property
    def bottom(self):
        return self.top + self.height


@dataclass(frozen=True)
class FlowPage:
    first_line: int
    last_line: int
    # Onde fica o topo da tinta da primeira linha desta folha.
    body_top: float


@dataclass(frozen=True)
class FlowPlan:
    line_height: float
    paragraph_spacing: float
    removed_lines: int
    pages: tuple
    # Fim da última linha na última folha (base do bloco que acompanha).
    text_end: float
    mode: str = "natural"       # natural, stretch, compress ou break
    intensity: float = 0.0


@dataclass(frozen=True)
class FlowGeometry:
    first_top: float
    margin_top: float
    page_bottom: float
    block_height: float


def flow_box_of(template):
    """A caixa adaptativa visível da página, se houver."""
    for box in template.get("boxes", []):
        if box.get("flow") and box.get("visible", True):
            return box
    return None


def margin_mm(box, key):
    try:
        value = float(box.get(key, DEFAULT_MARGIN_MM))
    except (TypeError, ValueError):
        return DEFAULT_MARGIN_MM
    if value != value:
        return DEFAULT_MARGIN_MM
    return max(0.0, min(MAX_MARGIN_MM, value))


def _px_per_mm(template):
    canvas = template.get("canvas_size", {})
    try:
        height = float(canvas.get("h", 0))
        height_mm = float(template.get("target_h_mm") or 0)
    except (TypeError, ValueError):
        height = height_mm = 0
    if height > 0 and height_mm > 0:
        return height / height_mm
    return CANVAS_DPI / 25.4


def _item_bounds(kind, item):
    x = float(item.get("x", 0) or 0)
    y = float(item.get("y", 0) or 0)
    if kind == "text":
        w, h = float(item.get("w", 0) or 0), float(item.get("h", 0) or 0)
    elif kind == "table":
        w = float(sum(item.get("column_widths") or []) or item.get("width", 0) or 0)
        h = float(sum(item.get("row_heights") or []) or item.get("height", 0) or 0)
    else:
        w, h = float(item.get("width", 0) or 0), float(item.get("height", 0) or 0)
    rotation = math.radians(float(item.get("rotation", 0) or 0))
    if rotation:
        cos, sin = abs(math.cos(rotation)), abs(math.sin(rotation))
        bw, bh = w * cos + h * sin, w * sin + h * cos
        cx, cy = x + w / 2, y + h / 2
        return cx - bw / 2, cy - bh / 2, bw, bh
    return x, y, w, h


# Chave do documento com a camada mais alta do fundo das folhas ("" = só o
# plano de fundo). Sem ela, vale a regra antiga, para os modelos já feitos
# saírem iguais.
SHEET_BACKGROUND_KEY = "flow_background_top"


def _sheet_ruler_index(template, entries):
    """Posição da régua em ``entries``: -1 sem fundo, None na regra antiga."""
    anchor = template.get(SHEET_BACKGROUND_KEY)
    if not isinstance(anchor, str):
        return None
    if not anchor:
        return -1
    # Camada que não existe mais (arquivo editado à mão): regra antiga.
    return next((index for index, (key, _, _) in enumerate(entries) if key == anchor), None)


def flow_roles(template, box):
    """Papel de cada objeto da página: fundo, cabeçalho, bloco ou a caixa.

    Devolve o mapa ``id(item) -> papel`` e a altura do bloco, medida do pé da
    caixa adaptativa ao fim do objeto mais baixo do bloco.
    """
    canvas = template.get("canvas_size", {})
    canvas_w = float(canvas.get("w", 0) or 0)
    canvas_h = float(canvas.get("h", 0) or 0)
    box_bottom = float(box.get("y", 0) or 0) + float(box.get("h", 0) or 0)
    entries = layer_entries(template)
    flow_index = next((index for index, (_, _, item) in enumerate(entries) if item is box), len(entries))
    ruler = _sheet_ruler_index(template, entries)
    shapes = {item.get("object_id"): item for item in template.get("shapes", [])}
    roles = {}
    block_bottom = box_bottom
    masked = []
    for index, (_, kind, item) in enumerate(entries):
        if item is box:
            roles[id(item)] = "flow"
            continue
        if kind == "image" and item.get("mask_shape_id") in shapes:
            masked.append(item)
            continue
        x, y, w, h = _item_bounds(kind, item)
        if ruler is None:
            covers_page = (
                canvas_w > 0 and canvas_h > 0
                and x <= canvas_w * 0.01 and y <= canvas_h * 0.01
                and x + w >= canvas_w * 0.99 and y + h >= canvas_h * 0.99
            )
            background = covers_page and index < flow_index
        else:
            background = index <= ruler
        if item.get("is_document_background") or background:
            roles[id(item)] = "background"
        elif y >= box_bottom - 0.5:
            roles[id(item)] = "block"
            if item.get("visible", True):
                block_bottom = max(block_bottom, y + h)
        else:
            roles[id(item)] = "header"
    for item in masked:
        roles[id(item)] = roles.get(id(shapes[item["mask_shape_id"]]), "header")
    return roles, max(0.0, block_bottom - box_bottom)


def sheet_background_top(template):
    """Camada mais alta do fundo das folhas, como a geração entende hoje.

    Com a régua gravada, é a dela. Sem a régua, é onde a regra antiga põe o
    fundo, para o editor mostrar a régua no lugar certo ao abrir modelos
    antigos. "" quando só o plano de fundo se repete.
    """
    entries = layer_entries(template)
    ruler = _sheet_ruler_index(template, entries)
    if ruler is not None:
        return entries[ruler][0] if ruler >= 0 else ""
    box = flow_box_of(template) or {}
    roles, _height = flow_roles(template, box)
    top = ""
    for key, kind, item in entries:
        if (roles.get(id(item)) == "background" and not item.get("is_document_background")
                and not (kind == "image" and item.get("mask_shape_id"))):
            top = key
    return top


def flow_geometry(template, box, block_height):
    canvas_h = float(template.get("canvas_size", {}).get("h", 0) or 0)
    scale = _px_per_mm(template)
    return FlowGeometry(
        first_top=float(box.get("y", 0) or 0),
        margin_top=margin_mm(box, "flow_margin_top_mm") * scale,
        page_bottom=canvas_h - margin_mm(box, "flow_margin_bottom_mm") * scale,
        block_height=block_height,
    )


def document_lines(doc):
    """Linhas do documento em ordem, sem as linhas vazias do fim."""
    layout = doc.documentLayout()
    lines = []
    last_text = -1
    block = doc.begin()
    while block.isValid():
        block_y = layout.blockBoundingRect(block).y()
        text = block.text()
        text_layout = block.layout()
        for index in range(text_layout.lineCount()):
            line = text_layout.lineAt(index)
            lines.append(FlowLine(block_y + line.y(), line.height()))
            if text[line.textStart():line.textStart() + line.textLength()].strip():
                last_text = len(lines) - 1
        block = block.next()
    return lines[:last_text + 1]


def first_ink_offset(doc):
    """Distância do topo da primeira linha ao topo da sua tinta."""
    block = doc.begin()
    if not block.isValid() or block.layout().lineCount() == 0:
        return 0.0
    line = block.layout().lineAt(0)
    ink_top, _ = line_reference_ink_bounds(doc, block, line)
    return line.ascent() + ink_top


def flow_document(box, html, line_height, paragraph_spacing):
    """O mesmo documento que a geração desenha, com o espaçamento escolhido."""
    return build_document({**box, "line_height": line_height,
                           "paragraph_spacing": paragraph_spacing}, html)


def _apply_spacing(doc, box, line_height, paragraph_spacing):
    # Equivale a flow_document, sem refazer a leitura do HTML a cada tentativa.
    cursor = QTextCursor(doc)
    cursor.select(QTextCursor.SelectionType.Document)
    block = QTextBlockFormat()
    block.setLineHeight(line_height * 100, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
    if paragraph_spacing:
        block.setTopMargin(0)
        block.setBottomMargin(paragraph_margin(doc.defaultFont(), line_height, paragraph_spacing))
    cursor.mergeBlockFormat(block)


def _paginate(lines, start, end, first_top, next_top, bottom, ink):
    pages = []
    index = start
    top = first_top
    while index < end:
        first = index
        offset = top - ink - lines[first].top
        while index < end and lines[index].bottom + offset <= bottom + _EPSILON:
            index += 1
        if index == first:
            index += 1  # Uma linha maior que a folha ainda precisa sair.
        pages.append(FlowPage(first, index - 1, top))
        top = next_top
    return pages


def _text_end(pages, lines, ink):
    last = pages[-1]
    offset = last.body_top - ink - lines[last.first_line].top
    return lines[last.last_line].bottom + offset


def _is_valid(pages, lines, ink, geometry):
    text_end = _text_end(pages, lines, ink)
    fits = text_end + geometry.block_height <= geometry.page_bottom + _EPSILON
    last = pages[-1]
    enough = len(pages) == 1 or last.last_line - last.first_line + 1 >= MIN_LAST_LINES
    return fits and enough, text_end


def plan_text_flow(box, html, geometry):
    """Escolhe o espaçamento e divide o texto em folhas.

    Devolve ``None`` quando não há texto a distribuir.
    """
    base_height = float(box.get("line_height", 1.15) or 1.15)
    base_spacing = paragraph_spacing_lines(box)
    doc = flow_document(box, html, base_height, base_spacing)
    font = doc.defaultFont()

    def attempt(line_height, spacing, removed, mode, intensity):
        _apply_spacing(doc, box, line_height, spacing)
        lines = document_lines(doc)
        if not lines:
            return None, None
        ink = first_ink_offset(doc)
        shift = removed * text_line_unit(font, line_height) / 2
        pages = _paginate(
            lines, 0, len(lines), geometry.first_top + shift,
            geometry.margin_top + shift, geometry.page_bottom - shift, ink,
        )
        valid, text_end = _is_valid(pages, lines, ink, geometry)
        plan = FlowPlan(line_height, spacing, removed, tuple(pages), text_end, mode, intensity)
        return valid, plan

    valid, natural = attempt(base_height, base_spacing, 0, "natural", 0.0)
    if natural is None:
        return None
    if valid:
        return natural

    stretched = None
    for step in range(1, STEPS + 1):
        amount = step / STEPS
        valid, plan = attempt(
            base_height * (1 + STRETCH_LINE_HEIGHT * amount),
            base_spacing + STRETCH_PARAGRAPH * amount,
            int(round(STRETCH_REMOVED_LINES * amount)), "stretch", amount,
        )
        if valid:
            stretched = plan
            break
    compressed = None
    for step in range(1, STEPS + 1):
        amount = step / STEPS
        valid, plan = attempt(
            base_height * (1 - COMPRESS_LINE_HEIGHT * amount),
            base_spacing, 0, "compress", amount,
        )
        if valid:
            compressed = plan
            break

    if compressed is not None and (
        stretched is None
        or (stretched.intensity > STRETCH_PREFERRED and compressed.intensity <= COMPRESS_ACCEPTED)
    ):
        return compressed
    if stretched is not None:
        return stretched
    return _break_plan(doc, box, base_height, base_spacing, geometry)


def _break_plan(doc, box, line_height, spacing, geometry):
    """Último recurso: as últimas linhas vão com o bloco para uma folha nova."""
    _apply_spacing(doc, box, line_height, spacing)
    lines = document_lines(doc)
    ink = first_ink_offset(doc)
    split = max(0, len(lines) - MIN_LAST_LINES)
    pages = _paginate(lines, 0, split, geometry.first_top, geometry.margin_top,
                      geometry.page_bottom, ink)
    pages.append(FlowPage(split, len(lines) - 1,
                          geometry.margin_top if pages else geometry.first_top))
    return FlowPlan(line_height, spacing, 0, tuple(pages), _text_end(pages, lines, ink), "break", 0.0)


def page_clip(lines, page):
    """Faixa do documento (em y) que pertence à folha, sem cortar letras."""
    first, last = page.first_line, page.last_line
    if first > 0:
        gap = max(0.0, lines[first].top - lines[first - 1].bottom)
        top = lines[first].top - gap / 2
    else:
        top = -1e7
    if last + 1 < len(lines):
        gap = max(0.0, lines[last + 1].top - lines[last].bottom)
        bottom = lines[last].bottom + gap / 2
    else:
        bottom = 1e7
    return top, bottom
