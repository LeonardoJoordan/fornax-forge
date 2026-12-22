"""Prévia dos piores casos: os registros mais arriscados numa imagem só.

A partir da conferência (``model_check.py``), escolhe as linhas com problemas,
as de texto mais longo e mais curto e as com campos vazios, e desenha todas
lado a lado, com o motivo em cima e as camadas com problema contornadas.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen

from core.data_privacy import mask_row
from core.dynamic_images import dynamic_image_fields
from core.i18n import tr
from core.table_model import table_size

from .model_check import LEVELS, ModelCheck, _identity, _layer_transform

MAX_CASES = 24
MARK_COLOR = "#e02020"


@dataclass
class Case:
    row: int
    reasons: list[str] = field(default_factory=list)
    layers: set = field(default_factory=set)  # camadas com problema nesta linha

    def as_dict(self) -> dict:
        return {"linha": self.row, "motivos": self.reasons, "camadas_com_problema": sorted(self.layers)}


def _short_reason(code) -> str:
    return {
        "texto_nao_cabe": tr("texto não cabe"),
        "texto_cortado": tr("texto cortado"),
        "palavra_partida": tr("palavra partida"),
        "sobreposicao": tr("textos sobrepostos"),
        "fora_da_folha": tr("fora da folha"),
        "tabela_nao_cabe": tr("tabela não cabe"),
        "texto_riscado": tr("texto riscado"),
        "campo_vazio": tr("campo vazio"),
        "linha_vazia": tr("linha vazia"),
        "valor_suspeito": tr("erro de planilha"),
        "foto_vazia": tr("sem foto"),
        "foto_nao_encontrada": tr("foto não encontrada"),
        "foto_ambigua": tr("foto repetida"),
        "foto_ilegivel": tr("foto ilegível"),
        "foto_baixa_resolucao": tr("foto de baixa resolução"),
        "foto_cortada": tr("foto muito cortada"),
    }.get(code, "")


def worst_rows(check: ModelCheck, count: int) -> list[Case]:
    """Até ``count`` linhas, das mais arriscadas para as menos."""
    report = check.report()
    cases: dict[int, Case] = {}

    def add(row, reason):
        if row is None or (row not in cases and len(cases) >= count):
            return
        case = cases.setdefault(row, Case(row))
        if reason and reason not in case.reasons:
            case.reasons.append(reason)

    for level in LEVELS:
        for problem in report.problems:
            if problem.level == level and problem.rows and _short_reason(problem.code):
                add(problem.details.get("pior_linha", problem.rows[0]), _short_reason(problem.code))
    filled = [row for row in check.lengths if check.lengths[row] > 0]
    if filled:
        add(max(filled, key=lambda row: check.lengths[row]), tr("textos mais longos"))
        add(max(filled, key=lambda row: check.usage[row]), tr("caixa mais apertada"))
        add(min(filled, key=lambda row: check.lengths[row]), tr("textos mais curtos"))
        # Sobrando lugar, completa com os próximos textos mais longos.
        for row in sorted(filled, key=lambda row: check.lengths[row], reverse=True):
            if len(cases) >= count:
                break
            if row not in cases:
                add(row, "")
    for number, _plain, _rich in check.rows:
        if len(cases) >= count:
            break
        if number not in cases:
            add(number, "")
    for problem in report.problems:
        for row in problem.rows:
            if row in cases:
                cases[row].layers.update(
                    layer for layer in (problem.layer, problem.details.get("outra_camada")) if layer)
                reason = _short_reason(problem.code)
                if reason and reason not in cases[row].reasons:
                    cases[row].reasons.append(reason)
    return list(cases.values())


def _marks(page, layers):
    """Contornos, nas medidas da página, das camadas com problema."""
    for collection in ("boxes", "images", "shapes", "tables", "signatures"):
        for item in page.template.get(collection, []):
            if _identity(item) not in layers:
                continue
            if collection == "tables":
                width, height = table_size(item)
            else:
                width = float(item.get("w", item.get("width", 0)) or 0)
                height = float(item.get("h", item.get("height", 0)) or 0)
            yield _layer_transform(item, width, height).mapToPolygon(QRectF(0, 0, width, height).toRect())


def _tiles(check, case, side, hidden, image_fields):
    """As faces de um registro, já com os contornos."""
    rich = next(rich for number, _plain, rich in check.rows if number == case.row)
    if hidden:
        rich = mask_row(rich, image_fields)
    tiles = []
    for page in check.pages:
        if page.id == "organogram":
            continue
        image = page.renderer.render_preview_image(rich, side)
        if page.renderer.flow_box is None and case.layers:
            scale = image.width() / page.width
            painter = QPainter(image)
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.scale(scale, scale)
                painter.setPen(QPen(QColor(MARK_COLOR), max(1.5, side / 400) / scale, Qt.PenStyle.DashLine))
                for polygon in _marks(page, case.layers):
                    painter.drawPolygon(polygon)
            finally:
                painter.end()
        tiles.append(image)
    return tiles


def _grid(count, aspect) -> int:
    """Colunas que deixam a imagem perto de 4:3."""
    return min(range(1, count + 1),
               key=lambda columns: abs(math.log(columns * aspect / math.ceil(count / columns) / (4 / 3))))


def worst_cases_image(check: ModelCheck, cases, *, max_side=1600, hidden=False) -> QImage:
    pages = [page for page in check.pages if page.id != "organogram"]
    aspect = sum(page.width / page.height for page in pages)
    columns = _grid(len(cases), aspect)
    lines = math.ceil(len(cases) / columns)
    # Cada registro ocupa uma célula: a legenda em cima e as faces lado a lado.
    side = max(160, int(max_side / max(columns * len(pages), lines)))
    image_fields = set(dynamic_image_fields(check.document))
    rendered = [_tiles(check, case, side, hidden, image_fields) for case in cases]
    gap = max(6, round(max_side / 160))
    font = QFont()
    font.setPixelSize(max(12, round(max_side / 100)))
    font.setBold(True)
    metrics = QFontMetricsF(font)
    caption = math.ceil(metrics.height() * 1.5)
    cell_width = max(sum(tile.width() for tile in tiles) + gap * (len(tiles) - 1) for tiles in rendered)
    cell_height = max(max(tile.height() for tile in tiles) for tiles in rendered) + caption
    sheet = QImage(columns * cell_width + (columns + 1) * gap, lines * cell_height + (lines + 1) * gap,
                   QImage.Format.Format_RGB32)
    if sheet.isNull():
        raise MemoryError("Não foi possível reservar memória para a imagem.")
    sheet.fill(QColor("#d5d8dd"))
    painter = QPainter(sheet)
    try:
        painter.setFont(font)
        for index, (case, tiles) in enumerate(zip(cases, rendered)):
            line, column = divmod(index, columns)
            left = gap + column * (cell_width + gap)
            top = gap + line * (cell_height + gap)
            label = tr("Linha {linha}").format(linha=case.row)
            if case.reasons:
                label += ": " + ", ".join(case.reasons)
            painter.setPen(QColor(MARK_COLOR if case.layers else "#20242c"))
            painter.drawText(QRectF(left, top, cell_width, caption),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                             metrics.elidedText(label, Qt.TextElideMode.ElideRight, cell_width))
            for tile in tiles:
                painter.drawImage(left, top + caption, tile)
                left += tile.width() + gap
    finally:
        painter.end()
    if max(sheet.width(), sheet.height()) > max_side:
        sheet = sheet.scaled(max_side, max_side, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    return sheet
