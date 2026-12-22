"""Descrição estruturada de um modelo, pensada para leitura por pessoas e IAs.

Posições e tamanhos são informados em milímetros, a partir da página do
modelo. Identificadores (``id``) são os mesmos ``object_id`` do documento.
"""

from __future__ import annotations

import re
from html import unescape

from core.dynamic_images import dynamic_image_fields
from core.model_document import adapt_model_page, iter_page_link_items
from features.generator.image_output import export_choices, restored_export_mode
from features.generator.job import model_print_size_mm

from .data_files import model_columns

_COLLECTIONS = (
    ("boxes", "texto"),
    ("images", "imagem"),
    ("shapes", "forma"),
    ("tables", "tabela"),
    ("signatures", "assinatura"),
)
_PLACEHOLDER = re.compile(r"\{([^{}]+)\}")
_ALIGN_NAMES = {"left": "esquerda", "center": "centro", "right": "direita", "justify": "justificado"}
_VERTICAL_NAMES = {"top": "topo", "center": "meio", "bottom": "base"}


def _plain_text(html_text: str, limit: int = 160) -> str:
    without_head = re.sub(r"(?is)<(head|style|script)[^>]*>.*?</\1>", "", html_text or "")
    text = unescape(re.sub(r"<[^>]+>", " ", without_head))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _round(value):
    return None if value is None else round(float(value), 2)


def _layer(item: dict, kind: str, mm_per_px: tuple[float, float]) -> dict:
    sx, sy = mm_per_px
    if kind == "tabela":
        from core.table_model import table_size
        width, height = table_size(item)
    else:
        width = item.get("w", item.get("width"))
        height = item.get("h", item.get("height"))
    layer = {
        "id": item.get("object_id") or item.get("signature_id") or item.get("id"),
        "tipo": kind,
        "nome": item.get("custom_name") or item.get("id") or "",
        "x_mm": _round((item.get("x") or 0) * sx),
        "y_mm": _round((item.get("y") or 0) * sy),
        "largura_mm": _round(width * sx) if width is not None else None,
        "altura_mm": _round(height * sy) if height is not None else None,
        "rotacao": item.get("rotation", 0),
        "visivel": item.get("visible", True),
        "bloqueado": item.get("locked", False),
        "opacidade": round(float(item.get("opacity", 1.0)) * 100, 1),
    }
    if kind == "texto":
        text = _plain_text(item.get("html", ""))
        layer["texto"] = text
        layer["campos"] = list(dict.fromkeys(_PLACEHOLDER.findall(text)))
        layer["fonte"] = item.get("font_family")
        layer["tamanho_fonte"] = item.get("font_size")
        layer["cor"] = item.get("font_color")
        layer["alinhamento"] = _ALIGN_NAMES.get(item.get("align"), item.get("align"))
        layer["vertical"] = _VERTICAL_NAMES.get(item.get("vertical_align"), item.get("vertical_align"))
        layer["entrelinha"] = item.get("line_height")
        if item.get("letter_spacing"):
            layer["espacamento_letras"] = item["letter_spacing"]
        if item.get("paragraph_spacing"):
            layer["espaco_paragrafos"] = item["paragraph_spacing"]
        if item.get("flow"):
            from core.text_flow import margin_mm
            layer["texto_corrido"] = {"margem_cima_mm": margin_mm(item, "flow_margin_top_mm"),
                                      "margem_baixo_mm": margin_mm(item, "flow_margin_bottom_mm")}
        if (item.get("shadow") or {}).get("enabled"):
            layer["sombra"] = True
    if kind == "forma":
        layer["forma"] = item.get("shape_type")
        layer["cor_preenchimento"] = item.get("fill_color")
        if item.get("outline_enabled"):
            layer["contorno"] = {"cor": item.get("outline_color"),
                                 "espessura_mm": _round(float(item.get("outline_width") or 0) * sx)}
        if item.get("dynamic_image_field"):
            layer["campo_imagem"] = item["dynamic_image_field"]
    if kind == "imagem" and item.get("mask_shape_id"):
        layer["mascara"] = item["mask_shape_id"]
    if kind == "tabela":
        from core.table_model import table_fields
        from .edit_tables import describe_cells
        try:
            layer["campos"] = table_fields(item)
            layer["tabela"] = describe_cells(item, mm_per_px)
        except (KeyError, TypeError):
            layer["campos"] = []
    if item.get("has_link"):
        layer["link"] = item.get("link_key")
    return layer


def _sheet_background_layers(template) -> list[str]:
    from core.document_layers import layer_entries
    from core.text_flow import flow_box_of, flow_roles
    roles, _height = flow_roles(template, flow_box_of(template) or {})
    return [key for key, _kind, item in layer_entries(template)
            if roles.get(id(item)) == "background" and not item.get("is_document_background")]


def _page_layers(page, mm_per_px) -> list[dict]:
    """Camadas da página, de trás para a frente."""
    layers = [_layer(item, kind, mm_per_px) for collection, kind in _COLLECTIONS
              for item in page.get(collection, [])]
    order = {object_id: index for index, object_id in enumerate(page.get("layer_order") or [])}
    layers.sort(key=lambda layer: order.get(layer["id"], len(order)))
    return layers


def _describe_organogram(board) -> dict:
    from core.organogram import board_bounds
    from .edit_board import describe_blocks, describe_connector
    bounds = board_bounds(board)
    return {
        "blocos": [group.get("name") for group in board.get("groups", [])],
        "estrutura": describe_blocks(board),
        "conectores": describe_connector(board),
        "margem_mm": board.get("margin_mm"),
        "tamanho_mm": [_round(bounds.width() * 25.4 / 300), _round(bounds.height() * 25.4 / 300)],
        # Textos, formas, imagens e tabelas do quadro (pagina: "quadro").
        "camadas": _page_layers(board, (25.4 / 300, 25.4 / 300)),
    }


def describe_model(model) -> dict:
    from core.model_types import CLI_NAMES, LONG_TEXT, model_type
    document = model.document
    front = adapt_model_page(document, "front")
    width_mm, height_mm = model_print_size_mm(front)
    canvas = front.get("canvas_size", {})
    canvas_w = canvas.get("w") or 1000
    canvas_h = canvas.get("h") or 1000
    mm_per_px = (width_mm / canvas_w, height_mm / canvas_h)

    pages = []
    for page in document.get("pages", []):
        pages.append({"pagina": page.get("page_id"), "camadas": _page_layers(page, mm_per_px)})
    if model_type(document) == LONG_TEXT and pages:
        # Camadas que se repetem em todas as folhas (abaixo da régua).
        pages[0]["fundo_das_folhas"] = _sheet_background_layers(front)

    organogram = document.get("organogram")
    modes = [{"modo": mode, "nome": label} for label, mode, _tip in export_choices()]
    return {
        "modelo": {
            "nome": model.name,
            "caminho": str(model.path),
            "tipo": model.kind,
            "protecao": model.protection,
            "desbloqueado": model.unlocked,
            "aviso": model.notice or None,
        },
        "tipo_de_modelo": CLI_NAMES[model_type(document)],
        "tamanho_mm": [_round(width_mm), _round(height_mm)],
        "tela_px": [canvas_w, canvas_h],
        "paginas": pages,
        "colunas_de_dados": [column.as_dict() for column in model_columns(document)],
        "campos_de_imagem": dynamic_image_fields(document),
        "organograma": None if organogram is None else _describe_organogram(organogram),
        "links": sum(1 for _ in iter_page_link_items(document)),
        "saida": {
            "modo_padrao": restored_export_mode(front),
            "padrao_nome_arquivo": front.get("output_suffix") or "{modelo}",
            "modos": modes,
            "imposicao": document.get("imposition_settings"),
            "ladrilhos": document.get("tiling_settings"),
        },
    }
