"""Modo sem dados pessoais: o assistente de IA trabalha sem ver a tabela.

Com ele ligado, a linha de comando, o servidor MCP e o controle do programa
aberto não devolvem nenhum valor da tabela: só os nomes das colunas, a
quantidade de linhas e o tamanho dos textos. As prévias com dados saem com
letras trocadas ("Maria 12" vira "Xxxxx 00") e sem as fotos. A conferência
continua medindo os valores verdadeiros, aqui no computador, e só conta o que
achou.

Liga-se em Configurações, no programa, ou pela variável de ambiente
``FORNAX_OCULTAR_DADOS=1``. Um pedido pode ligá-lo (``--ocultar-dados``), mas
nunca desligá-lo: quem escolhe é a pessoa, não o assistente.
"""

from __future__ import annotations

import os
import re
from html import escape, unescape

SETTING_KEY = "privacy/hide_table_from_assistants"
ENVIRONMENT_KEY = "FORNAX_OCULTAR_DADOS"
NOTICE = ("Os dados da tabela estão escondidos dos assistentes de IA (Configurações do programa). "
          "Trabalhe com as colunas, os tamanhos e a conferência; os valores não são mostrados.")
_OFF_VALUES = {"", "0", "false", "nao", "não", "no", "off"}
_TAG = re.compile(r"(<[^>]*>)")
_NUMBER = re.compile(r"[-+]?[\d.,\s]*\d[%ºª]?")
_DATE = re.compile(r"\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}")


def table_hidden(settings=None, *, requested=False) -> bool:
    """Se os valores da tabela devem ficar escondidos deste pedido."""
    if requested or os.environ.get(ENVIRONMENT_KEY, "").strip().casefold() not in _OFF_VALUES:
        return True
    if settings is None:
        from core.settings import get_app_settings
        settings = get_app_settings()
    return bool(settings.value(SETTING_KEY, False, type=bool))


def set_table_hidden(settings, hidden) -> None:
    settings.setValue(SETTING_KEY, bool(hidden))


def mask_text(value) -> str:
    """Troca letras e algarismos, mantendo o tamanho e os espaços."""
    return "".join("X" if char.isupper() else "x" if char.isalpha() else "0" if char.isdigit() else char
                   for char in str(value or ""))


def mask_html(value) -> str:
    """O mesmo para o texto formatado das células, sem tocar nas marcas."""
    text = str(value or "")
    if "<" not in text:
        return mask_text(text)
    return "".join(part if part.startswith("<") else escape(mask_text(unescape(part)), quote=False)
                   for part in _TAG.split(text))


def mask_row(row, image_fields=()) -> dict:
    """Uma linha para prévias: textos trocados e sem as fotos.

    As chaves internas (assinaturas, bloco, folha) ficam, porque decidem o que
    aparece e não são mostradas.
    """
    result = {}
    for key, value in (row or {}).items():
        if key in image_fields:
            result[key] = ""
        elif not isinstance(value, str) or key == "modelo" or key.startswith("__") or "\x00" in key:
            result[key] = value
        else:
            result[key] = mask_html(value)
    return result


def _kind(values) -> str:
    if all(_DATE.fullmatch(value) for value in values):
        return "data"
    if all(_NUMBER.fullmatch(value) for value in values):
        return "numero"
    if all("@" in value and " " not in value for value in values):
        return "email"
    return "texto"


def summarize_columns(names, rows) -> list[dict]:
    """O que se pode saber de cada coluna sem ver os valores.

    ``rows`` são pares (número da linha, valores simples). Os números das
    linhas começam em 1, como na tabela e em ``previa --linha``.
    """
    summary = []
    for name in names:
        filled = [(number, str(row.get(name, "") or "").strip()) for number, row in rows]
        empty = [number for number, value in filled if not value]
        filled = [(number, value) for number, value in filled if value]
        column = {"coluna": name, "preenchidas": len(filled), "vazias": len(empty)}
        if empty and filled:
            column["linhas_vazias"] = empty[:20]
        if filled:
            shortest = min(filled, key=lambda entry: len(entry[1]))
            longest = max(filled, key=lambda entry: len(entry[1]))
            values = [value for _number, value in filled]
            column.update({
                "tipo": _kind(values), "valores_diferentes": len(set(values)),
                "menor": {"linha": shortest[0], "letras": len(shortest[1])},
                "maior": {"linha": longest[0], "letras": len(longest[1])},
                "media_de_letras": round(sum(map(len, values)) / len(values), 1),
            })
        summary.append(column)
    return summary
