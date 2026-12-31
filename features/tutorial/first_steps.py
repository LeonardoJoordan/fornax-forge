"""Fase 1: dez convites de aniversário, feitos do zero.

As regras dos tutoriais estão em ``base.py``. Aqui tudo é mostrado, e a arte
já chega pronta e no tamanho da folha. Os conceitos difíceis (campos, caixas
que somem e trechos opcionais) aparecem com um resultado que muda na hora.
"""

from __future__ import annotations

import re

from PySide6.QtCore import QRect, QTimer
from PySide6.QtGui import QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QGraphicsItem
from shiboken6 import isValid

from core.i18n import localized_file, tr
from core.starter_templates import TEMPLATES_DIR
from core.text_layout import PLACEHOLDER_PATTERN

from . import base
from .base import Tutorial, start_tutorial
from .coach_marks import visible_rect
from .demos import FieldsPicture, LayersPicture, MissingDataDemo
from .people import NAMES

# Tem o tamanho exato da folha em branco: 148 × 105 mm a 300 DPI.
ARTWORK = TEMPLATES_DIR / "tutorial" / "convite-aniversario.jpg"
# O espaço livre da arte, em partes da folha: esquerda, topo, largura e altura.
MESSAGE_AREA = (0.185, 0.365, 0.63, 0.475)

# Em qual dos pontos do balão cada etapa aparece.
PROGRESS = {
    "new_model": 0, "model_type": 0, "blank": 0,
    "add_image": 1,
    "lock": 2,
    "add_text": 3, "field": 3,
    "column": 4,
    "style": 5,
    "save": 6,
    "paste": 7,
    "preview": 8,
    "missing": 9,
    "folder": 10, "generate": 10,
}
STEP_COUNT = 11


def artwork():
    """A arte com o título no idioma do programa; o espaço da mensagem é o mesmo nas três."""
    return localized_file(ARTWORK)


class FirstStepsTutorial(Tutorial):
    """A primeira fase, com cada clique mostrado."""

    ID = "convite"
    AFTER_BLANK = "add_image"
    AFTER_SAVE = "paste"

    def __init__(self, workspace):
        super().__init__(workspace)
        self.text_box = None
        self._shown = None
        self._style_before = None

    def _progress(self):
        step = PROGRESS.get(self.stage)
        return None if step is None else (step, STEP_COUNT)

    def _go(self, stage):
        self._shown = None
        super()._go(stage)

    def _forget_editor(self):
        super()._forget_editor()
        self.text_box = None
        self._style_before = None

    # --- começo --------------------------------------------------------------

    def _show_welcome(self):
        self._say_welcome(
            tr("Vamos fazer o seu primeiro cartão?"),
            tr("São dez convites de aniversário, cada um com um nome. Eu mostro onde clicar, e você faz."),
            "new_model",
        )

    def _show_new_model(self):
        self._say(
            self.workspace,
            title=tr("Crie um modelo novo"),
            body=tr("Clique em Arquivo e depois em Novo modelo."),
            targets=self._new_model_rects, lit=self._open_menu_rects,
            action=self.workspace._new_model_action.trigger,
        )

    # --- arte de fundo -------------------------------------------------------

    def _image(self):
        """A imagem do cartão, procurada de novo a cada vez.

        Desfazer e refazer recriam os objetos: guardar um deles levaria a um
        objeto já destruído.
        """
        return next((item for item in self.editor.scene.items() if self.editor._is_mask_image(item)), None)

    def _show_add_image(self):
        self.editor.ready_image = str(artwork())
        self._say(
            self.editor,
            title=tr("Coloque a arte do convite"),
            body=tr("Clique em Imagens. Nos seus cartões, ele abre as suas pastas; aqui, já deixei uma arte pronta."),
            targets=lambda: [visible_rect(self.editor.btn_add_img, self.editor)],
            lit=lambda: [self._paper_rect()],
            action=self.editor.btn_add_img.click,
        )

    def _check_add_image(self, _modal):
        image = self._image()
        if image is None:
            return
        if image._original_path == str(artwork()):
            image.custom_name = tr("Arte do convite")
        self._fit_to_page(image)
        self.editor.refresh_layer_list()
        self.editor.save_snapshot()
        self._done("lock", tr("Já tem cara de convite!"))

    def _lock_button(self):
        return self._row_lock(self._image())

    def _lock_rect(self):
        button = self._lock_button()
        return QRect() if button is None else visible_rect(button, self.editor)

    def _show_lock(self):
        self._say(
            self.editor,
            title=tr("Tranque a arte no cadeado"),
            body=tr("Tudo no cartão fica em camadas, e a de cima cobre a de baixo. "
                    "Trancada, a arte não sai do lugar sem querer."),
            extra=LayersPicture(artwork()),
            targets=lambda: [self._lock_rect()],
            lit=lambda: [visible_rect(self.editor.layer_list, self.editor), self._paper_rect()],
            action=self._lock_image,
        )

    def _lock_image(self):
        button = self._lock_button()
        if button is not None:
            button.click()

    def _check_lock(self, _modal):
        image = self._image()
        if image is None:
            self._go("add_image")
        elif not image.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable:
            # Se ela foi arrastada antes de ser trancada, volta para o lugar.
            self._fit_to_page(image)
            self._done("add_text")

    # --- texto ---------------------------------------------------------------

    def _box_rect(self):
        if not self._box_alive():
            return QRect()
        return self._view_rect(self.text_box.sceneBoundingRect()).adjusted(-6, -6, 6, 6)

    def _box_alive(self):
        return self.text_box is not None and isValid(self.text_box) and self.text_box.scene() is not None

    def _show_add_text(self):
        self.text_box = None
        self.editor.ready_image = ""
        self._say(
            self.editor,
            title=tr("Clique em Texto"),
            body=tr("Tudo o que muda de um cartão para outro começa por aqui."),
            targets=lambda: [visible_rect(self.editor.btn_add, self.editor)],
            action=self.editor.btn_add.click,
        )

    def _check_add_text(self, _modal):
        from features.editor.canvas_items import DesignerBox
        box = next((item for item in self.editor.scene.items() if isinstance(item, DesignerBox)), None)
        if box is not None:
            self.text_box = box
            self._prepare_text_box()
            self._go("field")

    def _prepare_text_box(self):
        """Escreve o convite no espaço livre da arte, com o cursor no lugar do nome."""
        box, editor = self.text_box, self.editor
        editor.scene.clearSelection()
        box.setSelected(True)
        image = self._image()
        if image is not None and box.zValue() < image.zValue():
            # Criada antes da arte, ficaria escondida atrás dela.
            box.setZValue(editor._next_object_z())
            editor.refresh_layer_list()
        paper = editor._document_rect
        left, top, width, height = MESSAGE_AREA
        box.setRect(0, 0, paper.width() * width, paper.height() * height)
        box.setPos(paper.left() + paper.width() * left, paper.top() + paper.height() * top)
        box.state.font_size = 16
        box.state.align = "center"
        box.state.vertical_align = "center"
        box.apply_state()
        editor.canvas_edit.begin(box)
        before, after = self._greeting()
        cursor = QTextCursor(box.text_item.document())
        cursor.select(QTextCursor.SelectionType.Document)
        bold, plain = QTextCharFormat(), QTextCharFormat()
        bold.setFontWeight(QFont.Weight.Bold)
        plain.setFontWeight(QFont.Weight.Normal)
        cursor.mergeCharFormat(bold)
        cursor.insertText(before + after)
        cursor.insertBlock()
        cursor.mergeCharFormat(plain)
        cursor.insertText(tr("Espero você na minha festa, sábado, às 16h."))
        cursor.setPosition(len(before))
        box.text_item.setTextCursor(cursor)
        editor.canvas_edit.checkpoint()

    @staticmethod
    def _greeting():
        """O que vem antes e depois do nome."""
        before, _field, after = tr("Olá, {nome}!").partition("{nome}")
        return before, after

    def _box_text(self):
        return self.text_box.text_item.toPlainText() if self._box_alive() else ""

    def _show_field(self):
        self._say(
            self.editor,
            title=tr("Agora digite {campo}").format(campo="{" + tr("nome") + "}"),
            body=self._keys_hint(),
            targets=lambda: [self._box_rect()], lit=lambda: [self._paper_rect()],
            action=self._type_field,
        )

    @staticmethod
    def _keys_hint():
        return tr("As chaves {abre} {fecha} ficam ao lado do Enter, com Shift.").format(abre="{", fecha="}")

    def _type_field(self):
        if not self._box_alive():
            return
        editor, box = self.editor, self.text_box
        editor.canvas_edit.begin(box)
        cursor = QTextCursor(box.text_item.document())
        text, before = box.text_item.toPlainText(), self._greeting()[0]
        # Aproveita o que a pessoa já tinha começado a digitar.
        started = re.search(r"\{[^{}\n!]*\}?", text)
        if started:
            cursor.setPosition(started.start())
            cursor.setPosition(started.end(), QTextCursor.MoveMode.KeepAnchor)
        elif text.startswith(before):
            cursor.setPosition(len(before))
        else:
            cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText("{" + tr("nome") + "}")
        box.text_item.setTextCursor(cursor)

    def _check_field(self, _modal):
        if not self._box_alive():
            self._go("add_text")
            return
        text = self._box_text()
        match = re.search(PLACEHOLDER_PATTERN, text)
        if match:
            self.field = match.group(1)
            self.editor.canvas_edit.checkpoint()
            self.editor.sync_placeholders_list()
            self._done("column")
            return
        if re.search(r"\{[^{}]*\s[^{}]*\}", text):
            hint = tr("Use uma palavra só dentro das chaves, sem espaços.")
        elif self.editor.canvas_edit.box is not self.text_box:
            hint = tr("Dê dois cliques no texto para voltar a escrever.")
        else:
            hint = self._keys_hint()
        self._change_body(hint)

    def _show_column(self):
        self.editor.canvas_edit.finish()
        self._reveal(self.editor.lst_placeholders)
        self._say(
            self.editor,
            title=tr("{campo} virou uma coluna da tabela").format(campo="{" + self.field + "}"),
            body=tr("Cada linha preenchida faz um cartão. Com mais campos, a ordem desta lista "
                    "vira a ordem das colunas na tabela de dados: arraste para organizar."),
            extra=FieldsPicture(self.field, NAMES),
            targets=lambda: [visible_rect(self.editor.lst_placeholders, self.editor)],
            on_next=lambda: self._go("style"),
        )

    def _style_state(self):
        state = self.text_box.state
        return (state.html_content, state.font_size, state.font_family, state.font_color,
                state.align, state.vertical_align, self.text_box.opacity())

    def _show_style(self):
        editor = self.editor
        editor.canvas_edit.finish()
        if self._box_alive():
            editor.scene.clearSelection()
            self.text_box.setSelected(True)
            self._style_before = self._style_state()
        if editor.object_floating_bar.collapsed:
            editor.object_floating_bar.toggle_collapsed()
        self._reveal(editor.editor_texto_panel.spin_size)
        self._say(
            editor,
            title=tr("Mude o tamanho ou a cor"), body=self._style_hint(),
            targets=lambda: [visible_rect(editor.object_floating_bar, editor),
                             visible_rect(editor._text_section, editor)],
            lit=lambda: [self._paper_rect()],
            action=self._apply_style,
            on_next=lambda: self._go("save"),
        )

    def _apply_style(self):
        if not self._box_alive():
            return
        self.editor.scene.clearSelection()
        self.text_box.setSelected(True)
        self.editor.editor_texto_panel.spin_size.setValue(22)
        self.editor.update_font_color("#A8405C")  # o tom das letras da arte
        self.editor.save_snapshot()

    def _style_hint(self):
        if self.editor.object_floating_bar.isVisible():
            return tr("Use a barra junto do texto, que é um atalho, ou o painel da direita. "
                      "Os dois fazem o mesmo: trabalhe onde preferir.")
        # Numa janela muito pequena não sobra lugar para a barra.
        return tr("Use o painel da direita. Com a janela maior, os mesmos comandos "
                  "aparecem em uma barra junto do texto.")

    def _check_style(self, _modal):
        if not self._box_alive():
            self._go("save")
            return
        if self._style_before is None:
            return
        if self._style_state() == self._style_before:
            self._change_body(self._style_hint())
        else:
            self._style_before = None
            self.coach.bubble.set_texts(title=tr("Isso!"), done=True, next_text=tr("Continuar"),
                                        body=tr("Mexa à vontade e continue quando gostar."))

    # --- salvar e colar ------------------------------------------------------

    def _show_save(self):
        self.model_name = self._free_model_name()
        editor = self.editor
        editor.canvas_edit.finish()
        self._say(
            editor,
            title=tr("Salve o modelo"),
            body=tr("Clique em Salvar modelo e confirme o nome."),
            targets=lambda: [visible_rect(editor.btn_save, editor)],
            action=editor.btn_save.click,
        )

    def _show_paste(self):
        if not self.workspace.isVisible():
            QTimer.singleShot(base.TICK_MS, self, lambda: self._go("paste"))
            return
        self._open_table_panel()
        table, column = self._table(), self._column()
        if column >= 0 and table.rowCount():
            table.scrollTo(table.model().index(0, column))
        self._copied = False
        self._copy_names()
        self._say(
            self.workspace,
            title=tr("Cole uma lista de nomes"),
            body=tr("Já copiei dez nomes para você. Clique na célula marcada e aperte Ctrl+V."),
            tip=tr("Do Excel é igual: copie lá e cole aqui."),
            targets=lambda: [self._cells_rect([0])],
            action=self._paste_names,
        )

    def _copy_names(self):
        self._copy("\n".join(NAMES))

    def _paste_names(self):
        column = self._column()
        if column < 0:
            return
        self._copy_names()
        table = self._table()
        table.setCurrentCell(0, column)
        table._paste_from_clipboard()

    def _check_paste(self, _modal):
        if not self.workspace.isVisible():
            return
        if not self._copied:
            self._copy_names()
        if len(self._filled_rows()) >= 2:
            self._restore_clipboard()
            self._done("preview")

    def _show_preview(self):
        rows = self._filled_rows()
        self._start_row = self._table().currentRow()
        others = [row for row in rows if row != self._start_row]
        panel = self.workspace.preview_panel
        self._say(
            self.workspace,
            title=tr("Clique em outra linha"),
            body=tr("A prévia mostra o cartão de cada pessoa antes de gerar."),
            targets=lambda: [self._cells_rect(others)],
            lit=lambda: [visible_rect(panel, self.workspace, 0)],
            action=lambda: self._table().setCurrentCell(others[0] if others else 0, max(0, self._column())),
        )

    def _check_preview(self, _modal):
        if self._table().currentRow() not in (-1, self._start_row):
            self._done("missing", tr("Um cartão para cada linha!"))

    # --- dado faltando -------------------------------------------------------

    def _show_missing(self):
        self.demo = MissingDataDemo(NAMES[0], tr("professora"))
        self.demo.changed.connect(self._refresh_missing)
        self._say(
            self.workspace, width=430, extra=self.demo,
            title=" ", body=" ", on_next=self._next_missing,
        )
        self._refresh_missing()

    def _missing_phase(self):
        demo = self.demo
        if demo.vanished:
            return "gone" if demo.name_edit.text().strip() else "gone_name"
        return "optional" if demo.optional else "full"

    def _refresh_missing(self):
        if self.demo is None or self.coach is None or self.stage != "missing":
            return
        phase = self._missing_phase()
        if phase == self._shown:
            return
        self._shown = phase
        name = "{" + tr("nome") + "}"
        tip = ""
        if phase == "full":
            title = tr("E se faltar um dado?")
            body = tr("Apague a função de Ana na tabela e veja o cartão.")
            next_text = tr("Apagar a função")
        elif phase == "gone":
            title = tr("A caixa de texto inteira sumiu")
            body = tr("Com um campo vazio, a caixa não sai: nada de frase pela metade. "
                      "Para manter o resto, ponha o trecho entre barras.")
            next_text = tr("Colocar as barras")
        elif phase == "gone_name":
            title = tr("A caixa de texto inteira sumiu")
            body = tr("Com {campo} vazio, a caixa não sai. Escreva um nome para continuar.").format(campo=name)
            next_text = ""
        else:
            title = tr("Só o trecho entre barras é opcional")
            body = tr("Sem o dado, some só ele, e o resto do texto continua.")
            tip = tr("No editor: selecione o trecho e aperte Ctrl+2.")
            next_text = tr("Continuar")
        self.coach.bubble.set_texts(title=title, body=body, tip=tip, next_text=next_text)
        self.coach.refresh()

    def _next_missing(self):
        phase = self._missing_phase()
        if phase == "full":
            self.demo.clear_role()
        elif phase == "gone":
            self.demo.add_bars()
        else:
            self.demo = None
            self._go("generate" if self._output_ready() else "folder")

    # --- gerar ---------------------------------------------------------------

    def _show_generate(self):
        self._last_start_time = getattr(self.workspace, "start_time", None)
        body = tr("Clique em Gerar material e pronto.")
        if self._prefer_jpeg():
            body = tr("Já escolhi JPEG, que sai mais rápido. Clique em Gerar material.")
        self._say(
            self.workspace,
            title=tr("Gere os cartões"),
            body=body,
            targets=lambda: [visible_rect(self.workspace.btn_generate_cards, self.workspace)],
            lit=lambda: [visible_rect(self.workspace.cbo_export_format, self.workspace)],
            action=self.workspace.btn_generate_cards.click,
        )

    def _check_generate(self, _modal):
        state = self._generation_state()
        if state == "failed":
            self._go("generate")
        elif state == "finished":
            self._go("ready")

    def _show_ready(self):
        self._say_ready(
            title=tr("Pronto! {numero} cartões em {tempo} s").format(
                numero=len(self._filled_rows()), tempo=self._generation_time()),
            body=tr("Com cem nomes seria igual. Na próxima fase, mais coisas ficam por sua conta."),
            tip=tr("Para ver as fases de novo, abra o menu Ajuda."),
        )


def start_first_steps_tutorial(workspace):
    return start_tutorial(workspace, FirstStepsTutorial)
