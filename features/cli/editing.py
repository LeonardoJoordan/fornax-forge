"""Edição de modelos sem janela, para pessoas e agentes de IA.

As operações recebem medidas em milímetros, opacidades em % e ângulos em graus,
como a interface. Cada operação é um objeto JSON com a chave ``op``; a lista é
aplicada em ordem sobre uma cópia do documento, validada no fim pelas mesmas
regras usadas ao abrir e salvar modelos. Se qualquer operação falhar, nada é
gravado.

O texto das caixas é reescrito pelo mesmo mecanismo de rich text do editor
(``QTextDocument``), então fonte, tamanho, cor e estilos ficam no HTML como se
tivessem sido aplicados na interface.
"""

from __future__ import annotations

import re
from copy import deepcopy
from pathlib import Path

from core.model_document import (
    ModelDocumentError,
    adapt_model_page,
    add_blank_back_page,
    normalize_model_document,
    persistent_model_document,
    remove_model_page,
)
from core.text_layout import LETTER_SPACING_RANGE, PARAGRAPH_SPACING_RANGE, PLACEHOLDER_PATTERN
from core.long_text_field import FIELD, MARKER, restore_own_text, sample_text, use_field
from core.text_flow import MAX_MARGIN_MM, SHEET_BACKGROUND_KEY, flow_box_of, flow_roles
from core.text_units import DEFAULT_FONT_SIZE, FONT_SIZE_MAX, FONT_SIZE_MIN, clean_size

from . import edit_board, edit_labels, edit_layout, edit_tables
from .edit_base import (
    ALIGNMENTS, COLLECTIONS, DPI, PAGES, VERTICAL, EditError, _all_pages, _choice, _color, _find, _flag,
    _insert_layer, _item_id, _next_layer_id, _number, _page, _renumber, _Units,
)

SHAPES = {"retangulo": "rectangle", "retângulo": "rectangle", "rectangle": "rectangle",
          "elipse": "ellipse", "ellipse": "ellipse", "circulo": "ellipse", "círculo": "ellipse",
          "linha": "line", "line": "line"}
OUTLINE_POSITIONS = {"interno": "inside", "centralizado": "center", "externo": "outside",
                     "inside": "inside", "center": "center", "outside": "outside"}
EXPORT_MODES = {"png": "png", "jpeg": "jpeg", "jpg": "jpeg", "pdf": "pdf_item",
                "pdf-item": "pdf_item", "pdf_item": "pdf_item", "pdf-agrupado": "pdf_grouped",
                "pdf_grouped": "pdf_grouped"}
ORDER_MOVES = ("frente", "tras", "trás", "subir", "descer")


def _sheet_background(document: dict) -> list[str] | None:
    """Camadas do fundo das folhas, de baixo para cima; None fora da régua.

    Só vale nos textos longos com a régua gravada; sem ela, a regra antiga
    (o que cobre a página) não depende da ordem e nada precisa ser mantido.
    """
    from core.document_layers import layer_entries
    from core.model_types import allows_text_flow, model_type
    if not allows_text_flow(model_type(document)) or not isinstance(document.get(SHEET_BACKGROUND_KEY), str):
        return None
    template = adapt_model_page(document, "front")
    roles, _height = flow_roles(template, flow_box_of(template) or {})
    return [key for key, _kind, item in layer_entries(template)
            if roles.get(id(item)) == "background" and not item.get("is_document_background")]


def _keep_sheet_background(document: dict, background: list[str] | None) -> None:
    """Depois de mexer na ordem, o fundo continua o mesmo e embaixo, como no editor."""
    if background is None:
        return
    page = document["pages"][0]
    order = page.get("layer_order", [])
    items = {_item_id(item): item for collection in COLLECTIONS for item in page.get(collection, [])}
    floor = [key for key in order if items.get(key, {}).get("is_document_background")]
    kept = [key for key in order if key in background]
    page["layer_order"] = floor + kept + [key for key in order if key not in floor and key not in kept]
    roots = [key for key in kept if not items.get(key, {}).get("mask_shape_id")]
    document[SHEET_BACKGROUND_KEY] = roots[-1] if roots else ""
    _renumber(page)


def _placeholders(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(PLACEHOLDER_PATTERN, text or "")))


def _plain_from_html(html: str) -> str:
    from PySide6.QtGui import QTextDocument
    document = QTextDocument()
    document.setHtml(html or "")
    return document.toPlainText()


def _refresh_page_fields(page: dict) -> None:
    """Os campos da página acompanham as {variáveis} usadas nos textos."""
    found = []
    for box in page.get("boxes", []):
        for name in _placeholders(_plain_from_html(box.get("html", ""))):
            if name not in found:
                found.append(name)
    previous = [name for name in page.get("field_ids", []) if name in found]
    page["field_ids"] = previous + [name for name in found if name not in previous]


# ---------------------------------------------------------------------------
# Texto (mesmo rich text do editor)
# ---------------------------------------------------------------------------

def _rewrite_html(box: dict, *, text=None, family=None, size=None, color=None,
                  bold=None, italic=None, underline=None) -> str:
    from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor, QTextDocument
    document = QTextDocument()
    if box.get("html"):
        document.setHtml(box["html"])
    cursor = QTextCursor(document)
    if text is not None:
        probe = QTextCursor(document)
        probe.setPosition(min(1, max(0, document.characterCount() - 1)))
        base = probe.charFormat()
        if not box.get("html"):
            base = QTextCharFormat()
            base.setFontFamilies([box.get("font_family") or "Inter 18pt"])
            base.setFontPointSize(float(box.get("font_size") or DEFAULT_FONT_SIZE))
            base.setForeground(QColor(box.get("font_color") or "#000000"))
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(str(text), base)
    changes = QTextCharFormat()
    if family is not None:
        changes.setFontFamilies([family])
    if size is not None:
        changes.setFontPointSize(float(size))
    if color is not None:
        changes.setForeground(QColor(color))
    if bold is not None:
        changes.setFontWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    if italic is not None:
        changes.setFontItalic(bool(italic))
    if underline is not None:
        changes.setFontUnderline(bool(underline))
    cursor = QTextCursor(document)
    cursor.select(QTextCursor.SelectionType.Document)
    cursor.mergeCharFormat(changes)
    return document.toHtml()


def _fit_text_height(box: dict) -> float:
    from core.text_layout import build_document, resolve_rich_text
    content = box.get("html", "")
    if box.get("flow"):
        # Altura de partida: a do texto de exemplo que o editor mostra na caixa.
        content = resolve_rich_text(box, {FIELD: sample_text()}) or content
    document = build_document(box, content)
    document.setTextWidth(max(1.0, float(box.get("w") or 1)))
    return round(max(1.0, document.size().height()) + 2, 2)


def _leave_text_flow(box: dict) -> None:
    """A caixa volta a ser comum, com o que estava escrito nela antes."""
    if box.get("flow"):
        restore_own_text(box)
    for key in ("flow", "flow_margin_top_mm", "flow_margin_bottom_mm"):
        box.pop(key, None)


def _apply_text_flow(box: dict, op: dict) -> None:
    if "texto_corrido" not in op:
        return
    if not isinstance(op["texto_corrido"], bool):
        raise EditError("invalid_value", "'texto_corrido' deve ser true ou false.")
    if not op["texto_corrido"]:
        _leave_text_flow(box)
        return
    box["flow"] = True
    box.setdefault("flow_margin_top_mm", 20.0)
    box.setdefault("flow_margin_bottom_mm", 20.0)
    use_field(box)


def apply_text_fields(box: dict, op: dict, units: _Units) -> None:
    family = op.get("fonte")
    if family is not None and (not isinstance(family, str) or not family.strip()):
        raise EditError("invalid_value", "'fonte' deve ser o nome de uma família de fonte.")
    size = _number(op, "tamanho", minimum=FONT_SIZE_MIN, maximum=FONT_SIZE_MAX)
    color = _color(op.get("cor"), "cor")
    flags = {}
    for key, name in (("negrito", "bold"), ("italico", "italic"), ("sublinhado", "underline")):
        if key in op:
            if not isinstance(op[key], bool):
                raise EditError("invalid_value", f"'{key}' deve ser true ou false.")
            flags[name] = op[key]
    text = op.get("texto")
    if text is not None and not isinstance(text, str):
        raise EditError("invalid_value", "'texto' deve ser um texto. Use {campo} para dados variáveis.")
    # Antes da formatação: ela vale para o conteúdo que a caixa passa a usar.
    _apply_text_flow(box, op)
    if box.get("flow") and text is not None:
        if text.strip() != MARKER:
            raise EditError("invalid_value", "A caixa do texto corrido é sempre o campo {" + FIELD + "}: não envie "
                            "'texto'. O texto é preenchido nos dados, no campo '" + FIELD + "'.")
        text = None
    if text is not None or family or size or color or flags:
        box["html"] = _rewrite_html(box, text=text, family=family, size=size, color=color, **flags)
        box["rich_text_version"] = 1
    if family:
        box["font_family"] = family
    if size is not None:
        box["font_size"] = clean_size(size)
    if color:
        box["font_color"] = color
    if "alinhamento" in op:
        box["align"] = _choice(op["alinhamento"], ALIGNMENTS, "alinhamento")
    if "vertical" in op:
        box["vertical_align"] = _choice(op["vertical"], VERTICAL, "vertical")
    line_height = _number(op, "entrelinha", minimum=0.5, maximum=5)
    if line_height is not None:
        box["line_height"] = line_height
    indent = _number(op, "recuo_mm", minimum=0, maximum=42.33)
    if indent is not None:
        box["indent_px"] = units.x(indent)
    spacing = _number(op, "espacamento_letras", minimum=LETTER_SPACING_RANGE[0],
                      maximum=LETTER_SPACING_RANGE[1])
    if spacing is not None:
        if spacing:
            box["letter_spacing"] = spacing
        else:
            box.pop("letter_spacing", None)
    paragraph = _number(op, "espaco_paragrafos", minimum=PARAGRAPH_SPACING_RANGE[0],
                        maximum=PARAGRAPH_SPACING_RANGE[1])
    if paragraph is not None:
        if paragraph:
            box["paragraph_spacing"] = paragraph
        else:
            box.pop("paragraph_spacing", None)
    for key, field in (("margem_cima_mm", "flow_margin_top_mm"), ("margem_baixo_mm", "flow_margin_bottom_mm")):
        margin = _number(op, key, minimum=0, maximum=MAX_MARGIN_MM)
        if margin is not None:
            if not box.get("flow"):
                raise EditError("invalid_value", f"'{key}' só vale com texto_corrido: true.")
            box[field] = margin
    if text is not None:
        box["id"] = text.replace("{", "").replace("}", "").strip()[:200]


def _single_flow_box(document: dict, box: dict) -> None:
    """Só uma caixa adaptativa por modelo, como no editor."""
    if not box.get("flow"):
        return
    for page in document.get("pages", []):
        for other in page.get("boxes", []):
            if other is not box and other.get("flow"):
                _leave_text_flow(other)


# ---------------------------------------------------------------------------
# Propriedades comuns
# ---------------------------------------------------------------------------

def _size_keys(collection: str):
    return ("w", "h") if collection == "boxes" else ("width", "height")


def _apply_common(item: dict, collection: str, op: dict, units: _Units) -> None:
    width_key, height_key = _size_keys(collection)
    for key, target, convert in (("x_mm", "x", units.x), ("y_mm", "y", units.y)):
        value = _number(op, key, minimum=-100_000, maximum=100_000)
        if value is not None:
            item[target] = convert(value)
    width = _number(op, "largura_mm", minimum=0.01, maximum=10_000)
    height = _number(op, "altura_mm", minimum=0.01, maximum=10_000)
    if collection == "tables":
        if width is not None or height is not None:
            # O tamanho da tabela é a soma das linhas e colunas.
            edit_tables.resize_layer(item, units.x(width) if width is not None else None,
                                     units.y(height) if height is not None else None)
        width = height = None
    if collection in ("images", "signatures") and item.get("keep_proportion", True) and (
            (width is None) != (height is None)):
        ratio = float(item.get(height_key) or 1) / float(item.get(width_key) or 1)
        if width is not None:
            height = width * ratio * units.sx / units.sy
        else:
            width = height / ratio * units.sy / units.sx
    if width is not None:
        item[width_key] = units.x(width)
    if height is not None:
        item[height_key] = units.y(height)
    if (width is not None or height is not None) and collection != "boxes":
        item["longest_side"] = round(max(float(item[width_key]), float(item[height_key])), 2)
    rotation = _number(op, "rotacao", minimum=-360, maximum=360)
    if rotation is not None:
        item["rotation"] = round(rotation % 360, 2)
    opacity = _number(op, "opacidade", minimum=0, maximum=100)
    if opacity is not None:
        item["opacity"] = round(opacity / 100, 4)
    for key, target in (("visivel", "visible"), ("bloqueado", "locked"),
                        ("manter_proporcao", "keep_proportion")):
        if key in op:
            if not isinstance(op[key], bool):
                raise EditError("invalid_value", f"'{key}' deve ser true ou false.")
            item[target] = op[key]
    if "nome" in op:
        if not isinstance(op["nome"], str):
            raise EditError("invalid_value", "'nome' deve ser um texto.")
        item["custom_name"] = op["nome"].strip()
    if op.get("atras_dos_blocos") is not None:
        item["board_behind"] = _flag(op, "atras_dos_blocos")
    if "sombra" in op:
        item_shadow = _shadow(op["sombra"], item.get("shadow"), units)
        if item_shadow is None:
            item.pop("shadow", None)
        else:
            item["shadow"] = item_shadow
    if "link" in op:
        if collection == "tables":
            raise EditError("unsupported", "Tabelas não têm link.")
        link = op["link"]
        if link in (None, False, ""):
            item["has_link"] = False
        elif isinstance(link, str):
            item["has_link"] = True
            item["link_key"] = link.strip()
        else:
            raise EditError("invalid_value", "'link' deve ser o nome da coluna com o endereço, ou null.")


def _shadow(value, current, units: _Units):
    from core.text_effects import normalize_shadow
    if value in (None, False):
        return None
    if value is True:
        value = {"ativa": True}
    if not isinstance(value, dict):
        raise EditError("invalid_value", "'sombra' deve ser um objeto, true ou null.")
    shadow = normalize_shadow(current or {})
    shadow["enabled"] = value.get("ativa", True) is not False
    color = _color(value.get("cor"), "sombra.cor")
    if color:
        shadow["color"] = color
    opacity = _number(value, "opacidade", minimum=0, maximum=100)
    if opacity is not None:
        shadow["opacity"] = opacity / 100
    light = _number(value, "angulo_luz", minimum=-360, maximum=360)
    if light is not None:
        shadow["angle"] = (180 - light) % 360
    for key, target in (("distancia_mm", "distance"), ("desfoque_mm", "blur"),
                        ("expansao_mm", "spread")):
        number = _number(value, key, minimum=0, maximum=10)
        if number is not None:
            shadow[target] = units.x(number)
    return normalize_shadow(shadow)


def _apply_shape_fields(item: dict, op: dict, units: _Units) -> None:
    color = _color(op.get("cor_preenchimento", op.get("cor")), "cor_preenchimento")
    if color:
        item["fill_color"] = color
    fill_opacity = _number(op, "opacidade_preenchimento", minimum=0, maximum=100)
    if fill_opacity is not None:
        item["fill_opacity"] = fill_opacity / 100
    if "contorno" in op:
        outline = op["contorno"]
        if outline in (None, False):
            item["outline_enabled"] = False
        else:
            if outline is True:
                outline = {}
            if not isinstance(outline, dict):
                raise EditError("invalid_value", "'contorno' deve ser um objeto, true ou null.")
            item["outline_enabled"] = outline.get("ativo", True) is not False
            outline_color = _color(outline.get("cor"), "contorno.cor")
            if outline_color:
                item["outline_color"] = outline_color
            width = _number(outline, "espessura_mm", minimum=0.01, maximum=1000)
            if width is not None:
                item["outline_width"] = units.x(width)
            opacity = _number(outline, "opacidade", minimum=0, maximum=100)
            if opacity is not None:
                item["outline_opacity"] = opacity / 100
            if "posicao" in outline:
                item["outline_position"] = _choice(outline["posicao"], OUTLINE_POSITIONS, "contorno.posicao")
    radius = _number(op, "raio_mm", minimum=0, maximum=1000)
    if radius is not None:
        value = units.x(radius)
        item["corner_radius"] = value
        item["corner_radii"] = {key: value for key in ("top_left", "top_right", "bottom_right", "bottom_left")}
        item["corner_radii_linked"] = True
    if "campo_imagem" in op:
        field = op["campo_imagem"] or ""
        if not isinstance(field, str):
            raise EditError("invalid_value", "'campo_imagem' deve ser o nome da coluna das fotos.")
        item["dynamic_image_field"] = field.strip()
    if "ajuste_imagem" in op:
        fit = {"cobrir": "cover", "conter": "contain", "cover": "cover", "contain": "contain"}
        item["dynamic_image_fit"] = _choice(op["ajuste_imagem"], fit, "ajuste_imagem")


def _image_file(path_value, base_dir: Path | None) -> tuple[str, tuple[int, int]]:
    from PySide6.QtGui import QImageReader
    if not isinstance(path_value, str) or not path_value.strip():
        raise EditError("invalid_value", "Informe 'arquivo' com o caminho da imagem (PNG, JPEG ou SVG).")
    path = Path(path_value).expanduser()
    if not path.is_absolute() and base_dir is not None:
        path = base_dir / path
    path = path.resolve()
    if not path.is_file():
        raise EditError("file_not_found", f"Imagem não encontrada: {path}.")
    if path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".svg"):
        raise EditError("invalid_value", "A imagem deve ser PNG, JPEG ou SVG.")
    size = QImageReader(str(path)).size()
    if not size.isValid() or size.width() <= 0 or size.height() <= 0:
        raise EditError("invalid_value", f"Não foi possível ler a imagem: {path}.")
    return str(path), (size.width(), size.height())


# ---------------------------------------------------------------------------
# Operações
# ---------------------------------------------------------------------------

def new_text_box(document, op, units) -> dict:
    """Caixa de texto pronta, ainda fora da página."""
    layer_id = _next_layer_id(document)
    box = {
        "object_id": f"text:{layer_id}", "layer_id": layer_id, "custom_name": "",
        "id": "", "html": "", "rich_text_version": 1,
        "visible": True, "opacity": 1.0, "locked": False,
        "x": 0.0, "y": 0.0, "w": units.x(60), "h": units.y(10), "rotation": 0.0,
        "font_family": "Inter 18pt", "font_size": DEFAULT_FONT_SIZE, "font_color": "#000000",
        "has_link": False, "link_key": "", "align": "left", "vertical_align": "top",
        "indent_px": 0.0, "line_height": 1.15, "group_id": None, "keep_proportion": False,
        "z_value": 0.0,
    }
    if not isinstance(op.get("texto"), str) and op.get("texto_corrido") is not True:
        raise EditError("invalid_value", "Informe 'texto'. Use {campo} para dados variáveis, "
                        "por exemplo \"{nome}\".")
    apply_text_fields(box, op, units)
    _apply_common(box, "boxes", {k: v for k, v in op.items() if k != "altura_mm"}, units)
    if op.get("altura_mm") is not None:
        box["h"] = units.y(_number(op, "altura_mm", minimum=0.01, maximum=10_000))
    else:
        box["h"] = _fit_text_height(box)
    return box


def _placed(document, page, collection, item, op, units) -> dict:
    """Aplica as posições relativas do pedido e devolve onde a camada ficou."""
    if not edit_layout.place(document, page, collection, item, op, units):
        return {}
    return {"x_mm": round(float(item["x"]) / units.sx, 2), "y_mm": round(float(item["y"]) / units.sy, 2)}


def _refuse_board_fields(page, item) -> None:
    if page.get("page_id") == "organogram" and (
            _placeholders(_plain_from_html(item.get("html", ""))) or item.get("dynamic_image_field")):
        raise EditError("unsupported", "O quadro não recebe dados da tabela: {campo} e campo_imagem só valem no "
                        "cartão (pagina 'frente').")


def _op_add_text(document, op, units, context):
    page = _page(document, op.get("pagina"))
    box = new_text_box(document, op, units)
    _refuse_board_fields(page, box)
    page["boxes"].append(box)
    _single_flow_box(document, box)
    _insert_layer(page, box["object_id"])
    return {"criado": box["object_id"], "altura_mm": round(box["h"] / units.sy, 2),
            **_placed(document, page, "boxes", box, op, units)}


def _op_add_shape(document, op, units, context):
    page = _page(document, op.get("pagina"))
    shape_type = _choice(op.get("forma", "retangulo"), SHAPES, "forma")
    layer_id = _next_layer_id(document)
    shape = {
        "object_id": f"shape:{layer_id}", "layer_id": layer_id, "custom_name": "",
        "shape_type": shape_type, "x": 0.0, "y": 0.0, "width": units.x(40), "height": units.y(20),
        "rotation": 0.0, "z_value": 0.0, "visible": True, "opacity": 1.0, "locked": False,
        "keep_proportion": False, "is_document_background": False,
        "fill_color": "#d9d9d9", "fill_opacity": 1.0,
        "outline_enabled": False, "outline_color": "#000000", "outline_opacity": 1.0,
        "outline_width": units.x(0.2), "outline_position": "center", "outline_join": "miter",
        "corner_radius": 0.0,
        "corner_radii": {"top_left": 0.0, "top_right": 0.0, "bottom_right": 0.0, "bottom_left": 0.0},
        "corner_radii_linked": True, "dynamic_image_field": "", "dynamic_image_fit": "cover",
        "group_id": None, "has_link": False, "link_key": "", "mask_group_id": None,
        "mask_order": 0, "mask_shape_id": None,
    }
    if shape_type == "line":
        shape["line_body"] = True
        shape["height"] = units.y(0.75)
    _apply_common(shape, "shapes", op, units)
    _apply_shape_fields(shape, op, units)
    shape["longest_side"] = round(max(shape["width"], shape["height"]), 2)
    _refuse_board_fields(page, shape)
    page["shapes"].append(shape)
    _insert_layer(page, shape["object_id"])
    return {"criado": shape["object_id"], **_placed(document, page, "shapes", shape, op, units)}


def _op_add_image(document, op, units, context):
    page = _page(document, op.get("pagina"))
    path, (width_px, height_px) = _image_file(op.get("arquivo"), context["base_dir"])
    layer_id = _next_layer_id(document)
    natural_w = width_px * units.sx * 25.4 / DPI
    natural_h = height_px * units.sy * 25.4 / DPI
    image = {
        "object_id": f"image:{layer_id}", "layer_id": layer_id, "custom_name": Path(path).stem,
        "path": path, "visible": True, "opacity": 1.0, "locked": False,
        "x": 0.0, "y": 0.0, "width": round(natural_w, 2), "height": round(natural_h, 2),
        "longest_side": round(max(natural_w, natural_h), 2), "rotation": 0.0,
        "has_link": False, "link_key": "", "group_id": None, "keep_proportion": True,
        "z_value": 0.0, "mask_shape_id": None, "mask_order": 0,
    }
    _apply_common(image, "images", {k: v for k, v in op.items() if k != "arquivo"}, units)
    page["images"].append(image)
    _insert_layer(page, image["object_id"])
    context["new_files"].append(path)
    return {"criado": image["object_id"], **_placed(document, page, "images", image, op, units)}


def _op_change(document, op, units, context):
    page, collection, item = _find(document, op.get("alvo"), op.get("pagina"))
    if collection == "boxes":
        apply_text_fields(item, op, units)
        _single_flow_box(document, item)
        _apply_common(item, collection, op, units)
        if op.get("ajustar_altura") is True:
            item["h"] = _fit_text_height(item)
    else:
        text_only = {"texto", "fonte", "tamanho", "negrito", "italico", "sublinhado",
                     "alinhamento", "vertical", "entrelinha", "recuo_mm", "espacamento_letras",
                     "espaco_paragrafos", "texto_corrido", "margem_cima_mm", "margem_baixo_mm"}
        misplaced = sorted(text_only & set(op))
        if misplaced:
            raise EditError("invalid_value", f"{', '.join(misplaced)} só valem para camadas de texto.")
        _apply_common(item, collection, op, units)
        if collection == "shapes":
            _apply_shape_fields(item, op, units)
        if "arquivo" in op:
            if collection != "images":
                raise EditError("invalid_value", "'arquivo' só vale para imagens.")
            path, _size = _image_file(op["arquivo"], context["base_dir"])
            item["path"] = path
            context["new_files"].append(path)
    _refuse_board_fields(page, item)
    return {"alterado": _item_id(item), **_placed(document, page, collection, item, op, units)}


def _op_remove(document, op, units, context):
    sheet_background = _sheet_background(document)
    page, collection, item = _find(document, op.get("alvo"), op.get("pagina"))
    object_id = _item_id(item)
    page[collection].remove(item)
    masked = [image for image in page.get("images", []) if image.get("mask_shape_id") == object_id]
    for image in masked:
        page["images"].remove(image)
    removed = {object_id, *(_item_id(image) for image in masked)}
    page["layer_order"] = [value for value in page.get("layer_order", []) if value not in removed]
    _renumber(page)
    _keep_sheet_background(document, sheet_background)
    return {"removido": sorted(removed)}


def _op_duplicate(document, op, units, context):
    page, collection, item = _find(document, op.get("alvo"), op.get("pagina"))
    if collection == "signatures":
        raise EditError("unsupported", "Duplique assinaturas pela interface.")
    layer_id = _next_layer_id(document)
    if collection == "tables":
        from core.table_model import duplicate_table
        copy_item = duplicate_table(item, name=item["custom_name"] + " (cópia)")
        copy_item["layer_id"] = layer_id
    else:
        copy_item = deepcopy(item)
        prefix = _item_id(item).split(":")[0]
        copy_item["layer_id"] = layer_id
        copy_item["object_id"] = f"{prefix}:{layer_id}"
        copy_item["custom_name"] = (item.get("custom_name") or item.get("id") or prefix) + " (cópia)"
    # Com posição relativa ("abaixo_de"), o outro eixo continua o do original.
    step = 0 if any(op.get(key) is not None for key in edit_layout.RELATIVE_KEYS) else 5
    copy_item["x"] = round(float(item.get("x", 0)) + units.x(_number(op, "dx_mm", default=step)), 2)
    copy_item["y"] = round(float(item.get("y", 0)) + units.y(_number(op, "dy_mm", default=step)), 2)
    if op.get("nome"):
        copy_item["custom_name"] = str(op["nome"])
    page[collection].append(copy_item)
    _insert_layer(page, copy_item["object_id"], above=_item_id(item))
    return {"criado": copy_item["object_id"], **_placed(document, page, collection, copy_item, op, units)}


def _op_order(document, op, units, context):
    sheet_background = _sheet_background(document)
    page, _collection, item = _find(document, op.get("alvo"), op.get("pagina"))
    move = op.get("para")
    if move not in ORDER_MOVES:
        raise EditError("invalid_value", f"'para' deve ser um de: {', '.join(ORDER_MOVES)}.")
    order = page["layer_order"]
    object_id = _item_id(item)
    if object_id not in order:
        raise EditError("unsupported", "Esta camada não participa da ordem de camadas.")
    background = [value for value in order if value.startswith("shape:")
                  and any(shape.get("is_document_background") and shape["object_id"] == value
                          for shape in page.get("shapes", []))]
    index = order.index(object_id)
    order.remove(object_id)
    floor = len([value for value in order if value in background])
    if move == "frente":
        order.append(object_id)
    elif move in ("tras", "trás"):
        order.insert(floor, object_id)
    elif move == "subir":
        order.insert(min(len(order), index + 1), object_id)
    else:
        order.insert(max(floor, index - 1), object_id)
    _renumber(page)
    # Nos textos longos, a ordem muda dentro do fundo ou acima dele; só a
    # régua (fundo_das_folhas) muda o que é fundo.
    _keep_sheet_background(document, sheet_background)
    return {"ordem": list(page["layer_order"])}


def _op_sheet_background(document, op, units, context):
    from core.model_types import allows_text_flow, model_type
    if not allows_text_flow(model_type(document)):
        raise EditError("unsupported", "O fundo das folhas só existe nos modelos de textos longos.")
    page = document["pages"][0]
    order = page.get("layer_order", [])
    if op.get("nenhum") is True:
        if op.get("alvo") is not None:
            raise EditError("invalid_value", "Use 'alvo' ou 'nenhum', não os dois.")
        document[SHEET_BACKGROUND_KEY] = ""
        return {"fundo_das_folhas": []}
    _page_, _collection, item = _find(document, op.get("alvo"), "frente")
    object_id = _item_id(item)
    if item.get("mask_shape_id"):
        raise EditError("invalid_target", "Imagens de uma máscara acompanham a forma: use a forma como alvo.")
    if object_id not in order:
        raise EditError("unsupported", "Esta camada não participa da ordem de camadas.")
    box = flow_box_of(page)
    if box is not None and _item_id(box) in order[:order.index(object_id) + 1]:
        raise EditError("invalid_target", "A caixa do texto corrido não pode ficar no fundo das folhas: "
                        "escolha uma camada abaixo dela.")
    document[SHEET_BACKGROUND_KEY] = object_id
    return {"fundo_das_folhas": _sheet_background(document)}


def _op_document(document, op, units, context):
    result = {}
    if "nome" in op:
        if not isinstance(op["nome"], str) or not op["nome"].strip():
            raise EditError("invalid_value", "'nome' deve ser um texto.")
        document["name"] = op["nome"].strip()
        result["nome"] = document["name"]
    width = _number(op, "largura_mm", minimum=5, maximum=10_000)
    height = _number(op, "altura_mm", minimum=5, maximum=10_000)
    if width is not None or height is not None:
        width = width or float(document["target_w_mm"])
        height = height or float(document["target_h_mm"])
        canvas_w, canvas_h = round(width * DPI / 25.4), round(height * DPI / 25.4)
        document["target_w_mm"], document["target_h_mm"] = width, height
        document["canvas_size"] = {"w": canvas_w, "h": canvas_h}
        document["doc_aspect_ratio"] = width / height
        document["document_size_preset"] = "custom"
        for group in (document.get("organogram") or {}).get("groups", []):
            # O cartão dos blocos acompanha a proporção da folha, como no editor.
            group["card_h"] = group["card_w"] * canvas_h / canvas_w
        for page in document["pages"]:
            for shape in page.get("shapes", []):
                if shape.get("is_document_background"):
                    shape.update(width=float(canvas_w), height=float(canvas_h),
                                 longest_side=float(max(canvas_w, canvas_h)))
        result["tamanho_mm"] = [width, height]
    color = _color(op.get("cor_fundo"), "cor_fundo")
    if color:
        page = _page(document, op.get("pagina"))
        for shape in page.get("shapes", []):
            if shape.get("is_document_background"):
                shape["fill_color"] = color
        result["cor_fundo"] = color
    return result


def _op_output(document, op, units, context):
    result = {}
    if "formato" in op:
        mode = _choice(op["formato"], EXPORT_MODES, "formato")
        # Mesmas chaves gravadas pela janela principal ao trocar o formato.
        document["last_export_mode"] = mode
        document["last_export_format"] = mode.upper() if mode in ("png", "jpeg") else "PDF"
        document["last_single_pdf"] = mode == "pdf_grouped"
        result["formato"] = mode
    if "padrao_nome" in op:
        if not isinstance(op["padrao_nome"], str) or not op["padrao_nome"].strip():
            raise EditError("invalid_value", "'padrao_nome' deve ser um texto, por exemplo \"{nome}\".")
        document["output_suffix"] = op["padrao_nome"].strip()
        result["padrao_nome"] = document["output_suffix"]
    for key, target in (("imposicao", "imposition_settings"), ("ladrilhos", "tiling_settings")):
        if key in op:
            value = op[key]
            if value is None:
                document.pop(target, None)
            elif isinstance(value, dict):
                merged = dict(document.get(target) or {})
                merged.update(value)
                document[target] = merged
            else:
                raise EditError("invalid_value", f"'{key}' deve ser um objeto (ver 'documento').")
            result[key] = document.get(target)
    if "etiquetas" in op:
        result["etiquetas"] = edit_labels.apply_labels(document, op["etiquetas"])
    return result


def _op_back(document, op, units, context):
    action = op.get("acao")
    if action == "adicionar":
        updated = add_blank_back_page(document)
    elif action == "remover":
        updated = remove_model_page(document, "back")
    else:
        raise EditError("invalid_value", "'acao' deve ser 'adicionar' ou 'remover'.")
    document.clear()
    document.update(updated)
    return {"paginas": [page["page_id"] for page in document["pages"]]}


def _op_guide(document, op, units, context):
    page = _page(document, op.get("pagina"))
    vertical = op.get("orientacao") in ("vertical", "v")
    position = _number(op, "posicao_mm", minimum=-10_000, maximum=10_000)
    if position is None:
        raise EditError("invalid_value", "Informe 'posicao_mm' e 'orientacao' (vertical ou horizontal).")
    page.setdefault("guidelines", []).append(
        {"pos": units.x(position) if vertical else units.y(position), "vertical": vertical, "visible": True})
    return {"guias": len(page["guidelines"])}


def _op_raw(document, op, units, context):
    """Escape para especialistas: grava campos internos da camada sem conversão."""
    page, collection, item = _find(document, op.get("alvo"), op.get("pagina"))
    fields = op.get("campos")
    if not isinstance(fields, dict) or not fields:
        raise EditError("invalid_value", "'campos' deve ser um objeto com chaves internas da camada.")
    protected = {"object_id", "layer_id", "signature_id", "is_document_background"}
    blocked = sorted(protected & set(fields))
    if blocked:
        raise EditError("invalid_value", f"Campos de identidade não podem ser alterados: {', '.join(blocked)}.")
    item.update(deepcopy(fields))
    return {"alterado": _item_id(item)}


OPERATIONS = {
    "adicionar_texto": _op_add_text,
    "adicionar_forma": _op_add_shape,
    "adicionar_imagem": _op_add_image,
    "alterar": _op_change,
    "remover": _op_remove,
    "duplicar": _op_duplicate,
    "ordem": _op_order,
    "documento": _op_document,
    "saida": _op_output,
    "verso": _op_back,
    "guia": _op_guide,
    "campos_internos": _op_raw,
    "fundo_das_folhas": _op_sheet_background,
    **edit_layout.OPERATIONS,
    **edit_tables.OPERATIONS,
    **edit_board.OPERATIONS,
}

OPERATION_HELP = {
    "adicionar_texto": "texto (obrigatório, menos com texto_corrido; {campo} para dados), x_mm, y_mm, largura_mm, altura_mm "
                       "(sem ela, ajusta ao texto), fonte, tamanho (pt de verdade, como no Word; aceita decimais, ex.: 12.5), cor, negrito, italico, sublinhado, "
                       "alinhamento (esquerda|centro|direita|justificado), vertical (topo|meio|base), "
                       "entrelinha, recuo_mm, espacamento_letras (%), espaco_paragrafos (linhas), "
                       "texto_corrido (true: a caixa é o campo {texto_longo}, sem 'texto'; o texto vem dos dados, "
                       "continua em novas folhas, e o que está abaixo da caixa acompanha o fim dele; só uma caixa "
                       "por modelo de uma página), margem_cima_mm e "
                       "margem_baixo_mm (das folhas, com texto_corrido), rotacao, opacidade (%), nome, sombra, link, pagina",
    "adicionar_forma": "forma (retangulo|elipse|linha), x_mm, y_mm, largura_mm, altura_mm, cor_preenchimento, "
                       "opacidade_preenchimento (%), contorno {cor, espessura_mm, opacidade, posicao}, raio_mm, "
                       "campo_imagem (coluna das fotos), ajuste_imagem (cobrir|conter), rotacao, opacidade, nome, sombra",
    "adicionar_imagem": "arquivo (PNG/JPEG/SVG), x_mm, y_mm, largura_mm ou altura_mm (mantém a proporção), "
                        "rotacao, opacidade, nome, sombra, link",
    "alterar": "alvo (id ou nome) e qualquer campo de adicionar_*; ajustar_altura: true refaz a altura do texto; "
               "visivel, bloqueado, manter_proporcao; arquivo troca a imagem",
    "remover": "alvo",
    "duplicar": "alvo, nome, dx_mm, dy_mm (padrão 5 mm) ou a posição relativa de 'posicionar'",
    "ordem": "alvo, para (frente|tras|subir|descer)",
    "documento": "nome, largura_mm, altura_mm, cor_fundo",
    "saida": "formato (png|jpeg|pdf|pdf-agrupado), padrao_nome, imposicao {…}, ladrilhos {…}, "
             "etiquetas {…}: " + edit_labels.HELP,
    "verso": "acao (adicionar|remover)",
    "guia": "orientacao (vertical|horizontal), posicao_mm",
    "campos_internos": "alvo, campos {chave interna: valor} — sem conversão de unidades (avançado)",
    "fundo_das_folhas": "textos longos: alvo (a camada mais alta do fundo; ela e as de baixo se repetem "
                        "em todas as folhas, no mesmo lugar) ou nenhum: true (só o plano de fundo)",
    **edit_layout.OPERATION_HELP,
    **edit_tables.OPERATION_HELP,
    **edit_board.OPERATION_HELP,
}

_COMMON_KEYS = ("pagina", "nome", "x_mm", "y_mm", "largura_mm", "altura_mm", "rotacao", "opacidade", "visivel",
                "bloqueado", "manter_proporcao", "sombra", "link", "atras_dos_blocos", *edit_layout.RELATIVE_KEYS)
_TEXT_KEYS = ("texto", "fonte", "tamanho", "cor", "negrito", "italico", "sublinhado", "alinhamento", "vertical",
              "entrelinha", "recuo_mm", "espacamento_letras", "espaco_paragrafos", "texto_corrido",
              "margem_cima_mm", "margem_baixo_mm")
_SHAPE_KEYS = ("forma", "cor", "cor_preenchimento", "opacidade_preenchimento", "contorno", "raio_mm",
               "campo_imagem", "ajuste_imagem")
OPERATION_KEYS = {
    "adicionar_texto": (*_COMMON_KEYS, *_TEXT_KEYS),
    "adicionar_forma": (*_COMMON_KEYS, *_SHAPE_KEYS),
    "adicionar_imagem": (*_COMMON_KEYS, "arquivo"),
    "alterar": (*_COMMON_KEYS, *_TEXT_KEYS, *(key for key in _SHAPE_KEYS if key != "forma"), "alvo", "arquivo",
                "ajustar_altura"),
    "remover": ("alvo", "pagina"),
    "duplicar": ("alvo", "pagina", "nome", "dx_mm", "dy_mm", *edit_layout.RELATIVE_KEYS),
    "ordem": ("alvo", "pagina", "para"),
    "documento": ("nome", "largura_mm", "altura_mm", "cor_fundo", "pagina"),
    "saida": ("formato", "padrao_nome", "imposicao", "ladrilhos", "etiquetas"),
    "verso": ("acao",),
    "guia": ("orientacao", "posicao_mm", "pagina"),
    "campos_internos": ("alvo", "campos", "pagina"),
    "fundo_das_folhas": ("alvo", "nenhum"),
    **edit_layout.KEYS, **edit_tables.KEYS, **edit_board.KEYS,
}


def _units_for(document, op) -> _Units:
    page = op.get("pagina")
    on_board = PAGES.get(page.casefold() if isinstance(page, str) else page) == "organogram"
    return _Units.board() if on_board or op["op"] in edit_board.OPERATIONS else _Units(document)


def apply_operations(document: dict, operations, *, base_dir: Path | None = None):
    """Aplica as operações e devolve (documento validado, relatório, arquivos novos)."""
    if isinstance(operations, dict):
        operations = operations.get("operacoes", operations.get("ops", [operations]))
    if not isinstance(operations, list) or not operations:
        raise EditError("invalid_operations", "Informe uma lista de operações, por exemplo "
                        "[{\"op\": \"alterar\", \"alvo\": \"text:2\", \"texto\": \"{nome}\"}].")
    try:
        working = normalize_model_document(document)
    except ModelDocumentError as error:
        raise EditError("invalid_document", str(error)) from error
    working.pop("__source_schema_version", None)
    # O tipo fica gravado antes das operações: elas não podem trocá-lo
    # (texto corrido só em textos longos, verso só em cartões).
    from core.model_types import TYPE_KEY, model_type
    working.setdefault(TYPE_KEY, model_type(working))
    context = {"base_dir": base_dir, "new_files": []}
    report = []
    for index, op in enumerate(operations):
        if not isinstance(op, dict) or op.get("op") not in OPERATIONS:
            raise EditError("invalid_operation",
                            f"Operação {index + 1}: 'op' deve ser um de {', '.join(OPERATIONS)}.", index=index)
        units = _units_for(working, op)
        try:
            result = OPERATIONS[op["op"]](working, op, units, context)
            for page in _all_pages(working):
                _refresh_page_fields(page)
        except EditError as error:
            error.index = index
            error.message = f"Operação {index + 1} ({op['op']}): {error.message}"
            raise
        except (ModelDocumentError, KeyError, TypeError, ValueError) as error:
            raise EditError("invalid_operation", f"Operação {index + 1} ({op['op']}): {error}",
                            index=index) from error
        entry = {"op": op["op"], **result}
        unknown = sorted(set(op) - {"op"} - set(OPERATION_KEYS[op["op"]]))
        if unknown:
            # Uma chave escrita errada não muda nada: quem pediu precisa saber.
            entry["chaves_ignoradas"] = unknown
        report.append(entry)
    try:
        validated = normalize_model_document(working)
        validated.pop("__source_schema_version", None)
        persistent_model_document(validated)
    except ModelDocumentError as error:
        raise EditError("invalid_document", f"O resultado não é um modelo válido: {error}") from error
    return validated, report, context["new_files"]
