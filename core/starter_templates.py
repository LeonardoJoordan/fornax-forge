"""Catálogo local de pontos de partida; cada escolha cria uma cópia editável."""
from copy import deepcopy
from dataclasses import dataclass
import json
import math
from html import escape
from pathlib import Path

from core.i18n import tr
from core.resources import PROJECT_ROOT
from core.model_document import (normalize_model_document, ModelValidationError, iter_page_asset_paths,
                                 _blank_page, CURRENT_SCHEMA_VERSION, DEFAULT_NEW_MODEL_SIZE_MM)
from core.model_types import CARDS, LONG_TEXT, ORGANOGRAM, MODEL_TYPES, with_model_type
from core.organogram import add_organogram, new_group, group_rect, UNITS_PER_MM
from core.board_borders import bordered_group_bounds
from core.starter_texts import localize_starter
from core.text_units import DEFAULT_FONT_SIZE, LEGACY_POINT_SCALE, clean_size

TEMPLATES_DIR = PROJECT_ROOT / "assets" / "templates"


@dataclass(frozen=True)
class StarterTemplate:
    id: str
    kind: str
    title: str
    description: str
    path: Path
    configurable_grid: bool = False
    model_type: str | None = None


def starter_catalog(kind, *, directory=None, model_type=None):
    """Exemplos de um catálogo; com model_type, só os modelos daquele tipo."""
    directory = Path(directory or TEMPLATES_DIR).resolve()
    source = json.loads((directory / "catalog.json").read_text(encoding="utf-8"))
    result, ids = [], set()
    for entry in source["templates"]:
        if entry["kind"] != kind:
            continue
        path = (directory / entry["file"]).resolve()
        if not path.is_relative_to(directory) or entry["id"] in ids:
            raise ModelValidationError(tr("Entrada inválida no catálogo de exemplos."))
        ids.add(entry["id"])
        entry_type = entry.get("model_type", CARDS) if kind == "model" else None
        if entry_type is not None and entry_type not in MODEL_TYPES:
            raise ModelValidationError(tr("Entrada inválida no catálogo de exemplos."))
        if model_type is not None and entry_type != model_type:
            continue
        result.append(StarterTemplate(entry["id"], kind, entry["title"], entry["description"], path,
                                      entry.get("configurable_grid", False), entry_type))
    return tuple(result)


# Novos modelos em branco. As medidas ficam em mm; o canvas trabalha a 300 DPI.
LONG_TEXT_PAGE_MM = (210.0, 297.0)
ORGANOGRAM_CARD_MM = (90.0, 130.0)
_DPI = 300


def _px(mm):
    return round(float(mm) * _DPI / 25.4, 2)


def _blank_long_text_box():
    """Caixa adaptativa de exemplo: texto fixo, sem campos (quem cria os campos é a pessoa)."""
    from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor, QTextDocument
    from core.ui_font import DOCUMENT_FONT_FAMILY
    text = QTextDocument()
    style = QTextCharFormat()
    style.setFontFamilies([DOCUMENT_FONT_FAMILY])
    style.setFontPointSize(DEFAULT_FONT_SIZE)
    style.setForeground(QColor("#000000"))
    QTextCursor(text).insertText(tr("Escreva aqui o texto do documento."), style)
    return {
        "object_id": "text:1", "layer_id": 1, "custom_name": tr("Texto do documento"),
        "id": "", "html": text.toHtml(), "rich_text_version": 1,
        "visible": True, "opacity": 1.0, "locked": False,
        "x": _px(25), "y": _px(40), "w": _px(160), "h": _px(30), "rotation": 0.0,
        "font_family": DOCUMENT_FONT_FAMILY, "font_size": DEFAULT_FONT_SIZE, "font_color": "#000000",
        "has_link": False, "link_key": "", "align": "justify", "vertical_align": "top",
        "indent_px": 0.0, "line_height": 1.5, "group_id": None, "keep_proportion": False,
        "z_value": 0.0, "paragraph_spacing": 0.5,
        "flow": True, "flow_margin_top_mm": 25.0, "flow_margin_bottom_mm": 25.0,
    }


def blank_model_document(kind, *, name=""):
    """Documento em branco do tipo escolhido, já marcado com o tipo."""
    if kind not in MODEL_TYPES:
        raise ValueError(tr("Tipo de modelo desconhecido: {tipo!r}.").format(tipo=kind))
    width, height = {LONG_TEXT: LONG_TEXT_PAGE_MM, ORGANOGRAM: ORGANOGRAM_CARD_MM}.get(
        kind, DEFAULT_NEW_MODEL_SIZE_MM)
    document = {
        "schema_version": CURRENT_SCHEMA_VERSION, "name": name,
        "canvas_size": {"w": round(width * _DPI / 25.4), "h": round(height * _DPI / 25.4)},
        "target_w_mm": float(width), "target_h_mm": float(height),
        "doc_aspect_ratio": width / height, "doc_proportion_locked": False,
        "document_size_preset": "custom", "guidelines_visible": True, "guidelines_locked": False,
        "placeholders": [],
    }
    document["pages"] = [_blank_page(document, "front")]
    if kind == LONG_TEXT:
        box = _blank_long_text_box()
        document["pages"][0]["boxes"].append(box)
        document["pages"][0]["layer_order"].append(box["object_id"])
    if kind == ORGANOGRAM:
        document = add_organogram(document)
    return normalize_model_document(with_model_type(document, kind))


def _read_document(path):
    if path.suffix.lower() == ".fornax":
        from core.fornax_container import inspect_fornax, open_public_fornax, PUBLIC_MODE
        descriptor = inspect_fornax(path)
        if descriptor.mode != PUBLIC_MODE:
            raise ModelValidationError(tr("Use um exemplo .fornax salvo sem proteção."))
        opened = open_public_fornax(descriptor)
        return opened.document(), opened.asset
    source = json.loads(path.read_text(encoding="utf-8"))
    document = normalize_model_document(source)
    document["__model_dir"] = str(path.parent)
    assets = {reference: (path.parent / reference).read_bytes()
              for _page, _kind, reference in iter_page_asset_paths(document)}
    return document, assets.__getitem__ if assets else None


def _ours(template):
    """Só os exemplos do programa são traduzidos; os da pessoa ficam como ela fez."""
    return template.path.is_relative_to(TEMPLATES_DIR)


def model_from_starter(template):
    document, provider = _read_document(template.path)
    if _ours(template):
        document = normalize_model_document(localize_starter(document))
    document["name"] = ""
    # Preferências, origem e credenciais pertencem ao modelo que será criado.
    for key in ("origin_info", "protection_preferences", "imposition_settings", "tiling_settings",
                "last_export_mode", "last_export_format", "last_single_pdf"):
        document.pop(key, None)
    return document, provider


def organogram_from_starter(document, template, *, columns=None, rows=None):
    """Usa apenas a estrutura escolhida e mantém a Página 1 do documento atual."""
    result = add_organogram(document)
    if template is None:
        return result
    if template.path.suffix.lower() == ".fornax":
        source, _provider = _read_document(template.path)
    else:
        source = json.loads(template.path.read_text(encoding="utf-8"))
    if _ours(template):
        source = localize_starter(source)
    if "organogram" in source:
        # Um organograma desenhado no editor pode virar um exemplo. A estrutura
        # reaproveita os grupos/conexões, sem importar o cartão ou seus assets.
        source = normalize_model_document(source)
        board = result["organogram"]
        original = source["organogram"]
        source_canvas, canvas = source["canvas_size"], result["canvas_size"]
        ratio = (canvas["h"] / canvas["w"]) / (source_canvas["h"] / source_canvas["w"])
        board["groups"] = deepcopy(original["groups"])
        board["connections"] = deepcopy(original["connections"])
        board["connector_style"] = deepcopy(original["connector_style"])
        for group in board["groups"]:
            group["y"] *= ratio
            group["gap_y"] *= ratio
            group["card_h"] = group["card_w"] * canvas["h"] / canvas["w"]
        for key in ("grid_mm", "margin_mm"):
            board[key] = original[key]
        return normalize_model_document(result)
    if source.get("preset_version") not in (1, 2):
        raise ModelValidationError(tr("Versão de estrutura de exemplo não reconhecida."))
    board = result["organogram"]
    decorated = source["preset_version"] == 2
    if decorated:
        board["connector_style"] = deepcopy(source["connector_style"])
        board["margin_mm"] = source.get("margin_mm", 10)
    levels, positions, by_name = {}, {}, {}
    for settings in source["groups"]:
        group = new_group(result, columns=columns if template.configurable_grid and columns is not None else settings["columns"],
                          rows=rows if template.configurable_grid and rows is not None else settings["rows"],
                          card_width_mm=source.get("card_width_mm", 50), gap_mm=source.get("gap_mm", 5))
        group["name"] = settings["name"]
        group["order"] = len(board["groups"])
        if decorated:
            group["border"] = deepcopy(settings.get("border", source["border"]))
            for key in ("entry_sides", "exit_sides"):
                if key in settings:
                    group[key] = deepcopy(settings[key])
        level, column = settings["level"], settings["column"]
        if type(level) is not int or not 0 <= level <= 10 or not isinstance(column, (int, float)) or not math.isfinite(column) or abs(column) > 100:
            raise ModelValidationError(tr("Posição de grupo inválida no exemplo."))
        bounds = bordered_group_bounds(group) if decorated else group_rect(group)
        levels[level] = max(levels.get(level, 0), bounds.height())
        positions[group["id"]] = (level, column)
        board["groups"].append(group)
        by_name[group["name"]] = group["id"]
    horizontal_gap = source.get("column_gap_mm", 20) if decorated else 20
    vertical_gap = source.get("level_gap_mm", 20) if decorated else 20
    stride = max(((bordered_group_bounds(group) if decorated else group_rect(group)).width()
                  for group in board["groups"]), default=0) + horizontal_gap * UNITS_PER_MM
    for group in board["groups"]:
        level, column = positions[group["id"]]
        group["x"] = column * stride - group_rect(group).width() / 2
        group["y"] = sum(levels.get(index, 0) + vertical_gap * UNITS_PER_MM for index in range(level))
    board["connections"] = [{"source": by_name[edge["source"]], "target": by_name[edge["target"]]}
                            for edge in source.get("connections", [])]
    if decorated:
        # Usa a mesma ordem de pintura e salvamento dos conectores no editor.
        board["connections"].sort(key=lambda edge: (edge["source"], edge["target"]))
        _add_preset_title(board, source["title"])
    return normalize_model_document(result)


def _add_preset_title(board, title):
    """Título livre acompanha a largura composta, inclusive na grade ajustável."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QFont, QFontMetricsF, QGuiApplication
    from core.ui_font import DOCUMENT_FONT_FAMILY

    bounds = QRectF()
    for group in board["groups"]:
        bounds = bounds.united(bordered_group_bounds(group))
    padding = title.get("padding_mm", 0) * UNITS_PER_MM
    bounds = bounds.adjusted(-padding, 0, padding, 0)
    text = title["text"]
    # Os exemplos de estrutura guardam o tamanho na escala antiga (96 por
    # polegada num canvas de 300); a medida abaixo segue essa escala e o
    # resultado é levado ao pt de verdade (core/text_units.py).
    size = title.get("font_size", 90)
    # A escolha de uma grade estreita não pode deixar um título cortado.
    font = QFont(DOCUMENT_FONT_FAMILY, size, QFont.Weight.Bold)
    width = (QFontMetricsF(font).horizontalAdvance(text) if QGuiApplication.instance()
             else len(text) * size * 1.4)
    size = max(1, min(size, int(size * bounds.width() * 0.95 / max(1, width))))
    size = clean_size(size * LEGACY_POINT_SCALE)
    height = title.get("height_mm", 20) * UNITS_PER_MM
    gap = title.get("gap_mm", 12) * UNITS_PER_MM
    board["boxes"].append({
        "object_id": "text:1", "layer_id": 1,
        "custom_name": tr("Título do quadro"), "id": text,
        "html": f'<p align="center"><b>{escape(text)}</b></p>',
        "font_family": DOCUMENT_FONT_FAMILY, "font_size": size,
        "font_color": "#333333", "align": "center", "vertical_align": "center",
        "line_height": 1.15, "indent_px": 0.0, "rich_text_version": 1,
        "x": round(bounds.left(), 2), "y": round(bounds.top() - gap - height, 2),
        "w": round(bounds.width(), 2), "h": round(height, 2), "rotation": 0.0,
        "visible": True, "locked": False, "opacity": 1.0,
        "keep_proportion": False, "has_link": False, "link_key": f"Link - {tr('Título do quadro')}",
        "board_behind": False, "z_value": 0.0,
    })
    board["layer_order"].append("text:1")
