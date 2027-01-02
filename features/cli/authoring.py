"""Comandos de criação e edição de modelos (``criar``, ``editar``, ``documento``...).

Tudo o que a pessoa faz no editor pode ser feito aqui: criar um modelo em
branco ou a partir de um exemplo, adicionar e alterar camadas em mm, ajustar a
saída, importar e excluir modelos da biblioteca. As regras de proteção são as
mesmas da interface (ver ``saving.py``).
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from .app import EXIT_PASSWORD, EXIT_PROBLEM, CliError, _ensure_qt_application, _log, _open_model, \
    _read_password, _render_preview


# ---------------------------------------------------------------------------
# Entradas
# ---------------------------------------------------------------------------

def read_json_input(value: str, label: str):
    """Lê JSON de um arquivo, de ``-`` (entrada padrão) ou do próprio argumento."""
    base_dir = Path.cwd()
    if value == "-":
        raw = sys.stdin.read()
    else:
        stripped = value.strip()
        if stripped[:1] in ("[", "{"):
            raw = stripped
        else:
            path = Path(value).expanduser()
            if not path.is_file():
                raise CliError("file_not_found", f"Arquivo de {label} não encontrado: {path}.")
            if path.stat().st_size > 32 * 1024 * 1024:
                raise CliError("invalid_json", f"O arquivo de {label} excede 32 MiB.")
            raw = path.read_text(encoding="utf-8-sig")
            base_dir = path.resolve().parent
    try:
        return json.loads(raw), base_dir
    except json.JSONDecodeError as error:
        raise CliError("invalid_json", f"JSON de {label} inválido (linha {error.lineno}, coluna "
                       f"{error.colno}): {error.msg}.") from error


def _apply(document, operations, base_dir):
    from .editing import EditError, apply_operations
    try:
        return apply_operations(document, operations, base_dir=base_dir)
    except EditError as error:
        details = {"operacao": error.index + 1} if error.index is not None else None
        raise CliError(error.code, error.message, details=details) from error


def _save(document, destination, *, model, replace_existing=False, new_identity=False):
    from .saving import SaveError, save_document
    try:
        return save_document(document, destination, model=model, replace=replace_existing,
                             new_identity=new_identity)
    except SaveError as error:
        raise CliError(error.code, error.message,
                       EXIT_PASSWORD if error.password else EXIT_PROBLEM) from error


def _destination(model, output):
    from .saving import SaveError, resolve_destination
    try:
        return resolve_destination(model, output)
    except SaveError as error:
        raise CliError(error.code, error.message) from error


def _result_model(model, document, path):
    """Mesmo modelo, já com o documento editado, para descrever e pré-visualizar."""
    from .saving import combined_asset_provider
    return replace(model, document=document, path=Path(path) if path else model.path,
                   name=str(document.get("name") or model.name),
                   asset_provider=combined_asset_provider(model), snapshot=None)


def _finish(args, model, document, report, saved_path, *, simulated=False):
    from .describe import describe_model
    edited = _result_model(model, document, saved_path)
    result = {"operacoes": report}
    if simulated:
        result["simulacao"] = True
    else:
        result["arquivo"] = str(saved_path)
    if getattr(args, "previa", None):
        result["previa"] = _render_preview(edited, Path(args.previa), page_number=args.pagina_previa,
                                           max_side=args.lado_max)
    if not getattr(args, "sem_conferencia", False):
        from .checking import model_only_report
        result["conferencia"] = model_only_report(edited)
    result["modelo"] = describe_model(edited)
    if not args.json:
        for entry in report:
            details = ", ".join(f"{key}: {value}" for key, value in entry.items() if key != "op")
            print(f"✓ {entry['op']}" + (f" — {details}" if details else ""))
        if simulated:
            print("Simulação: nada foi gravado.")
        else:
            print(f"Modelo gravado em {saved_path}")
        if result.get("previa"):
            print(f"Prévia: {result['previa']['arquivo']}")
        if (result.get("conferencia") or {}).get("problemas"):
            from .checking import print_problems
            print_problems(result["conferencia"])
    return result


# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------

def blank_document(name: str, width_mm: float, height_mm: float, background: str = "#ffffff") -> dict:
    from core.model_document import CURRENT_SCHEMA_VERSION, _blank_page, normalize_model_document
    from .editing import DPI
    if not 5 <= width_mm <= 10_000 or not 5 <= height_mm <= 10_000:
        raise CliError("invalid_value", "Largura e altura devem estar entre 5 e 10.000 mm.")
    canvas = {"w": round(width_mm * DPI / 25.4), "h": round(height_mm * DPI / 25.4)}
    document = {
        "schema_version": CURRENT_SCHEMA_VERSION, "name": name, "canvas_size": canvas,
        "target_w_mm": float(width_mm), "target_h_mm": float(height_mm),
        "doc_aspect_ratio": width_mm / height_mm, "doc_proportion_locked": False,
        "document_size_preset": "custom", "guidelines_visible": True, "guidelines_locked": False,
        "placeholders": [],
    }
    document["pages"] = [_blank_page(document, "front")]
    document["pages"][0]["shapes"][0]["fill_color"] = background
    return normalize_model_document(document)


def cmd_exemplos(args):
    from core.model_types import CLI_NAMES
    from core.starter_templates import starter_catalog
    examples = [{"id": item.id, "tipo": CLI_NAMES[item.model_type], "titulo": item.title,
                 "descricao": item.description}
                for item in starter_catalog("model")]
    if not args.json:
        for item in examples:
            print(f"{item['id']} ({item['tipo']}): {item['titulo']} — {item['descricao']}")
    return {"exemplos": examples}


def _type_conflict(chosen, actual, origin):
    from core.model_types import CLI_NAMES
    if chosen is not None and chosen != actual:
        raise CliError("type_locked", f"{origin} é do tipo '{CLI_NAMES[actual]}', não "
                       f"'{CLI_NAMES[chosen]}'. O tipo de um modelo não muda.")


def cmd_criar(args):
    from core.model_types import (CARDS, LONG_TEXT, ORGANOGRAM, FROM_CLI_NAME, TYPE_KEY, model_type,
                                  with_model_type)
    from .saving import library_destination
    _ensure_qt_application()
    source = None
    if args.base and args.exemplo:
        raise CliError("invalid_arguments", "Use --base ou --exemplo, não os dois.")
    if args.nome.strip().lower().endswith(".fornax") and not args.saida:
        # Sem isto, o caminho inteiro virava o nome de um modelo da biblioteca.
        raise CliError("invalid_arguments", "O primeiro argumento é o nome do modelo, não o arquivo. "
                       "Para gravar num arquivo, informe também --saida.")
    chosen = FROM_CLI_NAME[args.tipo] if args.tipo else None
    try:
        if args.exemplo:
            from core.starter_templates import model_from_starter, starter_catalog
            template = next((item for item in starter_catalog("model") if item.id == args.exemplo), None)
            if template is None:
                raise CliError("example_not_found", f"Exemplo '{args.exemplo}' não encontrado. "
                               "Use 'exemplos' para ver a lista.")
            _type_conflict(chosen, template.model_type, f"O exemplo '{template.id}'")
            document, provider = model_from_starter(template)
            document.pop("__model_dir", None)
            document[TYPE_KEY] = template.model_type
            source = SimpleNamespace(kind="exemplo", path=template.path, protection="none",
                                     unlocked=False, asset_provider=provider, model_dir=None,
                                     model_id=None, password=None, name="", notice="",
                                     snapshot=None, close=lambda: None)
        elif args.base:
            source = _open_model(SimpleNamespace(modelo=args.base, senha_env=args.senha_env,
                                                 senha_stdin=args.senha_stdin))
            document = source.document
            document.pop("origin_info", None)
            _type_conflict(chosen, model_type(document), "O modelo base")
            document.setdefault(TYPE_KEY, model_type(document))
        else:
            # Textos longos começam numa folha A4 em pé; os outros, no tamanho de sempre.
            kind = chosen or CARDS
            default_width, default_height = (210.0, 297.0) if kind == LONG_TEXT else (148.0, 105.0)
            document = blank_document(args.nome,
                                      args.largura_mm if args.largura_mm is not None else default_width,
                                      args.altura_mm if args.altura_mm is not None else default_height,
                                      args.cor_fundo)
            if kind == ORGANOGRAM:
                from core.organogram import add_organogram
                document = add_organogram(document)
            with_model_type(document, kind)
        document["name"] = args.nome
        report = []
        if args.ops:
            operations, base_dir = read_json_input(args.ops, "operações")
            document, report, _files = _apply(document, operations, base_dir)
        else:
            document, report, _files = _apply(document, [{"op": "documento", "nome": args.nome}], None)
        destination = Path(args.saida).expanduser() if args.saida else library_destination(args.nome)
        saved = _save(document, destination, model=source, replace_existing=args.substituir,
                      new_identity=True)
        from .models import load_model
        reopened = load_model(str(saved), password=getattr(source, "password", None))
        try:
            return _finish(args, reopened, reopened.document, report, saved)
        finally:
            reopened.close()
    finally:
        if source is not None:
            source.close()


def cmd_editar(args):
    _ensure_qt_application()
    model = _open_model(args)
    try:
        if model.notice and model.protection != "none" and not model.unlocked:
            _log(args, f"Aviso: {model.notice}")
        operations, base_dir = read_json_input(args.ops, "operações")
        document, report, _files = _apply(model.document, operations, base_dir)
        if args.simular:
            return _finish(args, model, document, report, None, simulated=True)
        destination = _destination(model, args.saida)
        saved = _save(document, destination, model=model, replace_existing=args.substituir)
        return _finish(args, model, document, report, saved)
    finally:
        model.close()


def cmd_desfazer(args):
    """Volta à versão anterior do modelo (o ``.bak`` que cada gravação mantém).

    A versão atual passa a ser o novo ``.bak``: repetir o comando refaz a alteração.
    """
    from core.fornax_container import FornaxError
    from .models import ModelNotFound, PasswordRequired, _load_fornax
    current = _open_model(args)
    try:
        if current.kind != "fornax":
            raise CliError("unsupported", "Desfazer vale para modelos .fornax.")
        backup = Path(str(current.path) + ".bak")
        if not backup.is_file():
            raise CliError("nothing_to_undo", "Não há versão anterior guardada para este modelo.")
        try:
            previous = _load_fornax(backup, current.password)
        except PasswordRequired as error:
            raise CliError("password_required", str(error), EXIT_PASSWORD) from error
        except (ModelNotFound, FornaxError) as error:
            raise CliError("model_unreadable", f"A versão anterior não pôde ser lida: {error}") from error
        try:
            if previous.model_id != current.model_id:
                raise CliError("unsupported", "A cópia .bak pertence a outro modelo; nada foi alterado.")
            restored = replace(previous, path=current.path)
            saved = _save(previous.document, current.path, model=restored)
            report = [{"op": "desfazer", "restaurado_de": str(backup)}]
            return _finish(args, restored, previous.document, report, saved)
        finally:
            previous.close()
    finally:
        current.close()


def cmd_documento(args):
    from core.model_document import persistent_model_document
    model = _open_model(args)
    try:
        document = persistent_model_document(model.document)
        extracted = []
        if args.imagens:
            folder = Path(args.imagens).expanduser().resolve()
            folder.mkdir(parents=True, exist_ok=True)
            for page in [*document.get("pages", []), *([document["organogram"]]
                                                        if document.get("organogram") else [])]:
                references = [(page, "background_path")] if page.get("background_path") else []
                references += [(item, "path") for item in page.get("images", []) if item.get("path")]
                # Assinaturas nunca são extraídas: continuam só dentro do pacote.
                for holder, key in references:
                    reference = holder[key]
                    if Path(reference).is_absolute():
                        continue
                    target = folder / Path(reference).name
                    if model.asset_provider is not None:
                        target.write_bytes(bytes(model.asset_provider(reference)))
                    elif model.model_dir is not None:
                        target.write_bytes((model.model_dir / reference).read_bytes())
                    holder[key] = str(target)
                    extracted.append(str(target))
        text = json.dumps(document, ensure_ascii=False, indent=2)
        result = {"imagens_extraidas": extracted}
        if args.saida:
            output = Path(args.saida).expanduser()
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text + "\n", encoding="utf-8")
            result["arquivo"] = str(output.resolve())
            if not args.json:
                print(f"Documento salvo em {result['arquivo']}")
        elif args.json:
            result["documento"] = document
        else:
            print(text)
        return result
    finally:
        model.close()


def cmd_aplicar(args):
    from core.model_document import ModelDocumentError, normalize_model_document
    _ensure_qt_application()
    model = _open_model(args)
    try:
        document, _base_dir = read_json_input(args.documento, "documento")
        if not isinstance(document, dict):
            raise CliError("invalid_document", "O documento deve ser um objeto JSON (ver 'documento').")
        from core.model_types import TYPE_KEY, model_type
        current = model_type(model.document)
        document.setdefault(TYPE_KEY, current)
        _type_conflict(model_type(document), current, "O modelo")
        try:
            document = normalize_model_document(document)
            document.pop("__source_schema_version", None)
        except ModelDocumentError as error:
            raise CliError("invalid_document", f"Documento inválido: {error}") from error
        report = [{"op": "aplicar_documento"}]
        if args.simular:
            return _finish(args, model, document, report, None, simulated=True)
        destination = _destination(model, args.saida)
        saved = _save(document, destination, model=model, replace_existing=args.substituir)
        return _finish(args, model, document, report, saved)
    finally:
        model.close()


def cmd_importar(args):
    from core.fornax_container import FULL_MODE, PUBLIC_MODE, SIGNATURES_MODE, FornaxError
    from core.fornax_import import import_candidate, open_import_package
    from .saving import library_destination
    source = Path(args.arquivo).expanduser()
    if not source.is_file() or source.suffix.lower() != ".fornax":
        raise CliError("file_not_found", f"Informe um arquivo .fornax existente: {source}.")
    password = _read_password(args)
    try:
        with open_import_package(source) as candidates:
            candidate = candidates[0]
            mode = candidate.descriptor.mode
            with_signatures = bool(args.com_assinaturas)
            if mode == FULL_MODE and password is None:
                raise CliError("password_required", "Modelo integralmente protegido: informe a senha "
                               "com --senha-env ou --senha-stdin.", EXIT_PASSWORD)
            if with_signatures and password is None:
                raise CliError("password_required", "Para importar com assinaturas, informe a senha "
                               "(também protege a cópia local).", EXIT_PASSWORD)
            if mode == FULL_MODE:
                target = FULL_MODE
            elif with_signatures:
                target = mode if mode != PUBLIC_MODE else SIGNATURES_MODE
            else:
                target = PUBLIC_MODE
            name = args.nome or candidate.display_name
            destination = library_destination(name)
            saved = import_candidate(
                candidate, destination, include_signatures=with_signatures or mode == FULL_MODE,
                target_mode=target, transport_password=password, local_password=password,
                model_name=name, replace_existing=args.substituir,
            )
    except CliError:
        raise
    except FornaxError as error:
        exit_code = EXIT_PASSWORD if "senha" in str(error).casefold() else EXIT_PROBLEM
        raise CliError("import_failed", f"Não foi possível importar: {error}", exit_code) from error
    result = {"arquivo": str(saved.path), "nome": name, "protecao": saved.mode}
    if not args.json:
        print(f"Modelo '{name}' importado em {saved.path}")
    return result


def cmd_excluir(args):
    import shutil
    from core.legacy_copy import discard_legacy_copies
    from core.paths import get_models_dir
    from .models import ModelNotFound, _find_in_library
    if not args.confirmar:
        raise CliError("needs_confirmation", "Excluir é definitivo: repita com --confirmar.", 3)
    try:
        entry = _find_in_library(args.modelo)
    except ModelNotFound as error:
        raise CliError("model_not_found", str(error)) from error
    library = get_models_dir().resolve()
    path = entry.path.resolve()
    if path.parent != library:
        raise CliError("outside_library", "Só modelos da biblioteca podem ser excluídos.")
    if path.is_dir():
        shutil.rmtree(path)
    else:
        discard_legacy_copies(path)
        path.unlink()
    if not args.json:
        print(f"Modelo '{entry.display_name}' excluído.")
    return {"excluido": str(path), "nome": entry.display_name}


def cmd_fontes(args):
    from PySide6.QtGui import QFontDatabase
    _ensure_qt_application()
    families = sorted(set(QFontDatabase.families()), key=str.casefold)
    if args.filtro:
        families = [family for family in families if args.filtro.casefold() in family.casefold()]
    if not args.json:
        print("\n".join(families))
    return {"fontes": families, "padrao": "Inter 18pt"}


def cmd_operacoes(args):
    from .editing import OPERATION_HELP
    examples = [
        {"op": "adicionar_texto", "texto": "{nome}", "x_mm": 10, "y_mm": 40, "largura_mm": 128,
         "tamanho": 28, "negrito": True, "alinhamento": "centro", "cor": "#1f2a44"},
        {"op": "adicionar_forma", "forma": "retangulo", "x_mm": 0, "y_mm": 0, "largura_mm": 148,
         "altura_mm": 12, "cor_preenchimento": "#0b5394"},
        {"op": "adicionar_forma", "forma": "elipse", "x_mm": 54, "y_mm": 8, "largura_mm": 40,
         "altura_mm": 40, "campo_imagem": "foto"},
        {"op": "alterar", "alvo": "text:2", "texto": "Parabéns, {nome}!", "sombra": {"angulo_luz": 45}},
        {"op": "ordem", "alvo": "shape:5", "para": "tras"},
        {"op": "saida", "formato": "pdf-agrupado", "padrao_nome": "{nome} - {setor}"},
        {"op": "saida", "formato": "pdf-agrupado", "etiquetas": {"codigo": "6180", "orientacao": "automatica",
                                                                "borda_arte_mm": 1, "comecar_em": 1}},
        {"op": "adicionar_texto", "nome": "Cargo", "texto": "{cargo}", "largura_mm": 128, "tamanho": 14,
         "alinhamento": "centro", "abaixo_de": "Nome", "distancia_mm": 5, "alinhar": "centro"},
        {"op": "alinhar", "alvos": ["Logo", "Nome", "Cargo"], "para": "centro", "referencia": "pagina"},
        {"op": "distribuir", "alvos": ["Selo 1", "Selo 2", "Selo 3"], "direcao": "horizontal"},
        {"op": "adicionar_tabela", "nome": "Notas", "abaixo_de": "Nome", "distancia_mm": 8,
         "dados": [["Disciplina", "Nota"], ["Português", "{portugues}"], ["Matemática", "{matematica}"]],
         "larguras_colunas_mm": [90, 38], "cabecalho": True, "zebra": "#f2f5f9",
         "celulas": [{"linha": 2, "ate_linha": 3, "coluna": 2, "alinhamento": "centro"}]},
        {"op": "montar_organograma", "titulos": True, "largura_cartao_mm": 35, "estrutura": {
            "nome": "Direção", "pessoas": 1, "subordinados": [
                {"nome": "Financeiro", "pessoas": 3}, {"nome": "Pessoal", "pessoas": 6, "colunas": 3}]}},
        {"op": "adicionar_texto", "pagina": "quadro", "texto": "Quadro de pessoal", "largura_mm": 200,
         "tamanho": 30, "alinhamento": "centro", "acima_de": "Direção", "distancia_mm": 20, "alinhar": "centro"},
    ]
    result = {"operacoes": OPERATION_HELP, "exemplos": examples, "regras": [
        "Medidas em mm, a partir do canto superior esquerdo; tamanho de fonte em pt de verdade (12 = 12 pt do Word; aceita decimais); opacidade em %.",
        "Cores no formato #RRGGBB.",
        "'alvo' aceita o id (text:3, shape:5) ou o nome mostrado em Camadas; veja 'inspecionar'.",
        "Use {campo} no texto para dados variáveis: a coluna aparece na planilha.",
        "Imagens novas: caminho absoluto ou relativo ao arquivo de operações.",
        "As operações valem juntas: se uma falhar, nada é gravado.",
        "'pagina': 'frente' (padrão), 'verso' ou, nos organogramas, 'quadro' (o painel com os blocos; "
        "a frente é o cartão de uma pessoa).",
        "Posição relativa: abaixo_de, acima_de, a_direita_de, a_esquerda_de, centralizar_em, distancia_mm e "
        "alinhar valem em adicionar_* e alterar, no lugar de x_mm e y_mm, com o nome de outra camada ou 'pagina'.",
        "Camadas agrupadas andam juntas ao alinhar, distribuir e posicionar.",
        "Nas tabelas, linhas e colunas contam a partir de 1.",
        "Nos organogramas, o nome do bloco é o valor da coluna Bloco da tabela de dados.",
        "Uma chave que a operação não conhece volta em 'chaves_ignoradas'; dentro de estilo, borda, células e "
        "estrutura, ela é recusada.",
        "Depois de editar, a resposta traz 'conferencia'; com dados, use 'conferir --dados'.",
        "O tipo do modelo não muda: texto_corrido só em textos-longos, verso só em cartoes "
        "(ver 'criar --tipo').",
        "angulo_luz: 0° = luz da direita, 90° = de cima (sombra para baixo).",
    ]}
    if not args.json:
        for name, description in OPERATION_HELP.items():
            print(f"{name}: {description}")
    return result


def cmd_app(args):
    """Envia uma ação ao FORNAX aberto."""
    from features.workspace.live_control import LiveControlError, send_request
    request = {}
    if args.parametros:
        params, _base_dir = read_json_input(args.parametros, "parâmetros")
        if not isinstance(params, dict):
            raise CliError("invalid_json", "--parametros deve ser um objeto JSON.")
        request.update(params)
    request["acao"] = args.acao
    password = _read_password(args)
    if password is not None:
        request["senha"] = password
    try:
        # A conferência mede cada linha: numa tabela grande, leva mais que um pedido comum.
        seconds = args.tempo_limite or (120 if args.acao in ("conferir", "previa") else 15)
        reply = send_request(request, timeout_ms=seconds * 1000)
    except LiveControlError as error:
        raise CliError(error.code, error.message) from error
    if not reply.get("ok"):
        problem = reply.get("erro") or {}
        raise CliError(problem.get("codigo", "app_error"), problem.get("mensagem", "Falha no programa aberto."),
                       details=problem.get("detalhes"))
    reply.pop("ok", None)
    if not args.json:
        shown = {key: value for key, value in reply.items() if key != "png_base64"}
        print(json.dumps(shown, ensure_ascii=False, indent=2))
    return reply


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def add_parsers(sub, add_password_options):
    def output_options(parser, *, new=False):
        parser.add_argument("--saida", help=(
            "Arquivo .fornax de destino. Sem esta opção, o modelo é criado na biblioteca."
            if new else "Grava em outro arquivo .fornax. Sem esta opção, regrava o próprio modelo."))
        parser.add_argument("--substituir", action="store_true",
                            help="Permite sobrescrever um arquivo existente no destino.")
        parser.add_argument("--previa", metavar="PNG", help="Salva também uma prévia PNG do resultado.")
        parser.add_argument("--pagina-previa", type=int, default=1, help="Página da prévia (1 = frente).")
        parser.add_argument("--lado-max", type=int, default=1600, help="Maior lado da prévia, em pixels.")
        parser.add_argument("--sem-conferencia", action="store_true",
                            help="Não confere o resultado (a conferência sem dados vem em 'conferencia').")

    p = sub.add_parser("exemplos", description="Lista os exemplos prontos usados para criar modelos.")
    p.set_defaults(handler=cmd_exemplos)

    p = sub.add_parser("criar", description=(
        "Cria um modelo: em branco, a partir de um exemplo (--exemplo) ou como cópia de outro (--base). "
        "Pode receber operações de edição na mesma chamada (--ops)."))
    p.add_argument("nome", help="Nome do novo modelo.")
    p.add_argument("--tipo", choices=("cartoes", "textos-longos", "organograma"),
                   help="Tipo do modelo em branco (padrão: cartoes). Cada tipo tem só as ferramentas da "
                        "sua finalidade e não muda depois: texto corrido só em textos-longos, verso só em "
                        "cartoes, organograma só em organograma. Com --exemplo ou --base, o tipo vem deles.")
    p.add_argument("--largura-mm", type=float, default=None,
                   help="Largura em mm (modelo em branco; padrão 148, ou 210 em textos-longos).")
    p.add_argument("--altura-mm", type=float, default=None,
                   help="Altura em mm (modelo em branco; padrão 105, ou 297 em textos-longos).")
    p.add_argument("--cor-fundo", default="#ffffff", help="Cor do fundo (modelo em branco), #RRGGBB.")
    p.add_argument("--exemplo", help="Id de um exemplo (ver 'exemplos').")
    p.add_argument("--base", help="Modelo existente a copiar (arquivo, pasta ou nome na biblioteca).")
    p.add_argument("--ops", help="Operações de edição: arquivo JSON, '-' (entrada padrão) ou JSON direto.")
    output_options(p, new=True)
    add_password_options(p)
    p.set_defaults(handler=cmd_criar)

    p = sub.add_parser("editar", description=(
        "Aplica operações de edição a um modelo (ver 'operacoes'): adicionar, alterar, remover, "
        "duplicar e reordenar camadas; tamanho do documento; verso; formato e nome da saída."))
    p.add_argument("modelo", help="Arquivo .fornax, pasta de modelo ou nome na biblioteca.")
    p.add_argument("--ops", required=True,
                   help="Operações: arquivo JSON, '-' (entrada padrão) ou o JSON direto no argumento.")
    p.add_argument("--simular", action="store_true", help="Valida e descreve o resultado sem gravar.")
    output_options(p)
    add_password_options(p)
    p.set_defaults(handler=cmd_editar)

    p = sub.add_parser("desfazer", description=(
        "Volta o modelo à versão anterior (cada gravação guarda uma). Repetir o comando refaz."))
    p.add_argument("modelo", help="Arquivo .fornax ou nome na biblioteca.")
    p.add_argument("--previa", metavar="PNG", help="Salva também uma prévia PNG do resultado.")
    p.add_argument("--pagina-previa", type=int, default=1, help="Página da prévia (1 = frente).")
    p.add_argument("--lado-max", type=int, default=1600, help="Maior lado da prévia, em pixels.")
    add_password_options(p)
    p.set_defaults(handler=cmd_desfazer)

    p = sub.add_parser("operacoes", description="Descreve as operações aceitas por 'editar' e 'criar --ops'.")
    p.set_defaults(handler=cmd_operacoes)

    p = sub.add_parser("documento", description=(
        "Exporta o documento interno do modelo em JSON, para edição avançada com 'aplicar'. "
        "Atenção: neste formato as medidas estão em pixels da cena (300 por polegada)."))
    p.add_argument("modelo", help="Arquivo .fornax, pasta de modelo ou nome na biblioteca.")
    p.add_argument("--saida", help="Arquivo JSON de destino. Sem esta opção, imprime o documento.")
    p.add_argument("--imagens", metavar="PASTA",
                   help="Extrai as imagens (não as assinaturas) para a pasta e aponta o JSON para elas.")
    add_password_options(p)
    p.set_defaults(handler=cmd_documento)

    p = sub.add_parser("aplicar", description=(
        "Substitui o documento de um modelo por um JSON exportado com 'documento' e alterado. "
        "Caminhos absolutos de imagem são lidos do disco; os demais vêm do próprio modelo."))
    p.add_argument("modelo", help="Arquivo .fornax, pasta de modelo ou nome na biblioteca.")
    p.add_argument("--documento", required=True, help="Arquivo JSON, '-' (entrada padrão) ou JSON direto.")
    p.add_argument("--simular", action="store_true", help="Valida e descreve o resultado sem gravar.")
    output_options(p)
    add_password_options(p)
    p.set_defaults(handler=cmd_aplicar)

    p = sub.add_parser("importar", description="Copia um arquivo .fornax para a biblioteca, com identidade nova.")
    p.add_argument("arquivo", help="Arquivo .fornax recebido.")
    p.add_argument("--nome", help="Nome do modelo na biblioteca (padrão: o nome gravado no arquivo).")
    p.add_argument("--com-assinaturas", action="store_true",
                   help="Inclui as assinaturas; exige a senha, que também protege a cópia local.")
    p.add_argument("--substituir", action="store_true", help="Substitui um modelo de mesmo nome.")
    add_password_options(p)
    p.set_defaults(handler=cmd_importar)

    p = sub.add_parser("excluir", description="Exclui um modelo da biblioteca (definitivo).")
    p.add_argument("modelo", help="Nome do modelo na biblioteca.")
    p.add_argument("--confirmar", action="store_true", help="Confirma a exclusão definitiva.")
    p.set_defaults(handler=cmd_excluir)

    p = sub.add_parser("fontes", description="Lista as famílias de fontes disponíveis para os textos.")
    p.add_argument("--filtro", help="Mostra só as famílias que contêm este texto.")
    p.set_defaults(handler=cmd_fontes)

    from .edit_labels import cmd_etiquetas
    p = sub.add_parser("etiquetas", description=(
        "Lista as folhas de etiquetas prontas e as que a pessoa salvou, com as medidas em mm. Para usar uma: "
        "'editar' com a operação {\"op\": \"saida\", \"etiquetas\": {\"codigo\": \"6180\"}}. Também salva, renomeia "
        "e exclui as folhas da pessoa, que valem para todos os modelos."))
    p.add_argument("--filtro", help="Mostra só os códigos e nomes que contêm este texto.")
    p.add_argument("--salvar", metavar="NOME", help="Salva uma folha medida, com --medidas.")
    p.add_argument("--medidas", help=(
        "A folha em JSON, um arquivo JSON ou '-': folha_largura_mm, folha_altura_mm, etiqueta_largura_mm, "
        "etiqueta_altura_mm, colunas, linhas, borda_esquerda_mm, borda_cima_mm, espaco_colunas_mm, "
        "espaco_linhas_mm e formato; na redonda, diametro_mm."))
    p.add_argument("--substituir", action="store_true", help="Com --salvar, troca a folha salva de mesmo nome.")
    p.add_argument("--renomear", metavar="NOME", help="Muda o nome de uma folha salva, com --novo-nome.")
    p.add_argument("--novo-nome", help="O nome novo, com --renomear.")
    p.add_argument("--excluir", metavar="NOME", help="Exclui uma folha salva. Os modelos que a usam não mudam.")
    p.set_defaults(handler=cmd_etiquetas)

    p = sub.add_parser("app", description=(
        "Controla o FORNAX aberto na mesma conta de usuário. Ações: acoes, "
        "estado, modelos, selecionar_modelo, recarregar, desbloquear, planilha_ler, planilha_definir, "
        "planilha_limpar, planilha_resumo (colunas, tamanhos e vazios), conferir (o que sairia "
        "errado; aceita ignorar), previa (linha, pagina, lado_max, piores), formato, pasta_saida, pasta_imagens, "
        "gerar, parar, pdf_editavel (saida, linha, substituir: salva só esse item, para mudar em outro programa), "
        "abrir_editor, captura. A planilha fica só em memória."))
    p.add_argument("acao", help="Ação a executar (use 'acoes' para a lista).")
    p.add_argument("--parametros", help="Parâmetros da ação em JSON, por exemplo '{\"nome\": \"Crachá\"}', "
                                         "um arquivo JSON ou '-' (entrada padrão).")
    p.add_argument("--tempo-limite", type=int, help="Segundos de espera pela resposta (padrão: 15; 120 em "
                                                   "conferir e previa).")
    add_password_options(p)
    p.set_defaults(handler=cmd_app)


COMMANDS = ("app", "exemplos", "criar", "editar", "desfazer", "operacoes", "documento", "aplicar", "importar",
            "excluir", "fontes", "etiquetas")
