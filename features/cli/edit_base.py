"""Base das operações de edição: medidas, validação de valores e camadas.

Usada por ``editing.py`` e pelas famílias de operações (tabelas, organogramas
e alinhamento).
"""

from __future__ import annotations

import re

DPI = 300.0
COLLECTIONS = ("boxes", "images", "shapes", "tables", "signatures")
PAGES = {None: "front", "frente": "front", "front": "front", 1: "front", "1": "front",
         "verso": "back", "back": "back", 2: "back", "2": "back",
         "quadro": "organogram", "organograma": "organogram", "organogram": "organogram"}
ALIGNMENTS = {"esquerda": "left", "centro": "center", "direita": "right", "justificado": "justify",
              "left": "left", "center": "center", "right": "right", "justify": "justify"}
VERTICAL = {"topo": "top", "meio": "center", "base": "bottom",
            "top": "top", "center": "center", "bottom": "bottom"}
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class EditError(Exception):
    def __init__(self, code: str, message: str, *, index: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.index = index


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

class _Units:
    """Converte mm <-> unidades da cena a partir do próprio documento."""

    def __init__(self, document: dict):
        canvas = document.get("canvas_size") or {}
        width_px = float(canvas.get("w") or 0) or 1.0
        height_px = float(canvas.get("h") or 0) or 1.0
        width_mm = float(document.get("target_w_mm") or width_px * 25.4 / DPI)
        height_mm = float(document.get("target_h_mm") or height_px * 25.4 / DPI)
        self.sx = width_px / width_mm
        self.sy = height_px / height_mm

    def x(self, mm):
        return round(float(mm) * self.sx, 2)

    def y(self, mm):
        return round(float(mm) * self.sy, 2)

    def mm(self, px):
        return round(float(px) / self.sx, 2)

    @classmethod
    def board(cls):
        """O quadro do organograma usa a escala exata, sem arredondar a folha."""
        units = cls.__new__(cls)
        units.sx = units.sy = DPI / 25.4
        return units


def _flag(op: dict, key: str) -> bool | None:
    """Valor verdadeiro/falso opcional."""
    if op.get(key) is None:
        return None
    if not isinstance(op[key], bool):
        raise EditError("invalid_value", f"'{key}' deve ser true ou false.")
    return op[key]


def _integer(op: dict, key: str, *, minimum: int, maximum: int, default: int | None = None) -> int | None:
    value = op.get(key, default)
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise EditError("invalid_value", f"'{key}' deve ser um número inteiro de {minimum} a {maximum}.")
    return value


def _known_keys(value: dict, allowed, label: str) -> None:
    """Uma chave escrita errada é recusada, em vez de ignorada em silêncio."""
    unknown = sorted(set(value) - set(allowed))
    if unknown:
        raise EditError("invalid_value", f"{label}: {', '.join(unknown)} não existe(m). "
                        f"Use: {', '.join(sorted(allowed))}.")


def _number(op: dict, key: str, *, minimum=None, maximum=None, default=None):
    value = op.get(key, default)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EditError("invalid_value", f"'{key}' deve ser um número.")
    value = float(value)
    if minimum is not None and value < minimum or maximum is not None and value > maximum:
        raise EditError("invalid_value", f"'{key}' fora do intervalo ({minimum} a {maximum}).")
    return value


def _color(value, key):
    if value is None:
        return None
    if not isinstance(value, str) or not _HEX.match(value):
        raise EditError("invalid_value", f"'{key}' deve ser uma cor no formato #RRGGBB.")
    return value.lower()


def _choice(value, options: dict, key: str):
    if value is None:
        return None
    normalized = options.get(value.casefold() if isinstance(value, str) else value)
    if normalized is None:
        accepted = ", ".join(sorted({k for k in options if isinstance(k, str)}))
        raise EditError("invalid_value", f"'{key}' inválido: {value!r}. Use: {accepted}.")
    return normalized


def _page(document: dict, reference) -> dict:
    page_id = PAGES.get(reference.casefold() if isinstance(reference, str) else reference)
    if page_id is None:
        raise EditError("invalid_page", f"Página inválida: {reference!r}. Use 'frente', 'verso' ou, nos "
                        "organogramas, 'quadro'.")
    if page_id == "organogram":
        if document.get("organogram") is None:
            raise EditError("invalid_page", "Só organogramas têm 'quadro'.")
        return document["organogram"]
    page = next((value for value in document["pages"] if value["page_id"] == page_id), None)
    if page is None:
        raise EditError("invalid_page", "O modelo não tem verso. Use {\"op\": \"verso\", "
                        "\"acao\": \"adicionar\"} antes.")
    return page


def _all_pages(document: dict) -> list[dict]:
    """Frente, verso e o quadro do organograma."""
    board = document.get("organogram")
    return [*document["pages"], *([board] if board is not None else [])]


def _item_id(item: dict) -> str:
    return item.get("object_id") or item.get("signature_id") or ""


def _find(document: dict, target, page_ref=None):
    """Localiza uma camada por id (``text:3``) ou pelo nome mostrado em Camadas."""
    if not isinstance(target, str) or not target.strip():
        raise EditError("invalid_target", "Informe 'alvo' com o id ou o nome da camada.")
    wanted = target.strip()
    pages = [_page(document, page_ref)] if page_ref is not None else _all_pages(document)
    by_id, by_name = [], []
    for page in pages:
        for collection in COLLECTIONS:
            for item in page.get(collection, []):
                if item.get("is_document_background"):
                    continue
                if _item_id(item) == wanted:
                    by_id.append((page, collection, item))
                elif wanted.casefold() in {str(item.get("custom_name") or "").casefold(),
                                           str(item.get("id") or "").casefold()}:
                    by_name.append((page, collection, item))
    matches = by_id or by_name
    if not matches:
        raise EditError("target_not_found", f"Camada '{wanted}' não encontrada. Use 'inspecionar' "
                        "para ver ids e nomes.")
    if len(matches) > 1:
        ids = ", ".join(_item_id(item) for _page_, _collection, item in matches)
        raise EditError("ambiguous_target", f"Mais de uma camada se chama '{wanted}': {ids}. Use o id.")
    return matches[0]


def _next_layer_id(document: dict) -> int:
    highest = -1
    for page in _all_pages(document):
        for collection in COLLECTIONS:
            for item in page.get(collection, []):
                value = item.get("layer_id")
                if isinstance(value, int):
                    highest = max(highest, value)
    return highest + 1


def _renumber(page: dict) -> None:
    """Mantém z_value coerente com layer_order (de trás para a frente)."""
    items = {_item_id(item): item for collection in COLLECTIONS for item in page.get(collection, [])}
    position = 0
    for object_id in page.get("layer_order", []):
        item = items.get(object_id)
        if item is None or item.get("is_document_background"):
            continue
        position += 1
        item["z_value"] = float(position)


def _insert_layer(page: dict, object_id: str, *, above: str | None = None) -> None:
    order = page.setdefault("layer_order", [])
    if object_id in order:
        order.remove(object_id)
    if above in order:
        order.insert(order.index(above) + 1, object_id)
    else:
        order.append(object_id)
    _renumber(page)
