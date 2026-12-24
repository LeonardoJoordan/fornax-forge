"""Fase 5: o verso do crachá e a folha pronta para imprimir e cortar."""

from __future__ import annotations

from PySide6.QtGui import QImage
from shiboken6 import isValid

from core.i18n import tr

from .badge import CIRCLE, JOB_AREA, NAME_AREA, SIZE
from .coach_marks import visible_rect
from .materials import SOURCE
from .people import staff
from .phase import ConfigSteps, Part, Phase, Step

NUMBER_AREA = (0.12, 0.33, 0.76, 0.36)


class BadgePrinting(ConfigSteps, Phase):
    ID = "impressao"
    MATERIALS = ("verso-cracha.jpg",)

    def field_names(self):
        return {"nome": tr("nome"), "cargo": tr("cargo"), "foto": tr("Imagem"), "matricula": tr("matricula")}

    def _base_model_name(self):
        return tr("Crachá para imprimir")

    def welcome(self):
        return (tr("Fase 5: impressão dos crachás"),
                tr("Vamos dar um verso ao crachá e montar as folhas, com vários em cada uma e marcas para cortar."))

    def build(self):
        rows = [dict(row, matricula=str(1001 + index)) for index, row in enumerate(staff())]
        number = tr("Matrícula {matricula}")
        return (
            Step("edit", tr("Abra um modelo pronto"),
                 tr("Deixei um crachá na sua lista de modelos. Clique em Editar modelo."),
                 host="workspace", before=self._deliver_badge, watch=self._check_editor,
                 parts=(Part(done=lambda: False,
                             targets=lambda: [self._at(self.workspace.btn_config_model)],
                             lit=lambda: [visible_rect(self.workspace.preview_panel, self.workspace, 0)],
                             action=self.workspace.btn_config_model.click),)),
            Step("back", tr("Crie o verso"), tr("Clique no + ao lado de Página 1."),
                 praise=tr("Esta é a página de trás!"),
                 parts=(Part(done=lambda: self.editor._active_page_id == "back",
                             targets=lambda: [self._at(self._control("pageAdd"))],
                             lit=lambda: [self._paper_rect()], action=self._add_back),)),
            self.background_step(self.MATERIALS[0], tr("Monte o fundo do verso"), page="back"),
            Step("number", tr("Escreva a matrícula"),
                 tr("Adicione um texto: {texto}").format(texto=self.local(number)), known=True, page="back",
                 parts=(self.text_part("number", number, NUMBER_AREA, count=1, size=14, color="#0E3A5D", bold=True),)),
            self.save_step(tr("Salve o modelo"), tr("Depois, encerre a edição.")),
            self.paste_step(rows, tr("Cole a lista"),
                            tr("Copiei tudo, até as matrículas. Cole na primeira célula."),
                            tip=tr("A pasta das fotos já está escolhida."), before=self.choose_photos),
            self.output_step(tr("Monte a folha de impressão"),
                             tr("No menu Arquivo, clique em Configurar saída.")),
            Step("sheet", tr("Vários por folha"),
                 tr("Clique em Itens por folha. O programa calcula quantos cabem no A4."),
                 host="dialog", reopen="output", praise=tr("Coube tudo!"),
                 parts=(Part(done=lambda: self._layout().items_button.isChecked(),
                             targets=lambda: [self._at(self._layout().items_button)],
                             action=lambda: self._layout().items_button.click()),)),
            Step("marks", tr("Ligue as marcas de corte"),
                 tr("São os risquinhos que mostram onde passar a tesoura."),
                 host="dialog", reopen="output",
                 parts=(Part(done=lambda: self._layout().crop_marks.isChecked(),
                             targets=lambda: [self._at(self._layout().crop_marks)],
                             action=lambda: self._layout().crop_marks.click()),)),
            Step("preset", tr("Guarde para a próxima vez"),
                 tr("Clique em Criar nova predefinição e confirme o nome. Depois, clique em OK."),
                 host="dialog", reopen="output", closes=True, watch=self.name_preset(tr("Crachás na folha A4")),
                 parts=(Part(done=self._has_preset, label=tr("Criar a predefinição"),
                             targets=lambda: [self._at(self.dialog.btn_new_preset)],
                             action=lambda: self.dialog.btn_new_preset.click()),
                        self.confirm_part(self._preset_saved))),
            self.generate_step(tr("Gere um PDF só"),
                               tr("O PDF Agrupado junta todas as folhas, com frente e verso, em um arquivo."),
                               wanted="pdf_grouped", format_label=tr("Escolher PDF Agrupado"), known=False),
        )

    def ready(self):
        files = self._output_files(".pdf")
        return {
            "title": tr("Pronto para imprimir!"),
            "body": tr("Na impressora, escolha tamanho real (100%) e frente e verso. "
                       "Na próxima fase: um certificado com assinatura protegida por senha."),
            "pictures": self._sheets() or self.drawn_cards(),
            "action": (lambda: self._open(files[0])) if files else None,
            "help_text": tr("Abrir o PDF"),
        }

    # --- o crachá pronto -----------------------------------------------------

    def _deliver_badge(self):
        """Põe na biblioteca um crachá como o da fase 4."""
        if self.model_name:
            return
        from core.fornax_container import save_public_fornax
        from core.model_types import CARDS
        from core.starter_templates import blank_model_document
        from features.cli.editing import apply_operations
        from features.cli.saving import combined_asset_provider, library_destination
        name = self._free_model_name()
        document = blank_model_document(CARDS, name=name)
        width, height = SIZE

        def at(share):
            left, top, wide, tall = share
            return {"x_mm": left * width, "y_mm": top * height, "largura_mm": wide * width, "altura_mm": tall * height}
        document = apply_operations(document, [
            {"op": "documento", "largura_mm": width, "altura_mm": height},
            {"op": "adicionar_imagem", "arquivo": str(SOURCE / "cracha" / "fundo-cracha.jpg"),
             "x_mm": 0, "y_mm": 0, "largura_mm": width, "bloqueado": True},
            {"op": "adicionar_forma", "forma": "elipse", "campo_imagem": self.fields["foto"], **at(CIRCLE)},
            {"op": "adicionar_texto", "texto": self.local("{nome}"), "tamanho": 15, "negrito": True,
             "cor": "#0E3A5D", "alinhamento": "centro", "vertical": "meio", **at(NAME_AREA)},
            {"op": "adicionar_texto", "texto": self.local("{cargo}"), "tamanho": 11,
             "cor": "#3B5B73", "alinhamento": "centro", "vertical": "meio", **at(JOB_AREA)},
        ])[0]
        save_public_fornax(document, library_destination(name), asset_provider=combined_asset_provider(None))
        self.model_name = name
        self.workspace._reload_models_from_disk(select_name=name)

    def _check_editor(self, _modal):
        editor = getattr(self.workspace, "editor_window", None)
        if editor is not None and isValid(editor) and editor.isVisible():
            self._watch_editor(editor)
            self._done("back", tr("Este é o editor dele!"))

    def _add_back(self):
        # O botão some quando a página nasce; o clique normal já conta com isso.
        self.editor.add_model_page()

    # --- a folha -------------------------------------------------------------

    def _layout(self):
        return self.dialog.tiling_panel

    def _has_preset(self):
        if self._dialog_open():
            return self.dialog.active_preset_name != self.dialog.SYSTEM_PRESET_NAME
        return self._preset_saved()

    def _preset_saved(self):
        settings = (self.workspace.cached_model_data or {}).get("imposition_settings") or {}
        return bool(settings.get("enabled"))

    def _sheets(self):
        previews = self.workspace._sheet_preview_paths
        found = [previews[key] for key in sorted(previews)][:4]
        return [(lambda image=item: image) if isinstance(item, QImage) else item for item in found]
