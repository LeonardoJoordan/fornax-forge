"""Comandos de linha do FORNAX Forge.

Uso: ``python -m features.cli <comando> ...`` ou ``python main.py <comando> ...``.
Com ``--json`` a resposta sai em uma única linha JSON no stdout; mensagens de
progresso vão para o stderr. Códigos de saída:

* 0 — sucesso;
* 1 — falha durante a geração;
* 2 — problema de entrada (modelo, dados, configuração);
* 3 — aviso que exige confirmação explícita (ver ``--aceitar-sem-links``);
* 4 — senha necessária ou incorreta.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

EXIT_OK = 0
EXIT_GENERATION_FAILED = 1
EXIT_PROBLEM = 2
EXIT_NEEDS_CONFIRMATION = 3
EXIT_PASSWORD = 4

from features.generator.job import MAX_GENERATION_ITEMS as DEFAULT_MAX_ITEMS  # noqa: E402

MODE_ALIASES = {
    "png": "png",
    "jpeg": "jpeg",
    "jpg": "jpeg",
    "pdf": "pdf_item",
    "pdf-item": "pdf_item",
    "pdf_item": "pdf_item",
    "pdf-agrupado": "pdf_grouped",
    "pdf_grouped": "pdf_grouped",
    "pdf-grouped": "pdf_grouped",
}


class CliError(Exception):
    def __init__(self, code: str, message: str, exit_code: int = EXIT_PROBLEM, *, details=None,
                 title: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.exit_code = exit_code
        self.details = details
        self.title = title


# ---------------------------------------------------------------------------
# Infraestrutura
# ---------------------------------------------------------------------------

def _ensure_qt_application():
    """Cria a aplicação Qt sem janelas, com as mesmas fontes da interface."""
    if sys.platform != "win32":
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from core.qt_bootstrap import configure_qt_environment
    configure_qt_environment()
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication([sys.argv[0]])
        from core.settings import SETTINGS_APPLICATION, SETTINGS_ORGANIZATION
        from core.ui_font import install_ui_font
        app.setOrganizationName(SETTINGS_ORGANIZATION)
        app.setApplicationName(SETTINGS_APPLICATION)
        install_ui_font(app)
    return app


def _read_password(args) -> str | None:
    if getattr(args, "senha_env", None):
        value = os.environ.get(args.senha_env)
        if value is None:
            raise CliError("password_env_missing",
                           f"A variável de ambiente '{args.senha_env}' não está definida.", EXIT_PASSWORD)
        return value
    if getattr(args, "senha_stdin", False):
        return sys.stdin.readline().rstrip("\r\n")
    return None


def _open_model(args):
    from core.fornax_container import FornaxError
    from .models import ModelNotFound, PasswordRequired, load_model
    try:
        return load_model(args.modelo, password=_read_password(args))
    except PasswordRequired as error:
        raise CliError("password_required", str(error), EXIT_PASSWORD) from error
    except ModelNotFound as error:
        raise CliError("model_not_found", str(error)) from error
    except FornaxError as error:
        exit_code = EXIT_PASSWORD if "senha" in str(error).casefold() else EXIT_PROBLEM
        raise CliError("model_unreadable", str(error), exit_code) from error


def _load_data(args, model):
    from .data_files import DataFileError, load_records
    try:
        return load_records(args.dados, model.document)
    except DataFileError as error:
        raise CliError("invalid_data", str(error)) from error
    except OSError as error:
        raise CliError("invalid_data", f"Não foi possível ler os dados: {error}") from error


def _log(args, message: str):
    if not getattr(args, "silencioso", False):
        print(message, file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------

def cmd_listar(args):
    from .models import library_models
    models = []
    for entry in library_models():
        models.append({
            "nome": entry.display_name,
            "arquivo": str(entry.path),
            "tipo": entry.kind,
            "protecao": entry.descriptor.mode if entry.descriptor else "none",
        })
    if not args.json:
        for model in models:
            lock = "" if model["protecao"] == "none" else f"  [protegido: {model['protecao']}]"
            print(f"{model['nome']}  —  {model['arquivo']}{lock}")
    return {"modelos": models}


def cmd_inspecionar(args):
    from .describe import describe_model
    model = _open_model(args)
    try:
        description = describe_model(model)
    finally:
        model.close()
    if not args.json:
        info = description["modelo"]
        print(f"Modelo: {info['nome']} ({info['caminho']})")
        print(f"Proteção: {info['protecao']}" + (" — desbloqueado" if info["desbloqueado"] else ""))
        if info["aviso"]:
            print(f"Aviso: {info['aviso']}")
        width, height = description["tamanho_mm"]
        print(f"Tipo de modelo: {description['tipo_de_modelo']}")
        print(f"Tamanho: {width} × {height} mm; páginas: {len(description['paginas'])}")
        print("Colunas de dados: " + ", ".join(column["name"] for column in description["colunas_de_dados"]))
        if description["campos_de_imagem"]:
            print("Campos de imagem: " + ", ".join(description["campos_de_imagem"]))
        if description["organograma"]:
            print("Blocos do organograma: " + ", ".join(description["organograma"]["blocos"]))
        print(f"Saída padrão: {description['saida']['modo_padrao']}; "
              f"nome dos arquivos: {description['saida']['padrao_nome_arquivo']}")
        for page in description["paginas"]:
            print(f"\nPágina {page['pagina']}:")
            for layer in page["camadas"]:
                extra = f" — \"{layer['texto']}\"" if layer.get("texto") else ""
                print(f"  {layer['id']} [{layer['tipo']}] {layer['nome']} "
                      f"@ ({layer['x_mm']}, {layer['y_mm']}) mm{extra}")
    return description


def _preview_row(args, model):
    """Primeira linha (ou ``--linha``) dos dados como a prévia da planilha."""
    if not args.dados:
        return None, None
    from features.generator.job import expand_records
    loaded = _load_data(args, model)
    for warning in loaded.warnings:
        _log(args, f"Aviso: {warning}")
    index = (args.linha or 1) - 1
    if not 0 <= index < len(loaded.records):
        raise CliError("invalid_row", f"Linha {args.linha} inexistente; os dados têm "
                       f"{len(loaded.records)} registro(s).")
    organogram = model.document.get("organogram") is not None
    records = loaded.records if organogram else [loaded.records[index]]
    if not organogram:
        records[0].copies = 1
    plain, rich, _sources = expand_records(records, model.slug, organogram=organogram)
    return plain, rich


def preview_image(document, asset_provider, *, plain=None, rich=None, page_number=1, max_side=1600,
                  image_dir=""):
    """Prévia em memória, usada também pelo controle do programa aberto."""
    if document.get("organogram") is not None:
        from features.generator.organogram import OrganogramRenderer
        renderer = OrganogramRenderer(
            document, plain or [], rich or [], asset_provider=asset_provider,
            dynamic_image_dir=image_dir, layout_preview=not plain,
        )
        return renderer.preview(max_side=max_side)
    from features.generator.renderer import renderers_for_document
    renderers = renderers_for_document(document, image_dir, asset_provider=asset_provider)
    page = page_number - 1
    if not 0 <= page < len(renderers):
        raise CliError("invalid_page", f"Página {page_number} inexistente; o modelo tem "
                       f"{len(renderers)} página(s).")
    return renderers[page].render_preview_image(rich[0] if rich else None, max_side)


def _render_preview(model, output: Path, *, plain=None, rich=None, page_number=1, max_side=1600,
                    image_dir=""):
    output = Path(output).expanduser()
    if output.suffix.lower() != ".png":
        raise CliError("invalid_output", "A prévia é salva em PNG: use um nome terminado em .png.")
    output.parent.mkdir(parents=True, exist_ok=True)
    image = preview_image(model.document, model.asset_provider, plain=plain, rich=rich,
                          page_number=page_number, max_side=max_side, image_dir=image_dir)
    if not image.save(str(output), "PNG"):
        raise CliError("write_failed", f"Não foi possível salvar a prévia em {output}.")
    return {"arquivo": str(output.resolve()), "largura_px": image.width(), "altura_px": image.height()}


def cmd_previa(args):
    _ensure_qt_application()
    model = _open_model(args)
    try:
        if args.piores is not None:
            from .checking import preview_worst_cases
            result = preview_worst_cases(args, model, Path(args.saida).expanduser())
        else:
            plain, rich = _preview_row(args, model)
            result = _render_preview(model, Path(args.saida), plain=plain, rich=rich,
                                     page_number=args.pagina, max_side=args.lado_max,
                                     image_dir=args.pasta_imagens or "")
    finally:
        model.close()
    if not args.json:
        for case in result.get("casos", ()):
            print(f"Linha {case['linha']}: {', '.join(case['motivos']) or 'sem problemas'}")
        print(f"Prévia salva em {result['arquivo']} ({result['largura_px']} × {result['altura_px']} px)")
    return result


def cmd_pdf_editavel(args):
    """Um registro em PDF com textos e imagens separados, para mudar em outro programa."""
    from features.generator.editable_pdf import check_editable, save_editable_pdf
    from features.generator.job import GenerationProblem, check_dynamic_images
    _ensure_qt_application()
    output = editable_pdf_output(args.saida, args.substituir)
    model = _open_model(args)
    try:
        check_editable(model.document)
        plain, rich = _preview_row(args, model)
        plain, rich = (rows[0] if rows else {"modelo": model.slug} for rows in (plain, rich))
        images = args.pasta_imagens or ""
        check_dynamic_images(model.document, [plain], [(args.linha or 1) - 1], images)
        output.parent.mkdir(parents=True, exist_ok=True)
        saved = save_editable_pdf(model.document, output, plain, rich, asset_provider=model.asset_provider,
                                  dynamic_image_dir=images)
    except GenerationProblem as problem:
        hint = " (Use --pasta-imagens.)" if problem.code == "dynamic_image_dir_missing" else ""
        raise CliError(problem.code, problem.message + hint, details=problem.details, title=problem.title) from problem
    except ValueError as error:
        raise CliError("unsupported", str(error)) from error
    except OSError as error:
        raise CliError("write_failed", f"Não foi possível salvar {output}: {error}") from error
    finally:
        model.close()
    result = editable_pdf_reply(saved)
    if not args.json:
        print(f"PDF editável salvo em {result['arquivo']} ({result['paginas']} página(s))")
        if result.get("aviso"):
            print(result["aviso"])
    return result


def editable_pdf_output(value, replace) -> Path:
    """Destino conferido; serve também ao controle do programa aberto."""
    output = Path(value).expanduser()
    if output.suffix.lower() != ".pdf":
        raise CliError("invalid_output", "Use um nome terminado em .pdf.")
    if output.exists() and not replace:
        raise CliError("already_exists", f"Já existe um arquivo em {output}. Use 'substituir' para trocá-lo.")
    return output


def editable_pdf_reply(saved) -> dict:
    result = {"arquivo": str(saved.path.resolve()), "paginas": saved.pages, "assinaturas_de_fora": saved.signatures}
    if saved.signatures:
        result["aviso"] = ("As assinaturas não entram no PDF editável, para não serem copiadas; o espaço delas "
                           "fica em branco. Para o documento assinado, use gerar.")
    return result


def cmd_gerar(args):
    from features.generator.job import (
        GenerationProblem, GenerationRequest, check_dynamic_images, check_links_in_raster,
        expand_records, prepare_generation, stored_tiling_settings,
    )
    from features.generator.image_output import restored_export_mode
    from core.model_document import adapt_model_page

    app = _ensure_qt_application()
    model = _open_model(args)
    handed_over = False
    try:
        if model.notice:
            _log(args, f"Aviso: {model.notice}")
        loaded = _load_data(args, model)
        for warning in loaded.warnings:
            _log(args, f"Aviso: {warning}")
        organogram = model.document.get("organogram") is not None
        rows_plain, rows_rich, source_rows = expand_records(loaded.records, model.slug,
                                                            organogram=organogram)
        if not rows_plain:
            raise CliError("empty_data", "Os dados não produzem nenhum item (tabela vazia ou cópias = 0).")
        if len(rows_plain) > args.max_itens:
            raise CliError(
                "too_many_items",
                f"Os dados produzem {len(rows_plain)} itens, acima do limite de {args.max_itens}. "
                "Revise a coluna Cópias ou aumente --max-itens conscientemente.",
                details={"itens": len(rows_plain), "limite": args.max_itens},
            )

        front = adapt_model_page(model.document, "front")
        mode = MODE_ALIASES[args.formato] if args.formato else restored_export_mode(front)
        pattern = args.padrao or front.get("output_suffix") or "{modelo}"
        directory = args.pasta_imagens or ""

        try:
            check_dynamic_images(model.document, rows_plain, source_rows, directory)
            if not args.aceitar_sem_links:
                check_links_in_raster(model.document, mode)
        except GenerationProblem as problem:
            exit_code = EXIT_NEEDS_CONFIRMATION if problem.needs_confirmation else EXIT_PROBLEM
            message = problem.message
            if problem.needs_confirmation:
                message += "\n(Use --aceitar-sem-links para confirmar.)"
            elif problem.code == "dynamic_image_dir_missing":
                message += " (Use --pasta-imagens.)"
            raise CliError(problem.code, message, exit_code, details=problem.details,
                           title=problem.title) from problem

        if args.simular:
            result = {"simulacao": True, "itens": len(rows_plain), "registros": len(loaded.records),
                      "modo": mode, "padrao_nome_arquivo": pattern, "avisos": loaded.warnings}
            if not args.json:
                print(f"Simulação: {len(rows_plain)} item(ns) de {len(loaded.records)} registro(s), "
                      f"modo {mode}. Nada foi gerado.")
            return result

        from core.performance import ExportPerformance
        from core.settings import get_app_settings
        settings = get_app_settings()
        request = GenerationRequest(
            document=model.document,
            rows_plain=rows_plain,
            rows_rich=rows_rich,
            source_rows=source_rows,
            output_base=Path(args.saida).expanduser(),
            export_mode=mode,
            settings=settings,
            performance=ExportPerformance(),
            filename_pattern=pattern,
            tiling_settings=stored_tiling_settings(model.document),
            dynamic_image_dir=directory,
            asset_provider=model.asset_provider,
            authorized_snapshot=model.snapshot,
            protected_content=model.protected_content,
            model_dir=model.model_dir,
        )
        try:
            started = prepare_generation(request)
        except GenerationProblem as problem:
            model.snapshot = None  # prepare_generation já liberou a autorização.
            raise CliError(problem.code, problem.message, details=problem.details,
                           title=problem.title) from problem
        handed_over = True  # o worker libera a autorização ao terminar
        return _run_worker(args, app, started, len(rows_plain), mode, loaded.warnings)
    finally:
        if not handed_over:
            model.close()


def _run_worker(args, app, started, item_count, mode, warnings):
    from PySide6.QtCore import QEventLoop, QTimer
    from core.compiled_slots import release_connected_objects
    errors: list[str] = []
    loop = QEventLoop()
    worker = started.worker
    last_progress = [-1]

    def on_progress(value):
        if value != last_progress[0] and value % 10 == 0:
            last_progress[0] = value
            _log(args, f"{value}%")

    worker.progress_updated.connect(on_progress)
    worker.log_updated.connect(lambda message: _log(args, message))
    worker.error_occurred.connect(errors.append)
    # Uma recusa no planejamento termina dentro de ``start()``, antes do laço:
    # sem esta marca, o laço esperaria para sempre por um sinal que já passou.
    finished = [False]

    def on_finished():
        finished[0] = True
        loop.quit()

    worker.finished_process.connect(on_finished)
    # Mantém o Python atento a Ctrl+C enquanto o laço do Qt está ativo.
    heartbeat = QTimer()
    heartbeat.start(200)
    heartbeat.timeout.connect(lambda: None)
    worker.start()
    try:
        if not finished[0]:
            loop.exec()
    except KeyboardInterrupt:
        worker.stop()
        errors.append("Geração interrompida pelo usuário.")
    finally:
        heartbeat.stop()
    if hasattr(worker, "wait"):
        worker.wait()
    # O gerenciador avisa o fim quando o último item fica pronto, mas as
    # threads ainda saem de run(). Sem esperar, o processo termina com elas
    # rodando e o Qt aborta (código 134), mesmo com os arquivos gravados.
    for thread in [*getattr(worker, "workers", []), getattr(worker, "assembler_worker", None)]:
        if thread is not None and hasattr(thread, "wait"):
            thread.wait()
    app.processEvents()
    # O servidor MCP gera várias vezes no mesmo processo.
    release_connected_objects()

    files = sorted(str(path) for path in started.output_dir.rglob("*") if path.is_file()
                   and not path.name.startswith("."))
    result = {
        "pasta": str(started.output_dir),
        "arquivos": files,
        "itens": item_count,
        "modo": mode,
        "tipo": started.kind,
        "avisos": warnings,
    }
    if errors:
        raise CliError("generation_failed", errors[0], EXIT_GENERATION_FAILED,
                       details={**result, "erros": errors})
    if not args.json:
        print(f"Gerado(s) {len(files)} arquivo(s) em {started.output_dir}")
    return result


def cmd_comandos(args, parser):
    """Descreve os comandos e parâmetros em JSON, para integração com IAs."""
    commands = []
    subparsers = next(action for action in parser._actions
                      if isinstance(action, argparse._SubParsersAction))
    for name, subparser in subparsers.choices.items():
        params = []
        for action in subparser._actions:
            if isinstance(action, argparse._HelpAction):
                continue
            params.append({
                "nome": action.option_strings[-1] if action.option_strings else action.dest,
                "posicional": not action.option_strings,
                "obrigatorio": bool(action.required) if action.option_strings else True,
                "descricao": action.help or "",
                "opcoes": list(action.choices) if action.choices else None,
                "padrao": action.default if action.default not in (None, argparse.SUPPRESS) else None,
                "tipo": "booleano" if action.nargs == 0 else "texto",
            })
        commands.append({"comando": name, "descricao": subparser.description or "",
                         "parametros": params})
    from .editing import OPERATION_HELP
    result = {"comandos": commands, "operacoes_de_edicao": OPERATION_HELP,
              "servidor_mcp": "fornax-forge mcp (ou python main.py mcp)", "codigos_de_saida": {
        "0": "sucesso", "1": "falha na geração", "2": "problema de entrada",
        "3": "confirmação necessária", "4": "senha necessária ou incorreta"}}
    if not args.json:
        for command in commands:
            print(f"{command['comando']}: {command['descricao']}")
    return result


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def _add_password_options(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--senha-env", metavar="VARIAVEL",
                       help="Nome da variável de ambiente que contém a senha do modelo protegido. "
                            "A senha nunca é aceita diretamente na linha de comando.")
    group.add_argument("--senha-stdin", action="store_true",
                       help="Lê a senha do modelo protegido da primeira linha da entrada padrão.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fornax",
        description="FORNAX Forge sem janela: criar e editar modelos, gerar materiais, prévias e "
                    "controlar o programa aberto.",
    )
    parser.add_argument("--json", action="store_true",
                        help="Responde com uma linha JSON no stdout (recomendado para automações).")
    parser.add_argument("--silencioso", action="store_true", help="Não mostra progresso no stderr.")
    sub = parser.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("listar", description="Lista os modelos da biblioteca.")
    p.set_defaults(handler=cmd_listar)

    p = sub.add_parser("inspecionar", description=(
        "Descreve um modelo: tamanho, páginas, camadas (em mm), colunas de dados, "
        "campos de imagem, blocos de organograma e saída padrão."))
    p.add_argument("modelo", help="Arquivo .fornax, pasta de modelo ou nome na biblioteca.")
    _add_password_options(p)
    p.set_defaults(handler=cmd_inspecionar)

    p = sub.add_parser("previa", description="Renderiza uma prévia PNG do modelo, opcionalmente com uma linha de dados.")
    p.add_argument("modelo", help="Arquivo .fornax, pasta de modelo ou nome na biblioteca.")
    p.add_argument("--saida", required=True, help="Arquivo PNG de destino.")
    p.add_argument("--dados", help="CSV, TSV ou JSON com os dados, ou o JSON direto no argumento.")
    p.add_argument("--piores", type=int, metavar="N",
                   help="Em vez de uma linha, mostra lado a lado os N registros mais arriscados (textos mais "
                        "longos e mais curtos, campos vazios, problemas), com as camadas problemáticas "
                        "contornadas em vermelho. Sugestão: 6.")
    p.add_argument("--linha", type=int, default=1, help="Registro dos dados usado na prévia (começa em 1).")
    p.add_argument("--pagina", type=int, default=1, help="Página do modelo (1 = frente).")
    p.add_argument("--lado-max", type=int, default=1600, help="Maior lado da imagem, em pixels.")
    p.add_argument("--pasta-imagens", help="Pasta das imagens variáveis (fotos).")
    _add_password_options(p)
    p.set_defaults(handler=cmd_previa)

    p = sub.add_parser("gerar", description="Gera o material em lote a partir de um arquivo de dados.")
    p.add_argument("modelo", help="Arquivo .fornax, pasta de modelo ou nome na biblioteca.")
    p.add_argument("--dados", required=True,
                   help="CSV, TSV ou JSON; a primeira linha nomeia as colunas. Aceita também o JSON direto no "
                        "argumento: [{\"nome\": \"Ana\"}].")
    p.add_argument("--saida", required=True,
                   help="Pasta base; cada geração cria nela uma subpasta 'FORNAX - Forja nº N'.")
    p.add_argument("--formato", choices=sorted(MODE_ALIASES),
                   help="Formato de saída. Sem esta opção, usa o último formato salvo no modelo.")
    p.add_argument("--padrao", help="Padrão do nome dos arquivos, por exemplo '{nome} - {cargo}'.")
    p.add_argument("--pasta-imagens", help="Pasta das imagens variáveis (fotos).")
    p.add_argument("--aceitar-sem-links", action="store_true",
                   help="Confirma gerar imagens de um modelo com links (links só existem em PDF).")
    p.add_argument("--max-itens", type=int, default=DEFAULT_MAX_ITEMS,
                   help="Limite de segurança de itens produzidos (após as cópias).")
    p.add_argument("--simular", action="store_true", help="Valida tudo e informa a quantidade, sem gerar arquivos.")
    _add_password_options(p)
    p.set_defaults(handler=cmd_gerar)

    p = sub.add_parser("pdf-editavel", description=(
        "Salva um registro em um PDF com textos, formas e imagens separados, para mudar em programas como o "
        "LibreOffice Draw e o Inkscape. As assinaturas ficam de fora. Para imprimir, use 'gerar'."))
    p.add_argument("modelo", help="Arquivo .fornax, pasta de modelo ou nome na biblioteca.")
    p.add_argument("--saida", required=True, help="Arquivo PDF de destino.")
    p.add_argument("--dados", help="CSV, TSV ou JSON com os dados, ou o JSON direto no argumento.")
    p.add_argument("--linha", type=int, default=1, help="Registro dos dados que será salvo (começa em 1).")
    p.add_argument("--pasta-imagens", help="Pasta das imagens variáveis (fotos).")
    p.add_argument("--substituir", action="store_true", help="Troca o arquivo de destino, se ele já existir.")
    _add_password_options(p)
    p.set_defaults(handler=cmd_pdf_editavel)

    from .authoring import add_parsers
    add_parsers(sub, _add_password_options)
    from .checking import add_parsers as add_check_parsers
    add_check_parsers(sub, _add_password_options)
    from .comparing import add_parsers as add_compare_parsers
    add_compare_parsers(sub, _add_password_options)

    p = sub.add_parser("comandos", description="Lista comandos e parâmetros (use com --json).")
    p.set_defaults(handler=None)
    return parser


COMMANDS = frozenset(("listar", "inspecionar", "previa", "gerar", "comandos", "exemplos", "criar",
                      "editar", "desfazer", "operacoes", "documento", "aplicar", "importar", "excluir", "fontes",
                      "etiquetas", "app", "mcp", "conferir", "comparar", "pdf-editavel"))


def is_cli_invocation(argv) -> bool:
    """``main.py`` usa a CLI quando o primeiro argumento é um comando ou opção global."""
    return len(argv) > 1 and (argv[1] in COMMANDS or argv[1] in ("--json", "--silencioso", "--help", "-h"))


def _use_utf8_stdio() -> None:
    """Fixa UTF-8 na entrada e na saída padrão, em qualquer sistema.

    Com entrada ou saída redirecionada, o Python do Windows usa a página de
    código local (cp1252): acentos vindos de um cliente MCP, de ``--ops -`` ou
    de ``--senha-stdin`` chegariam corrompidos, e a resposta ``--json`` sairia
    ilegível para quem lê em UTF-8. No Linux e no macOS isso já é o padrão.
    O ``-sig`` aceita a marca BOM que alguns programas do Windows enviam.
    """
    for stream, encoding in ((sys.stdin, "utf-8-sig"), (sys.stdout, "utf-8"), (sys.stderr, "utf-8")):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding=encoding)
        except (OSError, ValueError):
            pass


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    _use_utf8_stdio()
    if argv[:1] == ["mcp"]:
        from .mcp_server import main as mcp_main
        return mcp_main()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.comando == "comandos":
            result = cmd_comandos(args, parser)
        else:
            _ensure_qt_application()
            result = args.handler(args)
        if args.json:
            print(json.dumps({"ok": True, **result}, ensure_ascii=False))
        return EXIT_OK
    except CliError as error:
        if args.json:
            payload = {"ok": False, "erro": {"codigo": error.code, "mensagem": error.message}}
            if error.title:
                payload["erro"]["titulo"] = error.title
            if error.details is not None:
                payload["erro"]["detalhes"] = error.details
            print(json.dumps(payload, ensure_ascii=False))
        else:
            print(f"Erro: {error.message}", file=sys.stderr)
        return error.exit_code
