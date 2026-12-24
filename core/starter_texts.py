"""Textos dos modelos prontos no idioma escolhido.

Os arquivos dos exemplos são um só, em português. Ao abrir um exemplo em inglês
ou espanhol, os textos, os nomes das camadas e os campos são trocados pelos de
``assets/templates/texts/<idioma>.json``. Assim, as imagens não se repetem no
pacote, e corrigir o desenho de um exemplo vale para os três idiomas.
"""
from functools import lru_cache
from html import escape, unescape
import json
import re

from core.i18n import current_locale
from core.resources import PROJECT_ROOT

TEXTS_DIR = PROJECT_ROOT / "assets" / "templates" / "texts"
_FIELD = re.compile(r"\{([^{}]+)\}")
_RUN = re.compile(r">([^<]+)<")


@lru_cache(maxsize=4)
def starter_texts(locale):
    """As trocas de um idioma, ou None quando os exemplos ficam como estão."""
    path = TEXTS_DIR / f"{locale}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _with_fields(text, table):
    return _FIELD.sub(lambda found: "{" + table["fields"].get(found[1], found[1]) + "}", text)


def _text(text, table):
    """Troca o miolo e conserva os espaços das pontas, que separam os trechos."""
    core = text.strip()
    start = text[:len(text) - len(text.lstrip())]
    end = text[len(text.rstrip()):] if core else ""
    return start + _with_fields(table["texts"].get(core, core), table) + end


def _html(html, table):
    head, mark, body = html.partition("<body")
    if not mark:
        head, body = "", html
    return head + mark + _RUN.sub(
        lambda found: ">" + escape(_text(unescape(found[1]), table), quote=False) + "<", body)


def _plain(html):
    """O texto sem formatação e sem chaves, como o editor grava em ``id``."""
    body = html.partition("<body")[2] or html
    paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S) or [body]
    # Um parágrafo vazio é gravado pelo Qt com um <br> sozinho, que não é outra linha.
    paragraphs = ["" if re.fullmatch(r"\s*<br\s*/?>\s*", line) else line for line in paragraphs]
    lines = [unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", line))) for line in paragraphs]
    return _FIELD.sub(r"\1", "\n".join(lines))


def _name(name, table):
    return _with_fields(name, table) if _FIELD.fullmatch(name) else table["names"].get(name, name)


def _localize_page(page, table):
    fields = table["fields"]
    for kind in ("boxes", "images", "shapes"):
        for item in page.get(kind, ()):
            item["custom_name"] = _name(item.get("custom_name", ""), table)
            link = item.get("link_key", "")
            if link in fields:
                item["link_key"] = fields[link]
            elif link:
                item["link_key"] = f"Link - {item['custom_name']}"
            if item.get("dynamic_image_field"):
                item["dynamic_image_field"] = fields.get(item["dynamic_image_field"], item["dynamic_image_field"])
            if "html" in item:
                item["html"] = _html(item["html"], table)
                item["id"] = _plain(item["html"])
    if "field_ids" in page:
        page["field_ids"] = _kept_fields(page["field_ids"], page, table)


def _kept_fields(names, page, table):
    """Os campos com o nome novo, sem os que o texto traduzido deixou de usar.

    ``{artigo} estagiári{artigo}``, por exemplo, só faz sentido em português.
    """
    used = set()
    for box in page.get("boxes", ()):
        used.update(_FIELD.findall(unescape(box.get("html", ""))))
    renamed = [table["fields"].get(name, name) for name in names]
    return [new for old, new in zip(names, renamed) if new in used or old in table["fields"]]


def localize_starter(source):
    """Troca os textos do exemplo recém-lido; em português, não muda nada."""
    table = starter_texts(current_locale())
    if table is None:
        return source
    pages = source.get("pages", ())
    for page in pages:
        _localize_page(page, table)
    if source.get("placeholders"):
        kept = {name for page in pages for name in page.get("field_ids", ())}
        renamed = [table["fields"].get(name, name) for name in source["placeholders"]]
        source["placeholders"] = [name for name in renamed if name in kept]
    if source.get("output_suffix"):
        source["output_suffix"] = _text(source["output_suffix"], table)
    board = source.get("organogram")
    if board:
        _localize_page(board, table)
    for group in (*source.get("groups", ()), *(board or {}).get("groups", ())):
        group["name"] = table["names"].get(group["name"], group["name"])
    if source.get("preset_version"):
        # Nas estruturas, as ligações citam os blocos pelo nome.
        for edge in source.get("connections", ()):
            for side in ("source", "target"):
                edge[side] = table["names"].get(edge[side], edge[side])
        if "title" in source:
            source["title"]["text"] = _text(source["title"]["text"], table)
    return source
