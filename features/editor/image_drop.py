"""Arrastar imagens do computador e soltar no canvas do editor.

Cada arquivo solto vira uma imagem nova, centrada onde o mouse soltou; vários
arquivos ficam levemente deslocados um do outro. Soltar sobre uma imagem não a
substitui: para trocar uma foto, exclua a antiga (decisão do usuário).

Só arquivos locais PNG e JPG, os mesmos do botão Imagens. O programa não
acessa a rede, então imagens arrastadas do navegador como endereço da
internet são recusadas.
"""
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPointF
from PySide6.QtGui import QImageReader

from .canvas_items import mm_to_px

IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg'}
DROP_OFFSET_MM = 5  # Entre as imagens soltas de uma vez.


def dropped_image_paths(mime) -> list[str]:
    """Arquivos de imagem locais e legíveis contidos no arraste."""
    if mime is None or not mime.hasUrls():
        return []
    paths = []
    for url in mime.urls():
        if not url.isLocalFile():
            continue
        path = Path(url.toLocalFile())
        if path.suffix.lower() in IMAGE_SUFFIXES and path.is_file() and QImageReader(str(path)).canRead():
            paths.append(str(path))
    return paths


class ImageDrop(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        viewport = window.view.viewport()
        viewport.setAcceptDrops(True)
        viewport.installEventFilter(self)

    def available(self):
        window = self.window
        return (window.btn_add_img.isEnabled()
                and not getattr(window, '_mask_edit_session', None))

    def eventFilter(self, source, event):
        kind = event.type()
        if kind not in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            return False
        paths = dropped_image_paths(event.mimeData())
        if not paths or not self.available():
            return False  # Outros arrastes seguem o caminho normal do canvas.
        event.acceptProposedAction()
        if kind == QEvent.Type.Drop:
            self.drop(paths, self.window.view.mapToScene(event.position().toPoint()))
        return True

    def drop(self, paths, scene_pos: QPointF):
        offset = mm_to_px(DROP_OFFSET_MM)
        added = []
        for index, path in enumerate(paths):
            center = QPointF(scene_pos.x() + index * offset, scene_pos.y() + index * offset)
            item = self.window.add_image_file(path, center=center, snapshot=False)
            if item is not None:
                added.append(item)
        if not added:
            return
        window = self.window
        window.scene.clearSelection()
        for item in added:
            item.setSelected(True)
        window.refresh_layer_list()
        window.save_snapshot()  # Um passo só no desfazer, mesmo com vários arquivos.
        window.view.setFocus()
