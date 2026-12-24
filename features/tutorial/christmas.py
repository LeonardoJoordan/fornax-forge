"""Fase 2: cartão de Natal, com uma faixa transparente atrás da mensagem."""

from __future__ import annotations

from core.i18n import tr

from .people import NAMES
from .phase import Part, Phase, Step

SIZE = (210, 148)              # A5 deitado, em mm
BAND = (0.07, 0.27, 0.74, 0.2)  # de propósito fora do centro
SHAPE_COLOR = "#d9d9d9"        # como toda forma nova nasce


class ChristmasCard(Phase):
    ID = "natal"
    MATERIALS = ("fundo-natal.jpg",)

    def _base_model_name(self):
        return tr("Cartão de Natal")

    def welcome(self):
        return (tr("Fase 2: cartão de Natal"),
                tr("Dez cartões com uma faixa transparente atrás da mensagem. "
                   "O que você já aprendeu agora fica por sua conta."))

    def build(self):
        message = tr("Feliz Natal, {nome}!")
        return (
            self.new_model_step(tr("Crie um novo modelo")),
            self.size_step(
                *SIZE, tr("Escolha o tamanho do cartão"),
                tr("Esta é a medida real: é assim que ele vai sair no papel. Escolha A5 na lista."),
                preset="A5", tip=tr("A4 é a folha comum da impressora. A5 é a metade dela.")),
            Step("image", tr("Coloque a arte"),
                 tr("Clique em Imagens e escolha o arquivo {arquivo}.").format(arquivo=self.MATERIALS[0]),
                 parts=(self.image_part("background", self.MATERIALS[0], placed=self._show_whole),)),
            Step("cover", tr("Ajuste a arte à folha"),
                 tr("Ela é maior que a folha: arraste-a para um canto e puxe a alça do canto oposto. "
                    "Perto da beirada, ela encaixa."),
                 tip=tr("Diminuir uma imagem mantém a qualidade. Aumentar demais deixa a resolução "
                        "abaixo da recomendada."),
                 needs=("background",), before=lambda: self._select("background"),
                 parts=(self.cover_part("background"),)),
            Step("lock", tr("Tranque a arte"), tr("Você já fez isso: o cadeado fica em Camadas."),
                 known=True, needs=("background",), parts=(self.lock_part("background"),)),
            Step("band", tr("Desenhe uma faixa"),
                 tr("Em Elementos, escolha Quadrado."),
                 parts=(self.shape_part("band", "rectangle", BAND,
                                        hint=tr("Agora arraste sobre a folha, de um canto ao outro da faixa.")),)),
            Step("center", tr("Centralize a faixa"),
                 tr("Em Alinhar, escolha Centralizar na horizontal. O programa mede por você."),
                 needs=("band",), before=lambda: self._select("band"), parts=(self._center_part(),)),
            Step("paint", tr("Pinte a faixa"),
                 tr("Clique no quadradinho da cor e escolha um vermelho."),
                 needs=("band",), before=self._show_fill, parts=(self._color_part(), self._opacity_part()),
                 praise=tr("Ficou bonito!"),
                 wait=tr("A arte continua aparecendo por trás da faixa. Mude a cor e a transparência à vontade.")),
            Step("message", tr("Escreva a mensagem"),
                 tr("Adicione um texto: {texto}").format(texto=self.local(message)), known=True, needs=("band",),
                 parts=(self.text_part("message", message, self._band_area, count=1,
                                       size=30, color="#FFFFFF", bold=True),)),
            Step("shadow", tr("Dê destaque ao texto"),
                 tr("Clique em Habilitar sombra."), needs=("message",), before=self._show_shadow,
                 parts=(Part(done=lambda: bool(self._item("message").state.shadow),
                             targets=lambda: [self._at(self._shadow_button())],
                             lit=lambda: [self._paper_rect()],
                             action=lambda: self._shadow_button().click()),)),
            self.save_step(),
            self.paste_step([{"nome": name} for name in NAMES], tr("Cole os nomes"),
                            tr("Já copiei dez nomes. Clique na primeira célula e aperte Ctrl+V.")),
            self.generate_step(tr("Gere os cartões"), tr("Falta só clicar em Gerar material.")),
        )

    def ready(self):
        return {
            "title": tr("Pronto! {numero} cartões em {tempo} s").format(
                numero=len(self._filled_rows(self.fields["nome"])), tempo=self._generation_time()),
            "body": tr("Tamanho, formas e transparência servem para qualquer material. "
                       "Na próxima fase: foto recortada e imagem com link."),
        }

    # --- a faixa -------------------------------------------------------------

    def _band_area(self):
        band = self._item("band")
        return band.mapToScene(band.rect()).boundingRect()

    def _center_part(self):
        def done():
            return abs(self._band_area().center().x() - self.editor._document_rect.center().x()) < 0.5

        def place():
            self._select("band")
            self.editor.align_selected("hcenter")
        order = [edge for edge, _icon, _label in self.editor_class().ALIGN_ACTIONS]
        # A primeira linha do menu só diz a que o alinhamento se refere.
        menu = self.editor_menu(lambda: self.editor.btn_align, 1 + order.index("hcenter"))
        return Part(done=done, targets=lambda: [self._at(self.editor.btn_align)],
                    lit=lambda: [self._paper_rect()], action=place, menu=menu,
                    hint=lambda: "" if self._selected("band") else tr("Clique na faixa para selecioná-la."))

    def _alpha(self):
        return self._control("shapeFillAlpha")

    def _swatch(self):
        return self._control("shapeFillSwatch")

    def _show_fill(self):
        self._select("band")
        self._reveal(self._swatch())

    def _color_part(self):
        def paint():
            band = self._item("band")
            band.fill_color = "#B3202E"
            band.update()
            self._changed()
            self._refresh_panel("band")
        return Part(done=lambda: self._item("band").fill_color.lower() != SHAPE_COLOR,
                    label=tr("Escolher a cor"), targets=lambda: [self._at(self._swatch())],
                    lit=lambda: [self._paper_rect()], action=paint)

    def _opacity_part(self):
        def fade():
            self._select("band")
            self._alpha().setValue(70)
            self._alpha().editingFinished.emit()
        return Part(done=lambda: 0 < self._item("band").fill_opacity < 0.95,
                    label=tr("Deixar transparente"), targets=lambda: [self._at(self._alpha().parentWidget(), 8)],
                    lit=lambda: [self._paper_rect()], action=fade,
                    hint=lambda: tr("Agora arraste as setinhas embaixo do 100% para a esquerda, até uns 70%."),
                    settle=lambda: self._item("band").fill_opacity)

    # --- o texto -------------------------------------------------------------

    def _shadow_button(self):
        return self.editor.text_shadow_controls.enabled

    def _show_shadow(self):
        self.finish_text()
        self._select("message")
        self._reveal(self._shadow_button())
