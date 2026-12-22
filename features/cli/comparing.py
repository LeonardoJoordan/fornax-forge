"""Comando ``comparar``: o modelo sobre a foto do documento que se quer refazer."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .app import CliError, _ensure_qt_application, _mask_preview, _open_model, _preview_row

LEGEND = {
    "sobrepor": "Vermelho: só na foto. Azul: só no modelo. Escuro: os dois coincidem.",
    "lado-a-lado": "Foto endireitada e modelo, na mesma escala. Régua em mm.",
    "referencia": "Foto endireitada, com a régua em mm da folha: leia nela as posições das camadas.",
    "foto": "Foto como está, com régua em %: leia nela os quatro cantos do papel para usar em --cantos.",
}


def _numbers(value, count, option) -> list[float]:
    """Aceita "1,2 3,4", "1;2;3;4" e JSON ([[1,2],[3,4]])."""
    found = [float(number) for number in re.findall(r"-?\d+(?:\.\d+)?", value)]
    if len(found) != count:
        raise CliError("invalid_value", f"{option} precisa de {count} números (com ponto nos decimais); "
                       f"recebi {len(found)}.")
    return found


def _corners(value):
    if not value:
        return None
    numbers = _numbers(value, 8, "--cantos")
    if any(not -20 <= number <= 120 for number in numbers):
        raise CliError("invalid_value", "--cantos usa % da largura e da altura da foto (0 a 100).")
    return tuple(zip(numbers[::2], numbers[1::2]))


def suggested_operations(document, page_id, layers) -> list[dict]:
    """As sugestões como operações de 'editar', para aplicar e comparar de novo."""
    from core.model_document import adapt_model_page
    from .edit_base import _Units
    units = _Units(document)
    boxes = {box.get("object_id"): box for box in adapt_model_page(document, page_id).get("boxes", [])}
    operations = []
    for layer in layers:
        if layer["no_lugar"]:
            continue
        operation = {"op": "alterar", "alvo": layer["camada"]}
        if page_id == "back":
            operation["pagina"] = "verso"
        move_x, move_y = layer["mover_x_mm"], layer["mover_y_mm"]
        box = boxes.get(layer["camada"])
        if "tamanho_sugerido_pt" in layer and box is not None:
            operation["tamanho"] = layer["tamanho_sugerido_pt"]
            needed = layer.pop("_largura_mm") + 2
            extra = needed - float(box.get("w", 0)) / units.sx
            if extra > 0:
                # A letra maior precisa caber numa linha só, crescendo para onde o texto cresce.
                operation["largura_mm"] = round(needed, 1)
                move_x -= extra * {"center": .5, "right": 1}.get(box.get("align", "left"), 0)
            if box.get("vertical_align", "top") == "top":
                operation["ajustar_altura"] = True
        if round(move_x, 1):
            operation["mover_x_mm"] = round(move_x, 1)
        if round(move_y, 1):
            operation["mover_y_mm"] = round(move_y, 1)
        if len(operation) > 2 + ("pagina" in operation):
            operations.append(operation)
    return operations


def cmd_comparar(args):
    from features.generator.reference_compare import PHOTO, PhotoError, ReferenceCompare, load_photo
    _ensure_qt_application()
    output = Path(args.saida).expanduser()
    if output.suffix.lower() != ".png":
        raise CliError("invalid_output", "A comparação é salva em PNG: use um nome terminado em .png.")
    if not 400 <= args.lado_max <= 6000:
        raise CliError("invalid_value", "--lado-max deve ficar entre 400 e 6000 pixels.")
    if not 0 <= args.grade_mm <= 500:
        raise CliError("invalid_value", "--grade-mm deve ficar entre 0 (sem régua) e 500.")
    corners = _corners(args.cantos)
    area = _numbers(args.area_mm, 4, "--area-mm") if args.area_mm else None
    photo_path = Path(args.referencia).expanduser()
    if output.resolve() == photo_path.resolve():
        raise CliError("invalid_output", "A comparação apagaria a imagem de referência: escolha outro nome.")
    model = _open_model(args)
    try:
        if model.document.get("organogram") is not None and args.modo != PHOTO:
            raise CliError("unsupported", "No organograma, a comparação ainda não existe: use a prévia.")
        plain, rich = _mask_preview(args, model, *_preview_row(args, model))
        try:
            compare = ReferenceCompare(
                model.document, load_photo(photo_path), corners=corners, page_number=args.pagina,
                row=(plain[0], rich[0]) if rich else None, asset_provider=model.asset_provider,
                model_dir=model.model_dir, image_dir=args.pasta_imagens or "")
            found = compare.compare(args.modo, area=area, max_side=args.lado_max, grid_mm=args.grade_mm)
        except PhotoError as error:
            raise CliError("invalid_reference", str(error)) from error
        output.parent.mkdir(parents=True, exist_ok=True)
        if not found.image.save(str(output), "PNG"):
            raise CliError("write_failed", f"Não foi possível salvar a comparação em {output}.")
        result = {"arquivo": str(output.resolve()), "largura_px": found.image.width(),
                  "altura_px": found.image.height(), "modo": args.modo, "legenda": LEGEND[args.modo],
                  "avisos": found.notes}
        if args.modo != PHOTO:
            result.update(folha_mm=[round(compare.width_mm, 2), round(compare.height_mm, 2)],
                          area_mm=list(found.area_mm), pixels_por_mm=found.pixels_per_mm,
                          cores_da_foto=found.colors)
        if found.layers or found.unmatched:
            result["operacoes_sugeridas"] = suggested_operations(
                model.document, compare.page.id, found.layers)
            for layer in found.layers:
                layer.pop("_largura_mm", None)
            result["camadas"], result["sem_correspondencia"] = found.layers, found.unmatched
    finally:
        model.close()
    if not args.json:
        for note in found.notes:
            print(f"Aviso: {note}")
        for layer in found.layers:
            if layer["no_lugar"]:
                print(f"{layer['nome']}: no lugar ({layer['coincidencia']}%)")
            else:
                size = f", letra de {layer['tamanho_sugerido_pt']} pt" if "tamanho_sugerido_pt" in layer else ""
                print(f"{layer['nome']}: mover {layer['mover_x_mm']} mm em X e {layer['mover_y_mm']} mm em Y{size} "
                      f"({layer['coincidencia']}%)")
        for layer in found.unmatched:
            print(f"{layer['nome']}: não achei na foto; confira na imagem")
        if result.get("operacoes_sugeridas"):
            print("Para aplicar: editar --ops '" + json.dumps(result["operacoes_sugeridas"], ensure_ascii=False) + "'")
        print(f"Comparação salva em {result['arquivo']}. {result['legenda']}")
    return result


def add_parsers(sub, add_password_options):
    from features.generator.reference_compare import MODES
    p = sub.add_parser("comparar", description=(
        "Refaz um documento que já existe: põe o modelo sobre a foto (ou digitalização) dele e diz quantos mm "
        "falta mover cada camada e o tamanho da letra. Passos: 1) crie o modelo em branco no tamanho do papel; "
        "2) modo 'foto', para ler os quatro cantos do papel; 3) modo 'referencia', para ler as posições em mm e as "
        "cores; 4) crie as camadas com 'editar'; 5) modo 'sobrepor' e aplique 'operacoes_sugeridas', até as "
        "camadas ficarem no lugar. Escreva nas camadas o mesmo texto do documento (ou passe-o em --dados)."))
    p.add_argument("modelo", help="Arquivo .fornax, pasta de modelo ou nome na biblioteca.")
    p.add_argument("--referencia", required=True, help="Foto ou digitalização do documento (PNG ou JPG).")
    p.add_argument("--saida", required=True, help="Arquivo PNG de destino.")
    p.add_argument("--modo", choices=MODES, default=MODES[0],
                   help="sobrepor: vermelho é a foto e azul é o modelo; lado-a-lado; referencia: só a foto "
                        "endireitada, com régua em mm; foto: a foto como está, com régua em porcentagem para achar os cantos.")
    p.add_argument("--cantos", metavar="X,Y",
                   help="Cantos do papel na foto, em porcentagem da largura e da altura, nesta ordem: superior esquerdo, "
                        "superior direito, inferior direito, inferior esquerdo. Exemplo: \"9,12.5 92,8 95.5,90 5,86\". "
                        "Sem isto, a foto inteira é o papel (digitalização já recortada).")
    p.add_argument("--area-mm", metavar="X,Y,L,A",
                   help="Mostra só um pedaço da folha, ampliado: x, y, largura e altura em mm.")
    p.add_argument("--grade-mm", type=float, default=10.0, help="Distância entre as linhas da régua; 0 tira a régua.")
    p.add_argument("--pagina", type=int, default=1, help="Página do modelo (1 = frente).")
    p.add_argument("--lado-max", type=int, default=1600, help="Maior lado da imagem, em pixels.")
    p.add_argument("--dados", help="Valores do documento da foto, para os campos {campo} ficarem iguais: JSON "
                                   "direto ([{\"nome\": \"Ana\"}]), CSV ou TSV.")
    p.add_argument("--linha", type=int, default=1, help="Registro dos dados a usar (começa em 1).")
    p.add_argument("--pasta-imagens", help="Pasta das imagens variáveis (fotos).")
    add_password_options(p)
    p.set_defaults(handler=cmd_comparar)


COMMANDS = ("comparar",)
