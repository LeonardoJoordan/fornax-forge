"""Fase 3: convite para o celular, com foto recortada e um mapa que abre um link."""

from __future__ import annotations

from features.editor.canvas_items import RectangleItem

from core.i18n import tr

from .people import NAMES
from .phase import Part, Phase, Step

SIZE = (90, 160)  # em mm: a proporção da tela de um celular em pé
MAP_LINK = "https://www.openstreetmap.org/search?query=Parque%20Ibirapuera"
PHOTO = (0.06, 0.05, 0.88, 0.37)
CIRCLE = (0.2, 0.075, 0.6, 0.3375)
MAP = (0.36, 0.665, 0.28, 0.1575)


class DigitalInvitation(Phase):
    ID = "digital"
    MATERIALS = ("fundo-formatura.jpg", "foto-formandos.jpg", "mapa.png")

    def field_names(self):
        return {"nome": tr("nome"), "link": tr("Link")}

    def _base_model_name(self):
        return tr("Convite digital")

    def welcome(self):
        return (tr("Fase 3: convite digital"),
                tr("Um convite para mandar pelo celular, com a foto da turma em um círculo "
                   "e um mapa que abre o caminho da festa."))

    def build(self):
        background, photo, icon = self.MATERIALS
        message = tr("{nome}, venha à nossa formatura!")
        return (
            self.new_model_step(tr("Crie um novo modelo"), tr("Comece em branco, em Cartões.")),
            self.size_step(
                *SIZE, tr("Digite o tamanho"),
                tr("Tela de celular não tem tamanho de papel. Digite 90 de largura (L) e 160 de altura (A).")),
            self.background_step(background, tr("Monte o fundo")),
            Step("photo", tr("Coloque a foto da turma"),
                 tr("O arquivo se chama {arquivo}.").format(arquivo=photo), known=True,
                 parts=(self.image_part("photo", photo, placed=self._place_photo),)),
            Step("circle", tr("Desenhe um círculo sobre a foto"),
                 tr("Está em Elementos, junto do Quadrado."), known=True,
                 parts=(self.shape_part("circle", "ellipse", CIRCLE,
                                        hint=tr("Arraste em volta dos rostos. Com Shift apertado, ele sai redondinho.")),)),
            Step("mask", tr("Recorte a foto no círculo"), needs=("photo", "circle"),
                 before=self._show_mask, parts=(self._mask_part(),)),
            Step("frame", tr("Enquadre a turma"),
                 tr("Arraste a foto dentro do círculo e puxe os cantos dela. Depois clique em Concluir."),
                 needs=("photo", "circle"), parts=(self._frame_part(),), praise=tr("Que foto!")),
            Step("message", tr("Escreva o convite"),
                 tr("Adicione um texto: {texto}").format(texto=self.local(message)), known=True,
                 parts=(self.text_part("message", message, (0.08, 0.43, 0.84, 0.225), count=1,
                                       size=20, color="#FFFFFF", bold=True),)),
            Step("map", tr("Coloque o mapa"),
                 tr("O arquivo se chama {arquivo}.").format(arquivo=icon), known=True, before=self.finish_text,
                 parts=(self.image_part("map", icon, tr("Colocar a imagem")), self._small_part())),
            Step("link", tr("Faça o mapa abrir um link"),
                 tr("Clique em Habilitar link."), needs=("map",), before=self._show_link,
                 parts=(self._link_part(),), praise=tr("Agora é um botão!"),
                 wait=tr("A tabela ganhou a coluna Link, e cada pessoa pode ter o seu. "
                         "Serve para mapa, vídeo, lista de presentes…")),
            self.save_step(),
            self.paste_step([{"nome": name, "link": MAP_LINK} for name in NAMES], tr("Cole nomes e links"),
                            tr("Copiei duas colunas de uma vez. Cole na primeira célula, como sempre.")),
            self.generate_step(tr("Gere em PDF"),
                               tr("O link só funciona em PDF: imagem não tem onde clicar."),
                               wanted="pdf_item", format_label=tr("Escolher PDF"), known=False),
        )

    def ready(self):
        files = self._output_files(".pdf")
        return {
            "title": tr("Pronto! {numero} convites em {tempo} s").format(
                numero=len(self._filled_rows(self.fields["nome"])), tempo=self._generation_time()),
            "body": tr("Abra um deles e clique no mapa. Na próxima fase: uma foto diferente para cada pessoa."),
            "pictures": self.drawn_cards(),
            "action": (lambda: self._open(files[0])) if files else None,
            "help_text": tr("Abrir um convite"),
        }

    # --- a foto --------------------------------------------------------------

    def _place(self, image, share):
        """Cabe na área, sem deformar, com o centro no centro dela."""
        area = self._area(share)
        scale = min(area.width() / image._logical_w, area.height() / image._logical_h)
        width, height = image._logical_w * scale, image._logical_h * scale
        image.resize_custom(width, height)
        image.setPos(area.center().x() - width / 2, area.center().y() - height / 2)

    def _place_photo(self, image):
        self._place(image, PHOTO)
        self._changed()

    def _show_mask(self):
        self._select("photo")
        self._reveal(self._control("maskEnabled"))

    def _masked(self):
        photo = self._item("photo")
        return photo is not None and isinstance(photo.parentItem(), RectangleItem)

    def _mask_part(self):
        def button():
            create = self._control("maskCreate")
            return create if create.isVisible() else self._control("maskEnabled")

        def hint():
            if not self._selected("photo"):
                return tr("Clique na foto para selecioná-la.")
            if self._control("maskCreate").isVisible():
                return tr("Agora clique em Aplicar: a foto entra no círculo.")
            return tr("Com a foto selecionada, clique em Aplicar máscara.")
        return Part(
            done=self._masked, targets=lambda: [self._at(button())], hint=hint,
            lit=lambda: [self._paper_rect()],
            action=lambda: self.editor.create_mask(self._item("photo"), self._item("circle")),
        )

    def _frame_part(self):
        def frame():
            photo, circle = self._item("photo"), self._item("circle")
            if self.editor._mask_edit_session is None and not self._masked():
                self.editor.create_mask(photo, circle)
            hole = circle.rect()
            height = hole.height() * 1.18
            width = height * photo._logical_w / photo._logical_h
            photo.resize_custom(width, height)
            # Os rostos ficam um pouco abaixo do meio da foto.
            photo.setPos(hole.center().x() - width / 2, hole.center().y() - height * 0.57)
            self.editor.finish_mask_edit(True)
        return Part(done=lambda: self._masked() and self.editor._mask_edit_session is None,
                    targets=lambda: [self._item_at("circle"), *self._finish_button()],
                    lit=lambda: [self._paper_rect()], action=frame)

    def _finish_button(self):
        from PySide6.QtWidgets import QPushButton
        return [self._at(button) for button in self._control("maskControls").findChildren(QPushButton, "primary")]

    # --- o mapa --------------------------------------------------------------

    def _small_part(self):
        def done():
            icon = self._item("map")
            if icon is None:
                return False
            page, rect = self.editor._document_rect, icon.mapToScene(icon.rect()).boundingRect()
            return (rect.width() < page.width() * 0.45 and rect.top() > page.height() * 0.58
                    and page.contains(rect.center()))

        def shrink():
            self._place(self._item("map"), MAP)
            self._changed()
        return Part(done=done, label=tr("Diminuir e levar para baixo"), action=shrink,
                    targets=lambda: [self._item_at("map")], lit=lambda: [self._paper_rect()],
                    hint=lambda: tr("Puxe um canto para diminuir e arraste para baixo do texto."),
                    settle=lambda: self._item("map").mapToScene(self._item("map").rect()).boundingRect().getRect())

    def _show_link(self):
        self._select("map")
        self._reveal(self.editor.caixa_texto_panel.chk_link)

    def _link_part(self):
        def switch():
            self._select("map")
            if not self._item("map").has_link:
                self.editor.caixa_texto_panel.chk_link.click()

        def done():
            icon = self._item("map")
            if not (icon.has_link and icon.link_key):
                return False
            self.fields["link"] = icon.link_key
            return True
        return Part(done=done, targets=lambda: [self._at(self.editor.caixa_texto_panel.chk_link)],
                    lit=lambda: [self._paper_rect()], action=switch,
                    hint=lambda: "" if self._selected("map") else tr("Clique no mapa para selecioná-lo."))
