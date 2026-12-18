"""Tamanho de fonte das caixas de texto em pontos de verdade (1/72 de polegada).

Até o formato 6, o tamanho das caixas de texto era desenhado como se o canvas
tivesse 96 pixels por polegada, mas o canvas tem 300: um "12" saía com 3,84 pt,
e o 12 pt do Word equivalia a 37,5 no programa. As células de tabela já usavam
o ponto de verdade, então o mesmo número dava tamanhos diferentes.

A partir do formato 7, o número é o pt de verdade em todo lugar. Ao abrir um
modelo antigo, os tamanhos das caixas de texto (e os tamanhos e margens de
parágrafo gravados no texto formatado) são multiplicados por 96/300, na
memória: o texto sai idêntico, pixel a pixel. O arquivo só muda quando a
pessoa salva, e o original fica numa cópia (``keep_original_copy``).
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

# Primeiro formato com o tamanho da fonte das caixas em pt de verdade.
POINTS_SCHEMA_VERSION = 7
# Fator que leva um tamanho antigo (desenhado a 96 por polegada num canvas de
# 300) ao pt de verdade: 38 antigo = 12,16 pt.
LEGACY_POINT_SCALE = 96 / 300
# Tamanho de uma caixa de texto nova (decisão do usuário: o padrão dos
# documentos). Antes era 16 na escala antiga, cerca de 5 pt.
DEFAULT_FONT_SIZE = 12.0
# Limites do campo. O mínimo acomoda modelos antigos convertidos (1 antigo
# vira 0,32 pt); o máximo é o de antes.
FONT_SIZE_MIN = 0.25
FONT_SIZE_MAX = 999.0
FONT_SIZE_DECIMALS = 2
FONT_SIZE_STEP = 0.5
# Cópia do arquivo de antes da conversão, feita no primeiro salvamento. Não
# termina em .fornax, para não aparecer na biblioteca, e nunca é sobrescrita.
ORIGINAL_COPY_SUFFIX = ".antes-1.4.bak"

_STYLE_RE = re.compile(r'(\bstyle\s*=\s*)(["\'])(.*?)\2', re.IGNORECASE | re.DOTALL)
_FONT_SIZE_RE = re.compile(r"(font-size\s*:\s*)(\d+(?:\.\d+)?)(pt)", re.IGNORECASE)
# A 300 por polegada, o Qt multiplica as margens de parágrafo dadas em px.
_MARGIN_RE = re.compile(r"(margin(?:-(?:top|bottom|left|right))?\s*:)([^;\"']*)", re.IGNORECASE)
_PX_RE = re.compile(r"(-?\d+(?:\.\d+)?)(px)", re.IGNORECASE)


def clean_size(value) -> float:
    """Tamanho com no máximo quatro casas, sem resíduo de ponto flutuante."""
    rounded = round(float(value), 4)
    return float(int(rounded)) if rounded == int(rounded) else rounded


def format_size(value) -> str:
    """Tamanho para exibir: 12, 12,5 ou 12,16 (sem zeros sobrando)."""
    text = f"{round(float(value), FONT_SIZE_DECIMALS):.{FONT_SIZE_DECIMALS}f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _scale_number(match, factor):
    return f"{match.group(1)}{clean_size(float(match.group(2)) * factor):g}{match.group(3)}"


def scale_html_points(html: str, factor: float = LEGACY_POINT_SCALE) -> str:
    """Converte, dentro dos atributos ``style``, tamanhos em pt e margens em px."""
    if not isinstance(html, str) or not html:
        return html

    def style(match):
        content = _FONT_SIZE_RE.sub(lambda m: _scale_number(m, factor), match.group(3))
        content = _MARGIN_RE.sub(
            lambda m: m.group(1) + _PX_RE.sub(
                lambda px: f"{clean_size(float(px.group(1)) * factor):g}{px.group(2)}", m.group(2)),
            content)
        return f"{match.group(1)}{match.group(2)}{content}{match.group(2)}"

    return _STYLE_RE.sub(style, html)


def _text_pages(document: dict):
    yield from document.get("pages") or []
    if isinstance(document.get("organogram"), dict):
        yield document["organogram"]


def upgrade_text_points(document: dict) -> None:
    """Leva as caixas de texto de um documento antigo ao pt de verdade.

    Altera ``document`` no lugar. As tabelas não mudam: já usavam o pt de
    verdade. Uma caixa sem tamanho usava 16 na escala antiga.
    """
    for page in _text_pages(document):
        if not isinstance(page, dict):
            continue
        for box in page.get("boxes") or []:
            if not isinstance(box, dict):
                continue
            size = box.get("font_size", 16)
            if isinstance(size, (int, float)) and not isinstance(size, bool):
                box["font_size"] = clean_size(size * LEGACY_POINT_SCALE)
            if isinstance(box.get("html"), str):
                box["html"] = scale_html_points(box["html"])
    document["schema_version"] = POINTS_SCHEMA_VERSION


def original_copy_path(path: str | Path) -> Path:
    path = Path(path)
    return path.with_name(path.name + ORIGINAL_COPY_SUFFIX)


def keep_original_copy(path: str | Path, source_schema_version) -> Path | None:
    """Guarda o arquivo de antes da conversão, uma vez, antes de regravá-lo.

    Só age quando o arquivo existe, veio de um formato anterior ao 7 e ainda
    não tem a cópia. Copia os bytes como estão: um modelo protegido continua
    protegido na cópia.
    """
    if not isinstance(source_schema_version, int) or source_schema_version >= POINTS_SCHEMA_VERSION:
        return None
    path = Path(path)
    copy = original_copy_path(path)
    if not path.is_file() or copy.exists():
        return None
    temporary = copy.with_name("." + copy.name + ".tmp")
    shutil.copy2(path, temporary)
    temporary.replace(copy)
    return copy
