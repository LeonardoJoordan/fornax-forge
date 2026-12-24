"""O campo "Texto longo" e o texto de exemplo que aparece na caixa do editor.

Decisões do usuário (2026-12-24): antes, a pessoa escrevia ``{texto}`` na caixa
adaptativa e não tinha como ver se o recuo, o espaço entre parágrafos ou o
alinhamento ficaram bons. Agora a caixa marcada como texto longo:

- é sempre o mesmo campo, que a pessoa não digita: por dentro, ``texto_longo``;
  na tela, "Texto longo". Um nome de campo não aceita espaço;
- mostra, só no editor, um texto de exemplo. Ele não é gravado no modelo, não
  vai para a tabela de dados e não sai na prévia nem na impressão;
- ignora o que estava escrito nela, também nos modelos feitos antes disto. O
  conteúdo fica guardado no modelo e volta quando a opção é desmarcada, para um
  clique sem querer não custar o trabalho da pessoa.

No documento, a caixa guarda o campo em ``html``, como qualquer outra: a geração,
a prévia, a tabela e o controle por IA não precisaram de um caminho próprio.
Este módulo não carrega o Qt, porque a leitura dos modelos passa por aqui.
"""
from html import escape, unescape
from html.parser import HTMLParser
import re

from core.lazy_i18n import tr

FIELD = "texto_longo"
MARKER = "{" + FIELD + "}"
# O conteúdo que a caixa não está usando: o da pessoa, enquanto ela é texto
# longo; o campo com a formatação escolhida, depois de desmarcada.
OTHER_HTML_KEY = "flow_other_html"

_NO_MARGINS = "margin-top:0px; margin-bottom:0px; margin-left:0px; margin-right:0px;"
_LETTER_STYLES = ("font-family", "font-size", "font-weight", "font-style", "text-decoration", "color")
_LETTER_TAGS = {
    "b": ("font-weight", "700"), "strong": ("font-weight", "700"),
    "i": ("font-style", "italic"), "em": ("font-style", "italic"),
    "u": ("text-decoration", "underline"),
}
_VOID_TAGS = ("br", "hr", "img", "meta", "link", "input")


def field_label(name):
    """O nome do campo como a pessoa o vê."""
    return tr("Texto longo") if name == FIELD else name


def sample_paragraphs():
    """Os três parágrafos do exemplo, que contam como a própria caixa funciona."""
    return (
        tr("Este texto é só um exemplo: ele não é impresso nem vai para a tabela. Use-o para ajustar "
           "a letra, o alinhamento, o recuo da primeira linha e o espaço entre os parágrafos, vendo "
           "o resultado na hora, antes de escrever o seu."),
        tr("O seu texto é escrito depois, na tela principal, no espaço Texto longo. Ele pode ser menor "
           "ou maior do que este. Quando não couber na primeira folha, continua sozinho nas folhas "
           "seguintes."),
        tr("O começo da caixa fica sempre no mesmo lugar. O fim dela marca a distância até o que vem "
           "embaixo, como a data e a assinatura, que acompanham a última linha do texto."),
    )


def sample_text(repeats=1):
    return "\n".join(sample_paragraphs() * max(1, repeats))


def without_box_styles(html):
    """Tira do HTML o que, nas caixas antigas, vinha das propriedades da caixa."""
    for name in ("color", "background-color", "font-size", "font-family"):
        html = re.sub(name + r'\s*:[^;"]+;?', "", html)
    html = re.sub(r"(?i)<h[1-6]([^>]*)>", r"<p\1>", html)
    return re.sub(r"(?i)</h[1-6]>", "</p>", html)


def _body(html):
    head, mark, body = html.partition("<body")
    return mark + body if mark else head


def holds_only_field(html):
    """A caixa já é o campo, e nada além dele?"""
    if FIELD not in html:
        return False
    return unescape(re.sub(r"<[^>]*>", "", _body(html))).strip() == MARKER


class _FirstLetter(HTMLParser):
    """Formatação da primeira letra do texto."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.found = None

    def handle_starttag(self, tag, attrs):
        if tag in _VOID_TAGS:
            return
        style = {}
        if tag in _LETTER_TAGS:
            name, value = _LETTER_TAGS[tag]
            style[name] = value
        for declaration in (dict(attrs).get("style") or "").split(";"):
            name, _, value = declaration.partition(":")
            name, value = name.strip().lower(), value.strip()
            if name in _LETTER_STYLES and value:
                style[name] = value
        self.stack.append((tag, style))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return

    def handle_data(self, data):
        if self.found is None and data.strip():
            self.found = {name: value for _tag, style in self.stack for name, value in style.items()}


def _first_letter_style(html):
    parser = _FirstLetter()
    parser.feed(_body(html))
    parser.close()
    return "; ".join(f"{name}:{value}" for name, value in (parser.found or {}).items())


def field_html(html="", text=MARKER):
    """O campo com a formatação que a primeira letra de ``html`` tinha."""
    style = escape(_first_letter_style(html).replace('"', "'"), quote=False)
    content = escape(text, quote=False)
    if style:
        content = f'<span style="{style};">{content}</span>'
    return f'<p style="{_NO_MARGINS}">{content}</p>'


def use_field(box):
    """Faz da caixa o campo "Texto longo", guardando o que estava escrito nela.

    Altera ``box`` e devolve se algo mudou.
    """
    html = box.get("html")
    if not isinstance(html, str):
        html = escape(str(box.get("id") or ""), quote=False)
    if holds_only_field(html):
        return False
    if box.get("rich_text_version") != 1:
        html = without_box_styles(html)
    other = box.get(OTHER_HTML_KEY)
    box["html"] = other if isinstance(other, str) and holds_only_field(other) else field_html(html)
    box["rich_text_version"] = 1
    box["id"] = FIELD
    if html.strip():
        box[OTHER_HTML_KEY] = html
    return True


def restore_own_text(box):
    """Devolve à caixa desmarcada o conteúdo anterior e guarda o campo formatado."""
    html = box.get("html") or ""
    if not holds_only_field(html):
        return False
    own = box.get(OTHER_HTML_KEY)
    if not isinstance(own, str) or holds_only_field(own):
        # A caixa nasceu como texto longo: não havia conteúdo anterior.
        own = field_html(html, tr("Escreva aqui o texto do documento."))
    box["html"] = own
    box["rich_text_version"] = 1
    box["id"] = unescape(re.sub(r"<[^>]*>", "", _body(own))).replace("{", "").replace("}", "").strip()
    box[OTHER_HTML_KEY] = html
    return True


def fields_in(html):
    """Nomes dos campos de um HTML, sem carregar o Qt."""
    return re.findall(r"\{(\w+)\}", unescape(re.sub(r"<[^>]*>", "", _body(html))))


def upgrade_flow_boxes(page, required=()):
    """Leva ao campo fixo as caixas de texto longo da página, na memória.

    ``required``: campos que a página usa fora dos textos (tabelas, links e
    imagens). O arquivo só muda quando a pessoa salva.
    """
    boxes = [box for box in page.get("boxes", []) if box.get("flow")]
    if not boxes:
        return False
    before = list(page.get("field_ids", []))
    dropped = set()
    for box in boxes:
        if use_field(box):
            dropped.update(fields_in(box.get(OTHER_HTML_KEY, "")))
    used = {FIELD, *required}
    for box in page.get("boxes", []):
        used.update(fields_in(box.get("html", "")))
    fields = [name for name in before if name in used or name not in dropped]
    if FIELD not in fields:
        fields.append(FIELD)
    page["field_ids"] = fields
    return fields != before
