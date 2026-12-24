"""Cópia da pasta de um modelo antigo, guardada na conversão para ``.fornax``.

A conversão confere o arquivo novo e tira a pasta antiga da biblioteca. Para
haver como voltar atrás, os arquivos dela ficam num ZIP ao lado do modelo, em
``modelo.fornax.pasta-antiga.zip``, que "Importar modelos" sabe abrir.

As assinaturas da pasta antiga estão abertas. Por isso, a cópia só existe
enquanto o modelo é público: proteger o modelo a apaga, com a mesma regra do
``.bak``.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import zipfile
from uuid import uuid4

from core.file_transactions import sync_directory
from core.i18n import tr

_MIDDLE = ".pasta-antiga"
_ENDING_RE = re.compile(r"(?:-\d+)?\.zip", re.IGNORECASE)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def legacy_copies(package) -> tuple[Path, ...]:
    """Cópias guardadas ao lado de um ``.fornax``."""
    package = Path(package)
    prefix = package.name + _MIDDLE
    if not package.parent.is_dir():
        return ()
    return tuple(sorted(
        path for path in package.parent.iterdir()
        if path.name.startswith(prefix) and _ENDING_RE.fullmatch(path.name[len(prefix):])
    ))


def _free_path(package: Path) -> Path:
    path, number = package.with_name(f"{package.name}{_MIDDLE}.zip"), 2
    while path.exists() or path.is_symlink():
        path = package.with_name(f"{package.name}{_MIDDLE}-{number}.zip")
        number += 1
    return path


def _holds(archive_path: Path, files: dict[str, str]) -> bool:
    """O ZIP tem todos os arquivos (nome → SHA-256), intactos?"""
    try:
        with zipfile.ZipFile(archive_path) as archive:
            return all(_sha256(archive.read(name)) == digest for name, digest in files.items())
    except (OSError, KeyError, zipfile.BadZipFile, RuntimeError):
        return False


def keep_legacy_copy(source, inventory: list[dict], package) -> Path | None:
    """Guarda os arquivos intactos da pasta e devolve o caminho do ZIP.

    Pode ser repetida depois de uma interrupção: se uma cópia já tem tudo o que
    ainda está na pasta, não cria outra. O que mudou desde a conversão fica
    fora, porque a limpeza também não o apaga. Uma falha é erro para quem
    chama, que não deve limpar a pasta.
    """
    source, package = Path(source), Path(package)
    files, contents = {}, []
    for item in inventory:
        path = source.joinpath(*item["path"].split("/"))
        if path.is_symlink() or not path.is_file():
            continue
        if _sha256(path.read_bytes()) == item["sha256"]:
            name = f"{source.name}/{item['path']}"
            files[name] = item["sha256"]
            contents.append((name, path))
    if not files:
        return None
    for existing in legacy_copies(package):
        if not existing.is_symlink() and _holds(existing, files):
            return existing
    pending = package.with_name(f".{package.name}.pending-{uuid4().hex}.zip")
    try:
        with zipfile.ZipFile(pending, "x", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, path in contents:
                # Um arquivo com data anterior a 1980 não cabe no ZIP; a data
                # não importa para importar de novo.
                archive.writestr(zipfile.ZipInfo(name), path.read_bytes(), zipfile.ZIP_DEFLATED)
        with pending.open("r+b") as stream:
            os.fsync(stream.fileno())
        if not _holds(pending, files):
            raise OSError(tr("A cópia da pasta antiga não confere com os arquivos originais."))
        destination = _free_path(package)
        os.replace(pending, destination)
        sync_directory(destination.parent)
        return destination
    finally:
        pending.unlink(missing_ok=True)


def discard_legacy_copies(package) -> None:
    for path in legacy_copies(package):
        path.unlink(missing_ok=True)


def move_legacy_copies(package, renamed) -> None:
    """Acompanha o modelo renomeado, para a regra da proteção continuar valendo."""
    if Path(package) == Path(renamed):
        return
    for path in legacy_copies(package):
        os.replace(path, _free_path(Path(renamed)))
