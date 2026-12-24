"""Fase 9: organograma com fotos, dividido em folhas."""

from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QDialog, QLineEdit, QPushButton, QSpinBox

from core.i18n import tr
from core.model_types import ORGANOGRAM
from core.organogram import BLOCK_DESTINATION_KEY, UNITS_PER_MM, group_rect, new_group

from .catalog import done_phases, phases
from .coach_marks import visible_rect
from .people import staff
from .phase import ConfigSteps, Part, Phase, Step

# Em partes do cartão de 90 × 130 mm.
CIRCLE = (0.2222, 0.09, 0.5556, 0.3846)
NAME_AREA = (0.05, 0.53, 0.9, 0.15)
JOB_AREA = (0.05, 0.69, 0.9, 0.11)
GAP_MM = 25  # entre os dois blocos, para o conector aparecer
GRID_MM = 5  # o quadro encaixa os blocos de 5 em 5 mm


class StaffBoard(ConfigSteps, Phase):
    ID = "organograma"
    MODEL_KIND = ORGANOGRAM
    MATERIALS = ("fundo-cartao.jpg",)

    def __init__(self, workspace):
        self.blocks = {}  # "chief" e "team" -> código do bloco
        self._cut_dialog = None
        super().__init__(workspace)

    def field_names(self):
        return {"nome": tr("nome"), "cargo": tr("cargo"), "foto": tr("Imagem"), "bloco": BLOCK_DESTINATION_KEY}

    def _base_model_name(self):
        return tr("Quadro de pessoal")

    def welcome(self):
        return (tr("Fase 9: organograma"),
                tr("Um quadro com a foto de cada pessoa e quem responde a quem. "
                   "Você desenha um cartão só, e o programa monta o resto."))

    def build(self):
        chief, team = self.names()
        return (
            self.new_model_step(tr("Crie um novo modelo"), tr("O tipo agora é Organogramas.")),
            self.background_step(self.MATERIALS[0], tr("Monte o fundo do cartão"), page="front"),
            Step("photo", tr("Reserve o lugar da foto"), tr("Um círculo no alto, com uma foto para cada pessoa."),
                 known=True, page="front",
                 parts=(self.shape_part("circle", "ellipse", CIRCLE, tr("Desenhar o círculo"),
                                        hint=tr("Arraste onde a foto vai ficar.")),
                        self.photo_part("circle", tr("Usar imagem variável")))),
            Step("texts", tr("Escreva os campos"), tr("São dois textos: {texto}").format(
                texto=self.local("{nome} " + tr("e") + " {cargo}")), known=True, page="front",
                 parts=(self.text_part("name", "{nome}", NAME_AREA, count=1, label=tr("Nome"),
                                       size=22, color="#143A5A", bold=True),
                        self.text_part("job", "{cargo}", JOB_AREA, count=2, label=tr("Cargo"),
                                       size=17, color="#3B5B73"))),
            Step("board", tr("O cartão está pronto"), tr("Agora vamos ao quadro: clique em Organograma."),
                 before=self.finish_text, after=lambda: self.editor._zoom_to_fit(),
                 parts=(Part(done=lambda: self.editor._active_page_id == "organogram", targets=self._board_tab,
                             lit=lambda: [self._paper_rect()],
                             action=lambda: self.editor.switch_model_page("organogram")),)),
            Step("chief", tr("O bloco de quem coordena"),
                 tr("Em Quadro, escolha Adicionar bloco. Já preenchi: {nome}, com um cartão só.").format(nome=chief),
                 page="organogram", watch=self._fill_block, parts=(self._block_part("chief", chief, 1, 1),)),
            Step("team", tr("O bloco da equipe"),
                 tr("Adicione outro bloco: {nome}, com 3 colunas e 3 linhas.").format(nome=team),
                 page="organogram", known=True, watch=self._blocks_exist("chief"),
                 parts=(self._block_part("team", team, 3, 3),), praise=tr("Já deixei no lugar!")),
            Step("connect", tr("Ligue os dois blocos"), page="organogram", watch=self._blocks_exist("chief", "team"),
                 parts=(self._connect_part(),), praise=tr("Ligados!")),
            self.save_step(),
            self.paste_step((), tr("Cole a lista"),
                            tr("Copiei dez pessoas. A coluna Bloco diz em que bloco cada uma entra."),
                            tip=tr("A pasta das fotos já está escolhida."), before=self._prepare_people),
            Step("whole", tr("Veja o quadro inteiro"), tr("Embaixo da prévia, troque Item por Organograma."),
                 host="workspace", praise=tr("Todo mundo no lugar!"),
                 parts=(Part(done=lambda: self._views().currentData() == "sheet",
                             targets=lambda: [visible_rect(self._views(), self.workspace)],
                             lit=lambda: [visible_rect(self.workspace.preview_panel, self.workspace, 0)],
                             action=lambda: self._views().setCurrentIndex(self._views().findData("sheet"))),)),
            self.output_step(tr("O quadro é maior que a folha"),
                             tr("Abra Configurar saída para dividi-lo."), known=True),
            Step("tiles", tr("Divida em folhas"), tr("Ladrilhos corta o quadro em folhas A4, sem mudar o tamanho."),
                 host="dialog", reopen="output", closes=True, watch=self.name_preset(tr("Quadro em folhas A4")),
                 tip=tr("Para mudar o lugar do corte, arraste o quadro no mapa."),
                 parts=(Part(done=self._tiled, label=tr("Clicar em Ladrilhos"),
                             targets=lambda: [self._at(self.dialog.tiling_panel.tiles_button)],
                             action=lambda: self.dialog.tiling_panel.tiles_button.click()),
                        self.confirm_part(self._tiles_saved))),
            self.generate_step(tr("Gere o quadro"), tr("O PDF Agrupado deixa todas as folhas em um arquivo."),
                               wanted="pdf_grouped", format_label=tr("Escolher PDF Agrupado")),
        )

    def ready(self):
        files = self._output_files(".pdf")
        everything = {phase.id for phase in phases()} <= done_phases() | {self.ID}
        return {
            "title": tr("Pronto! Seu quadro está montado"),
            "body": tr("Imprima em tamanho real (100%) e cole as folhas lado a lado. "
                       "Quando a equipe mudar, basta trocar a lista."),
            "tip": tr("Você concluiu todas as fases! Volte a qualquer uma quando quiser relembrar.") if everything else "",
            "pictures": [self._picture],
            "action": (lambda: self._open(files[0])) if files else None,
            "help_text": tr("Abrir o PDF"),
        }

    @staticmethod
    def names():
        return tr("Diretoria"), tr("Equipe")

    # --- os blocos -----------------------------------------------------------

    def _board_tab(self):
        return [self._at(button) for button in self.editor.findChildren(QPushButton, "pageMain")
                if button.text() == tr("Organograma")]

    def _block(self, role):
        number = self.blocks.get(role)
        return next((item for item in self.editor._board_items() if item.data["id"] == number), None)

    def _block_rect(self, role):
        item = self._block(role)
        return QRect() if item is None else self._scene_at(item.mapToScene(item.rect()).boundingRect())

    def _blocks_exist(self, *roles):
        """Volta a pedir um bloco que foi apagado."""
        def watch(_modal):
            for role in roles:
                if self.editor is not None and self.editor._active_page_id == "organogram" and self._block(role) is None:
                    self._go(role)
                    return
        return watch

    def _block_part(self, role, name, columns, rows):
        def done():
            if self._block(role) is not None:
                return True
            taken = set(self.blocks.values())
            item = next((item for item in self.editor._board_items() if item.data["id"] not in taken), None)
            if item is None:
                return False
            self.blocks[role] = item.data["id"]
            self._place_blocks()
            return True

        def add():
            self.editor.add_board_group(dict(new_group(self.editor._model_document, columns=columns, rows=rows), name=name))
        button = self.editor_menu(lambda: self.editor.btn_add_sig, 0)
        return Part(done=done, targets=lambda: [self._at(self.editor.btn_add_sig)], action=add, menu=button,
                    lit=lambda: [self._paper_rect()])

    def _place_blocks(self):
        """A equipe fica embaixo da direção, com as duas centralizadas."""
        top = 0.0
        self.editor.scene._board_snap_suspended = True
        try:
            for role in ("chief", "team"):
                item = self._block(role)
                if item is None:
                    continue
                size = group_rect(item.data)
                step = GRID_MM * UNITS_PER_MM
                item.setPos(-size.width() / 2, round(top / step) * step)
                top = item.pos().y() + size.height() + GAP_MM * UNITS_PER_MM
        finally:
            self.editor.scene._board_snap_suspended = False
        self.editor._update_board_connections()
        self.editor._update_board_extent()
        self.editor.save_snapshot()
        self.editor._zoom_to_fit()

    def _fill_block(self, modal):
        """Na primeira vez, a janela do bloco já vem preenchida."""
        if not isinstance(modal, QDialog) or modal is self._answered_dialog:
            return
        name, sizes = modal.findChild(QLineEdit, "boardBlockName"), modal.findChildren(QSpinBox)
        if name is not None and len(sizes) == 2:
            self._answered_dialog = modal
            name.setText(self.names()[0])
            for control in sizes:
                control.setValue(1)

    # --- a ligação -----------------------------------------------------------

    def _connect_part(self):
        chief, team = self.names()

        def linked(source, target):
            return any(edge["source"] == self.blocks[source] and edge["target"] == self.blocks[target]
                       for edge in self.editor._board_connections_data())

        def choosing():
            return bool(getattr(self.editor, "_board_connection_sources", None))

        def ready():
            block = self._block("team")
            return block is not None and [item for item in self.editor.scene.selectedItems()] == [block]

        def hint():
            if linked("team", "chief"):
                return tr("Ficou ao contrário. Clique em Fazer por mim para inverter.")
            if choosing():
                return tr("Agora clique no bloco {nome}, que fica acima.").format(nome=self._block_name("chief", chief))
            if ready():
                return tr("Em Quadro, escolha Conectar a elemento.")
            return tr("Clique no bloco {nome} para selecioná-lo.").format(nome=self._block_name("team", team))

        def targets():
            if choosing():
                return [self._block_rect("chief")]
            return [self._at(self.editor.btn_add_sig)] if ready() else [self._block_rect("team")]

        def link():
            self.editor.cancel_board_connection()
            if linked("team", "chief"):
                self.editor.set_board_parent(self.blocks["chief"], None)
            self.editor.set_board_parent(self.blocks["team"], self.blocks["chief"])
        return Part(done=lambda: linked("chief", "team"), hint=hint, targets=targets, action=link,
                    menu=self.editor_menu(lambda: self.editor.btn_add_sig, 1), lit=lambda: [self._paper_rect()])

    def _block_name(self, role, usual):
        block = self._block(role)
        return block.data["name"] if block is not None else usual

    # --- as pessoas ----------------------------------------------------------

    def _prepare_people(self):
        """Distribui as pessoas pelos blocos que ficaram no modelo."""
        self.choose_photos()
        groups = {group["id"]: group["name"]
                  for group in ((self.workspace.cached_model_document or {}).get("organogram") or {}).get("groups", [])}
        names = list(groups.values()) or [""]
        chief = groups.get(self.blocks.get("chief"), names[0])
        team = groups.get(self.blocks.get("team"), names[-1])
        self.rows = [dict(person, bloco=team if index else chief) for index, person in enumerate(staff())]

    # --- a saída -------------------------------------------------------------

    def _views(self):
        return self.workspace.preview_panel.cbo_preview_mode

    def _tiled(self):
        if not self._dialog_open():
            return self._tiles_saved()
        if not self.dialog.tiling_panel.tiles_button.isChecked():
            return False
        if self._cut_dialog is not self.dialog:
            self._cut_dialog = self.dialog
            self._cut_between_cards()
        return True

    def _cut_between_cards(self):
        """Desce o quadro na folha até o corte cair no espaço entre dois cartões."""
        panel = self.dialog.tiling_panel
        plan, cards = panel.plan, [slot[2] for slot in panel.renderer.slots]
        if plan is None or plan.columns != 1 or plan.rows < 2 or panel.offset_y.value():
            return
        sheet = plan.paper[1] - 2 * plan.margin_mm
        spare = int(plan.rows * sheet - plan.drawing_bounds.height() / UNITS_PER_MM)
        for down in range(spare + 1):
            cuts = [plan.drawing_bounds.top() + (row * sheet - down) * UNITS_PER_MM for row in range(1, plan.rows)]
            # Um milímetro de folga: nem encostar no cartão.
            if not any(card.top() - UNITS_PER_MM < cut < card.bottom() + UNITS_PER_MM for card in cards for cut in cuts):
                panel.offset_y.setValue(down)
                return

    def _tiles_saved(self):
        settings = (self.workspace.cached_model_document or {}).get("tiling_settings") or {}
        return bool(settings.get("enabled")) and settings.get("mode", "tiles") == "tiles"

    def _picture(self):
        from features.generator.organogram import OrganogramRenderer
        workspace = self.workspace
        plain, rich = workspace._scrape_table_data()
        return OrganogramRenderer(
            workspace.cached_model_document, plain, rich, asset_provider=workspace._fornax_asset_provider,
            dynamic_image_dir=workspace.table_panel.txt_dynamic_image_dir.text().strip()).preview()
