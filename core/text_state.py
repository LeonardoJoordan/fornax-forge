from dataclasses import dataclass, field

from core.text_units import DEFAULT_FONT_SIZE
from core.ui_font import DOCUMENT_FONT_FAMILY

@dataclass
class TextState:
    """
    Fonte da Verdade para as propriedades de texto.
    Isola os metadados de formatação global do conteúdo HTML (limpo).
    """
    html_content: str = "Placeholder"
    font_family: str = DOCUMENT_FONT_FAMILY
    font_size: float = DEFAULT_FONT_SIZE  # pt de verdade (core/text_units.py)
    align: str = "left"
    vertical_align: str = "top"
    indent_px: float = 0.0
    line_height: float = 1.15
    letter_spacing: float = 0.0
    paragraph_spacing: float = 0.0
    # Texto corrido: a caixa continua em novas folhas entre estas margens.
    flow: bool = False
    flow_margin_top_mm: float = 20.0
    flow_margin_bottom_mm: float = 20.0
    # O conteúdo que a caixa não está usando agora (core/long_text_field.py).
    flow_other_html: str = ""
    font_color: str = "#000000"
    has_link: bool = False
    link_key: str = ""
    shadow: dict = field(default_factory=dict)
