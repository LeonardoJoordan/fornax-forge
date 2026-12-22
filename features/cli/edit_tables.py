"""Operações de tabela: criar do zero e alterar, com medidas em mm.

As células contam a partir de 1, como na tela (linha 1, coluna 1 é o canto
superior esquerdo). O texto das células aceita ``{campo}``, como nas caixas.
"""

from __future__ import annotations

import re
from html import escape

from core.table_model import (
    cell_at, format_cells, format_edges, insert_columns, insert_rows, merge_cells,
    new_table, plain_cell_text, remove_columns, remove_rows, resize_table, set_cell_html, split_cell, table_size,
    validate_style,
)

from .edit_base import (
    ALIGNMENTS, VERTICAL, EditError, _choice, _color, _find, _flag, _insert_layer, _integer, _item_id,
    _known_keys, _next_layer_id, _number, _page,
)
from .edit_layout import RELATIVE_KEYS

EMPHASIS = {"negrito": "bold", "italico": "italic", "sublinhado": "underline"}
STYLE_KEYS = ("fonte", "tamanho", "cor", "fundo", "opacidade_fundo", "alinhamento", "vertical", "margem_mm",
              "entrelinha", "quebrar", *EMPHASIS)
CELL_KEYS = ("linha", "coluna", "ate_linha", "ate_coluna", "texto", "mesclar", "separar", "borda", *STYLE_KEYS)
BORDER_KEYS = ("cor", "espessura_mm", "opacidade", "visivel", "onde")
BORDER_TARGETS = {"todas": "all", "externas": "outer", "internas": "inner", "nenhuma": "none"}
CONTENT_KEYS = ("estilo", "cabecalho", "zebra", "borda", "celulas", "larguras_colunas_mm", "alturas_linhas_mm")
COMMON_KEYS = ("pagina", "nome", "x_mm", "y_mm", "largura_mm", "altura_mm", "rotacao", "opacidade", "visivel",
               "bloqueado", "manter_proporcao", "sombra", "atras_dos_blocos")
ADD_KEYS = (*COMMON_KEYS, *RELATIVE_KEYS, *CONTENT_KEYS, "dados", "linhas", "colunas")
CHANGE_KEYS = (*COMMON_KEYS, *RELATIVE_KEYS, *CONTENT_KEYS, "alvo", "inserir_linhas", "inserir_colunas", "remover_linhas",
               "remover_colunas", "ajustar_altura")
MIN_ROW_MM = 4.0


def _store(table: dict, changed: dict) -> None:
    """As operações de tabela devolvem cópias; a camada continua o mesmo objeto."""
    table.clear()
    table.update(changed)


# ---------------------------------------------------------------------------
# Texto das células
# ---------------------------------------------------------------------------

def _emphasis_css(emphasis: dict) -> str:
    css = []
    if emphasis.get("bold"):
        css.append("font-weight:700")
    if emphasis.get("italic"):
        css.append("font-style:italic")
    if emphasis.get("underline"):
        css.append("text-decoration:underline")
    return ";".join(css)


def cell_html(text, emphasis=None) -> str:
    if text is None:
        text = ""
    if isinstance(text, bool) or not isinstance(text, (str, int, float)):
        raise EditError("invalid_value", "O texto de uma célula deve ser um texto ou um número.")
    css = _emphasis_css(emphasis or {})
    lines = []
    for line in str(text).split("\n"):
        content = escape(line, quote=False)
        lines.append(f'<p><span style="{css}">{content}</span></p>' if css and content else f"<p>{content}</p>")
    return "".join(lines)


def _emphasized(html: str, emphasis: dict) -> str:
    """Muda negrito, itálico e sublinhado sem perder o resto da formatação."""
    from PySide6.QtGui import QFont, QTextFormat
    from core.html_utils import TextOnlyDocument
    document = TextOnlyDocument()
    document.setHtml(html)
    parts = []
    block = document.begin()
    while block.isValid():
        spans = []
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid():
                source = fragment.charFormat()
                values = {
                    "bold": emphasis.get("bold", source.fontWeight() > QFont.Weight.Medium),
                    "italic": emphasis.get("italic", source.fontItalic()),
                    "underline": emphasis.get("underline", source.fontUnderline()),
                }
                css = [_emphasis_css(values)]
                if source.hasProperty(QTextFormat.Property.ForegroundBrush):
                    css.append(f"color:{source.foreground().color().name()}")
                if source.hasProperty(QTextFormat.Property.FontPointSize):
                    css.append(f"font-size:{source.fontPointSize():g}pt")
                families = source.fontFamilies()
                if source.hasProperty(QTextFormat.Property.FontFamilies) and families:
                    css.append(f"font-family:'{families[0]}'")
                content = escape(fragment.text(), quote=False).replace("\u2028", "<br/>")
                style = escape(";".join(part for part in css if part), quote=True)
                spans.append(f'<span style="{style}">{content}</span>' if style else content)
            iterator += 1
        parts.append(f"<p>{''.join(spans)}</p>")
        block = block.next()
    return "".join(parts) or "<p></p>"


# ---------------------------------------------------------------------------
# Estilos
# ---------------------------------------------------------------------------

def _style(value: dict, units, label: str) -> tuple[dict, dict]:
    """(estilo da célula, ênfases do texto) a partir das chaves em português."""
    style = {}
    if value.get("fonte") is not None:
        style["font_family"] = value["fonte"]
    size = _number(value, "tamanho", minimum=1, maximum=200)
    if size is not None:
        style["font_size"] = size
    for key, target in (("cor", "font_color"), ("fundo", "fill_color")):
        color = _color(value.get(key), f"{label}.{key}")
        if color:
            style[target] = color
    if "fundo" in value and value["fundo"] is None:
        style["fill_opacity"] = 0.0
    elif value.get("fundo"):
        style["fill_opacity"] = 1.0
    opacity = _number(value, "opacidade_fundo", minimum=0, maximum=100)
    if opacity is not None:
        style["fill_opacity"] = opacity / 100
    if value.get("alinhamento") is not None:
        style["align"] = _choice(value["alinhamento"], ALIGNMENTS, "alinhamento")
        if style["align"] == "justify":
            raise EditError("invalid_value", "Células aceitam alinhamento esquerda, centro ou direita.")
    if value.get("vertical") is not None:
        style["vertical_align"] = _choice(value["vertical"], VERTICAL, "vertical")
    padding = _number(value, "margem_mm", minimum=0, maximum=40)
    if padding is not None:
        style["padding"] = units.x(padding)
    line_height = _number(value, "entrelinha", minimum=.5, maximum=5)
    if line_height is not None:
        style["line_height"] = line_height
    wrap = _flag(value, "quebrar")
    if wrap is not None:
        style["wrap"] = wrap
    validate_style(style)
    emphasis = {target: _flag(value, key) for key, target in EMPHASIS.items() if value.get(key) is not None}
    return style, emphasis


def _border(value, units, label="borda") -> tuple[dict, str | None]:
    if value in (None, False):
        return {"visible": False}, None
    if value is True:
        return {"visible": True}, None
    if not isinstance(value, dict):
        raise EditError("invalid_value", f"'{label}' deve ser um objeto, true ou false.")
    _known_keys(value, BORDER_KEYS, label)
    style = {}
    color = _color(value.get("cor"), f"{label}.cor")
    if color:
        style["color"] = color
    width = _number(value, "espessura_mm", minimum=0, maximum=8)
    if width is not None:
        style["width"] = units.x(width)
    opacity = _number(value, "opacidade", minimum=0, maximum=100)
    if opacity is not None:
        style["opacity"] = opacity / 100
    visible = _flag(value, "visivel")
    if visible is not None:
        style["visible"] = visible
    validate_style(style, border=True)
    return style, _choice(value.get("onde"), BORDER_TARGETS, f"{label}.onde")


def _range(table, value) -> tuple[int, int, int, int]:
    """Intervalo de células, em índices a partir de 0. Sem linha ou coluna, a faixa inteira."""
    top = _integer(value, "linha", minimum=1, maximum=table["rows"])
    left = _integer(value, "coluna", minimum=1, maximum=table["columns"])
    bottom = _integer(value, "ate_linha", minimum=top or 1, maximum=table["rows"],
                      default=top or table["rows"])
    right = _integer(value, "ate_coluna", minimum=left or 1, maximum=table["columns"],
                     default=left or table["columns"])
    return (top or 1) - 1, (left or 1) - 1, bottom - 1, right - 1


def _apply_emphasis(table, area, emphasis):
    if not emphasis:
        return table
    top, left, bottom, right = area
    for cell in list(table["cells"]):
        if top <= cell["row"] <= bottom and left <= cell["column"] <= right:
            if plain_cell_text(cell["html"]).strip():
                table = set_cell_html(table, cell["row"], cell["column"], _emphasized(cell["html"], emphasis))
    return table


def _format(table, area, value, units, label):
    style, emphasis = _style(value, units, label)
    if style:
        table = format_cells(table, *area, style)
    return _apply_emphasis(table, area, emphasis)


def _apply_cell(table, value, units):
    if not isinstance(value, dict):
        raise EditError("invalid_value", "Cada item de 'celulas' deve ser um objeto com linha e coluna.")
    _known_keys(value, CELL_KEYS, "celulas")
    area = _range(table, value)
    if _flag(value, "separar"):
        table = split_cell(table, area[0], area[1])
    if _flag(value, "mesclar"):
        table = merge_cells(table, *area)
    if "texto" in value:
        # Num intervalo sem mesclar, o texto vai para a primeira célula.
        emphasis = {target: value.get(key) for key, target in EMPHASIS.items()}
        table = set_cell_html(table, area[0], area[1], cell_html(value["texto"], emphasis))
    table = _format(table, area, value, units, "celulas")
    if "borda" in value:
        style, target = _border(value["borda"], units, "celulas.borda")
        table = format_edges(table, *area, style or {"visible": True}, target=target or "all")
    return table


# ---------------------------------------------------------------------------
# Medidas
# ---------------------------------------------------------------------------

def _tracks(table, value, key, units, *, columns):
    tracks = "column_widths" if columns else "row_heights"
    count = len(table[tracks])
    if not isinstance(value, list) or len(value) != count:
        raise EditError("invalid_value", f"'{key}' deve ter {count} medida(s), uma por "
                        f"{'coluna' if columns else 'linha'}.")
    convert = units.x if columns else units.y
    return {**table, tracks: [convert(_number({key: size}, key, minimum=.1, maximum=10_000)) for size in value]}


def fit_rows(table, units, *, minimum_mm=MIN_ROW_MM):
    """Ajusta cada linha à altura do texto (com {campo} no lugar dos valores)."""
    from core.table_layout import TableLayout
    layout = TableLayout(table, None)
    heights = [units.y(minimum_mm)] * table["rows"]
    spans = []
    for cell in layout.cells:
        inset = cell.rect.height() - cell.inner.height()
        needed = cell.text_height + inset + 1
        row, span = cell.cell["row"], cell.cell["row_span"]
        if span == 1:
            heights[row] = max(heights[row], needed)
        else:
            spans.append((row, span, needed))
    for row, span, needed in spans:
        missing = needed - sum(heights[row:row + span])
        if missing > 0:
            heights[row + span - 1] += missing
    return {**table, "row_heights": [round(height, 2) for height in heights]}


def _apply_content(table, op, units):
    whole = (0, 0, table["rows"] - 1, table["columns"] - 1)
    if op.get("estilo") is not None:
        if not isinstance(op["estilo"], dict):
            raise EditError("invalid_value", "'estilo' deve ser um objeto.")
        _known_keys(op["estilo"], STYLE_KEYS, "estilo")
        table = _format(table, whole, op["estilo"], units, "estilo")
    if op.get("zebra") is not None:
        color = _color(op["zebra"], "zebra")
        for row in range(2, table["rows"], 2):
            table = format_cells(table, row, 0, row, table["columns"] - 1,
                                 {"fill_color": color, "fill_opacity": 1.0})
    header = op.get("cabecalho")
    if header:
        if header is True:
            header = {"negrito": True, "fundo": "#e6e9ee"}
        if not isinstance(header, dict):
            raise EditError("invalid_value", "'cabecalho' deve ser true ou um objeto de estilo.")
        _known_keys(header, STYLE_KEYS, "cabecalho")
        table = _format(table, (0, 0, 0, table["columns"] - 1), header, units, "cabecalho")
    if "borda" in op:
        style, target = _border(op["borda"], units)
        if target is None:
            # Sem 'onde', muda a borda da tabela toda, inclusive a das células novas.
            table = {**table, "border": {**table["border"], **style}, "edges": []}
        else:
            table = format_edges(table, *whole, {"visible": True, **style}, target=target)
    cells = op.get("celulas")
    if cells is not None:
        if not isinstance(cells, list):
            raise EditError("invalid_value", "'celulas' deve ser uma lista.")
        for value in cells:
            table = _apply_cell(table, value, units)
    if op.get("larguras_colunas_mm") is not None:
        table = _tracks(table, op["larguras_colunas_mm"], "larguras_colunas_mm", units, columns=True)
    if op.get("alturas_linhas_mm") is not None:
        table = _tracks(table, op["alturas_linhas_mm"], "alturas_linhas_mm", units, columns=False)
    return table


def _grid(value) -> list[list]:
    if (not isinstance(value, list) or not value or not all(isinstance(row, list) for row in value)
            or not any(value)):
        raise EditError("invalid_value", "'dados' deve ser uma lista de linhas, por exemplo "
                        "[[\"Módulo\", \"Horas\"], [\"{modulo}\", \"{horas}\"]].")
    columns = max(map(len, value))
    return [[*row, *[""] * (columns - len(row))] for row in value]


def _check_board_fields(page, table) -> None:
    from core.table_model import table_fields
    if page.get("page_id") == "organogram" and table_fields(table):
        raise EditError("unsupported", "O quadro não recebe dados da tabela: {campo} só vale no cartão "
                        "(pagina 'frente').")


# ---------------------------------------------------------------------------
# Operações
# ---------------------------------------------------------------------------

def op_add_table(document, op, units, context):
    from .editing import _apply_common, _placed
    page = _page(document, op.get("pagina"))
    data = _grid(op["dados"]) if op.get("dados") is not None else None
    rows = _integer(op, "linhas", minimum=1, maximum=100, default=len(data) if data else 3)
    columns = _integer(op, "colunas", minimum=1, maximum=100, default=len(data[0]) if data else 3)
    if data and (rows < len(data) or columns < len(data[0])):
        raise EditError("invalid_value", "'linhas' e 'colunas' não podem ser menores que 'dados'.")
    layer_id = _next_layer_id(document)
    count = len(page.get("tables", [])) + 1
    page_width = float(document["canvas_size"]["w"])
    # Sem largura, a tabela ocupa a folha com 10 mm de cada lado (ou o que couber).
    width = _number(op, "largura_mm", minimum=1, maximum=10_000)
    width = units.x(width) if width is not None else max(page_width * .5, page_width - 2 * units.x(10))
    table = new_table(rows, columns, width=width, height=rows * units.y(8), name=f"Tabela {count}")
    for row, values in enumerate(data or []):
        for column, value in enumerate(values):
            if value not in ("", None):
                cell_at(table, row, column)["html"] = cell_html(value)
    table["layer_id"] = layer_id
    table = _apply_content(table, op, units)
    if op.get("alturas_linhas_mm") is None and op.get("altura_mm") is None:
        table = fit_rows(table, units)
    common = {key: value for key, value in op.items() if key in COMMON_KEYS}
    if op.get("larguras_colunas_mm") is not None:
        common.pop("largura_mm", None)
    _apply_common(table, "tables", common, units)
    if op.get("x_mm") is None and page.get("page_id") != "organogram":
        table["x"] = round(max(0.0, (page_width - table_size(table)[0]) / 2), 2)
    _check_board_fields(page, table)
    page.setdefault("tables", []).append(table)
    _insert_layer(page, table["object_id"])
    return {"criado": table["object_id"], **_measures(table, units),
            **_placed(document, page, "tables", table, op, units)}


def _axis_change(table, op, key, units, change):
    value = op.get(key)
    if value is None:
        return table
    if isinstance(value, int) and not isinstance(value, bool):
        value = {"em": value}
    if not isinstance(value, dict):
        raise EditError("invalid_value", f"'{key}' deve ser um número de linha/coluna ou "
                        "{\"em\": 2, \"quantidade\": 1}.")
    _known_keys(value, ("em", "quantidade"), key)
    rows = "linhas" in key
    inserting = key.startswith("inserir")
    limit = table["rows" if rows else "columns"]
    index = _integer(value, "em", minimum=1, maximum=limit + (1 if inserting else 0),
                     default=limit + 1 if inserting else None)
    if index is None:
        raise EditError("invalid_value", f"Informe 'em' em '{key}'.")
    return change(table, index - 1, _integer(value, "quantidade", minimum=1, maximum=100, default=1))


def _measures(table, units) -> dict:
    width, height = table_size(table)
    return {"largura_mm": round(width / units.sx, 2), "altura_mm": round(height / units.sy, 2),
            "linhas": table["rows"], "colunas": table["columns"]}


def op_change_table(document, op, units, context):
    from .editing import _apply_common, _placed
    page, collection, table = _find(document, op.get("alvo"), op.get("pagina"))
    if collection != "tables":
        raise EditError("invalid_target", f"'{op.get('alvo')}' não é uma tabela. Use 'alterar'.")
    changed = table
    for key, change in (("remover_linhas", remove_rows), ("remover_colunas", remove_columns),
                        ("inserir_linhas", insert_rows), ("inserir_colunas", insert_columns)):
        changed = _axis_change(changed, op, key, units, change)
    changed = _apply_content(changed, op, units)
    if _flag(op, "ajustar_altura"):
        changed = fit_rows(changed, units)
    _check_board_fields(page, changed)
    _store(table, changed)
    _apply_common(table, "tables", {key: value for key, value in op.items() if key in COMMON_KEYS}, units)
    return {"alterado": _item_id(table), **_measures(table, units),
            **_placed(document, page, collection, table, op, units)}


def resize_layer(table, width, height) -> None:
    """Largura e altura em unidades da cena, para 'alterar' e 'adicionar_tabela'."""
    current = table_size(table)
    _store(table, resize_table(table, width or current[0], height or current[1]))


def describe_cells(table, mm_per_px) -> dict:
    """Conteúdo e medidas da tabela para 'inspecionar'."""
    sx, sy = mm_per_px
    cells = []
    for cell in table["cells"]:
        text = re.sub(r"\s*\n\s*", "\n", plain_cell_text(cell["html"])).strip()
        merged = cell["row_span"] > 1 or cell["column_span"] > 1
        if not text and not merged:
            continue
        entry = {"linha": cell["row"] + 1, "coluna": cell["column"] + 1, "texto": text[:160]}
        if merged:
            entry["ate_linha"] = cell["row"] + cell["row_span"]
            entry["ate_coluna"] = cell["column"] + cell["column_span"]
        cells.append(entry)
    return {
        "linhas": table["rows"], "colunas": table["columns"],
        "larguras_colunas_mm": [round(value * sx, 2) for value in table["column_widths"]],
        "alturas_linhas_mm": [round(value * sy, 2) for value in table["row_heights"]],
        "celulas": cells[:300],
    }


OPERATIONS = {"adicionar_tabela": op_add_table, "alterar_tabela": op_change_table}
OPERATION_HELP = {
    "adicionar_tabela": "dados [[linha 1...], [linha 2...]] (textos; aceita {campo}) ou linhas e colunas; x_mm, y_mm, "
                        "largura_mm (padrão: a folha menos 10 mm de cada lado; sem x_mm, fica no centro), altura_mm (padrão: cada linha se "
                        "ajusta ao texto), larguras_colunas_mm [...], alturas_linhas_mm [...], estilo {fonte, tamanho, "
                        "cor, fundo (null = sem fundo), alinhamento, vertical, margem_mm, entrelinha, quebrar, negrito, "
                        "italico, sublinhado}, cabecalho (true ou um estilo para a 1ª linha), zebra (cor das linhas "
                        "alternadas), borda {cor, espessura_mm, opacidade, visivel, onde (todas|externas|internas|"
                        "nenhuma)} ou false, celulas [{linha, coluna, ate_linha, ate_coluna, texto, mesclar, borda e "
                        "qualquer chave de estilo}] (contam a partir de 1), nome, rotacao, opacidade, sombra, pagina",
    "alterar_tabela": "alvo e qualquer campo de adicionar_tabela (menos dados); inserir_linhas/inserir_colunas/"
                      "remover_linhas/remover_colunas {em, quantidade}; celulas com separar: true desfaz uma "
                      "mescla; ajustar_altura: true refaz a altura das linhas pelo texto",
}
KEYS = {"adicionar_tabela": ADD_KEYS, "alterar_tabela": CHANGE_KEYS}
