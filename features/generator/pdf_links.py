from io import BytesIO
from pathlib import Path
import re
import threading

from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.annotations import Link
from pypdf.generic import RectangleObject

from core.i18n import tr


def _pdf_link_rect(page, rect, canvas_width, canvas_height):
    """Converte um QRectF do canvas (origem superior) para coordenadas PDF."""
    if canvas_width <= 0 or canvas_height <= 0:
        raise ValueError(tr("As dimensões do canvas devem ser maiores que zero."))

    page_box = page.mediabox
    page_left = float(page_box.left)
    page_bottom = float(page_box.bottom)
    page_width = float(page_box.width)
    page_height = float(page_box.height)

    scale_x = page_width / float(canvas_width)
    scale_y = page_height / float(canvas_height)

    x0 = page_left + rect.x() * scale_x
    x1 = page_left + (rect.x() + rect.width()) * scale_x

    # O canvas/Qt cresce de cima para baixo. O sistema de coordenadas do PDF
    # cresce de baixo para cima, portanto os limites verticais são invertidos.
    canvas_y0 = rect.y() * scale_y
    canvas_y1 = (rect.y() + rect.height()) * scale_y
    y0 = page_bottom + page_height - canvas_y1
    y1 = page_bottom + page_height - canvas_y0

    return x0, y0, x1, y1


# Uma linha do mapa de letras: duas posições da fonte e, depois, as letras delas.
_LETTER_MAP_LINE = re.compile(rb"^(<[0-9A-Fa-f]+> <[0-9A-Fa-f]+> )(.*)$", re.MULTILINE)


def _fix_spaces(writer):
    """O Qt registra o espaço como tabulação no mapa de letras de cada fonte.

    A página aparece certa, mas copiar o texto ou abri-lo para editar trazia
    tabulações no lugar dos espaços.
    """
    for page in writer.pages:
        for reference in (page["/Resources"].get("/Font") or {}).values():
            letters = reference.get_object().get("/ToUnicode")
            if letters is not None:
                stream = letters.get_object()
                stream.set_data(_LETTER_MAP_LINE.sub(
                    lambda line: line[1] + line[2].replace(b"<0009>", b"<0020>"), stream.get_data()))


# Quantas threads reescrevem PDFs com o pypdf ao mesmo tempo. O pypdf é Python
# puro: com dezenas de threads de geração fazendo isso juntas, a interface
# esperava a vez do GIL e ficava segundos sem responder. Como o GIL já deixa o
# pypdf andar uma thread por vez, o limite não atrasa a geração (medido: o
# mesmo tempo com 2 ou 30); o desenho e a compressão seguem em paralelo.
PYPDF_CONCURRENCY = 2
_PYPDF_SLOTS = threading.BoundedSemaphore(PYPDF_CONCURRENCY)


def inject_pdf_links(
    pdf_path, links_by_page, canvas_width, canvas_height, *, memory_only=False, page_labels=None,
    page_size_mm=None, scale_content_to_page=False, fix_spaces=False,
):
    """Adiciona hyperlinks, rótulos e marcadores de navegação a um PDF pronto.

    Ver ``_inject_pdf_links``; aqui só se limita quantas threads fazem isso juntas.
    """
    if not links_by_page and not page_labels and page_size_mm is None:
        return 0
    with _PYPDF_SLOTS:
        return _inject_pdf_links(
            pdf_path, links_by_page, canvas_width, canvas_height, memory_only=memory_only,
            page_labels=page_labels, page_size_mm=page_size_mm,
            scale_content_to_page=scale_content_to_page, fix_spaces=fix_spaces,
        )


def _inject_pdf_links(
    pdf_path, links_by_page, canvas_width, canvas_height, *, memory_only=False, page_labels=None,
    page_size_mm=None, scale_content_to_page=False, fix_spaces=False,
):
    """Adiciona hyperlinks, rótulos e marcadores de navegação a um PDF pronto.

    ``links_by_page`` mapeia o índice (base zero) de cada página para uma lista
    de dicionários com ``rect`` (QRectF) e ``url``. O modo comum usa troca
    atômica; ``memory_only`` evita criar uma segunda cópia sensível no disco.
    Os opcionais identificam páginas e corrigem o tamanho físico sem redimensionar a arte;
    ``fix_spaces`` acerta os espaços dos PDFs com textos de verdade.
    """
    if not links_by_page and not page_labels and page_size_mm is None:
        return 0

    pdf_path = Path(pdf_path)
    temp_path = pdf_path.with_name(f".{pdf_path.name}.links.tmp")
    inserted_links = 0

    try:
        with pdf_path.open("rb") as source_file:
            reader = PdfReader(source_file)
            writer = PdfWriter()
            writer.clone_document_from_reader(reader)
            if fix_spaces:
                _fix_spaces(writer)
            if page_size_mm is not None:
                width, height = (value * 72 / 25.4 for value in page_size_mm)
                for page in writer.pages:
                    # QPageSize arredonda para pontos inteiros. Corrige o papel
                    # mantendo a escala e a posição do desenho a partir do topo.
                    if scale_content_to_page:
                        # PDF raster: a imagem ocupa a página inteira do Qt.
                        # Corrigir também a escala preserva o tamanho físico da
                        # arte ao retirar o arredondamento para pontos inteiros.
                        page.add_transformation(Transformation().scale(
                            sx=width / float(page.mediabox.width),
                            sy=height / float(page.mediabox.height)))
                    else:
                        offset_y = height - float(page.mediabox.height)
                        page.add_transformation(Transformation().translate(ty=offset_y))
                    page.mediabox = RectangleObject((0, 0, width, height))
                    page.cropbox = RectangleObject((0, 0, width, height))
            for page_index, label in enumerate(page_labels or []):
                writer.set_page_label(page_index, page_index, prefix=label)
                writer.add_outline_item(str(label), page_index)

            for raw_page_index, links in links_by_page.items():
                page_index = int(raw_page_index)
                if page_index < 0 or page_index >= len(writer.pages):
                    continue

                page = writer.pages[page_index]
                for link_data in links:
                    url = str(link_data.get("url", "")).strip()
                    rect = link_data.get("rect")
                    if not url or rect is None:
                        continue

                    writer.add_annotation(
                        page_number=page_index,
                        annotation=Link(
                            rect=_pdf_link_rect(
                                page,
                                rect,
                                canvas_width,
                                canvas_height,
                            ),
                            url=url,
                        ),
                    )
                    inserted_links += 1

            if inserted_links or page_labels or page_size_mm is not None:
                if memory_only:
                    output = BytesIO()
                    writer.write(output)
                    rewritten = output.getvalue()
                else:
                    with temp_path.open("wb") as output_file:
                        writer.write(output_file)

        if inserted_links or page_labels or page_size_mm is not None:
            if memory_only:
                pdf_path.write_bytes(rewritten)
            else:
                temp_path.replace(pdf_path)
        return inserted_links
    finally:
        if temp_path.exists():
            temp_path.unlink()
