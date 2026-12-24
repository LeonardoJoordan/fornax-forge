"""Resumo de cada coluna da tabela: preenchidas, vazias, tipo e tamanhos.

Numa tabela de mil linhas, mostra de uma vez o que ajuda a montar o modelo
(o texto mais longo, as linhas vazias), sem precisar ler todas as linhas.
"""

from __future__ import annotations

import re

_NUMBER = re.compile(r"[-+]?[\d.,\s]*\d[%ºª]?")
_DATE = re.compile(r"\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}")


def _kind(values) -> str:
    if all(_DATE.fullmatch(value) for value in values):
        return "data"
    if all(_NUMBER.fullmatch(value) for value in values):
        return "numero"
    if all("@" in value and " " not in value for value in values):
        return "email"
    return "texto"


def summarize_columns(names, rows) -> list[dict]:
    """Uma entrada por coluna, na ordem de ``names``.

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
