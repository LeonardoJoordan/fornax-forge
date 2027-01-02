"""PDF editável de um item só: textos, formas e imagens separados, para mudar em outro programa.

O PDF da geração é uma imagem por página, e sai igual em qualquer impressora. Este
é para abrir no LibreOffice Draw, no Inkscape e em programas parecidos. Por isso
fica fora da lista de formatos: não tem lote, folha de impressão nem ladrilhos.

As assinaturas nunca entram. Neste PDF cada imagem é um objeto solto, e qualquer
pessoa copiaria a assinatura com dois cliques. O espaço delas continua no lugar.
"""
import os
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QImage, QPageLayout, QPainter, QPdfWriter

from core.i18n import tr
from core.model_document import adapt_model_page
from core.naming_engine import MAX_OUTPUT_BASENAME, apply_pattern, sanitize_filename

from .job import DEFAULT_FILENAME_PATTERN, model_print_size_mm
from .pdf_links import inject_pdf_links
from .renderer import renderers_for_document, row_page_renderers, signature_is_visible
from .workers import pdf_painter, physical_page

# A mesma grade da tela e da geração: as posições saem iguais às da prévia.
DPI = 300


@dataclass(frozen=True)
class EditablePdf:
    path: Path
    pages: int
    signatures: int  # quantas ficaram de fora


def editable_pdf_name(pattern, row_plain) -> str:
    """Nome sugerido: o da geração, com um final que separa este PDF do de impressão."""
    ending = f" - {tr('editável')}"
    base = sanitize_filename(apply_pattern(pattern or DEFAULT_FILENAME_PATTERN, row_plain))
    return f"{base[:MAX_OUTPUT_BASENAME - len(ending)].rstrip()}{ending}.pdf"


def check_editable(document):
    """Recusa o organograma, que já sai com textos de verdade pela geração."""
    if document.get("organogram") is not None:
        raise ValueError(tr("O PDF do organograma já sai com textos editáveis: use Gerar material."))


def _without_signatures(document, row):
    """A linha com as assinaturas desligadas e quantas delas apareceriam.

    Desligar, em vez de tirar do modelo, mantém no lugar o bloco que acompanha o
    fim dos textos longos.
    """
    signatures = [item for page in document["pages"] for item in page.get("signatures") or []]
    hidden = {item.get("signature_id"): False for item in signatures}
    return {**row, "__signature_visibility__": hidden}, sum(signature_is_visible(item, row) for item in signatures)


def save_editable_pdf(document, path, row_plain, row_rich, *, asset_provider=None, dynamic_image_dir=None):
    """Grava o registro em ``path`` e devolve um :class:`EditablePdf`.

    O arquivo só é trocado no fim: se algo falhar, o que já existia continua inteiro.
    """
    check_editable(document)
    path = Path(path)
    row_plain, signatures = _without_signatures(document, row_plain)
    row_rich, _count = _without_signatures(document, row_rich)
    renderers = row_page_renderers(
        renderers_for_document(document, dynamic_image_dir, asset_provider=asset_provider), row_plain, row_rich)
    width_mm, height_mm = model_print_size_mm(adapt_model_page(document, "front"))
    canvas = renderers[0].tpl["canvas_size"]
    partial = path.with_name(f".{path.name}.parte")
    try:
        links = _paint(partial, path.stem, renderers, row_plain, row_rich, (width_mm, height_mm), canvas)
        # ``memory_only``: só existe uma cópia em disco, e é a que a pessoa pediu.
        inject_pdf_links(partial, links, canvas["w"], canvas["h"], memory_only=True,
                         page_size_mm=(width_mm, height_mm), fix_spaces=True)
        os.replace(partial, path)
    finally:
        partial.unlink(missing_ok=True)
    return EditablePdf(path, len(renderers), signatures)


class _EditablePainter(QPainter):
    """Guarda a transparência dentro de cada imagem, e as sombras também são imagens.

    O Qt a grava à parte, e o LibreOffice Draw ignora: um fundo a 15% abria com a
    cor cheia e cobria a leitura dos textos.
    """

    def drawImage(self, *args):
        opacity = self.opacity()
        if opacity >= 1:
            super().drawImage(*args)
        elif opacity > 0:
            self.setOpacity(1)
            try:
                super().drawImage(*(_faded(item, opacity) if isinstance(item, QImage) else item for item in args))
            finally:
                self.setOpacity(opacity)


def _faded(image, opacity):
    """Cópia da imagem com a transparência multiplicada; as cores não mudam."""
    faded = image.convertToFormat(QImage.Format.Format_RGBA8888)
    if not faded.isNull():
        pixels = faded.bits()
        pixels[3::4] = bytes(pixels[3::4]).translate(bytes(round(alpha * opacity) for alpha in range(256)))
    return faded


def _paint(target, title, renderers, row_plain, row_rich, size_mm, canvas):
    writer = QPdfWriter(str(target))
    writer.setResolution(DPI)
    writer.setTitle(title)
    writer.setCreator("FORNAX Forge")
    writer.setPageLayout(QPageLayout(physical_page(*size_mm), QPageLayout.Orientation.Portrait,
                                     QMarginsF(0, 0, 0, 0)))
    links = {}
    painter = pdf_painter(writer, _EditablePainter)
    try:
        for index, renderer in enumerate(renderers):
            if index and not writer.newPage():
                raise OSError(tr("Não foi possível adicionar uma folha ao PDF."))
            painter.save()
            try:
                painter.scale(size_mm[0] / 25.4 * DPI / canvas["w"], size_mm[1] / 25.4 * DPI / canvas["h"])
                found = []
                renderer.paint_card(painter, row_plain, row_rich, found)
                links[index] = found
            finally:
                painter.restore()
    finally:
        painter.end()
    return links
