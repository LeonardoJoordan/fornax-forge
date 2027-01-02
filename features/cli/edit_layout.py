"""Alinhar, distribuir e posicionar uma camada em relação a outra.

Segue as regras do editor: um objeto (ou grupo) se alinha à página e vários,
entre si; objetos agrupados andam juntos; a medida é a caixa do objeto já
girada. ``pelo_texto`` troca a caixa do texto pela área das letras, útil quando
a caixa é bem maior que o texto.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF
from PySide6.QtGui import QTransform

from core.table_model import table_size

from .edit_base import COLLECTIONS, EditError, _choice, _find, _flag, _item_id, _number, _page

EDGES = {"esquerda": "left", "centro": "hcenter", "direita": "right", "topo": "top", "meio": "vcenter",
         "base": "bottom", "left": "left", "hcenter": "hcenter", "right": "right", "top": "top",
         "vcenter": "vcenter", "bottom": "bottom"}
DIRECTIONS = {"horizontal": True, "h": True, "vertical": False, "v": False}
PAGE_NAMES = ("pagina", "página", "folha")
RELATIVE_KEYS = ("abaixo_de", "acima_de", "a_direita_de", "a_esquerda_de", "centralizar_em", "distancia_mm",
                 "alinhar", "pelo_texto", "mover_x_mm", "mover_y_mm")
_SIDES = ("abaixo_de", "acima_de", "a_direita_de", "a_esquerda_de")


def item_rect(item, collection, *, by_text=False) -> QRectF:
    """Retângulo ocupado na página, com a rotação."""
    if by_text and collection == "boxes" and not item.get("flow"):
        from features.generator.model_check import measure_box
        ink = measure_box(item, item.get("html", ""), {})
        if not ink.bounds.isEmpty():
            return ink.bounds
    if collection == "tables":
        width, height = table_size(item)
    elif collection == "boxes":
        width, height = float(item.get("w", 0)), float(item.get("h", 0))
    else:
        width, height = float(item.get("width", 0)), float(item.get("height", 0))
    transform = QTransform()
    transform.translate(float(item.get("x", 0)) + width / 2, float(item.get("y", 0)) + height / 2)
    transform.rotate(float(item.get("rotation", 0) or 0))
    return transform.mapRect(QRectF(-width / 2, -height / 2, width, height))


def _page_rect(document, page) -> QRectF:
    if page.get("page_id") == "organogram":
        from core.organogram import board_bounds
        margin = float(page.get("margin_mm", 0)) * 300 / 25.4
        return board_bounds(page).adjusted(margin, margin, -margin, -margin)
    canvas = document["canvas_size"]
    return QRectF(0, 0, float(canvas["w"]), float(canvas["h"]))


def _unit(page, collection, item):
    """A camada e as do mesmo grupo: agrupadas, andam juntas."""
    if item.get("mask_shape_id"):
        raise EditError("invalid_target", f"'{_item_id(item)}' está dentro de uma máscara e acompanha a forma: "
                        "use a forma como alvo.")
    group = item.get("group_id")
    if group is None:
        return [(collection, item)]
    return [(name, other) for name in COLLECTIONS for other in page.get(name, [])
            if other.get("group_id") == group and not other.get("mask_shape_id")]


def _unit_rect(unit, by_text) -> QRectF:
    rect = QRectF()
    for collection, item in unit:
        rect = rect.united(item_rect(item, collection, by_text=by_text))
    return rect


def _move(unit, dx, dy) -> None:
    for _collection, item in unit:
        item["x"] = round(float(item.get("x", 0)) + dx, 2)
        item["y"] = round(float(item.get("y", 0)) + dy, 2)


def _targets(document, op, *, minimum=1):
    targets = op.get("alvos", op.get("alvo"))
    if isinstance(targets, str):
        targets = [targets]
    if not isinstance(targets, list) or len(targets) < minimum:
        raise EditError("invalid_target", f"Informe 'alvos' com pelo menos {minimum} camada(s).")
    page, units = None, []
    for target in targets:
        found, collection, item = _find(document, target, op.get("pagina"))
        if page is not None and found is not page:
            raise EditError("invalid_target", "As camadas precisam estar na mesma página.")
        page = found
        if any(item is member for unit in units for _name, member in unit):
            continue
        units.append(_unit(page, collection, item))
    if len(units) < minimum:
        raise EditError("invalid_target", f"São precisos pelo menos {minimum} objetos (um grupo vale por um).")
    return page, units


def _reference_rect(document, page, reference, by_text) -> QRectF:
    """Retângulo da página, de um bloco ou de outra camada da mesma página."""
    if isinstance(reference, str) and reference.strip().casefold() in PAGE_NAMES:
        return _page_rect(document, page)
    if page.get("page_id") == "organogram" and isinstance(reference, str):
        from core.board_borders import bordered_group_bounds
        from core.organogram import block_name_key
        for group in page.get("groups", []):
            if block_name_key(group["name"]) == block_name_key(reference):
                return bordered_group_bounds(group)
    _found, collection, item = _find(document, reference, page["page_id"])
    return item_rect(item, collection, by_text=by_text)


def _offset(edge, current, target) -> tuple[float, float]:
    return {
        "left": (target.left() - current.left(), 0.0),
        "hcenter": (target.center().x() - current.center().x(), 0.0),
        "right": (target.right() - current.right(), 0.0),
        "top": (0.0, target.top() - current.top()),
        "vcenter": (0.0, target.center().y() - current.center().y()),
        "bottom": (0.0, target.bottom() - current.bottom()),
    }[edge]


def _report(document, page, units, scale) -> list[dict]:
    result = []
    for unit in units:
        for collection, item in unit:
            result.append({"camada": _item_id(item), "x_mm": round(float(item["x"]) / scale.sx, 2),
                           "y_mm": round(float(item["y"]) / scale.sy, 2)})
    return result


def op_align(document, op, units, context):
    page, targets = _targets(document, op)
    edges = op.get("para")
    edges = [edges] if isinstance(edges, str) else edges
    if not isinstance(edges, list) or not edges:
        raise EditError("invalid_value", "Informe 'para': esquerda, centro, direita, topo, meio ou base "
                        "(ou uma lista, como [\"centro\", \"meio\"]).")
    edges = [_choice(edge, EDGES, "para") for edge in edges]
    by_text = bool(_flag(op, "pelo_texto"))
    margin = _number(op, "margem_mm", minimum=0, maximum=10_000, default=0)
    reference = op.get("referencia")
    if reference is None:
        reference = "pagina" if len(targets) == 1 else "selecao"
    if reference in ("selecao", "seleção"):
        area = QRectF()
        for unit in targets:
            area = area.united(_unit_rect(unit, by_text))
    else:
        area = _reference_rect(document, page, reference, by_text)
    area = area.adjusted(units.x(margin), units.y(margin), -units.x(margin), -units.y(margin))
    for unit in targets:
        for edge in edges:
            _move(unit, *_offset(edge, _unit_rect(unit, by_text), area))
    return {"alinhado": _report(document, page, targets, units)}


def op_distribute(document, op, units, context):
    horizontal = _choice(op.get("direcao"), DIRECTIONS, "direcao")
    if horizontal is None:
        raise EditError("invalid_value", "Informe 'direcao': horizontal ou vertical.")
    gap = _number(op, "espaco_mm", minimum=-1000, maximum=10_000)
    page, targets = _targets(document, op, minimum=2 if gap is not None else 3)
    by_text = bool(_flag(op, "pelo_texto"))
    measured = [(_unit_rect(unit, by_text), unit) for unit in targets]
    start = QRectF.left if horizontal else QRectF.top
    size = QRectF.width if horizontal else QRectF.height
    measured.sort(key=lambda entry: start(entry[0]))
    if gap is not None:
        gap = units.x(gap) if horizontal else units.y(gap)
    else:
        # Como no editor: os das pontas não se movem.
        span = start(measured[-1][0]) + size(measured[-1][0]) - start(measured[0][0])
        gap = (span - sum(size(rect) for rect, _unit_ in measured)) / (len(measured) - 1)
    position = start(measured[0][0])
    for rect, unit in measured:
        delta = position - start(rect)
        _move(unit, *((delta, 0) if horizontal else (0, delta)))
        position += size(rect) + gap
    return {"distribuido": _report(document, page, [unit for _rect, unit in measured], units),
            "espaco_mm": round(gap / (units.sx if horizontal else units.sy), 2)}


def place(document, page, collection, item, op, units) -> bool:
    """Aplica as chaves relativas de ``op``; diz se alguma foi usada."""
    if not any(op.get(key) is not None for key in RELATIVE_KEYS):
        return False
    unit = _unit(page, collection, item)
    by_text = bool(_flag(op, "pelo_texto"))
    sides = [key for key in _SIDES if op.get(key) is not None]
    distance = _number(op, "distancia_mm", minimum=-10_000, maximum=10_000, default=0)
    if op.get("distancia_mm") is not None and not sides:
        raise EditError("invalid_value", "'distancia_mm' precisa de abaixo_de, acima_de, a_direita_de ou "
                        "a_esquerda_de.")
    if op.get("alinhar") is not None and not sides:
        raise EditError("invalid_value", "'alinhar' acompanha abaixo_de, acima_de, a_direita_de ou a_esquerda_de. "
                        "Para alinhar à página ou entre camadas, use a operação 'alinhar'.")
    if op.get("centralizar_em") is not None:
        area = _reference_rect(document, page, op["centralizar_em"], by_text)
        rect = _unit_rect(unit, by_text)
        _move(unit, area.center().x() - rect.center().x(), area.center().y() - rect.center().y())
    for side in sides:
        reference = op[side]
        if isinstance(reference, str) and reference.strip() in (_item_id(item), item.get("custom_name")):
            raise EditError("invalid_target", f"'{side}' aponta para a própria camada.")
        area = _reference_rect(document, page, reference, by_text)
        rect = _unit_rect(unit, by_text)
        if side == "abaixo_de":
            _move(unit, 0, area.bottom() + units.y(distance) - rect.top())
        elif side == "acima_de":
            _move(unit, 0, area.top() - units.y(distance) - rect.bottom())
        elif side == "a_direita_de":
            _move(unit, area.right() + units.x(distance) - rect.left(), 0)
        else:
            _move(unit, area.left() - units.x(distance) - rect.right(), 0)
    if sides and op.get("alinhar") is not None:
        area = _reference_rect(document, page, op[sides[0]], by_text)
        _move(unit, *_offset(_choice(op["alinhar"], EDGES, "alinhar"), _unit_rect(unit, by_text), area))
    dx = _number(op, "mover_x_mm", minimum=-10_000, maximum=10_000, default=0)
    dy = _number(op, "mover_y_mm", minimum=-10_000, maximum=10_000, default=0)
    _move(unit, units.x(dx), units.y(dy))
    return True


def op_position(document, op, units, context):
    page, collection, item = _find(document, op.get("alvo"), op.get("pagina"))
    if not place(document, page, collection, item, op, units):
        raise EditError("invalid_value", "Informe abaixo_de, acima_de, a_direita_de, a_esquerda_de, "
                        "centralizar_em, mover_x_mm ou mover_y_mm.")
    return {"posicionado": _report(document, page, [_unit(page, collection, item)], units)}


OPERATIONS = {"alinhar": op_align, "distribuir": op_distribute, "posicionar": op_position}
OPERATION_HELP = {
    "alinhar": "alvos [ids ou nomes], para (esquerda|centro|direita|topo|meio|base, ou uma lista), referencia "
               "(pagina | selecao | id ou nome de outra camada; padrão: a página para um alvo, a seleção para "
               "vários), margem_mm (recuo da referência), pelo_texto (mede as letras, não a caixa)",
    "distribuir": "alvos (3 ou mais), direcao (horizontal|vertical): espaços iguais, sem mover os das pontas; com "
                  "espaco_mm (2 ou mais alvos), usa exatamente esse espaço a partir do primeiro",
    "posicionar": "alvo e uma ou mais de: abaixo_de, acima_de, a_direita_de, a_esquerda_de (id ou nome da outra "
                  "camada, ou 'pagina'), distancia_mm, alinhar (esquerda|centro|direita|topo|meio|base com a mesma "
                  "camada), centralizar_em (camada ou 'pagina'), mover_x_mm, mover_y_mm, pelo_texto. As mesmas chaves "
                  "valem em adicionar_* e alterar",
}
KEYS = {
    "alinhar": ("alvos", "alvo", "para", "referencia", "margem_mm", "pelo_texto", "pagina"),
    "distribuir": ("alvos", "direcao", "espaco_mm", "pelo_texto", "pagina"),
    "posicionar": ("alvo", "pagina", *RELATIVE_KEYS),
}
