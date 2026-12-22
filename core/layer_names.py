"""Nome das camadas de imagem e de assinatura.

Dentro do ``.fornax``, cada imagem é guardada com um código aleatório no lugar
do nome do arquivo. Uma camada sem nome próprio era mostrada pelo nome do
arquivo, e nos modelos convertidos das pastas antigas isso virava o código
(``2cb9892c-7f56-…``), que ainda era gravado como nome ao salvar.

Aqui o código nunca vale como nome: a conversão das pastas guarda o nome do
arquivo original antes de ele se perder, e um código já gravado conta como
camada sem nome.
"""

from __future__ import annotations

from pathlib import PurePosixPath
import re

from core.i18n import tr

# O editor numera nomes repetidos (" 2"), e a linha de comando marca as cópias.
_CODE_RE = re.compile(
    r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}(?: \d+| \(cópia\))*", re.IGNORECASE)
_COLLECTIONS = ("signatures", "images")


def is_internal_code(name) -> bool:
    """O nome é só o código de um arquivo interno do ``.fornax``?"""
    return isinstance(name, str) and _CODE_RE.fullmatch(name.strip()) is not None


def name_from_file(reference) -> str:
    """Nome do arquivo sem a extensão, ou vazio quando é só um código."""
    if not isinstance(reference, str):
        reference = str(reference or "")
    stem = PurePosixPath(reference.replace("\\", "/")).stem.strip()
    return "" if is_internal_code(stem) else stem


def _pages(document):
    yield from document.get("pages") or []
    if isinstance(document.get("organogram"), dict):
        yield document["organogram"]


def _items(page, collections=_COLLECTIONS):
    if not isinstance(page, dict):
        return
    for collection in collections:
        for item in page.get(collection) or []:
            if isinstance(item, dict):
                yield item


def _name(item) -> str:
    return str(item.get("custom_name") or "").strip()


def _free_name(base, used) -> str:
    name, number = base, 2
    while name.casefold() in used:
        name, number = f"{base} {number}", number + 1
    return name


def clear_internal_codes(document: dict) -> None:
    """Tira os códigos que foram gravados como nome de camada."""
    for page in _pages(document):
        for item in _items(page):
            if is_internal_code(item.get("custom_name")):
                item["custom_name"] = ""


def keep_file_names(document: dict) -> None:
    """Dá às camadas sem nome o nome do arquivo delas, antes de ele se perder."""
    for page in _pages(document):
        used = {_name(item).casefold() for item in _items(page)} - {""}
        for item in _items(page):
            name = "" if _name(item) else name_from_file(item.get("path"))
            if name:
                item["custom_name"] = _free_name(name, used)
                used.add(item["custom_name"].casefold())


def signature_label(number: int) -> str:
    """Nome de uma assinatura sem nome, igual na tabela de dados e em Camadas."""
    return tr("Assinatura {numero}").format(numero=number)


def number_unnamed_signatures(document: dict) -> None:
    """Dá às assinaturas cujo nome se perdeu o mesmo rótulo da tabela de dados.

    O número é a posição da assinatura no modelo. Assim, a coluna que a pessoa
    marca na tabela e a camada do editor têm sempre o mesmo nome.
    """
    signatures = [item for page in document.get("pages") or []
                  for item in _items(page, ("signatures",))]
    for number, item in enumerate(signatures, start=1):
        if not _name(item) and not name_from_file(item.get("path")):
            item["custom_name"] = signature_label(number)
