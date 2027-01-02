"""Alturas dos botões e campos do programa, em pixels.

Ficam aqui para todas as telas usarem as mesmas (decisão do usuário, 2026-12-30).
Um campo ao lado de um botão fica 2 px mais alto de cada lado, com os centros
alinhados. Nada em que a pessoa clica fica mais baixo que ``COMPACT``.
"""

BUTTON = 30    # botões em geral
FIELD = 34     # campos de texto, listas e números
PREVIEW = 26   # setas, Frente/Verso e Item/Impressão, em volta da prévia
COMPACT = 22   # "Habilitar link", "Habilitar sombra" e os outros do painel do editor

# O painel e a barra do editor em teste com a altura da tela inicial. Antes, os
# campos de número tinham 30 e as listas, 32. Para voltar, basta mudar aqui.
EDITOR_FIELD = FIELD
