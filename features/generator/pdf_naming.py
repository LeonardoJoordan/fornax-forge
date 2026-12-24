"""Identificação das páginas sem alterar os pixels ou a ordem da produção."""
from pathlib import Path
import re

from core.i18n import tr
from core.naming_engine import sanitize_filename


def page_suffix(index):
    """Final do nome de cada página de um registro com mais de uma: ``_pag1``."""
    return f"_{tr('pag')}{index + 1}"


def side_suffix(index):
    """Final do nome da frente (0) e do verso (1) de uma folha de impressão."""
    return f"_{tr('frente') if index == 0 else tr('verso')}"


def sheet_name(pattern, number):
    return f"{pattern}_{tr('Folha')}_{number:02d}"


def without_suffix(stem):
    """Nome sem o final da página ou do lado.

    Aceita também os finais em português: a pasta pode ter arquivos de antes
    de a pessoa trocar o idioma.
    """
    pages = "|".join({"pag", re.escape(tr('pag'))})
    sides = "|".join({"frente", "verso", re.escape(tr('frente')), re.escape(tr('verso'))})
    return re.sub(rf"_(?:(?:{pages})\d+|{sides})$", "", stem, flags=re.IGNORECASE)


def grouped_pdf_name(output_dir):
    # A pasta já contém o número reservado para esta Forja.
    return f"{sanitize_filename(Path(output_dir).name)}.pdf"


def face_labels(base, count, *, pages=False):
    """Frente e verso do modelo; com ``pages``, folhas numeradas (texto corrido)."""
    if count == 1:
        return (base,)
    if count == 2 and not pages:
        return (f"{base} — {tr('Frente')}", f"{base} — {tr('Verso')}")
    return tuple(f"{base} — {tr('Página {numero}').format(numero=index + 1)}" for index in range(count))


def sheet_page_labels(slots, face_count):
    indexes = [task[0] + 1 for task in slots if task is not None]
    if not indexes:
        raise ValueError(tr("A folha não possui cartões para identificar."))
    base = tr("Cartão de {inicio} a {fim}").format(inicio=min(indexes), fim=max(indexes))
    return face_labels(base, face_count)
