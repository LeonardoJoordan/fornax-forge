"""Operações do quadro dos organogramas: blocos, hierarquia e conectores.

O cartão é a frente do modelo; cada bloco repete o cartão em linhas e colunas,
e cada posição recebe uma pessoa da tabela (coluna Bloco). As medidas do
quadro são em mm; ele cresce com o que está nele.
"""

from __future__ import annotations

import math

from core.board_borders import DEFAULT_BORDER, bordered_group_bounds
from core.board_connectors import connector_style
from core.organogram import block_name_key, group_rect, new_group, validate_block_name

from .edit_base import (
    EditError, _choice, _color, _flag, _insert_layer, _integer, _known_keys, _next_layer_id, _number, _renumber,
)

SIDES = {"cima": "top", "topo": "top", "baixo": "bottom", "base": "bottom", "esquerda": "left", "direita": "right",
         "top": "top", "bottom": "bottom", "left": "left", "right": "right"}
POSITIONS = {"interno": "inside", "centralizado": "center", "externo": "outside",
             "inside": "inside", "center": "center", "outside": "outside"}
CONNECTOR_KEYS = ("cor", "espessura_mm", "opacidade", "raio_mm")
BORDER_KEYS = ("cartoes", "conjunto", "cor", "espessura_mm", "opacidade", "raio_mm", "folga_mm", "posicao")
BLOCK_KEYS = ("nome", "colunas", "linhas", "pessoas", "largura_cartao_mm", "espaco_mm", "espaco_horizontal_mm",
              "espaco_vertical_mm", "borda", "conector", "entrada", "saida")
LAYOUT_KEYS = ("distancia_vertical_mm", "distancia_horizontal_mm")
TITLE_KEYS = ("tamanho", "cor", "fonte", "negrito", "distancia_mm")
TITLE_PREFIX = "Título do bloco "
MAX_DEPTH = 30


def _board(document) -> dict:
    board = document.get("organogram")
    if board is None:
        raise EditError("unsupported", "Só modelos do tipo organograma têm blocos (criar --tipo organograma).")
    return board


def _block(board, name, key="alvo") -> dict:
    if not isinstance(name, str) or not name.strip():
        raise EditError("invalid_target", f"Informe '{key}' com o nome do bloco.")
    for group in board["groups"]:
        if group["id"] == name or block_name_key(group["name"]) == block_name_key(name):
            return group
    names = ", ".join(group["name"] for group in board["groups"]) or "nenhum"
    raise EditError("target_not_found", f"Bloco '{name}' não encontrado. Blocos: {names}.")


def _connector(value, label) -> dict:
    if not isinstance(value, dict):
        raise EditError("invalid_value", f"'{label}' deve ser um objeto.")
    _known_keys(value, CONNECTOR_KEYS, label)
    style = {}
    color = _color(value.get("cor"), f"{label}.cor")
    if color:
        style["color"] = color
    for key, target, minimum, maximum, factor in (("espessura_mm", "width_mm", .05, 20, 1),
                                                  ("opacidade", "opacity", 0, 100, 100),
                                                  ("raio_mm", "radius_mm", 0, 1000, 1)):
        number = _number(value, key, minimum=minimum, maximum=maximum)
        if number is not None:
            style[target] = number / factor
    return style


def _border(value, current) -> dict:
    if value in (None, False):
        return {}
    if value is True:
        value = {"cartoes": True}
    if not isinstance(value, dict):
        raise EditError("invalid_value", "'borda' deve ser um objeto, true ou null.")
    _known_keys(value, BORDER_KEYS, "borda")
    style = {key: item for key, item in {**DEFAULT_BORDER, **(current or {})}.items()
             if key not in ("cards_style", "group_style")}
    cards, group = _flag(value, "cartoes"), _flag(value, "conjunto")
    if cards is None and group is None and not (style["cards"] or style["group"]):
        cards = True
    if cards is not None:
        style["cards"] = cards
    if group is not None:
        style["group"] = group
    color = _color(value.get("cor"), "borda.cor")
    if color:
        style["color"] = color
    for key, target, minimum, maximum, factor in (("espessura_mm", "width_mm", .01, 100, 1),
                                                  ("opacidade", "opacity", 0, 100, 100),
                                                  ("raio_mm", "radius_mm", 0, 1000, 1),
                                                  ("folga_mm", "padding_mm", 0, 1000, 1)):
        number = _number(value, key, minimum=minimum, maximum=maximum)
        if number is not None:
            style[target] = number / factor
    if value.get("posicao") is not None:
        style["cards_position"] = style["group_position"] = _choice(value["posicao"], POSITIONS, "borda.posicao")
    style.pop("target", None)
    return style


def _sides(value, key) -> list[str]:
    values = [value] if isinstance(value, str) else value
    if not isinstance(values, list) or not values:
        raise EditError("invalid_value", f"'{key}' deve ser cima, baixo, esquerda ou direita (ou uma lista).")
    return list(dict.fromkeys(_choice(side, SIDES, key) for side in values))


def _set_block(document, group, value, units) -> None:
    """Aplica ao bloco as chaves em português que vieram no pedido."""
    board = document["organogram"]
    canvas = document["canvas_size"]
    if value.get("nome") is not None:
        validate_block_name(value["nome"], board["groups"], exclude_id=group["id"])
        group["name"] = value["nome"].strip()
    people = _integer(value, "pessoas", minimum=1, maximum=2500)
    columns = _integer(value, "colunas", minimum=1, maximum=100)
    rows = _integer(value, "linhas", minimum=1, maximum=100)
    if people is not None:
        # Só a quantidade de pessoas: até 4 por linha, ou as colunas pedidas.
        columns = columns or (math.ceil(people / rows) if rows else min(people, 4))
        rows = rows or math.ceil(people / columns)
        if columns * rows < people or max(columns, rows) > 100:
            raise EditError("invalid_value", f"{columns} × {rows} posições não bastam para {people} pessoas.")
    group["columns"] = columns or group["columns"]
    group["rows"] = rows or group["rows"]
    width = _number(value, "largura_cartao_mm", minimum=1, maximum=1000)
    if width is not None:
        group["card_w"] = units.x(width)
        group["card_h"] = group["card_w"] * canvas["h"] / canvas["w"]
    for key, targets in (("espaco_mm", ("gap_x", "gap_y")), ("espaco_horizontal_mm", ("gap_x",)),
                         ("espaco_vertical_mm", ("gap_y",))):
        gap = _number(value, key, minimum=0, maximum=1000)
        if gap is not None:
            group.update({target: units.x(gap) for target in targets})
    if "borda" in value:
        border = _border(value["borda"], group.get("border"))
        if border:
            group["border"] = border
        else:
            group.pop("border", None)
    if value.get("entrada") is not None:
        group["entry_sides"] = _sides(value["entrada"], "entrada")
    if value.get("saida") is not None:
        group["exit_sides"] = _sides(value["saida"], "saida")


def _link(board, group, superior, style=None) -> None:
    """Liga o bloco ao superior (ou desliga, com ``None``)."""
    previous = next((edge for edge in board["connections"] if edge["target"] == group["id"]), None)
    if superior is None:
        if previous is not None:
            board["connections"].remove(previous)
        return
    if superior["id"] == group["id"]:
        raise EditError("invalid_value", "Um bloco não pode ser superior dele mesmo.")
    parents = {edge["target"]: edge["source"] for edge in board["connections"] if edge is not previous}
    node = superior["id"]
    while node in parents:
        node = parents[node]
        if node == group["id"]:
            raise EditError("invalid_value", f"'{superior['name']}' já está abaixo de '{group['name']}': "
                            "a hierarquia não pode dar a volta.")
    if previous is not None:
        previous["source"] = superior["id"]
    else:
        previous = {"source": superior["id"], "target": group["id"]}
        board["connections"].append(previous)
    if style:
        previous["style"] = {**previous.get("style", {}), **style}


def _apply_link(board, group, value) -> None:
    if "superior" in value:
        superior = value["superior"]
        _link(board, group, None if superior in (None, False, "") else _block(board, superior, "superior"))
    if value.get("conector") is not None:
        style = _connector(value["conector"], "conector")
        edge = next((edge for edge in board["connections"] if edge["target"] == group["id"]), None)
        if edge is None:
            raise EditError("invalid_value", f"'{group['name']}' não tem superior: 'conector' muda a linha até ele.")
        edge["style"] = {**edge.get("style", {}), **style}


def _describe(group, units) -> dict:
    rect = group_rect(group)
    return {"bloco": group["name"], "x_mm": round(rect.x() / units.sx, 2) + 0.0,
            "y_mm": round(rect.y() / units.sy, 2) + 0.0,
            "largura_mm": round(rect.width() / units.sx, 2), "altura_mm": round(rect.height() / units.sy, 2),
            "posicoes": group["columns"] * group["rows"]}


# ---------------------------------------------------------------------------
# Disposição automática
# ---------------------------------------------------------------------------

def arrange(board, units, *, vertical_mm=15.0, horizontal_mm=10.0, title_space=0.0) -> None:
    """Hierarquia de cima para baixo: cada superior centralizado sobre os seus."""
    groups = {group["id"]: group for group in board["groups"]}
    parents = {edge["target"]: edge["source"] for edge in board["connections"]}
    children: dict[str, list[str]] = {}
    for group in board["groups"]:
        if group["id"] in parents:
            children.setdefault(parents[group["id"]], []).append(group["id"])
    roots = [group["id"] for group in board["groups"] if group["id"] not in parents]
    gap_x, gap_y = units.x(horizontal_mm), units.y(vertical_mm)
    # A moldura do conjunto pode passar dos cartões: conta o que se vê.
    size = {identity: bordered_group_bounds(group) for identity, group in groups.items()}
    levels: list[float] = []
    widths: dict[str, float] = {}

    def measure(identity, depth):
        while len(levels) <= depth:
            levels.append(0.0)
        levels[depth] = max(levels[depth], size[identity].height())
        below = [measure(child, depth + 1) for child in children.get(identity, [])]
        widths[identity] = max(size[identity].width(), sum(below) + gap_x * max(0, len(below) - 1))
        return widths[identity]

    def put(identity, left, depth):
        tops = sum(levels[:depth]) + depth * (gap_y + title_space) + title_space
        group = groups[identity]
        cards = group_rect(group)
        group["x"] = round(left + (widths[identity] - size[identity].width()) / 2 + cards.x() - size[identity].x(), 2)
        group["y"] = round(tops + cards.y() - size[identity].y(), 2)
        below = children.get(identity, [])
        position = left + (widths[identity] - sum(widths[child] for child in below)
                           - gap_x * max(0, len(below) - 1)) / 2
        for child in below:
            put(child, position, depth + 1)
            position += widths[child] + gap_x

    left = 0.0
    for root in roots:
        measure(root, 0)
    for root in roots:
        put(root, left, 0)
        left += widths[root] + gap_x


def _remove_titles(board) -> None:
    removed = {box["object_id"] for box in board["boxes"]
               if str(box.get("custom_name") or "").startswith(TITLE_PREFIX)}
    if removed:
        board["boxes"] = [box for box in board["boxes"] if box["object_id"] not in removed]
        board["layer_order"] = [key for key in board.get("layer_order", []) if key not in removed]
        _renumber(board)


def _titles(board) -> dict:
    """Título escrito por estas operações, pelo id do bloco."""
    names = {TITLE_PREFIX + group["name"]: group["id"] for group in board["groups"]}
    return {names[box["custom_name"]]: box for box in board["boxes"] if box.get("custom_name") in names}


def _anchors(board) -> dict:
    """Ponto do bloco que o título acompanha: o meio da borda de cima."""
    rects = {group["id"]: bordered_group_bounds(group) for group in board["groups"]}
    return {identity: (rect.center().x(), rect.top()) for identity, rect in rects.items()}


def _titles_follow(board, titles, before) -> None:
    """Leva os títulos junto com os blocos que mudaram de lugar."""
    after = _anchors(board)
    for identity, box in titles.items():
        box["x"] = round(box["x"] + after[identity][0] - before[identity][0], 2)
        box["y"] = round(box["y"] + after[identity][1] - before[identity][1], 2)


def _title_boxes(document, options, units):
    """Nome de cada bloco, em texto do quadro, logo acima dele.

    A caixa encosta no bloco e a folga fica por dentro: o quadro interrompe os
    conectores na caixa inteira, e uma folga por fora deixava ali um toco de linha.
    """
    from .editing import new_text_box
    board = document["organogram"]
    distance = units.y(_number(options, "distancia_mm", minimum=0, maximum=100, default=1.5))
    style = {"texto": "", "tamanho": 12, "negrito": True, "alinhamento": "centro", "vertical": "meio",
             **{key: value for key, value in options.items() if key != "distancia_mm"}}
    boxes = []
    for group in board["groups"]:
        box = new_text_box(document, {**style, "texto": group["name"], "nome": TITLE_PREFIX + group["name"],
                                      "largura_mm": max(20.0, group_rect(group).width() / units.sx)}, units)
        box["h"] = round(box["h"] + 2 * distance, 2)
        boxes.append((group, box))
    return boxes


def _place_titles(document, boxes, units) -> None:
    board = document["organogram"]
    for group, box in boxes:
        rect = bordered_group_bounds(group)
        # A ponta redonda do conector passa da borda pela metade da espessura.
        tip = max((connector_style(edge, board)["width_mm"] for edge in board["connections"]
                   if group["id"] in (edge["source"], edge["target"])), default=0) * units.y(1) / 2
        box["x"] = round(rect.center().x() - box["w"] / 2, 2)
        box["y"] = round(rect.top() - box["h"] + tip, 2)
        box["layer_id"] = _next_layer_id(document)
        box["object_id"] = f"text:{box['layer_id']}"
        board["boxes"].append(box)
        _insert_layer(board, box["object_id"])


def _arrange_op(document, op, units) -> None:
    board = document["organogram"]
    titles = op.get("titulos")
    boxes, space = [], 0.0
    if titles is not None:
        _remove_titles(board)
    kept, before = _titles(board), _anchors(board)
    if kept:
        space = max(box["h"] for box in kept.values())
    if titles:
        options = {} if titles is True else titles
        if not isinstance(options, dict):
            raise EditError("invalid_value", "'titulos' deve ser true, false ou um objeto de estilo.")
        _known_keys(options, TITLE_KEYS, "titulos")
        boxes = _title_boxes(document, options, units)
        space = max((box["h"] for _group, box in boxes), default=0.0)
    arrange(board, units, title_space=space,
            vertical_mm=_number(op, "distancia_vertical_mm", minimum=0, maximum=1000, default=15.0),
            horizontal_mm=_number(op, "distancia_horizontal_mm", minimum=0, maximum=1000, default=10.0))
    _titles_follow(board, kept, before)
    _place_titles(document, boxes, units)


# ---------------------------------------------------------------------------
# Operações
# ---------------------------------------------------------------------------

def _new_block(document, value, units, *, like=None) -> dict:
    """Cria o bloco; o que o pedido não diz vem de ``like`` (tamanho, espaços e borda)."""
    board = document["organogram"]
    group = new_group(document, columns=1, rows=1, card_width_mm=40, gap_mm=3)
    if like is not None:
        group.update({key: like[key] for key in ("card_w", "card_h", "gap_x", "gap_y")})
        if like.get("border"):
            group["border"] = dict(like["border"])
    group["filter_field"], group["filter_value"] = "", ""
    _set_block(document, group, value, units)
    board["groups"].append(group)
    return group


def op_add_block(document, op, units, context):
    board = _board(document)
    if not isinstance(op.get("nome"), str):
        raise EditError("invalid_value", "Informe 'nome': é o que a coluna Bloco da tabela usa.")
    occupied = [group_rect(group) for group in board["groups"]]
    group = _new_block(document, op, units, like=board["groups"][-1] if board["groups"] else None)
    _apply_link(board, group, op)
    x = _number(op, "x_mm", minimum=-10_000, maximum=10_000)
    y = _number(op, "y_mm", minimum=-10_000, maximum=10_000)
    # Sem posição, entra à direita dos que já existem, para não cobrir nenhum.
    group["x"] = units.x(x) if x is not None else (
        max((rect.right() for rect in occupied), default=-units.x(10)) + units.x(10))
    group["y"] = units.y(y) if y is not None else min((rect.top() for rect in occupied), default=0.0)
    return {"criado": group["name"], **_describe(group, units)}


def op_change_block(document, op, units, context):
    board = _board(document)
    group = _block(board, op.get("alvo"))
    titles, before, name = _titles(board), _anchors(board), group["name"]
    _set_block(document, group, op, units)
    if group["name"] != name and group["id"] in titles:
        title = titles[group["id"]]
        title["custom_name"] = TITLE_PREFIX + group["name"]
        from .editing import apply_text_fields
        apply_text_fields(title, {"texto": group["name"]}, units)
    _apply_link(board, group, op)
    for key, target, convert in (("x_mm", "x", units.x), ("y_mm", "y", units.y)):
        value = _number(op, key, minimum=-10_000, maximum=10_000)
        if value is not None:
            group[target] = convert(value)
    _titles_follow(board, titles, before)
    return {"alterado": group["name"], **_describe(group, units)}


def op_remove_block(document, op, units, context):
    board = _board(document)
    group = _block(board, op.get("alvo"))
    board["groups"].remove(group)
    board["connections"] = [edge for edge in board["connections"]
                            if group["id"] not in (edge["source"], edge["target"])]
    title = TITLE_PREFIX + group["name"]
    removed = {box["object_id"] for box in board["boxes"] if box.get("custom_name") == title}
    board["boxes"] = [box for box in board["boxes"] if box["object_id"] not in removed]
    board["layer_order"] = [key for key in board.get("layer_order", []) if key not in removed]
    return {"removido": group["name"]}


def op_build(document, op, units, context):
    """Monta o organograma inteiro a partir da hierarquia escrita em JSON."""
    board = _board(document)
    structure = op.get("estrutura")
    roots = [structure] if isinstance(structure, dict) else structure
    if not isinstance(roots, list) or not roots:
        raise EditError("invalid_value", "Informe 'estrutura': {\"nome\": \"Direção\", \"pessoas\": 1, "
                        "\"subordinados\": [...]} ou uma lista deles.")
    _remove_titles(board)
    board["groups"], board["connections"] = [], []
    defaults = {key: op[key] for key in BLOCK_KEYS if key in op and key not in ("nome", "conector")}
    if op.get("conectores") is not None:
        board["connector_style"] = {**board.get("connector_style", {}), **_connector(op["conectores"], "conectores")}

    def add(value, superior, depth):
        if not isinstance(value, dict) or not isinstance(value.get("nome"), str):
            raise EditError("invalid_value", "Cada bloco da estrutura precisa de 'nome'.")
        if depth > MAX_DEPTH:
            raise EditError("invalid_value", f"A hierarquia passa de {MAX_DEPTH} níveis.")
        _known_keys(value, (*BLOCK_KEYS, "subordinados"), f"Bloco '{value['nome']}'")
        # O que o bloco define substitui o padrão geral, inclusive a quantidade.
        inherited = dict(defaults)
        if any(value.get(key) is not None for key in ("pessoas", "colunas", "linhas")):
            for key in ("pessoas", "colunas", "linhas"):
                if key != "colunas" or value.get("linhas") is not None:
                    inherited.pop(key, None)
            if value.get("pessoas") is not None and inherited.get("colunas"):
                inherited["colunas"] = min(inherited["colunas"], value["pessoas"])
        group = _new_block(document, {**inherited, **value}, units)
        if superior is not None:
            _link(board, group, superior)
            if value.get("conector") is not None:
                _apply_link(board, group, {"conector": value["conector"]})
        below = value.get("subordinados") or []
        if not isinstance(below, list):
            raise EditError("invalid_value", f"'subordinados' de '{group['name']}' deve ser uma lista.")
        for child in below:
            add(child, group, depth + 1)

    for root in roots:
        add(root, None, 1)
    _arrange_op(document, op, units)
    return {"blocos": [_describe(group, units) for group in board["groups"]]}


def op_arrange(document, op, units, context):
    board = _board(document)
    if not board["groups"]:
        raise EditError("invalid_target", "O organograma ainda não tem blocos.")
    _arrange_op(document, op, units)
    return {"blocos": [_describe(group, units) for group in board["groups"]]}


def op_board(document, op, units, context):
    board = _board(document)
    margin = _number(op, "margem_mm", minimum=0, maximum=1000)
    if margin is not None:
        board["margin_mm"] = margin
    if op.get("conectores") is not None:
        board["connector_style"] = {**board.get("connector_style", {}), **_connector(op["conectores"], "conectores")}
    return {"margem_mm": board["margin_mm"], "conectores": describe_connector(board)}


def describe_connector(board) -> dict:
    style = connector_style(board=board)
    return {"cor": style["color"], "espessura_mm": style["width_mm"], "opacidade": round(style["opacity"] * 100, 1),
            "raio_mm": style["radius_mm"]}


def describe_blocks(board) -> list[dict]:
    from .edit_base import _Units
    units = _Units.board()
    names = {group["id"]: group["name"] for group in board.get("groups", [])}
    superiors = {edge["target"]: names.get(edge["source"]) for edge in board.get("connections", [])}
    return [{
        "nome": group["name"], **{key: value for key, value in _describe(group, units).items() if key != "bloco"},
        "colunas": group["columns"], "linhas": group["rows"],
        "largura_cartao_mm": round(group["card_w"] / units.sx, 2),
        "altura_cartao_mm": round(group["card_h"] / units.sy, 2),
        "espaco_horizontal_mm": round(group["gap_x"] / units.sx, 2),
        "espaco_vertical_mm": round(group["gap_y"] / units.sy, 2),
        "superior": superiors.get(group["id"]),
    } for group in board.get("groups", [])]


OPERATIONS = {
    "adicionar_bloco": op_add_block, "alterar_bloco": op_change_block, "remover_bloco": op_remove_block,
    "montar_organograma": op_build, "organizar_blocos": op_arrange, "quadro": op_board,
}
_BLOCK_HELP = ("colunas, linhas (ou só pessoas: até 4 por linha), largura_cartao_mm (a altura segue o cartão), "
               "espaco_mm (ou espaco_horizontal_mm e espaco_vertical_mm), borda {cartoes, conjunto, cor, "
               "espessura_mm, opacidade, raio_mm, folga_mm, posicao}, conector {cor, espessura_mm, opacidade, "
               "raio_mm}, entrada (lado onde chegam os subordinados; padrão baixo) e saida "
               "(lado que vai ao superior; padrão cima): cima|baixo|esquerda|direita")
OPERATION_HELP = {
    "montar_organograma": "organogramas: estrutura {nome, pessoas, subordinados [...]} (ou uma lista): refaz todos os "
                          "blocos, liga cada um ao superior e distribui tudo de cima para baixo. Valem para todos ou "
                          "em cada bloco: " + _BLOCK_HELP + ". Ainda: titulos (true ou {tamanho, cor, fonte, negrito, "
                          "distancia_mm}: escreve o nome sobre cada bloco), distancia_vertical_mm, "
                          "distancia_horizontal_mm, conectores (estilo de todas as linhas)",
    "adicionar_bloco": "nome (o que a coluna Bloco da tabela usa), superior (nome de outro bloco), x_mm, y_mm, "
                       + _BLOCK_HELP + ". Tamanho, espaços e borda que faltarem seguem o último bloco",
    "alterar_bloco": "alvo (nome do bloco) e qualquer campo de adicionar_bloco; superior: null desliga do superior",
    "remover_bloco": "alvo",
    "organizar_blocos": "refaz só as posições pela hierarquia: distancia_vertical_mm, distancia_horizontal_mm, titulos",
    "quadro": "margem_mm (em volta do organograma), conectores {cor, espessura_mm, opacidade, raio_mm}. Textos, "
              "formas, imagens e tabelas do quadro usam as outras operações com pagina: 'quadro'",
}
_ARRANGE_KEYS = (*LAYOUT_KEYS, "titulos")
KEYS = {
    "adicionar_bloco": (*BLOCK_KEYS, "superior", "x_mm", "y_mm"),
    "alterar_bloco": (*BLOCK_KEYS, "alvo", "superior", "x_mm", "y_mm"),
    "remover_bloco": ("alvo",),
    "montar_organograma": (*(key for key in BLOCK_KEYS if key not in ("nome", "conector")), "estrutura", "conectores",
                           *_ARRANGE_KEYS),
    "organizar_blocos": _ARRANGE_KEYS,
    "quadro": ("margem_mm", "conectores"),
}
