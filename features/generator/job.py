"""Orquestração da geração sem janela.

A interface e a linha de comando montam um :class:`GenerationRequest` e usam as
mesmas validações e os mesmos workers. Nenhuma função deste módulo abre
diálogos: problemas são devolvidos como :class:`GenerationProblem`, para que
cada cliente decida como apresentá-los (caixa de mensagem, log ou JSON).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from core.dynamic_images import dynamic_image_fields, resolve_dynamic_image
from core.i18n import tr
from core.model_document import adapt_model_page, iter_page_link_items
from core.organogram import BLOCK_DESTINATION_KEY, DISABLED_ROW_KEY, assignment_issue_text
from core.output_folders import create_forge_output_dir
from core.render_cache import ensure_background_proxy

from .image_output import raster_format
from .manager import RenderManager
from .renderer import renderers_for_document

SYSTEM_IMPOSITION_PRESET = "Definição do Modelo"
DEFAULT_FILENAME_PATTERN = "{modelo}"


class GenerationProblem(Exception):
    """Impedimento que o cliente apresenta ao usuário antes de criar arquivos.

    ``code`` é estável e serve a automações. ``title`` e ``message`` já estão
    traduzidos. ``needs_confirmation`` indica um aviso que pode ser aceito
    explicitamente (por exemplo, links que não existem em imagens).
    """

    def __init__(self, code: str, title: str, message: str, *,
                 needs_confirmation: bool = False, details: Any = None):
        super().__init__(message)
        self.code = code
        self.title = title
        self.message = message
        self.needs_confirmation = needs_confirmation
        self.details = details

    def without_values(self) -> "GenerationProblem":
        """O mesmo problema sem os valores da tabela (ver core/data_privacy.py)."""
        if self.code != "dynamic_images_unresolved" or not self.details:
            return self
        first = self.details[0]
        return GenerationProblem(
            self.code, self.title,
            tr("{quantidade} referência(s) de imagem precisam ser corrigidas. "
               "A primeira está na linha {linha}, campo '{campo}'.").format(
                quantidade=len(self.details), linha=first["row"], campo=first["field"]),
            needs_confirmation=self.needs_confirmation,
            details=[{key: value for key, value in entry.items() if key != "value"}
                     for entry in self.details],
        )

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "title": self.title,
            "message": self.message,
            "needs_confirmation": self.needs_confirmation,
            "details": self.details,
        }


@dataclass
class DataRecord:
    """Uma linha da planilha, antes da expansão de cópias."""

    values_plain: dict = field(default_factory=dict)
    values_rich: dict = field(default_factory=dict)
    copies: int = 1
    signature_visibility: dict | None = None
    use_signature: bool | None = None
    block: str | None = None


MAX_COPIES_PER_ROW = 1000
CONFIRM_GENERATION_ITEMS = 2000
MAX_GENERATION_ITEMS = 10_000


def parse_copies(value) -> int:
    """Regra da coluna Cópias: inteiro entre 0 e ``MAX_COPIES_PER_ROW``.

    Texto inválido vale 1. O teto evita que um zero a mais (ou uma colagem na
    coluna errada) crie milhões de itens na memória antes de qualquer aviso.
    """
    if value is None:
        return 1
    try:
        return min(MAX_COPIES_PER_ROW, max(0, int(str(value).strip())))
    except ValueError:
        return 1


def copies_exceed_limit(value) -> bool:
    try:
        return int(str(value).strip()) > MAX_COPIES_PER_ROW
    except (TypeError, ValueError):
        return False


def check_item_count(count: int, *, maximum: int = MAX_GENERATION_ITEMS,
                     confirm_above: int | None = CONFIRM_GENERATION_ITEMS) -> None:
    """Recusa lotes acima do limite e pede confirmação para lotes grandes."""
    if count > maximum:
        raise GenerationProblem(
            "too_many_items", tr("Lote grande demais"),
            tr("Os dados produzem {itens} itens; o limite por geração é {limite}. "
               "Revise a coluna Cópias ou divida os dados em mais de uma geração.").format(
                itens=count, limite=maximum),
            details={"itens": count, "limite": maximum},
        )
    if confirm_above is not None and count > confirm_above:
        raise GenerationProblem(
            "many_items", tr("Confirmar lote grande"),
            tr("Esta geração vai produzir {itens} itens e pode levar bastante tempo e "
               "ocupar muito espaço em disco. Deseja continuar?").format(itens=count),
            needs_confirmation=True, details={"itens": count},
        )


def expand_records(records: Iterable[DataRecord], model_slug: str, *, organogram: bool):
    """Converte linhas da planilha nas listas consumidas pelos renderizadores.

    Devolve ``(rows_plain, rows_rich, source_rows)``; ``source_rows`` aponta a
    linha de origem de cada item produzido.
    """
    data_plain, data_rich, source_rows = [], [], []
    for index, record in enumerate(records):
        row_p = {"modelo": model_slug}
        row_r = {"modelo": model_slug}
        if record.signature_visibility:
            row_p["__signature_visibility__"] = dict(record.signature_visibility)
            row_r["__signature_visibility__"] = dict(record.signature_visibility)
        if record.use_signature is not None:
            row_p["__use_signature__"] = row_r["__use_signature__"] = record.use_signature
        if record.block is not None:
            row_p[BLOCK_DESTINATION_KEY] = row_r[BLOCK_DESTINATION_KEY] = record.block
        for key, plain in record.values_plain.items():
            row_p[key] = plain
            row_r[key] = record.values_rich.get(key) or plain
        multiplier = max(0, int(record.copies))
        if organogram:
            # Um registro ocupa uma posição. Cópias não duplicam pessoas;
            # quantidade zero preserva uma posição vazia na composição.
            if multiplier == 0:
                row_p[DISABLED_ROW_KEY] = row_r[DISABLED_ROW_KEY] = True
            data_plain.append(row_p.copy())
            data_rich.append(row_r.copy())
            source_rows.append(index)
        elif multiplier > 0:
            for _ in range(multiplier):
                data_plain.append(row_p.copy())
                data_rich.append(row_r.copy())
                source_rows.append(index)
    return data_plain, data_rich, source_rows


def model_print_size_mm(model_data: dict | None) -> tuple[float, float]:
    """Tamanho físico próprio do modelo, sem presets de impressão."""
    data = model_data or {}
    w = data.get("target_w_mm", 0) or 0
    h = data.get("target_h_mm", 0) or 0
    if w > 0 and h > 0:
        return float(w), float(h)
    canvas = data.get("canvas_size", {})
    canvas_w = canvas.get("w", 1000)
    canvas_h = canvas.get("h", 1000)
    return (canvas_w / 300.0) * 25.4, (canvas_h / 300.0) * 25.4


def resolve_imposition_settings(document: dict | None, model_data: dict | None,
                                tiling_settings: dict) -> dict:
    """Configuração efetiva de imposição, sem deixar presets alterarem o modelo."""
    base_w, base_h = model_print_size_mm(model_data)
    configuration = tiling_settings or {}
    if configuration.get('layout_mode') == 'auto':
        from .output_layout import resolve_output_layout, output_bounds
        source = document or model_data or {}
        try:
            layout = resolve_output_layout(configuration, output_bounds(source),
                                           repeat=source.get('organogram') is None)
        except (ValueError, TypeError):
            # A prévia continua disponível ao abrir uma configuração inválida;
            # a geração valida novamente e informa o problema antes de criar arquivos.
            return {'enabled': False, 'target_w_mm': base_w, 'target_h_mm': base_h}
        return layout.imposition or {'enabled': False, 'target_w_mm': base_w, 'target_h_mm': base_h}
    if configuration.get('tiling'):
        return {'enabled': False, 'target_w_mm': base_w, 'target_h_mm': base_h}
    imp = (model_data or {}).get("imposition_settings", {}) or {}
    presets = imp.get("presets", {}) or {}
    active_name = imp.get("active_preset_name") or SYSTEM_IMPOSITION_PRESET

    if active_name == SYSTEM_IMPOSITION_PRESET or active_name not in presets:
        return {
            "enabled": False,
            "target_w_mm": base_w,
            "target_h_mm": base_h,
            "active_preset_name": SYSTEM_IMPOSITION_PRESET,
        }

    preset = presets[active_name]
    return {
        "enabled": preset.get("enabled", False),
        "sheet_w_mm": preset.get("sheet_w", 210.0),
        "sheet_h_mm": preset.get("sheet_h", 297.0),
        "crop_marks": preset.get("crop", True),
        "bleed_margin": preset.get("bleed", True),
        "target_w_mm": preset.get("w", base_w),
        "target_h_mm": preset.get("h", base_h),
        "active_preset_name": active_name,
    }


def stored_tiling_settings(document: dict) -> dict:
    """Configuração de saída gravada no próprio documento (sem preferências locais)."""
    from copy import deepcopy
    configured = document.get('tiling_settings')
    return deepcopy(configured) if isinstance(configured, dict) else {}


def check_dynamic_images(document: dict, rows_plain, source_rows, directory: str) -> None:
    """Confere cada referência de imagem variável; não confia em status anteriores."""
    fields = dynamic_image_fields(document or {})
    if not fields:
        return
    if not directory or not Path(directory).is_dir():
        raise GenerationProblem(
            "dynamic_image_dir_missing", tr("Pasta de imagens necessária"),
            tr("Selecione uma pasta de imagens válida antes de gerar o material."),
        )
    unresolved = []
    for production_index, row_data in enumerate(rows_plain):
        row_number = source_rows[production_index] + 1
        for field_name in fields:
            value = row_data.get(field_name, "")
            result = resolve_dynamic_image(directory, value)
            if value and result.status != "ok":
                unresolved.append((row_number, field_name, value, result.status))
    if unresolved:
        first = unresolved[0]
        reason = (
            tr("há mais de um arquivo com esse nome")
            if first[3] == "ambiguous" else tr("o arquivo não foi encontrado")
        )
        raise GenerationProblem(
            "dynamic_images_unresolved", tr("Imagens não resolvidas"),
            tr("{quantidade} referência(s) de imagem precisam ser corrigidas. "
               "A primeira está na linha {linha}, campo '{campo}': '{valor}' ({motivo}).").format(
                quantidade=len(unresolved), linha=first[0], campo=first[1],
                valor=first[2], motivo=reason,
            ),
            details=[{"row": row, "field": name, "value": value, "status": status}
                     for row, name, value, status in unresolved],
        )


def check_links_in_raster(document: dict, export_mode: str) -> None:
    """Links só existem em PDF; imagens exigem confirmação explícita."""
    document = document or {}
    has_any_link = bool(document and next(iter_page_link_items(document), None))
    if raster_format(export_mode) and has_any_link and not document.get("organogram"):
        raise GenerationProblem(
            "links_lost_in_images", tr("Aviso: links desativados em imagens"),
            tr("Este modelo possui links ativos, mas o formato de saída atual é uma imagem.\n\nOs links funcionam somente em PDF. Deseja continuar e gerar as imagens sem links?"),
            needs_confirmation=True,
        )


@dataclass
class GenerationRequest:
    """Tudo o que uma geração precisa, sem referências à interface."""

    document: dict
    rows_plain: list
    rows_rich: list
    source_rows: list
    output_base: str | Path
    export_mode: str
    settings: Any
    performance: Any
    filename_pattern: str = DEFAULT_FILENAME_PATTERN
    tiling_settings: dict = field(default_factory=dict)
    imposition_settings: dict | None = None
    dynamic_image_dir: str = ""
    asset_provider: Callable | None = None
    authorized_snapshot: Any = None
    protected_content: bool = False
    model_dir: Path | None = None
    print_size_mm: tuple[float, float] | None = None


@dataclass
class StartedGeneration:
    worker: Any
    output_dir: Path
    kind: str  # "cards", "organogram" ou "tiles"


def _close_snapshot(request: GenerationRequest) -> None:
    if request.authorized_snapshot is not None:
        request.authorized_snapshot.close()


def prepare_generation(request: GenerationRequest, *, parent=None) -> StartedGeneration:
    """Valida, cria a pasta de saída e devolve o worker pronto para ``start()``.

    Em caso de problema, fecha a autorização recebida e lança
    :class:`GenerationProblem`. Os workers expõem os sinais
    ``progress_updated``, ``log_updated``, ``error_occurred`` e
    ``finished_process``.
    """
    document = request.document
    if request.dynamic_image_dir and dynamic_image_fields(document):
        document["__dynamic_image_dir"] = request.dynamic_image_dir
    if document.get("organogram") is not None:
        return prepare_organogram(request, parent)

    from .output_layout import effective_settings
    try:
        output_configuration = effective_settings(document, request.tiling_settings)
    except (ValueError, TypeError) as error:
        _close_snapshot(request)
        raise GenerationProblem("invalid_output_configuration",
                                tr('Revise a configuração de saída'), str(error)) from error
    if output_configuration.get('tiling'):
        return prepare_tiled_pages(request, parent)
    return prepare_cards(request)


def prepare_cards(request: GenerationRequest) -> StartedGeneration:
    document = request.document
    model_data = adapt_model_page(document, "front")
    imposition_cfg = request.imposition_settings
    if imposition_cfg is None:
        imposition_cfg = resolve_imposition_settings(document, model_data, request.tiling_settings)
    if request.model_dir is not None:
        for page in document["pages"]:
            page_data = adapt_model_page(document, page["page_id"])
            ensure_background_proxy(request.model_dir, page_data)

    renderers = renderers_for_document(
        document, request.dynamic_image_dir, asset_provider=request.asset_provider,
    )
    output_dir, _forge_number = create_forge_output_dir(Path(request.output_base), request.settings)
    model_w_mm, model_h_mm = request.print_size_mm or model_print_size_mm(model_data)
    _mode, export_format, single_pdf = export_mode_details(request.export_mode)
    manager = RenderManager(
        renderers,
        request.rows_plain,
        request.rows_rich,
        output_dir,
        request.filename_pattern or DEFAULT_FILENAME_PATTERN,
        imposition_settings=imposition_cfg,
        export_format=export_format,
        single_pdf=single_pdf,
        target_w_mm=model_w_mm,
        target_h_mm=model_h_mm,
        source_rows=request.source_rows,
        authorized_snapshot=request.authorized_snapshot,
        protected_content=request.protected_content,
        performance=request.performance,
    )
    return StartedGeneration(manager, output_dir, "cards")


def prepare_organogram(request: GenerationRequest, parent=None) -> StartedGeneration:
    from .organogram import OrganogramWorker, OrganogramRenderer
    from .tiled_document import tiling_options
    from .output_layout import effective_settings
    document = request.document
    try:
        directory = document.get("__dynamic_image_dir")
        renderer = OrganogramRenderer(document, request.rows_plain, request.rows_rich,
                                      asset_provider=request.asset_provider,
                                      dynamic_image_dir=directory, fixed_layout=True)
        if renderer.assignment_issues:
            raise ValueError(tr("Corrija a distribuição dos registros antes de gerar:\n{pendencias}").format(
                pendencias=assignment_issue_text(renderer.assignment_issues)))
        if not renderer.slots:
            raise ValueError(tr("Não há cartões com informações válidas nos blocos do quadro."))
        configuration = effective_settings(document, request.tiling_settings)
        options = tiling_options(configuration, renderer.bounds)
        if options is not None:
            from core.tiling import build_tile_plan
            build_tile_plan(renderer.bounds, **options)
        mode = request.export_mode
        performance = request.performance
        if raster_format(mode):
            width, height = options['paper'] if options else (
                renderer.bounds.width() / (300 / 25.4), renderer.bounds.height() / (300 / 25.4))
            performance.validate(*performance.dimensions(width, height))
        output_dir, _number = create_forge_output_dir(Path(request.output_base), request.settings)
        worker = OrganogramWorker(
            document, request.rows_plain, request.rows_rich, output_dir,
            mode if raster_format(mode) else 'pdf', dpi=performance.dpi, performance=performance,
            tiling_options=options, separate_files=mode == 'pdf_item',
            asset_provider=request.asset_provider, dynamic_image_dir=directory,
            authorized_snapshot=request.authorized_snapshot, parent=parent)
    except Exception as error:
        _close_snapshot(request)
        raise GenerationProblem("organogram_not_ready", tr("Não foi possível gerar o quadro"),
                                str(error)) from error
    return StartedGeneration(worker, output_dir, "organogram")


def prepare_tiled_pages(request: GenerationRequest, parent=None) -> StartedGeneration:
    from .tiled_document import TiledDocumentWorker, PageTilingRenderer, tiling_options
    from .output_layout import effective_settings
    from core.tiling import build_tile_plan
    document = request.document
    try:
        configuration = effective_settings(document, request.tiling_settings)
        options = tiling_options(configuration)
        renderer = PageTilingRenderer(document, asset_provider=request.asset_provider)
        build_tile_plan(renderer.bounds, **tiling_options(configuration, renderer.bounds))
        performance = request.performance
        if raster_format(request.export_mode):
            performance.validate(*performance.dimensions(*options['paper']))
        output_dir, _number = create_forge_output_dir(Path(request.output_base), request.settings)
        worker = TiledDocumentWorker(
            document, request.rows_plain, request.rows_rich, output_dir,
            request.export_mode, options=options,
            dpi=performance.dpi, performance=performance,
            pattern=request.filename_pattern or DEFAULT_FILENAME_PATTERN,
            asset_provider=request.asset_provider,
            dynamic_image_dir=document.get('__dynamic_image_dir'),
            authorized_snapshot=request.authorized_snapshot, parent=parent)
    except Exception as error:
        _close_snapshot(request)
        raise GenerationProblem("tiles_not_ready", tr("Não foi possível gerar os ladrilhos"),
                                str(error)) from error
    return StartedGeneration(worker, output_dir, "tiles")


def export_mode_details(mode: str):
    """``(modo, formato, pdf_agrupado)`` como a caixa de formato da interface."""
    export_format = raster_format(mode) or "PDF"
    return mode, export_format, mode == "pdf_grouped"
