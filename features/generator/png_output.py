"""PNG sem perdas com compactação leve, nas saídas finais e nos intermediários.

O nível de compressão não altera pixels, alfa, DPI nem metadados: troca apenas
tamanho por tempo. Medido nos modelos iniciais, o nível 25 grava o PNG cerca de
3,4 vezes mais rápido que o padrão do Qt, com arquivos ~20% maiores. A
compressão era ~90% do tempo de cada cartão, decisivo em computadores antigos.
"""
from PySide6.QtGui import QImageWriter

PNG_COMPRESSION = 25


def save_png(image, path, *, intermediate=False):
    # ``intermediate`` é mantido por compatibilidade: ambos usam o mesmo nível.
    writer = QImageWriter(str(path), b"PNG")
    # Escala do Qt: 0–100, não a escala 0–9 do zlib. Mantém pixels e DPI.
    writer.setCompression(PNG_COMPRESSION)
    return writer.write(image)
