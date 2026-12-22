"""Comando ``conferir`` e a prévia dos piores casos.

A conferência mede tudo com os valores verdadeiros e responde sem eles: só
números de linha, nomes de campos, tamanhos e milímetros.
"""

from __future__ import annotations

from pathlib import Path

from core.data_privacy import summarize_columns, table_hidden

from .app import MODE_ALIASES, CliError, _ensure_qt_application, _load_data, _log, _open_model

SYMBOLS = {"erro": "✗", "aviso": "!", "dica": "·"}


def data_hidden(args) -> bool:
    return table_hidden(requested=getattr(args, "ocultar_dados", False))


def check_rows(loaded, model):
    """Linhas dos dados prontas para a conferência, uma por registro."""
    from features.generator.job import expand_records
    organogram = model.document.get("organogram") is not None
    for record in loaded.records:
        if not organogram:
            record.copies = min(1, record.copies)
    return expand_records(loaded.records, model.slug, organogram=organogram)


def model_check(model, *, rows=None, loaded=None, image_dir="", export_mode=None):
    from features.generator.model_check import ModelCheck
    plain, rich, sources = rows if rows is not None else (None, None, None)
    return ModelCheck(
        model.document, plain, rich, sources, asset_provider=model.asset_provider,
        model_dir=model.model_dir, image_dir=image_dir, export_mode=export_mode,
        missing_columns=loaded.missing_columns if loaded is not None else (),
        ignored_columns=loaded.ignored_columns if loaded is not None else (),
    )


def model_only_report(model) -> dict | None:
    """Conferência curta depois de criar ou editar, sem dados.

    É uma ajuda a mais na resposta: uma falha aqui nunca desfaz a edição.
    """
    try:
        report = model_check(model).run().as_dict()
    except Exception as error:  # noqa: BLE001
        return {"erro": f"A conferência não pôde ser feita: {error}"}
    return {key: report[key] for key in ("aprovado", "resumo", "problemas")}


def _ignored_codes(value) -> set[str]:
    return {code.strip() for code in (value or "").split(",") if code.strip()}


def print_problems(report: dict) -> None:
    for problem in report["problemas"]:
        print(f"{SYMBOLS[problem['nivel']]} [{problem['nivel']}] {problem['mensagem']}")
    counts = report["resumo"]
    if not report["problemas"]:
        print("Nada a corrigir.")
    else:
        print(f"{counts['erros']} erro(s), {counts['avisos']} aviso(s) e {counts['dicas']} dica(s).")


def cmd_conferir(args):
    _ensure_qt_application()
    model = _open_model(args)
    try:
        loaded = rows = None
        if args.dados:
            loaded = _load_data(args, model)
            rows = check_rows(loaded, model)
        mode = MODE_ALIASES[args.formato] if args.formato else None
        check = model_check(model, rows=rows, loaded=loaded, image_dir=args.pasta_imagens or "",
                            export_mode=mode)
        report = check.run()
        ignored = _ignored_codes(args.ignorar)
        report.problems = [problem for problem in report.problems if problem.code not in ignored]
        result = report.as_dict()
        if ignored:
            result["ignorados"] = sorted(ignored)
        if loaded is not None:
            names = [name for name in model.document.get("placeholders", [])
                     if name not in loaded.missing_columns]
            result["dados"] = summarize_columns(
                names, [(number, plain) for number, plain, _rich in check.rows])
    finally:
        model.close()
    if not args.json:
        print_problems(result)
    return result


def preview_worst_cases(args, model, output: Path):
    """``previa --piores N``: os registros mais arriscados numa imagem só."""
    from features.generator.worst_cases import MAX_CASES, worst_cases_image, worst_rows
    if not args.dados:
        raise CliError("missing_data", "--piores escolhe linhas dos dados: informe também --dados.")
    if model.document.get("organogram") is not None:
        raise CliError("unsupported", "No organograma, as pessoas já saem juntas: use a prévia comum e o "
                       "comando 'conferir'.")
    if not 1 <= args.piores <= MAX_CASES:
        raise CliError("invalid_value", f"--piores deve ficar entre 1 e {MAX_CASES}.")
    if output.suffix.lower() != ".png":
        raise CliError("invalid_output", "A prévia é salva em PNG: use um nome terminado em .png.")
    loaded = _load_data(args, model)
    for warning in loaded.warnings:
        _log(args, f"Aviso: {warning}")
    check = model_check(model, rows=check_rows(loaded, model), loaded=loaded,
                        image_dir=args.pasta_imagens or "")
    report = check.run()
    cases = worst_rows(check, args.piores)
    if not cases:
        raise CliError("empty_data", "Os dados não têm nenhuma linha.")
    image = worst_cases_image(check, cases, max_side=args.lado_max, hidden=data_hidden(args))
    output.parent.mkdir(parents=True, exist_ok=True)
    if not image.save(str(output), "PNG"):
        raise CliError("write_failed", f"Não foi possível salvar a prévia em {output}.")
    return {"arquivo": str(output.resolve()), "largura_px": image.width(), "altura_px": image.height(),
            "casos": [case.as_dict() for case in cases], "resumo": report.as_dict()["resumo"]}


def add_parsers(sub, add_password_options):
    p = sub.add_parser("conferir", description=(
        "Confere o modelo, com ou sem dados, e lista o que sairia errado: texto que não cabe, textos "
        "sobrepostos, letra sem contraste ou escondida, foto ausente ou de baixa resolução, objeto fora "
        "da folha, campo vazio. Cada problema traz a camada, as linhas, medidas em mm e, quando dá, o "
        "tamanho de fonte que resolve. Nunca mostra os valores da tabela. Corrija com 'editar' e confira "
        "de novo até 'aprovado' ser verdadeiro."))
    p.add_argument("modelo", help="Arquivo .fornax, pasta de modelo ou nome na biblioteca.")
    p.add_argument("--dados", help="CSV, TSV ou JSON com os dados, ou o JSON direto no argumento "
                                   "(assim nada é gravado em disco).")
    p.add_argument("--pasta-imagens", help="Pasta das imagens variáveis (fotos).")
    p.add_argument("--formato", choices=sorted(MODE_ALIASES),
                   help="Formato que será gerado, para conferir também os links.")
    p.add_argument("--ignorar", metavar="CODIGOS",
                   help="Códigos de problemas aceitos de propósito, separados por vírgula "
                        "(por exemplo campo_vazio,foto_vazia).")
    add_password_options(p)
    p.set_defaults(handler=cmd_conferir)


COMMANDS = ("conferir",)
