"""Folhas de etiquetas na linha de comando: o mesmo que o modo Etiquetas da tela."""

from __future__ import annotations

from copy import deepcopy

from core.label_sheets import (
    CATALOG, LabelSheet, default_settings, find_code, place_art, sheet_from_settings, validated_sheet,
    without_start,
)
from core.saved_label_sheets import (
    NameInUse, delete_sheet, find_saved, rename_sheet, save_sheet, saved_like, saved_sheets, search_key,
)
from core.tiling import UNITS_PER_MM

from .edit_base import EditError, _choice, _number

FITS = {"inteira": "contain", "preencher": "cover", "esticar": "stretch",
        "contain": "contain", "cover": "cover", "stretch": "stretch"}
ROTATIONS = {"automatica": "auto", "automática": "auto", "modelo": "none", "girada": "quarter",
             "auto": "auto", "none": "none", "quarter": "quarter"}
SHAPES = {"arredondada": "rounded", "reta": "square", "redonda": "round",
          "rounded": "rounded", "square": "square", "round": "round"}
# Medidas da folha personalizada: chave da operação e campo de ``LabelSheet``.
MEASURES = {"folha_largura_mm": "page_w", "folha_altura_mm": "page_h",
            "etiqueta_largura_mm": "label_w", "etiqueta_altura_mm": "label_h",
            "colunas": "columns", "linhas": "rows", "borda_esquerda_mm": "left", "borda_cima_mm": "top",
            "espaco_colunas_mm": "gap_x", "espaco_linhas_mm": "gap_y"}
KEYS = ("codigo", "encaixe", "orientacao", "borda_arte_mm", "comecar_em", "ajuste_mm", "formato", "diametro_mm",
        *MEASURES)
CUSTOM = "personalizada"
HELP = ("codigo (ver o comando 'etiquetas'; vale também o nome de uma folha salva) ou 'personalizada' com " + ", ".join(MEASURES) + ", formato "
        "(arredondada|reta|redonda) e, na redonda, diametro_mm no lugar da largura e da altura; encaixe "
        "(inteira|preencher|esticar), orientacao (automatica|modelo|girada: a arte na etiqueta), borda_arte_mm, "
        "comecar_em (número da primeira etiqueta livre), ajuste_mm [direita, baixo]; null desliga")


def _art_size(document):
    from features.generator.output_layout import output_bounds
    bounds = output_bounds(document)
    return bounds.width() / UNITS_PER_MM, bounds.height() / UNITS_PER_MM


def _custom_sheet(values, op):
    if "colunas" in op or "linhas" in op:
        for key in ("colunas", "linhas"):
            if key in op and (type(op[key]) is not int):
                raise EditError("invalid_value", f"'{key}' deve ser um número inteiro.")
    for key, name in MEASURES.items():
        if key in op:
            values[name] = op[key]
    if "diametro_mm" in op:
        values.update(label_w=op["diametro_mm"], label_h=op["diametro_mm"], shape="round")
    if "formato" in op:
        values["shape"] = _choice(op["formato"], SHAPES, "formato")
    return values


def apply_labels(document, op):
    """Configura a saída em etiquetas e grava a predefinição, como a tela faz."""
    from features.generator.job import SYSTEM_IMPOSITION_PRESET
    from features.generator.preset_warnings import with_model_ratio_snapshot
    imposition = document.setdefault("imposition_settings", {})
    if op is None:
        document.pop("tiling_settings", None)
        imposition.update(enabled=False, active_preset_name=SYSTEM_IMPOSITION_PRESET)
        return None
    if not isinstance(op, dict):
        raise EditError("invalid_value", "'etiquetas' deve ser um objeto, por exemplo {\"codigo\": \"6180\"}.")
    unknown = sorted(set(op) - set(KEYS))
    if unknown:
        raise EditError("invalid_value", f"Chaves desconhecidas em 'etiquetas': {', '.join(unknown)}. "
                                         f"Use: {', '.join(KEYS)}.")
    if document.get("organogram") is not None:
        raise EditError("invalid_value", "Organogramas são um desenho só e não saem em etiquetas.")
    width, height = _art_size(document)
    current = document.get("tiling_settings") or {}
    labels = {**default_settings(width, height), **deepcopy(current.get("labels") or {})}
    if "codigo" in op and op["codigo"] not in (None, "", CUSTOM):
        entry = find_code(op["codigo"]) or find_saved(op["codigo"])
        if entry is None:
            raise EditError("invalid_value", f"Código de etiqueta desconhecido: {op['codigo']!r}. Veja o comando "
                                             "'etiquetas' ou use 'personalizada' com as medidas.")
        # De uma folha salva, o modelo guarda só as medidas, como na tela.
        labels.update(code="" if entry.saved else entry.code, sheet=entry.sheet.as_dict())
    elif "codigo" in op:
        labels["code"] = ""
    if set(op) & {*MEASURES, "formato", "diametro_mm"}:
        if op.get("codigo") not in (None, "", CUSTOM):
            raise EditError("invalid_value", "Um código já traz as medidas. Para outras, use 'codigo': 'personalizada'.")
        labels.update(code="", sheet=_custom_sheet(dict(labels["sheet"]), op))
    if "encaixe" in op:
        labels["fit"] = _choice(op["encaixe"], FITS, "encaixe")
    if "orientacao" in op:
        labels["rotation"] = _choice(op["orientacao"], ROTATIONS, "orientacao")
    if "borda_arte_mm" in op:
        labels["border_mm"] = _number(op, "borda_arte_mm", minimum=0)
    if "comecar_em" in op:
        labels["start"] = op["comecar_em"]
    if "ajuste_mm" in op:
        labels["shift_mm"] = list(op["ajuste_mm"] or (0, 0))
    settings = dict(layout_mode="auto", enabled=True, tiling=False, mode="labels", labels=labels,
                    paper_index=0, paper=[210, 297], auto_orientation=True, target_size_mm=[width, height],
                    margin_policy="separate", margin_enabled=False, crop_marks=False, positioned=False,
                    offset_mm=[0, 0], overlap_mm=0, dpi=300)
    from features.generator.output_layout import resolve_output_layout, output_bounds
    layout = resolve_output_layout(settings, output_bounds(document))
    title = labels["code"] or _saved_name(labels)
    name = f"Etiquetas {title}" if title else "Etiquetas"
    presets = dict(imposition.get("presets") or {})
    presets[name] = with_model_ratio_snapshot(
        dict(enabled=True, sheet_w=210, sheet_h=297, w=width, h=height, crop=False, bleed=False,
             output_layout=without_start(settings)), width, height)
    document["tiling_settings"] = settings
    document["imposition_settings"] = {**layout.imposition, "presets": presets, "active_preset_name": name}
    return describe(labels, (width, height))


def _saved_name(labels):
    """Nome da folha salva com as medidas deste modelo, se houver."""
    entry = None if labels["code"] else saved_like(sheet_from_settings(labels))
    return entry.code if entry else ""


def describe(labels, art):
    sheet = sheet_from_settings(labels)
    placement = place_art(sheet, art, fit=labels["fit"], rotation=labels["rotation"], border_mm=labels["border_mm"])
    printed = placement.printed_size
    saved = _saved_name(labels)
    return {"codigo": labels["code"] or CUSTOM, **({"folha_salva": saved} if saved else {}),
            **describe_sheet(sheet), "arte_girada": placement.rotated, "arte_mm": [round(printed[0], 2), round(printed[1], 2)],
            "comecar_em": labels["start"]}


def describe_sheet(sheet: LabelSheet):
    return {"folha_mm": [sheet.page_w, sheet.page_h], "etiqueta_mm": [sheet.label_w, sheet.label_h],
            "formato": next(name for name, shape in SHAPES.items() if shape == sheet.shape),
            "colunas": sheet.columns, "linhas": sheet.rows, "por_folha": sheet.capacity,
            "bordas_mm": {"esquerda": round(sheet.left, 2), "direita": round(sheet.right, 2),
                          "cima": round(sheet.top, 2), "baixo": round(sheet.bottom, 2)},
            "espacos_mm": [round(sheet.gap_x, 2), round(sheet.gap_y, 2)]}


_CHANGES = {"salvar": "Folha salva", "renomear": "Folha renomeada", "excluir": "Folha excluída"}


def _asked_change(args):
    """Qual mudança nas folhas salvas foi pedida; ``None`` só lista."""
    from .app import CliError
    chosen = [name for name in _CHANGES if getattr(args, name) is not None]
    if len(chosen) > 1:
        raise CliError("invalid_arguments", "Use só um de cada vez: --salvar, --renomear ou --excluir.")
    action = chosen[0] if chosen else None
    for option, owner, needed in (("medidas", "salvar", True), ("substituir", "salvar", False),
                                  ("novo_nome", "renomear", True)):
        given, flag = getattr(args, option) not in (None, False), f"--{option.replace('_', '-')}"
        if given and action != owner:
            raise CliError("invalid_arguments", f"{flag} vale só com --{owner}.")
        if needed and not given and action == owner:
            raise CliError("invalid_arguments", f"Use --{owner} junto com {flag}.")
    return action


def _change_saved(action, args):
    """Salva, renomeia ou exclui uma folha da pessoa: o mesmo que os botões da tela."""
    from .app import CliError
    from .authoring import read_json_input
    try:
        if action == "salvar":
            measures, _base_dir = read_json_input(args.medidas, "medidas")
            return save_sheet(args.salvar, _measured_sheet(measures), replace=args.substituir)
        if action == "renomear":
            return rename_sheet(args.renomear, args.novo_nome)
        return delete_sheet(args.excluir)
    except NameInUse as error:
        hint = " Use --substituir para trocar as medidas dela." if action == "salvar" else ""
        raise CliError("name_in_use", f"{error}{hint}") from error
    except EditError as error:
        raise CliError(error.code, error.message) from error
    except ValueError as error:
        raise CliError("invalid_value", str(error)) from error
    except OSError as error:
        raise CliError("write_failed", f"Não foi possível gravar as folhas salvas: {error}") from error


def _measured_sheet(op):
    """Uma folha com as mesmas chaves da operação 'etiquetas'. Só os espaços e o formato podem faltar."""
    allowed = (*MEASURES, "formato", "diametro_mm")
    unknown = sorted(set(op) - set(allowed)) if isinstance(op, dict) else ["o JSON deve ser um objeto"]
    if unknown:
        raise EditError("invalid_value", f"Medidas desconhecidas: {', '.join(unknown)}. Use: {', '.join(allowed)}.")
    return validated_sheet(_custom_sheet({}, op))


def _describe_entry(entry):
    return {"codigo": entry.code, "papel": entry.paper, "salva": entry.saved, **describe_sheet(entry.sheet)}


def cmd_etiquetas(args):
    action = _asked_change(args)
    if action:
        entry = _change_saved(action, args)
        if not args.json:
            print(f"{_CHANGES[action]}: {entry.code}")
        return {"folha": _describe_entry(entry)}
    wanted, name = (args.filtro or "").casefold().replace(" ", ""), search_key(args.filtro)
    entries = [entry for entry in saved_sheets() if name in search_key(entry.code)]
    entries += [entry for entry in CATALOG if wanted in entry.code.casefold()]
    if not args.json:
        for entry in entries:
            sheet = entry.sheet
            print(f"{entry.code:<8} {entry.paper:<6} {sheet.label_w:g} × {sheet.label_h:g} mm, "
                  f"{sheet.columns} × {sheet.rows} = {sheet.capacity} por folha"
                  + (", redonda" if sheet.shape == "round" else "") + (", salva" if entry.saved else ""))
    return {"etiquetas": [_describe_entry(entry) for entry in entries]}
