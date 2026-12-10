"""Layout de texto compartilhado pelo renderer e pela edição no canvas."""
import re
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontMetrics, QFontMetricsF, QTextCursor, QTextCharFormat, QTextBlockFormat, QColor, QBrush
from core.html_utils import TextOnlyDocument, normalize_text_decoration, sanitize_text_html
from core.object_style import outline_pen
from core.font_utils import resolve_bundled_font_aliases
from core.ui_font import resolve_font_family

ALIGNMENTS = {"left": Qt.AlignLeft, "center": Qt.AlignHCenter, "right": Qt.AlignRight, "justify": Qt.AlignJustify}
REFERENCE_GLYPHS = "AÇgjpqy|{}"
PLACEHOLDER_PATTERN = r"\{([\w]+)\}"
LETTER_SPACING_RANGE = (-50.0, 200.0)
# Espaço entre parágrafos em linhas do próprio texto (0 = sem espaço extra).
PARAGRAPH_SPACING_RANGE = (0.0, 5.0)
_LETTER_SPACING_RE = re.compile(r'(?i)letter-spacing\s*:[^;"]+;?')


def paragraph_spacing_lines(box):
    """Espaço depois de cada parágrafo, em linhas do texto da caixa."""
    try:
        value = float(box.get("paragraph_spacing", 0) or 0)
    except (TypeError, ValueError):
        return 0.0
    if value != value:  # NaN
        return 0.0
    low, high = PARAGRAPH_SPACING_RANGE
    return max(low, min(high, value))


def text_line_unit(font, line_height):
    """Altura de uma linha do texto, usada como unidade do espaço entre parágrafos."""
    return QFontMetricsF(font).height() * float(line_height or 1.0)


def letter_spacing_percent(box):
    """Espaçamento entre letras da caixa, em % somado ao normal (0 = normal)."""
    try:
        value = float(box.get("letter_spacing", 0) or 0)
    except (TypeError, ValueError):
        return 0.0
    if value != value:  # NaN
        return 0.0
    low, high = LETTER_SPACING_RANGE
    return max(low, min(high, value))


def _reference_font_bounds(font, metrics):
    # Cache apenas deste cálculo: não retém texto/documento, nem depende de
    # invalidação global de DPI, fontes instaladas ou sessões protegidas.
    cached = metrics.get(font)
    if cached is not None:
        return cached
    rect = QFontMetrics(font).tightBoundingRect(REFERENCE_GLYPHS)
    bounds = (rect.top(), rect.bottom())
    metrics[QFont(font)] = bounds
    return bounds


def line_reference_ink_bounds(doc, block, line, _metrics=None):
    """Mede as fontes da linha por trechos, preservando os offsets do Qt."""
    fonts = {}
    start = block.position() + line.textStart()
    end = start + line.textLength()
    if start < end:
        cursor = QTextCursor(doc)
        cursor.setPosition(start)
        font = cursor.charFormat().font().resolve(doc.defaultFont())
        fonts[font.toString()] = font
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid():
                # Sem seleção, charFormat em p>início do bloco corresponde
                # ao caractere anterior. Fragmentos e linhas usam UTF-16.
                first = fragment.position() + 1
                last = first + fragment.length()
                if first >= end:
                    break
                if last > start:
                    font = fragment.charFormat().font().resolve(doc.defaultFont())
                    fonts[font.toString()] = font
            iterator += 1
    if not fonts:
        default = doc.defaultFont()
        fonts[default.toString()] = default
    metrics = {} if _metrics is None else _metrics
    bounds = [_reference_font_bounds(font, metrics) for font in fonts.values()]
    return min(top for top, _ in bounds), max(bottom for _, bottom in bounds)


def variables_in_html(content):
    doc = TextOnlyDocument()
    doc.setHtml(sanitize_text_html(content))
    return re.findall(PLACEHOLDER_PATTERN, doc.toPlainText())


def _html_plain_text(content):
    """Extrai texto real de um fragmento HTML, incluindo entidades do Qt."""
    doc = TextOnlyDocument()
    doc.setHtml(sanitize_text_html(content))
    return doc.toPlainText()


def _insert_cell_html(cursor, html, base_format):
    """Insere uma célula preservando a tipografia definida no modelo.

    O QTextEdit da planilha inclui fonte, tamanho e cor padrão em seu HTML. Esses
    atributos pertencem à interface da planilha, não ao conteúdo do modelo. Da
    célula importamos somente as ênfases que o usuário pode editar na tabela.
    A formatação padrão da célula nunca remove a ênfase do placeholder.
    """
    source = TextOnlyDocument()
    source.setHtml(sanitize_text_html(html))

    block = source.begin()
    first_block = True
    while block.isValid():
        if not first_block:
            cursor.insertText("\n", base_format)
        first_block = False

        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid():
                source_format = fragment.charFormat()
                output_format = QTextCharFormat(base_format)
                if source_format.fontWeight() > QFont.Weight.Normal:
                    output_format.setFontWeight(max(base_format.fontWeight(), source_format.fontWeight()))
                output_format.setFontItalic(base_format.fontItalic() or source_format.fontItalic())
                output_format.setFontUnderline(base_format.fontUnderline() or source_format.fontUnderline())
                cursor.insertText(fragment.text(), output_format)
            iterator += 1
        block = block.next()


def resolve_rich_text(box, values):
    """Substitui marcações por posições no documento, mesmo entre spans de estilo."""
    doc = build_document(box, box.get("html", ""))
    cursor = QTextCursor(doc)

    def select(text, start, end):
        # QTextCursor usa offsets UTF-16; índices Python contam code points.
        cursor.setPosition(len(text[:start].encode("utf-16-le")) // 2)
        cursor.setPosition(len(text[:end].encode("utf-16-le")) // 2, QTextCursor.KeepAnchor)

    def empty(name):
        value = str(values.get(name, ""))
        plain_value = _html_plain_text(value) if re.search(r"<[^>]+>", value) else value
        return not plain_value.strip()

    plain = doc.toPlainText()
    for match in reversed(list(re.finditer(r"\|([^|]*\{[\w]+\}[^|]*)\|", plain))):
        if any(empty(name) for name in re.findall(PLACEHOLDER_PATTERN, match[1])):
            select(plain, match.start(), match.end())
            cursor.removeSelectedText()
        else:
            select(plain, match.end()-1, match.end())
            cursor.removeSelectedText()
            select(plain, match.start(), match.start()+1)
            cursor.removeSelectedText()
    plain = doc.toPlainText()
    matches = list(re.finditer(PLACEHOLDER_PATTERN, plain))
    if any(empty(match[1]) for match in matches):
        return None
    for match in reversed(matches):
        select(plain, match.start(), match.end())
        value = str(values[match[1]])
        placeholder_format = QTextCharFormat(cursor.charFormat())
        if re.search(r"<[^>]+>", value):
            _insert_cell_html(cursor, value, placeholder_format)
        else:
            cursor.insertText(value, placeholder_format)
    return doc.toHtml()

def build_document(box, content):
    return configure_text_document(TextOnlyDocument(), box, content)


def _line_breaks_to_paragraphs(doc):
    """Na caixa adaptativa, cada quebra de linha do texto colado é um parágrafo.

    A planilha guarda o Enter como quebra de linha dentro do mesmo parágrafo.
    Num texto longo, cada parágrafo precisa do próprio recuo e do espaço
    entre parágrafos.
    """
    cursor = doc.find(" ")
    while not cursor.isNull():
        cursor.removeSelectedText()
        cursor.insertBlock()
        cursor = doc.find(" ", cursor)


def configure_text_document(doc, box, content):
    """Configura o mesmo documento de texto no editor, na prévia e na geração.

    O HTML conserva a formatação dos caracteres. Entrelinhas e recuo pertencem
    às propriedades da caixa, inclusive quando o HTML contém valores antigos.
    """
    doc.setDocumentMargin(0)
    rich = box.get("rich_text_version") == 1
    cleaned = sanitize_text_html(content)
    if not rich:
        for name in ("color", "background-color", "font-size", "font-family"):
            cleaned = re.sub(name + r'\s*:[^;"]+;?', "", cleaned)
        cleaned = re.sub(r"(?i)<h[1-6]([^>]*)>", r"<p\1>", cleaned)
        cleaned = re.sub(r"(?i)</h[1-6]>", "</p>", cleaned)
    cleaned = normalize_text_decoration(cleaned)
    # O espaçamento entre letras pertence à caixa, como a entrelinha.
    cleaned = _LETTER_SPACING_RE.sub("", cleaned)
    cleaned = re.sub(r"(?i)</?a\b[^>]*>", "", cleaned)
    font = QFont(resolve_font_family(box.get("font_family")), int(box.get("font_size", 16)))
    font.setStyleStrategy(QFont.StyleStrategy.ForceOutline)
    doc.setDefaultFont(font)
    doc.setDefaultStyleSheet("body { color: " + box.get("font_color", "#000000") + "; }" if rich else "")
    doc.setHtml(cleaned)
    if rich:
        resolve_bundled_font_aliases(doc)
    if box.get("flow"):
        _line_breaks_to_paragraphs(doc)
    options = doc.defaultTextOption()
    options.setAlignment(ALIGNMENTS.get(box.get("align", "left"), Qt.AlignLeft))
    doc.setDefaultTextOption(options)
    cursor = QTextCursor(doc)
    cursor.select(QTextCursor.Document)
    if not rich:
        color = QTextCharFormat()
        color.setForeground(QBrush(QColor(box.get("font_color", "#000000"))))
        cursor.mergeCharFormat(color)
    block = QTextBlockFormat()
    block.setTextIndent(box.get("indent_px", 0.0))
    block.setLineHeight(box.get("line_height", 1.15) * 100, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
    paragraph_spacing = paragraph_spacing_lines(box)
    if paragraph_spacing:
        # Só caixas com espaço definido mudam as margens dos parágrafos; as
        # demais continuam exatamente como antes deste recurso.
        block.setTopMargin(0)
        block.setBottomMargin(paragraph_spacing * text_line_unit(font, box.get("line_height", 1.15)))
    cursor.mergeBlockFormat(block)
    outline = QTextCharFormat()
    outline.setTextOutline(outline_pen(box))
    spacing = letter_spacing_percent(box)
    if spacing:
        outline.setFontLetterSpacingType(QFont.SpacingType.PercentageSpacing)
        outline.setFontLetterSpacing(100.0 + spacing)
    cursor.mergeCharFormat(outline)
    # Ajusta a margem pela API do documento, sem obter o wrapper do quadro
    # raiz: o PySide pode devolvê-lo com um tipo incorreto após recriar itens.
    doc.setDocumentMargin(0)
    doc.setTextWidth(box.get("w", 300))
    return doc

def text_geometry(doc, box_data):
    h = box_data.get("h", 100)
    layout = doc.documentLayout()
    logical_h = layout.documentSize().height()
    metrics = {}
    
    real_top = 0
    real_bottom = logical_h
    
    first_block = doc.begin()
    if first_block.isValid():
        text_layout = first_block.layout()
        if text_layout.lineCount() > 0:
            first_line = text_layout.lineAt(0)
            text_str = first_block.text()[first_line.textStart() : first_line.textStart() + first_line.textLength()]
            if text_str.strip():
                ink_top, _ = line_reference_ink_bounds(doc, first_block, first_line, metrics)
                real_top = first_line.y() + first_line.ascent() + ink_top

    last_block = doc.begin()
    last_valid_block = last_block
    while last_block.isValid():
        if last_block.text().strip(): last_valid_block = last_block
        last_block = last_block.next()
        
    if last_valid_block.isValid():
        text_layout = last_valid_block.layout()
        if text_layout.lineCount() > 0:
            last_line = text_layout.lineAt(text_layout.lineCount() - 1)
            text_str = last_valid_block.text()[last_line.textStart() : last_line.textStart() + last_line.textLength()]
            if text_str.strip():
                _, ink_bottom = line_reference_ink_bounds(doc, last_valid_block, last_line, metrics)
                block_y = layout.blockBoundingRect(last_valid_block).y()
                real_bottom = block_y + last_line.y() + last_line.ascent() + ink_bottom
                
    content_h = real_bottom - real_top
    
    y_offset = 0
    if box_data.get("vertical_align") == "center":
        y_offset = (h - content_h) / 2 - real_top
    elif box_data.get("vertical_align") == "bottom":
        y_offset = h - content_h - real_top
    else: 
        y_offset = -real_top


    return y_offset, real_top, content_h
