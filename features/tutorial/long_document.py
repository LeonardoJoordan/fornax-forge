"""Fase 8: um texto que continua em outras folhas, com papel timbrado."""

from __future__ import annotations

from PySide6.QtCore import QDate, QLocale, QRect
from PySide6.QtWidgets import QGraphicsItem

from core.i18n import current_locale, tr
from core.model_types import LONG_TEXT
from core.starter_templates import DEFAULT_FONT_SIZE

from .coach_marks import visible_rect
from .people import NAMES
from .phase import Part, Phase, Step

TITLE_AREA = (0.12, 0.14, 0.76, 0.045)
# Abaixo do título e com lugar para o texto de exemplo inteiro, já formatado.
BODY_AREA = (0.12, 0.205, 0.76, 0.27)
CLOSING_AREA = (0.12, 0.51, 0.76, 0.06)
INDENT_MM = 12.5
SPACING = 0.5  # em linhas
NEXT_SHEETS_TOP_MM = 42.0  # abaixo do brasão do papel timbrado
NAVY = "#1B3350"


class LongDocument(Phase):
    ID = "texto-longo"
    MODEL_KIND = LONG_TEXT
    MATERIALS = ("papel-timbrado.jpg",)

    def __init__(self, workspace):
        self._measured = ("", 1)
        super().__init__(workspace)

    def field_names(self):
        return {"nome": tr("nome"), "data": tr("data")}

    def _base_model_name(self):
        return tr("Elogio")

    def welcome(self):
        return (tr("Fase 8: documento longo"),
                tr("Um elogio em papel timbrado. O texto pode ter qualquer tamanho: "
                   "quando não cabe, o programa cria outra folha."))

    def build(self):
        letterhead = self.MATERIALS[0]
        return (
            self.new_model_step(tr("Crie um novo modelo"), tr("Desta vez, o tipo é Textos longos.")),
            self.background_step(letterhead, tr("Coloque o papel timbrado"), lock=False),
            Step("ruler", tr("Em todas as folhas"), needs=("background",), before=self._prepare_body,
                 parts=(self._ruler_part(),), praise=tr("O texto apareceu por cima!"),
                 wait=tr("O que fica abaixo da linha se repete em todas as folhas, sempre no mesmo lugar.")),
            Step("lock", tr("Agora, tranque o papel"),
                 tr("Ele já está no lugar certo, e o cadeado evita que saia dali."), known=True,
                 needs=("background",), parts=(self.lock_part("background"),)),
            Step("title", tr("Escreva o título"),
                 tr("Adicione um texto: {texto}").format(texto=self.local(tr("Elogio a {nome}"))), known=True,
                 parts=(self.text_part("title", tr("Elogio a {nome}"), TITLE_AREA, count=1, size=20,
                                       color=NAVY, bold=True),)),
            Step("body", tr("Deixe o texto do seu jeito"), before=self._show_paragraph,
                 tip=tr("A margem das outras folhas fica no painel da direita, em Texto corrido."),
                 parts=(self._indent_part(), self._spacing_part()), praise=tr("Você viu o resultado na hora!"),
                 wait=tr("Este texto de exemplo não é impresso nem vai para a tabela. "
                         "O verdadeiro, você cola depois de salvar, e ele sai com esta aparência.")),
            Step("closing", tr("Escreva o fim do documento"),
                 tr("Adicione mais um texto. Ele acompanha o fim do texto longo, sempre com esta mesma distância."),
                 before=self.finish_text,
                 parts=(self.text_part("closing", tr("{data}\nA Coordenação"), CLOSING_AREA, count=2, size=12,
                                       color=NAVY),)),
            self.save_step(),
            self._fill_step(),
            Step("short", tr("Cole o texto do elogio"),
                 tr("Copiei um texto curto. Clique no quadro grande e cole."), host="workspace",
                 before=lambda: self._copy(self.short_text()),
                 parts=(self._writing_part(self.short_text, lambda: len(self._written()) > 60),),
                 praise=tr("Coube em uma folha!")),
            Step("long", tr("Agora, um texto bem maior"),
                 tr("Já copiei outro. Aperte Ctrl+A para selecionar tudo e cole por cima."), host="workspace",
                 before=lambda: self._copy(self.long_text()), after=self._restore_clipboard,
                 parts=(self._writing_part(self.long_text, lambda: self._sheets() > 1),),
                 praise=tr("Nasceu outra folha!"),
                 wait=tr("O papel timbrado se repetiu, e a data foi sozinha para depois do fim do texto.")),
            self.generate_step(tr("Gere o documento"), tr("Escolha PDF: as folhas saem juntas, na ordem."),
                               wanted="pdf_item", format_label=tr("Escolher PDF")),
        )

    def ready(self):
        files = self._output_files(".pdf")
        return {
            "title": tr("Pronto! {numero} folhas em {tempo} s").format(
                numero=self._sheets(), tempo=self._generation_time()),
            "body": tr("O texto fica na tela até você limpar, mas nunca é gravado no computador. "
                       "Na próxima fase, a última: um organograma com fotos."),
            "pictures": self._pictures(),
            "action": (lambda: self._open(files[0])) if files else None,
            "help_text": tr("Abrir o PDF"),
        }

    # --- no editor -----------------------------------------------------------

    def _text_box(self):
        """A caixa que já vem no modelo e continua em outras folhas."""
        return next((box for box in self._boxes() if self.editor._is_flow_box(box)), None)

    def _prepare_body(self):
        """Abre espaço para o título, que será escrito logo depois."""
        box = self._text_box()
        if box is not None and "body" not in self.roles:
            self._name("body", box)
            area = self._area(BODY_AREA)
            box.setRect(0, 0, area.width(), area.height())
            box.setPos(area.topLeft())
            box.state.font_size = DEFAULT_FONT_SIZE
            box.state.paragraph_spacing = 0.0  # a pessoa vai separá-los
            box.state.flow_margin_top_mm = NEXT_SHEETS_TOP_MM
            box.apply_state()
            self._changed()

    def _layer_row(self, wanted):
        """Uma linha da lista de camadas: a de um objeto ou a do fundo das folhas."""
        from features.editor.editor_window import _SHEET_RULER_ROLE
        rows = self.editor.layer_list
        for index in range(rows.count()):
            row = rows.item(index)
            if (row.data(_SHEET_RULER_ROLE) if wanted == "ruler" else getattr(row, "_layer_owner", None) is wanted):
                rect = rows.visualItemRect(row).intersected(rows.viewport().rect())
                return QRect(rows.viewport().mapTo(self.editor, rect.topLeft()), rect.size())
        return QRect()

    def _ruler_part(self):
        def move():
            self._item("background").sheet_background = True
            self._changed()

        def hint():
            if self._item("background").flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable:
                return tr("Em Camadas, arraste o papel para baixo da linha Fundo das folhas.")
            return tr("Ele está trancado: abra o cadeado para poder arrastar.")
        return Part(done=lambda: getattr(self._item("background"), "sheet_background", False), action=move,
                    hint=hint,
                    targets=lambda: [self._layer_row(self._item("background")), self._layer_row("ruler")],
                    lit=lambda: [self._at(self.editor.layer_list), self._paper_rect()])

    def _show_paragraph(self):
        self.finish_text()
        self._select("body")
        self._reveal(self.editor.editor_texto_panel.spin_indent)

    def _format_part(self, control, value, chosen, label, body):
        """Um campo do painel da direita, com o texto de exemplo mudando na folha."""
        def adjust():
            if self._text_box() is None:
                self.editor.undo()
                return
            self._select("body")
            control().setValue(value)
            control().editingFinished.emit()

        def hint():
            if self._text_box() is None:
                return tr("A caixa do texto foi apagada. Aperte Ctrl+Z para trazê-la de volta.")
            return body if self._selected("body") else tr("Clique no texto de exemplo para selecioná-lo.")

        def targets():
            return [self._at(control().parentWidget()) if self._selected("body") else self._item_at("body")]

        def amount():
            box = self._text_box()
            return 0 if box is None else getattr(box.state, chosen)
        return Part(done=lambda: amount() > 0, label=label, hint=hint, targets=targets, action=adjust,
                    lit=lambda: [self._paper_rect()], settle=amount)

    def _indent_part(self):
        return self._format_part(
            lambda: self.editor.editor_texto_panel.spin_indent, INDENT_MM, "indent_px", tr("Recuar a primeira linha"),
            tr("Este texto é só um exemplo, para você ver como fica. No campo em destaque, "
               "arraste as setinhas para recuar a primeira linha."))

    def _spacing_part(self):
        return self._format_part(
            lambda: self.editor.editor_texto_panel.spin_ps, SPACING, "paragraph_spacing", tr("Separar os parágrafos"),
            tr("Agora arraste as setinhas deste outro campo, que separa um parágrafo do outro."))

    # --- na janela principal -------------------------------------------------

    def _fill_step(self):
        today = QLocale(current_locale()).toString(QDate.currentDate(), QLocale.FormatType.LongFormat)
        # O dia da semana não entra na data de um documento.
        date = today.split(", ", 1)[-1]
        step = self.paste_step([{"nome": NAMES[0], "data": date}], tr("Preencha o nome e a data"),
                               tr("Copiei os dois. Cole na primeira célula da tabela."), step_id="fill")
        step.after = None  # os próximos passos ainda copiam textos
        step.parts[0].done = lambda: self._offered() and all(
            self._filled_rows(self.fields[key]) for key in ("nome", "data"))
        return step

    def _offered(self):
        if not self._copied:
            self._copy_rows()
        return True

    def _writer(self):
        """O quadro grande onde se escreve o texto longo."""
        editors = self.workspace.table_panel.long_text_area.editors
        return next(iter(editors.values()))[0] if editors else None

    def _written(self):
        writer = self._writer()
        return writer.toPlainText().strip() if writer is not None else ""

    def _writing_part(self, text, enough):
        def write():
            self._writer().setPlainText(text())

        def done():
            if self._writer() is None:
                return True  # sem campo no texto longo, não há onde colar
            if not self._copied:
                self._copy(text())
            return bool(self._written()) and enough()
        return Part(done=done, action=write, settle=self._written,
                    targets=lambda: [visible_rect(self._writer(), self.workspace)],
                    lit=lambda: [visible_rect(self.workspace.preview_panel, self.workspace, 0)])

    def _row(self):
        return self.workspace._get_row_data_rich(0)

    def _sheets(self):
        """Quantas folhas o texto ocupa. Só mede de novo quando ele muda."""
        text = self._written()
        if self._measured[0] != text:
            row = self._row()
            self._measured = (text, self.workspace._preview_renderers[0].flow_page_count(row, row))
        return self._measured[1]

    def _pictures(self):
        row = self._row()
        pages = self.workspace._preview_renderers[0].fork().flow_page_renderers(row, row)
        return [lambda page=page: page.render_preview_image(row, max_side=380) for page in pages]

    # --- os textos -----------------------------------------------------------

    @staticmethod
    def short_text():
        return tr("Registramos nosso reconhecimento a Ana Silva pelo trabalho na Semana da Leitura. "
                  "O cuidado com cada visitante e a calma diante dos imprevistos foram notados por todas as equipes.")

    @staticmethod
    def long_text():
        return "\n".join((
            tr("Registramos nosso reconhecimento a Ana Silva pelo trabalho na Semana da Leitura, que neste ano "
               "reuniu mais de quatrocentas pessoas em cinco dias. O resultado começou a ser construído meses antes, "
               "com reuniões curtas, listas bem feitas e muita conversa com cada equipe."),
            tr("Na preparação, foram organizados os convites, a escala de voluntários e a arrumação das salas. Cada "
               "escola visitante recebeu um horário próprio e um roteiro, o que evitou filas e deixou as crianças "
               "aproveitarem o espaço com tranquilidade. Nenhum grupo voltou para casa sem participar."),
            tr("No segundo dia, uma chuva forte alagou a entrada principal pouco antes da abertura. Em menos de uma "
               "hora, as atividades foram para o salão dos fundos, os visitantes foram avisados e a programação "
               "seguiu sem cancelamentos. Muita gente só soube do problema quando a semana já havia terminado."),
            tr("O atendimento ao público também merece destaque. Pessoas idosas e pessoas com deficiência tiveram "
               "acompanhamento desde a chegada, e as dúvidas foram respondidas com paciência, mesmo nos horários de "
               "maior movimento. Nas fichas de avaliação, a palavra mais repetida foi acolhimento."),
            tr("Vale lembrar ainda o cuidado com os recursos. O material que sobrou foi separado, identificado e "
               "doado a três bibliotecas comunitárias, e a prestação de contas foi entregue na semana seguinte, "
               "completa e fácil de conferir. É um cuidado que faz diferença para toda a instituição."),
            tr("A programação também abriu espaço para quem mora na região. Houve oficina de encadernação, roda de "
               "histórias e uma mostra de livros antigos, montada com peças emprestadas por famílias do bairro. Tudo "
               "foi devolvido em perfeito estado, com um bilhete de agradecimento em cada caixa."),
            tr("As equipes pediram que este registro também falasse da convivência. Houve escuta nas decisões "
               "difíceis, bom humor nas horas de cansaço e disposição para ensinar quem estava ali pela primeira "
               "vez. Vários voluntários já se inscreveram para a próxima edição."),
            tr("Por tudo isso, agradecemos a dedicação, a responsabilidade e o respeito demonstrados em cada etapa. "
               "Que este exemplo continue inspirando as equipes e que o reconhecimento de hoje sirva de incentivo "
               "para os próximos desafios."),
        ))
