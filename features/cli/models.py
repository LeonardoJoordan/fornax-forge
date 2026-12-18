"""Localização e abertura de modelos para a linha de comando.

Aceita um arquivo ``.fornax``, uma pasta de modelo legado ou o nome de um
modelo da biblioteca. Modelos protegidos seguem as mesmas regras da interface:

* proteção integral exige senha;
* proteção de assinaturas, sem senha, usa somente a parte pública (sem as
  assinaturas protegidas);
* com senha, o conteúdo protegido é usado apenas em memória.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from core.fornax_container import (
    FULL_MODE,
    PUBLIC_MODE,
    SIGNATURES_MODE,
    FornaxError,
    inspect_fornax,
    open_public_fornax,
    unlock_fornax,
)
from core.fornax_session import AuthorizedJobSnapshot
from core.model_document import load_model_document
from core.template_manager import slugify_model_name


class ModelNotFound(Exception):
    pass


class PasswordRequired(Exception):
    pass


@dataclass
class LoadedModel:
    name: str
    path: Path
    kind: str  # "fornax" ou "legacy"
    protection: str  # "none", "signatures" ou "full"
    unlocked: bool
    document: dict
    asset_provider: Callable | None = None
    snapshot: Any = None
    model_dir: Path | None = None
    notice: str = ""
    model_id: str | None = None
    # Formato gravado no arquivo, antes da conversão na memória: decide a cópia
    # do original no primeiro salvamento (core/text_units.py).
    source_schema_version: int | None = None
    # Mantida só em memória, para regravar um modelo protegido editado pela CLI.
    password: str | None = field(default=None, repr=False)

    @property
    def slug(self) -> str:
        return slugify_model_name(self.name)

    @property
    def protected_content(self) -> bool:
        return self.protection != PUBLIC_MODE and self.unlocked

    def close(self) -> None:
        if self.snapshot is not None:
            self.snapshot.close()
            self.snapshot = None


def library_models():
    from core.model_library import scan_model_library
    from core.paths import get_models_dir
    return scan_model_library(get_models_dir())


def _find_in_library(reference: str):
    wanted = reference.strip().casefold()
    # Modelos integralmente protegidos não revelam o nome: vale o nome do arquivo.
    slug = slugify_model_name(reference.strip()).casefold()
    matches = [
        model for model in library_models()
        if wanted in (model.display_name.casefold(), model.key.casefold(),
                      model.path.stem.casefold(), model.path.name.casefold())
        or slug == model.path.stem.casefold()
    ]
    if len(matches) > 1:
        names = ", ".join(str(model.path) for model in matches)
        raise ModelNotFound(f"Mais de um modelo corresponde a '{reference}': {names}. Informe o caminho do arquivo.")
    if not matches:
        raise ModelNotFound(
            f"Modelo '{reference}' não encontrado. Use 'listar' para ver a biblioteca "
            "ou informe o caminho de um arquivo .fornax."
        )
    return matches[0]


def load_model(reference: str, *, password: str | None = None) -> LoadedModel:
    path = Path(reference).expanduser()
    if path.is_file() and path.suffix.lower() == ".fornax":
        return _load_fornax(path.resolve(), password)
    if path.is_dir():
        return _load_legacy(path.resolve())
    entry = _find_in_library(reference)
    if entry.is_fornax:
        return _load_fornax(entry.path, password)
    return _load_legacy(entry.path)


def _load_legacy(model_dir: Path) -> LoadedModel:
    try:
        document = load_model_document(model_dir)
    except (FileNotFoundError, ValueError) as error:
        raise ModelNotFound(f"Não foi possível abrir o modelo em '{model_dir}': {error}") from error
    return LoadedModel(
        name=str(document.get("name") or model_dir.name), path=model_dir, kind="legacy",
        protection=PUBLIC_MODE, unlocked=False, document=document, model_dir=model_dir,
    )


def _load_fornax(path: Path, password: str | None) -> LoadedModel:
    try:
        descriptor = inspect_fornax(path)
    except FornaxError as error:
        raise ModelNotFound(f"Arquivo .fornax inválido: {error}") from error
    if password is not None and descriptor.mode != PUBLIC_MODE:
        opened = unlock_fornax(descriptor, password)
        snapshot = AuthorizedJobSnapshot(opened)
        document = snapshot.document()
        return LoadedModel(
            name=str(document.get("name") or path.stem), path=path, kind="fornax",
            protection=descriptor.mode, unlocked=True, document=document,
            asset_provider=snapshot.asset, snapshot=snapshot,
            model_id=descriptor.model_id, password=password,
            source_schema_version=opened.source_schema_version,
        )
    if descriptor.mode == FULL_MODE:
        raise PasswordRequired(
            "Este modelo é integralmente protegido. Informe a senha com --senha-env NOME_DA_VARIAVEL "
            "ou --senha-stdin."
        )
    opened = open_public_fornax(descriptor)
    document = opened.document()
    notice = ""
    if descriptor.mode == SIGNATURES_MODE:
        notice = "Assinaturas protegidas omitidas: informe a senha para incluí-las."
    return LoadedModel(
        name=str(document.get("name") or path.stem), path=path, kind="fornax",
        protection=descriptor.mode, unlocked=False, document=document,
        asset_provider=opened.asset, notice=notice, model_id=descriptor.model_id,
        source_schema_version=opened.source_schema_version,
    )
