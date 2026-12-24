"""Fase 6: certificado com trecho opcional e assinatura protegida por senha."""

from __future__ import annotations

import re

from PySide6.QtCore import QLocale, QPoint, QRect, Qt
from PySide6.QtGui import QTextCursor

from core.i18n import current_locale, tr
from features.editor.canvas_items import SignatureItem
from features.spreadsheet.headers import is_signature_header

from .people import NAMES
from .phase import ConfigSteps, Part, Phase, Step

SIZE = (297, 210)  # A4 deitado
TITLE_AREA = (0.15, 0.13, 0.7, 0.14)
TEXT_AREA = (0.12, 0.32, 0.76, 0.3)
LINE_Y = 1040 / 1240  # onde a arte tem a linha da assinatura
GRADES = (9.5, None, 8.0, None, 10.0, 7.5)


class Certificate(ConfigSteps, Phase):
    ID = "certificado"
    MATERIALS = ("fundo-certificado.jpg", "assinatura.png")

    def field_names(self):
        return {"nome": tr("nome"), "nota": tr("nota")}

    def _base_model_name(self):
        return tr("Certificado de curso")

    def welcome(self):
        return (tr("Fase 6: certificado"),
                tr("Um certificado assinado, em que só quem tem nota mostra a nota. "
                   "E a assinatura fica trancada com senha."))

    def build(self):
        background, signature = self.MATERIALS
        title = tr("CERTIFICADO")
        self.excerpt = self.local(tr(", com nota {nota}"))
        self.message = self.local(tr("Certificamos que {nome} concluiu o curso de Informática Básica{trecho}.")).replace(
            "{trecho}", self.excerpt)
        return (
            self.new_model_step(tr("Crie um novo modelo"), tr("Comece em branco, em Cartões.")),
            self.size_step(*SIZE, tr("Defina o tamanho"), tr("Certificado vai em uma folha A4 deitada."),
                           preset="A4", known=True),
            self.background_step(background, tr("Monte o fundo")),
            Step("title", tr("Escreva o título"), tr("Adicione um texto: {texto}").format(texto=title), known=True,
                 parts=(self.text_part("title", title, TITLE_AREA, count=0, size=44, color="#1F3F68", bold=True),)),
            Step("text", tr("Cole o texto do certificado"),
                 tr("Já copiei um texto pronto. Clique em Texto e aperte Ctrl+V."),
                 before=self._offer_text, after=self._restore_clipboard,
                 parts=(self.text_part("text", self.message, TEXT_AREA, count=2, size=24, color="#33404F",
                                       prompt=lambda: tr("Agora aperte Ctrl+V.")),)),
            Step("optional", tr("Um trecho que pode sumir"), needs=("text",), before=self._edit_text,
                 parts=(self._optional_part(),), praise=tr("As barras marcam o trecho!"),
                 wait=tr("Quem estiver sem nota na tabela recebe o certificado sem esse trecho, com a vírgula e tudo.")),
            Step("signature", tr("Coloque a assinatura"),
                 tr("Clique em Assinatura e escolha o arquivo {arquivo}.").format(arquivo=signature),
                 before=self.finish_text,
                 parts=(self._signature_part(signature), self._line_part())),
            self.save_step(tr("Salve com senha"),
                           tr("Escolha Proteger assinaturas e crie uma senha. Sem ela, ninguém reaproveita a assinatura."),
                           tip=tr("Neste treino, use uma senha fácil de lembrar, como 12345678."), known=False),
            self.paste_step([{"nome": name, "nota": grade} for name, grade in zip(NAMES, self._grades())],
                            tr("Cole nomes e notas"), tr("Duas pessoas ainda estão sem nota. Cole na primeira célula.")),
            Step("missing", tr("Veja o trecho sumir"),
                 tr("Clique em uma pessoa sem nota e olhe o certificado dela."), host="workspace",
                 parts=(Part(done=lambda: self._table().currentRow() in self._without_grade(),
                             targets=lambda: [self._cells_rect(self._without_grade()[:1], self.fields[key])
                                              for key in ("nome", "nota")],
                             lit=lambda: [self._at(self.workspace.preview_panel, 0)],
                             action=self._choose_without_grade),),
                 praise=tr("Sumiu direitinho!"), wait=tr("A frase continua certa, sem buraco no meio.")),
            Step("signers", tr("Escolha quem leva a assinatura"),
                 tr("Desmarque a assinatura de uma pessoa: o certificado dela sai sem assinar."), host="workspace",
                 parts=(Part(done=self._someone_unsigned, targets=lambda: [self._signature_cell()],
                             lit=lambda: [self._at(self.workspace.preview_panel, 0)], action=self._unsign),)),
            self.output_step(tr("Dê nome aos arquivos"),
                             tr("Fica na janela Configurar saída, que você já conhece."), known=True),
            Step("names", tr("O nome da pessoa em cada arquivo"),
                 tr("Assim, você acha qualquer certificado na hora."), host="dialog", reopen="output", closes=True,
                 parts=(self._tab_part(), self._pattern_part(), self.confirm_part(self._has_pattern))),
            self.generate_step(tr("Gere os certificados"), tr("Em PDF, um arquivo por pessoa."),
                               wanted="pdf_item", format_label=tr("Escolher PDF")),
        )

    def ready(self):
        files = self._output_files(".pdf")
        return {
            "title": tr("Pronto! {numero} certificados em {tempo} s").format(
                numero=len(self._filled_rows(self.fields["nome"])), tempo=self._generation_time()),
            "body": tr("Os arquivos saíram como {exemplo}. Na próxima fase: um boletim com tabela de notas.").format(
                exemplo=files[0].name if files else "PDF"),
            "tip": tr("Em outro dia, o programa pede a senha para usar a assinatura. Guarde bem: não há como recuperá-la."),
            "pictures": self.drawn_cards(),
        }

    # --- o texto -------------------------------------------------------------

    def _offer_text(self):
        self.finish_text()
        self._copy(self.message)

    def _edit_text(self):
        self.editor.canvas_edit.begin(self._item("text"))

    def _optional_part(self):
        def done():
            text = self._item("text").text_item.toPlainText()
            field = re.escape("{" + self.fields["nota"] + "}")
            return re.search(rf"\|[^|]*{field}[^|]*\|", text) is not None

        def hint():
            if self.editor.canvas_edit.box is None:
                return tr("Dê dois cliques no texto para voltar a escrever.")
            return tr("Selecione “{trecho}” e aperte Ctrl+2.").format(trecho=self.excerpt)

        def wrap():
            self._edit_text()
            item = self._item("text").text_item
            start = item.toPlainText().find(self.excerpt)
            if start < 0:
                self._write(self._item("text"), self.message)
                start = self.message.find(self.excerpt)
            cursor = item.textCursor()
            cursor.setPosition(start)
            cursor.setPosition(start + len(self.excerpt), QTextCursor.MoveMode.KeepAnchor)
            self.editor.editor_texto_panel.wrap_selection(cursor, optional=True)
            item.setTextCursor(cursor)
            self.editor.canvas_edit.checkpoint()
        return Part(done=done, hint=hint, action=wrap, targets=lambda: [self._item_at("text")],
                    lit=lambda: [self._paper_rect()])

    # --- a assinatura --------------------------------------------------------

    def _signature_part(self, file):
        return Part(
            done=lambda: self._claim("signature", lambda item: isinstance(item, SignatureItem))[0] is not None,
            label=tr("Escolher o arquivo"), targets=lambda: [self._at(self.editor.btn_add_sig)],
            lit=lambda: [self._paper_rect()],
            action=lambda: self.editor.add_signature_file(str(self.folder() / file)))

    def _line_part(self):
        def spot():
            """O retângulo da assinatura apoiada na linha da arte."""
            item, page = self._item("signature"), self.editor._document_rect
            width, height = item.rect().width(), item.rect().height()
            return page.center().x() - width / 2, page.height() * LINE_Y - height * 0.82

        def done():
            item = self._item("signature")
            if item is None:
                return False
            page, rect = self.editor._document_rect, item.mapToScene(item.rect()).boundingRect()
            line = page.height() * LINE_Y
            return (abs(rect.center().x() - page.center().x()) < page.width() * 0.09
                    and rect.top() + rect.height() * 0.3 < line < rect.bottom() + rect.height() * 0.35)

        def carry():
            self._item("signature").setPos(*spot())
            self._changed()

        def targets():
            page = self.editor._document_rect
            line = QRect(QPoint(int(page.width() * 0.357), int(page.height() * LINE_Y) - 12),
                         QPoint(int(page.width() * 0.643), int(page.height() * LINE_Y) + 12))
            return [self._item_at("signature"), self._scene_at(line.toRectF())]
        return Part(done=done, label=tr("Levar até a linha"), action=carry, targets=targets,
                    lit=lambda: [self._paper_rect()], hint=lambda: tr("Arraste a assinatura até a linha."))

    def _signature_column(self):
        table = self._table()
        return next((column for column in range(table.columnCount())
                     if is_signature_header(table.horizontalHeaderItem(column))), -1)

    def _signature_cell(self):
        table, column = self._table(), self._signature_column()
        if column < 0:
            return QRect()
        area = table.visualRect(table.model().index(0, column)).intersected(table.viewport().rect())
        return QRect(table.viewport().mapTo(self.workspace, area.topLeft()), area.size()).adjusted(-3, -3, 3, 3)

    def _someone_unsigned(self):
        table, column = self._table(), self._signature_column()
        if column < 0:
            return True  # salvo sem a coluna: não há o que desmarcar
        return any(table.item(row, column) is not None
                   and table.item(row, column).checkState() == Qt.CheckState.Unchecked
                   for row in self._filled_rows(self.fields["nome"]))

    def _unsign(self):
        table, column = self._table(), self._signature_column()
        table.item(0, column).setCheckState(Qt.CheckState.Unchecked)
        table.setCurrentCell(0, column)

    # --- a tabela ------------------------------------------------------------

    @staticmethod
    def _grades():
        locale = QLocale(current_locale())
        return ["" if grade is None else locale.toString(grade, "f", 1) for grade in GRADES]

    def _without_grade(self):
        graded = set(self._filled_rows(self.fields["nota"]))
        return [row for row in self._filled_rows(self.fields["nome"]) if row not in graded]

    def _choose_without_grade(self):
        rows = self._without_grade()
        if rows:
            self._table().setCurrentCell(rows[0], self._column(self.fields["nome"]))

    # --- o nome dos arquivos -------------------------------------------------

    def _field_tag(self):
        return "{" + self.fields["nome"] + "}"

    def _has_pattern(self):
        return self._field_tag() in (self.workspace.current_filename_suffix or "")

    def _tab_part(self):
        def tab():
            bar = self.dialog.tabs.tabBar()
            rect = bar.tabRect(1)
            return QRect(bar.mapTo(self.dialog, rect.topLeft()), rect.size())
        return Part(done=lambda: not self._dialog_open() or self.dialog.tabs.currentIndex() == 1,
                    label=tr("Abrir Nomes dos arquivos"), targets=lambda: [tab()],
                    action=lambda: self.dialog.tabs.setCurrentIndex(1))

    def _pattern_part(self):
        def button():
            from PySide6.QtWidgets import QPushButton
            return next((button for button in self.dialog.findChildren(QPushButton, "variable")
                         if button.text() == self._field_tag()), None)

        def done():
            if self._dialog_open():
                return self._field_tag() in self.dialog.txt_pattern.text()
            return self._has_pattern()
        return Part(done=done, label=tr("Clicar em {campo}").format(campo=self._field_tag()),
                    targets=lambda: [self._at(button())], lit=lambda: [self._at(self.dialog.txt_pattern)],
                    action=lambda: button().click())
