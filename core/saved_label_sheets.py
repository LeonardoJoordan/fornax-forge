"""Folhas de etiquetas que a pessoa mediu e salvou, para usar em qualquer modelo.

Ficam em ``label_sheets.json``, na pasta de dados do programa: só o nome e as medidas,
nunca o que está na tabela. O modelo guarda as próprias medidas e não depende deste
arquivo: excluir uma folha daqui não muda o que já foi configurado.
"""
import json
import unicodedata

from PySide6.QtCore import QIODevice, QSaveFile

from core.i18n import tr
from core.label_sheets import PAPERS, TOLERANCE_MM, Catalogued, LabelSheet, find_code, validated_sheet
from core.paths import get_app_data_dir

NAME_LIMIT = 40
OTHER_PAPER = "Outro"


class NameInUse(ValueError):
    """Já existe uma folha salva com este nome. ``entry`` é a que existe."""

    def __init__(self, entry):
        super().__init__(tr("Já existe uma folha salva com o nome '{nome}'.").format(nome=entry.code))
        self.entry = entry


def _path():
    return get_app_data_dir() / "label_sheets.json"


def search_key(text):
    """O nome sem acentos, espaços nem maiúsculas, para a busca não depender deles."""
    plain = unicodedata.normalize("NFKD", str(text or "").casefold())
    return "".join(part for part in plain if part.isalnum())


def _clean_name(name):
    return " ".join(str(name or "").split())


def _same_name(first, second):
    return _clean_name(first).casefold() == _clean_name(second).casefold()


def _paper(sheet):
    for name, size in PAPERS.items():
        if all(abs(a - b) <= TOLERANCE_MM for a, b in zip(sorted(size), sorted((sheet.page_w, sheet.page_h)))):
            return name
    return OTHER_PAPER


def _entry(name, sheet):
    return Catalogued(name, _paper(sheet), sheet, saved=True)


def _read(*, before_writing=False):
    """As folhas do arquivo. O que não der para usar fica de fora, sem impedir o resto.

    Antes de gravar, um arquivo que existe e não abre é um erro: gravar por cima dele
    apagaria as folhas. O que está estragado por dentro fica guardado ao lado.
    """
    path = _path()
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))["sheets"]
    except FileNotFoundError:
        return []
    except OSError:
        if before_writing:
            raise
        return []
    except (ValueError, TypeError, KeyError):
        if before_writing:
            path.replace(path.with_name(path.name + ".bak"))
        return []
    entries = []
    for item in stored if isinstance(stored, list) else ():
        try:
            name = _clean_name(item["name"])
            sheet = validated_sheet(item["sheet"])
        except (ValueError, TypeError, KeyError):
            continue
        if name and not any(_same_name(name, entry.code) for entry in entries):
            entries.append(_entry(name, sheet))
    return entries


def _write(entries):
    path = _path()
    data = {"version": 1, "sheets": [{"name": entry.code, "sheet": entry.sheet.as_dict()} for entry in entries]}
    encoded = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    target = QSaveFile(str(path))
    if not target.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(target.errorString())
    if target.write(encoded) != len(encoded) or not target.commit():
        raise OSError(target.errorString())


def saved_sheets():
    """As folhas salvas, em ordem alfabética."""
    return sorted(_read(), key=lambda entry: (search_key(entry.code), entry.code))


def find_saved(name, entries=None):
    """A folha com este nome. Se não houver, vale o nome escrito sem acentos."""
    entries, key = saved_sheets() if entries is None else entries, search_key(name)
    return (next((entry for entry in entries if _same_name(entry.code, name)), None)
            or next((entry for entry in entries if key and search_key(entry.code) == key), None))


def saved_like(sheet, entries=None):
    """A folha salva com estas medidas: é assim que um modelo reencontra a dele."""
    def same(other):
        return all(abs(first - second) < .005 if isinstance(first, float) or isinstance(second, float)
                   else first == second
                   for first, second in zip(sheet.as_dict().values(), other.as_dict().values()))
    return next((entry for entry in (saved_sheets() if entries is None else entries) if same(entry.sheet)), None)


def _checked_name(name):
    name = _clean_name(name)
    if not name:
        raise ValueError(tr("Escreva um nome para a folha."))
    if len(name) > NAME_LIMIT:
        raise ValueError(tr("O nome da folha pode ter até {limite} letras.").format(limite=NAME_LIMIT))
    if find_code(name):
        raise ValueError(tr("'{nome}' é o código de uma folha que já vem com o programa. Escolha outro nome.").format(
            nome=name))
    return name


def save_sheet(name, sheet: LabelSheet, *, replace=False):
    """Grava uma folha. Com um nome já usado, só troca a anterior com ``replace``."""
    name, sheet = _checked_name(name), validated_sheet(sheet.as_dict())
    entries = _read(before_writing=True)
    current = next((entry for entry in entries if _same_name(entry.code, name)), None)
    if current and not replace:
        raise NameInUse(current)
    entry = _entry(name, sheet)
    _write([other for other in entries if other is not current] + [entry])
    return entry


def _stored(entries, name):
    found = find_saved(name, entries)
    if found is None:
        raise ValueError(tr("Não há uma folha salva com o nome '{nome}'.").format(nome=_clean_name(name)))
    return found


def rename_sheet(name, new_name):
    new_name, entries = _checked_name(new_name), _read(before_writing=True)
    current = _stored(entries, name)
    for entry in entries:
        if entry is not current and _same_name(entry.code, new_name):
            raise NameInUse(entry)
    renamed = _entry(new_name, current.sheet)
    _write([renamed if entry is current else entry for entry in entries])
    return renamed


def delete_sheet(name):
    entries = _read(before_writing=True)
    current = _stored(entries, name)
    _write([entry for entry in entries if entry is not current])
    return current
