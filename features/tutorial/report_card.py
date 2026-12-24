"""Fase 7: boletim escolar, com uma tabela dentro do documento."""

from __future__ import annotations

import re
import unicodedata

from PySide6.QtCore import QLocale, QRect, QRectF
from PySide6.QtWidgets import QDialog, QSpinBox

from core.i18n import current_locale, tr
from core.table_model import cell_at, format_cells, plain_cell_text, resize_table, set_cell_html
from features.editor.table_item import TableItem

from .people import NAMES
from .phase import Part, Phase, Step

SIZE = (148, 210)  # A5 em pé
TABLE_AREA = (0.09, 0.25, 0.82, 0.47)
ROWS, COLUMNS = 7, 3


def _key(text):
    """Nome de campo a partir do nome da matéria: sem acentos nem espaços."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\W+", "_", plain.lower())


class ReportCard(Phase):
    ID = "boletim"
    MATERIALS = ("fundo-boletim.jpg",)

    def field_names(self):
        self.subjects = (tr("Português"), tr("Matemática"), tr("Ciências"), tr("História"), tr("Geografia"))
        fields = {"nome": tr("nome")}
        for index, subject in enumerate(self.subjects):
            fields[f"nota{index}"] = _key(subject)
            # Curto, para caber na coluna: faltas_por, faltas_mat...
            fields[f"faltas{index}"] = f"{_key(tr('faltas'))}_{_key(subject)[:3]}"
        return fields

    def _base_model_name(self):
        return tr("Boletim escolar")

    def welcome(self):
        return (tr("Fase 7: boletim escolar"),
                tr("Uma tabela com as notas de cada estudante. "
                   "No fim, você cola a turma inteira de uma vez."))

    def build(self):
        return (
            self.new_model_step(tr("Crie um novo modelo"), tr("Comece em branco, em Cartões.")),
            self.size_step(*SIZE, tr("Defina o tamanho"), tr("Meia folha A4 em pé: escolha A5 e vire a folha."),
                           preset="A5", known=True),
            self.background_step(self.MATERIALS[0], tr("Monte o fundo")),
            Step("table", tr("Coloque uma tabela"),
                 tr("Em Elementos, escolha Tabela e confirme: 7 linhas e 3 colunas."), watch=self._size_table,
                 parts=(self._table_part(),), praise=tr("Já escrevi as matérias!")),
            Step("merge", tr("Junte a linha de cima"), needs=("table",), before=self._leave_cells,
                 parts=(self._merge_part(),)),
            Step("heading", tr("Escreva dentro da tabela"), needs=("table",), before=self._leave_cells,
                 parts=(self._cell_part(0, 0, tr("Boletim de {nome}")),)),
            Step("paint", tr("Pinte a linha do título"),
                 tr("Clique na cor, na barra da tabela, e escolha um verde claro."),
                 needs=("table",), before=self._show_heading, parts=(self._paint_part(),)),
            Step("grade", tr("Uma célula, um campo"), needs=("table",), before=self._leave_cells,
                 parts=(self._cell_part(2, 1, "{nota0}"),), after=self._fill_fields, praise=tr("É só isso!"),
                 wait=tr("Eu completo as outras: cada matéria tem a nota e as faltas. São 11 campos ao todo.")),
            self.save_step(),
            self.paste_step(self._class(), tr("Cole a turma inteira"),
                            tr("Copiei 10 estudantes com todas as notas. Cole na primeira célula."),
                            tip=tr("As colunas do Excel precisam estar na mesma ordem das colunas daqui.")),
            self.preview_step(tr("Confira as notas"), tr("Clique em outro nome da tabela e veja o boletim.")),
            self.generate_step(tr("Gere os boletins"),
                               tr("Para imprimir todos de uma vez, o melhor é o PDF Agrupado."),
                               wanted="pdf_grouped", format_label=tr("Escolher PDF Agrupado")),
        )

    def ready(self):
        files = self._output_files(".pdf")
        return {
            "title": tr("Pronto! {numero} boletins em {tempo} s").format(
                numero=len(self._filled_rows(self.fields["nome"])), tempo=self._generation_time()),
            "body": tr("Os dados da turma não ficam guardados no programa. "
                       "Na próxima fase: um texto que continua em várias folhas."),
            "pictures": self.drawn_cards(),
            "action": (lambda: self._open(files[0])) if files else None,
            "help_text": tr("Abrir o PDF"),
        }

    # --- dados ---------------------------------------------------------------

    def _class(self):
        locale = QLocale(current_locale())
        rows = []
        for person, name in enumerate(NAMES):
            row = {"nome": name}
            for index in range(len(self.subjects)):
                row[f"nota{index}"] = locale.toString(6 + (person * 3 + index * 5) % 9 / 2, "f", 1)
                row[f"faltas{index}"] = str((person * 2 + index * 3) % 5)
            rows.append(row)
        return rows

    # --- a tabela do modelo --------------------------------------------------

    def _size_table(self, modal):
        """A janela da tabela já abre com o tamanho certo; é só confirmar."""
        if not isinstance(modal, QDialog) or modal is self._answered_dialog:
            return
        spins = modal.findChildren(QSpinBox)
        if len(spins) == 2:
            self._answered_dialog = modal
            for spin, value in zip(spins, (ROWS, COLUMNS)):
                spin.setValue(value)

    def _table_part(self):
        def wanted(item):
            return isinstance(item, TableItem) and (item.data["rows"], item.data["columns"]) == (ROWS, COLUMNS)

        def done():
            item, new = self._claim("table", wanted)
            if new:
                self._prepare_table(item)
            return item is not None

        def hint():
            if any(isinstance(item, TableItem) for item in self.editor.scene.items()):
                return tr("Esta ficou com outro tamanho. Apague e faça uma com 7 linhas e 3 colunas.")
            return ""
        return Part(done=done, hint=hint, targets=lambda: [self._at(self.editor.btn_elements)],
                    lit=lambda: [self._paper_rect()],
                    menu=self.editor_menu(lambda: self.editor.btn_elements, 3),
                    action=lambda: self.editor.table_controller.add_table(ROWS, COLUMNS))

    def _prepare_table(self, item):
        """Lugar, tamanho e o que não muda: os títulos e as matérias."""
        from features.cli.edit_tables import cell_html
        area = self._area(TABLE_AREA)
        table = resize_table(item.to_data(), area.width(), area.height())
        table["column_widths"] = [area.width() * share for share in (0.42, 0.29, 0.29)]
        table["style"].update(font_size=12.0, vertical_align="center", padding=14.0)
        table["border"].update(color="#7FA893")
        table = format_cells(table, 0, 0, 0, COLUMNS - 1, {"font_size": 16.0, "align": "center"})
        table = format_cells(table, 1, 0, 1, COLUMNS - 1, {"fill_color": "#2F6B4F", "font_color": "#ffffff"})
        table = format_cells(table, 1, 1, ROWS - 1, COLUMNS - 1, {"align": "center"})
        for column, title in enumerate((tr("Matéria"), tr("Nota"), tr("Faltas"))):
            table = set_cell_html(table, 1, column, cell_html(title, {"bold": True}))
        for index, subject in enumerate(self.subjects):
            table = set_cell_html(table, 2 + index, 0, cell_html(subject))
        item.publish_table_data(table)
        item.setPos(area.topLeft())
        self._changed()

    def _leave_cells(self):
        self.editor.table_edit.finish()
        self._select("table")

    def _cells(self, top, left, bottom=None, right=None):
        """Onde um grupo de células aparece na janela."""
        item = self._item("table")
        if item is None:
            return QRect()
        layout = item.layout
        bottom, right = top if bottom is None else bottom, left if right is None else right
        rect = QRectF(layout.x[left], layout.y[top], layout.x[right + 1] - layout.x[left],
                      layout.y[bottom + 1] - layout.y[top])
        return self._scene_at(item.mapToScene(rect).boundingRect())

    def _bar_button(self, key):
        bar = self.editor.table_controller.floating_bar
        button = bar.buttons[key]
        return [self._at(button)] if bar.isVisible() and button.isVisible() else []

    def _merge_part(self):
        def chosen():
            item = self._item("table")
            return item is not None and item.selected_range == (0, 0, 0, COLUMNS - 1)

        def merge():
            self._leave_cells()
            item = self._item("table")
            item.select_cell(0, 0)
            item.select_cell(0, COLUMNS - 1, extend=True)
            self.editor.table_controller.structure("merge")

        def hint():
            if chosen():
                return tr("Agora clique em Mesclar células, na barra da tabela.")
            return tr("Arraste da primeira à última célula de cima, para selecionar as três.")
        return Part(done=lambda: cell_at(self._item("table").data, 0, 0)["column_span"] == COLUMNS, hint=hint,
                    targets=lambda: (self._bar_button("merge") if chosen() else []) or [
                        self._cells(0, 0, 0, COLUMNS - 1)],
                    lit=lambda: [self._paper_rect()], action=merge)

    def _cell_part(self, row, column, text):
        """Escrever um texto com campo em uma célula."""
        text = self.local(text)
        field = re.search(r"\{(\w+)\}", text).group(1)

        def written():
            return plain_cell_text(cell_at(self._item("table").to_data(), row, column)["html"])

        def write():
            from features.cli.edit_tables import cell_html
            self._leave_cells()
            self._item("table").publish_cell_html((row, column), cell_html(text))
            self.editor.sync_placeholders_list()
            self._changed()

        def hint():
            if self.editor.table_edit.item is not None:
                return tr("Escreva: {texto}").format(texto=text)
            return tr("Dê dois cliques na célula marcada e escreva: {texto}").format(texto=text)
        return Part(done=lambda: "{" + field + "}" in written(), targets=lambda: [self._cells(row, column)],
                    lit=lambda: [self._paper_rect()], action=write, hint=hint, settle=written)

    def _show_heading(self):
        self._leave_cells()
        self._item("table").select_cell(0, 0)

    def _paint_part(self):
        def paint():
            self._show_heading()
            self.editor.table_controller.cell_style({"fill_color": "#DCEFE3"})

        def painted():
            style = cell_at(self._item("table").data, 0, 0).get("style") or {}
            return style.get("fill_color", "#ffffff").lower() != "#ffffff"
        return Part(done=painted, targets=lambda: self._bar_button("fill") or [self._cells(0, 0, 0, COLUMNS - 1)],
                    lit=lambda: [self._paper_rect()], action=paint)

    def _fill_fields(self):
        """Completa as notas e as faltas que a pessoa não precisa repetir."""
        from features.cli.edit_tables import cell_html
        self._leave_cells()
        item = self._item("table")
        changes = {}
        for index in range(len(self.subjects)):
            for column, key in ((1, f"nota{index}"), (2, f"faltas{index}")):
                changes[2 + index, column] = cell_html("{" + self.fields[key] + "}")
        item.publish_cells_html(changes)
        self.editor.sync_placeholders_list()
        self._changed()
