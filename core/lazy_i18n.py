"""``tr()`` para os módulos que também servem sem o Qt.

``core.table_model`` e ``core.text_safety`` validam documentos sem carregar a
interface. Importar ``core.i18n`` no topo deles traria o Qt junto; aqui, ele só
é carregado quando uma mensagem precisa mesmo aparecer.
"""


def tr(text: str) -> str:
    from core.i18n import tr as translate
    return translate(text)
