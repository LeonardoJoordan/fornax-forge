"""Fase 4: crachá com a foto de cada pessoa."""

from __future__ import annotations

from pathlib import Path

from shiboken6 import isValid

from core.i18n import tr

from .coach_marks import visible_rect
from .people import PHOTOS, staff
from .phase import Part, Phase, Step

SIZE = (54, 86)  # em mm
CIRCLE = (0.25, 0.2, 0.5, 0.314)
NAME_AREA = (0.05, 0.6, 0.9, 0.12)
JOB_AREA = (0.05, 0.725, 0.9, 0.09)


class PhotoBadge(Phase):
    ID = "cracha"
    MATERIALS = ("fundo-cracha.jpg", *(f"fotos/{name}" for name in PHOTOS))

    def field_names(self):
        return {"nome": tr("nome"), "cargo": tr("cargo"), "foto": tr("Imagem")}

    def _base_model_name(self):
        return tr("Crachá")

    def welcome(self):
        return (tr("Fase 4: crachá com foto"),
                tr("Dez crachás, cada um com a sua foto. Ninguém vai recortar nem colar foto por foto."))

    def build(self):
        name, job = "{nome}", "{cargo}"
        return (
            self.new_model_step(tr("Crie um novo modelo"), tr("Comece em branco, em Cartões.")),
            self.size_step(*SIZE, tr("Defina o tamanho"),
                           tr("Um crachá comum tem 54 mm de largura e 86 mm de altura."), known=True),
            self.background_step(self.MATERIALS[0], tr("Monte o fundo")),
            Step("circle", tr("Desenhe o lugar da foto"),
                 tr("Um círculo, no meio da parte de cima."), known=True,
                 parts=(self.shape_part("circle", "ellipse", CIRCLE,
                                        hint=tr("Arraste onde a foto vai ficar. Com Shift apertado, ele sai redondinho.")),)),
            Step("photo", tr("Uma foto para cada pessoa"), needs=("circle",), before=self._show_photo,
                 parts=(self.photo_part("circle"),), praise=tr("O círculo agora espera uma foto!"),
                 wait=tr("A tabela ganhou a coluna Imagem. Nela vai só o nome do arquivo da foto, como ana.jpg.")),
            Step("texts", tr("Escreva os campos"), tr("São dois textos: {texto}").format(
                texto=self.local("{nome} " + tr("e") + " {cargo}")), known=True,
                 parts=(self.text_part("name", name, NAME_AREA, count=1, label=tr("Nome"),
                                       size=15, color="#0E3A5D", bold=True),
                        self.text_part("job", job, JOB_AREA, count=2, label=tr("Cargo"),
                                       size=11, color="#3B5B73"))),
            self.save_step(),
            Step("photos", tr("Mostre onde estão as fotos"), host="workspace", before=self._offer_photos,
                 parts=(self._folder_part(),), praise=tr("Fotos encontradas!")),
            self.paste_step(staff(), tr("Cole a lista"),
                            tr("Copiei três colunas: nome, cargo e o arquivo da foto. Cole na primeira célula."),
                            tip=tr("As fotos ficam todas em uma pasta. O programa busca cada uma pelo nome.")),
            self.preview_step(tr("Confira antes de gerar"),
                              tr("Clique em outra pessoa da tabela: foto, nome e cargo mudam juntos.")),
            self.generate_step(tr("Gere os crachás"), tr("Você já sabe onde fica.")),
        )

    def ready(self):
        return {
            "title": tr("Pronto! {numero} crachás em {tempo} s").format(
                numero=len(self._filled_rows(self.fields["nome"])), tempo=self._generation_time()),
            "body": tr("O programa encaixou cada foto no círculo. "
                       "Na próxima fase: o verso e vários crachás em cada folha, prontos para cortar."),
        }

    def finish(self):
        if not self._finished and isValid(self.workspace):
            self.workspace.start_image_folder = ""
        super().finish()

    # --- a foto --------------------------------------------------------------

    def _show_photo(self):
        self._select("circle")
        self._reveal(self._control("dynamicImageEnabled"))

    def photos(self):
        return self.folder() / "fotos"

    def _offer_photos(self):
        self._open_table_panel()
        # A janela de pastas já abre no lugar certo.
        self.workspace.start_image_folder = str(self.photos())

    def _folder_part(self):
        panel = self.workspace.table_panel

        def chosen():
            return panel.txt_dynamic_image_dir.text().strip()

        def hint():
            if chosen() and not (Path(chosen()) / PHOTOS[0]).is_file():
                return tr("As fotos do tutorial não estão nessa pasta. Escolha a pasta chamada fotos.")
            return tr("Clique na pasta e confirme: já abro no lugar das fotos.")
        return Part(done=lambda: bool(chosen()) and (Path(chosen()) / PHOTOS[0]).is_file(), hint=hint,
                    targets=lambda: [visible_rect(panel.btn_dynamic_image_dir, self.workspace)],
                    action=lambda: self.workspace._apply_dynamic_image_directory(str(self.photos())))
