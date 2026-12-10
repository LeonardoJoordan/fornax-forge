"""Tipos de modelo: cada um mostra só as ferramentas da sua finalidade.

Decisão do usuário (2026-12-10): o programa juntou habilidades demais numa
tela só. Os modelos passam a ter um tipo, escolhido em "Novo modelo":

- Cartões, certificados e diplomas: o uso original do programa, com muitos
  campos e dezenas ou centenas de itens de uma vez, a partir da tabela.
- Textos longos: referências elogiosas, declarações e afins; o texto continua
  em quantas folhas precisar (caixa adaptativa). Um documento por vez.
- Organogramas: carômetros, quadros de pessoal, turmas e equipes.

Por enquanto, cada modelo fica preso ao seu tipo (não há conversão). O tipo é
gravado no documento; arquivos anteriores, que não o têm, são classificados
pela estrutura e continuam abrindo como sempre.
"""
from core.i18n import tr

CARDS = "cards"
LONG_TEXT = "long_text"
ORGANOGRAM = "organogram"
MODEL_TYPES = (CARDS, LONG_TEXT, ORGANOGRAM)
TYPE_KEY = "model_type"
# Nomes usados na linha de comando e no MCP (sem acento, como as opções).
CLI_NAMES = {CARDS: "cartoes", LONG_TEXT: "textos-longos", ORGANOGRAM: "organograma"}
FROM_CLI_NAME = {name: kind for kind, name in CLI_NAMES.items()}


def _has_flow_box(document) -> bool:
    return any(box.get("flow") for page in document.get("pages", []) or []
               if isinstance(page, dict) for box in page.get("boxes", []) or [])


def model_type(document) -> str:
    """O tipo do documento; sem o campo gravado, deduzido da estrutura."""
    document = document or {}
    if document.get("organogram") is not None:
        return ORGANOGRAM  # A estrutura manda: só organogramas têm quadro.
    declared = document.get(TYPE_KEY)
    if declared in MODEL_TYPES:
        # Um organograma cujo quadro foi removido continua organograma.
        return declared
    return LONG_TEXT if _has_flow_box(document) else CARDS


def validate_model_type(document) -> None:
    """Um tipo gravado precisa combinar com a estrutura (a trava vale em todo lugar)."""
    from core.model_document import ModelValidationError
    kind = document.get(TYPE_KEY)
    if kind not in MODEL_TYPES:
        raise ModelValidationError(f"Tipo de modelo desconhecido: {kind!r}.")
    if document.get("organogram") is not None and kind != ORGANOGRAM:
        raise ModelValidationError("Só modelos do tipo organograma têm organograma.")
    if _has_flow_box(document) and not allows_text_flow(kind):
        raise ModelValidationError("A caixa adaptativa (texto corrido) é só dos modelos de textos longos.")
    if len(document.get("pages", []) or []) > 1 and not allows_back_page(kind):
        raise ModelValidationError("Só cartões, certificados e diplomas têm verso.")


def with_model_type(document, kind) -> dict:
    """Grava o tipo no documento (o próprio dicionário, devolvido por conveniência)."""
    if kind not in MODEL_TYPES:
        raise ValueError(f"Tipo de modelo desconhecido: {kind!r}.")
    document[TYPE_KEY] = kind
    return document


def type_title(kind) -> str:
    return {
        CARDS: tr("Cartões, certificados e diplomas"),
        LONG_TEXT: tr("Textos longos"),
        ORGANOGRAM: tr("Organogramas"),
    }[kind]


def type_description(kind) -> str:
    return {
        CARDS: tr("Crachás, convites, certificados e diplomas. Cada linha da tabela vira um item, "
                  "de um em um ou centenas de uma vez."),
        LONG_TEXT: tr("Referências elogiosas, declarações, ofícios e cartas. O texto continua "
                      "sozinho em quantas folhas precisar, e o que vem abaixo dele acompanha o fim."),
        ORGANOGRAM: tr("Carômetros, quadros de pessoal, salas de aula e equipes, "
                       "montados a partir de um cartão."),
    }[kind]


def adaptive_fields(document) -> list[str]:
    """Campos escritos dentro da caixa adaptativa, na ordem dos campos do modelo.

    Nos textos longos, a área de dados mostra esses campos numa área grande de
    texto, abaixo da linha com os demais.
    """
    from core.text_layout import variables_in_html
    if model_type(document) != LONG_TEXT:
        return []
    found = set()
    for page in (document or {}).get("pages", []) or []:
        for box in page.get("boxes", []) or []:
            if box.get("flow") and box.get("visible", True):
                found.update(variables_in_html(box.get("html", "")))
    return [name for name in (document or {}).get("placeholders", []) if name in found]


def allows_copies(kind) -> bool:
    """A coluna Cópias só existe nos cartões: um texto longo ou um organograma
    sai uma vez e se imprime quantas vezes quiser."""
    return kind == CARDS


# O que cada tipo permite. As telas e a linha de comando consultam estas
# funções, para a trava valer igual em todo lugar.
def allows_text_flow(kind) -> bool:
    return kind == LONG_TEXT


def allows_back_page(kind) -> bool:
    return kind == CARDS


def allows_organogram(kind) -> bool:
    return kind == ORGANOGRAM


def allows_imposition(kind) -> bool:
    # Organogramas mantêm a saída que já tinham; textos longos saem em folhas
    # próprias, um documento por vez.
    return kind != LONG_TEXT
