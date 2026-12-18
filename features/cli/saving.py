"""Gravação de modelos editados pela linha de comando.

Regras, iguais às da interface:

* a gravação é atômica e verificada (``core.fornax_container``);
* regravar o mesmo arquivo preserva a identidade do modelo (``model_id``);
* modelo protegido só é regravado com a senha, e continua protegido com ela
  no mesmo modo — sem a senha, as assinaturas protegidas se perderiam;
* modelo antigo em pasta é convertido para ``.fornax`` em um destino novo.
"""

from __future__ import annotations

from pathlib import Path

from core.fornax_container import (
    MAX_ASSET_BYTES,
    PUBLIC_MODE,
    FornaxError,
    save_protected_fornax,
    save_public_fornax,
)


class SaveError(Exception):
    def __init__(self, code: str, message: str, *, password: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.password = password


def _read_file(path: Path) -> bytes:
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")
    if path.stat().st_size > MAX_ASSET_BYTES:
        raise FornaxError(f"Imagem excede 128 MiB: {path.name}")
    return path.read_bytes()


def combined_asset_provider(model):
    """Serve imagens do pacote original e arquivos novos indicados por caminho absoluto."""
    original = model.asset_provider if model is not None else None
    model_dir = model.model_dir if model is not None else None

    def provider(reference: str) -> bytes:
        path = Path(reference)
        if path.is_absolute():
            return _read_file(path)
        if original is not None:
            return original(reference)
        if model_dir is not None:
            return _read_file(model_dir / reference)
        raise FileNotFoundError(f"Imagem sem origem conhecida: {reference}")

    return provider


def library_destination(name: str) -> Path:
    from core.paths import get_models_dir
    from core.template_manager import slugify_model_name
    slug = slugify_model_name(name) or "modelo"
    return get_models_dir() / f"{slug}.fornax"


def save_document(document: dict, destination: Path, *, model=None, replace: bool = False,
                  new_identity: bool = False) -> Path:
    """Grava ``document`` em ``destination`` com as regras de proteção do modelo de origem."""
    destination = Path(destination).expanduser()
    if destination.suffix.lower() != ".fornax":
        raise SaveError("invalid_output", "O destino deve ser um arquivo .fornax.")
    destination = destination.resolve()
    same_file = model is not None and model.kind == "fornax" and destination == Path(model.path).resolve()
    if destination.exists() and not same_file and not replace:
        raise SaveError("output_exists", f"Já existe um arquivo em {destination}. Use --substituir "
                        "para sobrescrevê-lo.")
    model_id = model.model_id if same_file and not new_identity else None
    protection = model.protection if model is not None else PUBLIC_MODE
    provider = combined_asset_provider(model)
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        # Modelo de antes da 1.4.0: o original fica guardado na primeira gravação.
        original = model.source_schema_version if same_file else None
        if protection != PUBLIC_MODE:
            if not model.unlocked or not model.password:
                raise SaveError(
                    "password_required",
                    "Este modelo é protegido: para alterá-lo, informe a senha com --senha-env ou "
                    "--senha-stdin. Sem ela, as assinaturas protegidas seriam perdidas.",
                    password=True,
                )
            save_protected_fornax(document, destination, model.password, mode=protection,
                                  asset_provider=provider, model_id=model_id,
                                  original_schema_version=original)
        else:
            save_public_fornax(document, destination, asset_provider=provider, model_id=model_id,
                               original_schema_version=original)
    except FornaxError as error:
        raise SaveError("save_failed", f"Não foi possível gravar o modelo: {error}") from error
    return destination


def resolve_destination(model, output: str | None) -> Path:
    """Sem ``--saida``, regrava o próprio arquivo; pasta antiga exige destino novo."""
    if output:
        return Path(output).expanduser()
    if model.kind != "fornax":
        raise SaveError("output_required", "Modelos antigos em pasta são gravados no formato atual: "
                        "informe --saida arquivo.fornax.")
    return Path(model.path)
