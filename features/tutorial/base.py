"""O que todas as fases do tutorial têm em comum.

Regras que mantêm os tutoriais curtos:

- uma ação por passo e, no máximo, duas frases por balão;
- o tutorial percebe sozinho quando a ação foi feita e segue;
- toda ação tem "Fazer por mim", para ninguém ficar preso;
- o que já foi ensinado volta em outras fases só como objetivo: o balão não
  aponta, e "Mostrar onde" fica à mão para quem não lembrar.

O estado da tela é conferido por um relógio (``_tick``), e não por um filtro de
eventos no aplicativo: o filtro em Python passaria por todos os eventos do
programa e pesaria nos computadores antigos.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QLocale, QMimeData, QObject, QPoint, QRect, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QInputDialog, QLineEdit, QMessageBox
from shiboken6 import isValid

from core.i18n import current_locale, tr
from core.model_types import CARDS, LONG_TEXT, ORGANOGRAM
from core.paths import get_models_dir
from features.spreadsheet.headers import table_column_key

from .coach_marks import CoachMark, Spotlight, visible_rect
from .demos import CardsReveal

TICK_MS = 100
PRAISE_MS = 750
EDITOR_WAIT_MS = 5000


class Tutorial(QObject):
    """Conduz um trabalho real, conferindo cada ação antes de avançar."""

    ID = ""
    MODEL_KIND = CARDS
    AFTER_BLANK = ""  # a etapa que vem com o editor aberto
    AFTER_SAVE = ""   # a etapa que vem com o editor fechado

    def __init__(self, workspace):
        super().__init__(workspace)
        self.workspace = workspace
        self.stage = ""
        self.editor = None
        self.dialog = None
        self.coach = None
        self.demo = None
        self.field = tr("nome")
        self.model_name = ""
        self._saved = False
        self._praising = False
        self._finished = False
        self._menu_spotlight = None
        self._menu_action = None
        self._box_spotlight = None
        self._answered_dialog = None
        self._muted_widgets = []
        self._clipboard_backup = None
        self._copied_text = ""
        self._copied = False
        self._start_row = -1
        self._last_start_time = None
        self._action = self._on_next = None
        self._hidden = None      # o passo já ensinado, enquanto não aponta
        self._revealed = False   # a pessoa pediu "Mostrar onde"
        self._box_button = None
        self._editor_wait = 0
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._tick)

    def start(self):
        self._go("welcome")
        self._timer.start()

    # --- o que cada fase define ----------------------------------------------

    def _progress(self):
        """(ponto atual, total) dos pontos do balão, ou None."""
        return None

    def _base_model_name(self):
        return tr("Meu primeiro cartão")

    # --- andamento -----------------------------------------------------------

    def _go(self, stage):
        if self._finished:
            return
        self.stage = stage
        self._praising = self._revealed = False
        getattr(self, f"_show_{stage}")()

    def _done(self, next_stage, text=None):
        """Comemora por um instante e segue para a próxima etapa."""
        if self._praising or self._finished:
            return
        self._praising = True
        if self.coach is not None:
            self.coach.bubble.celebrate(text or tr("Isso!"))
        stage = self.stage

        def advance():
            if self._praising and self.stage == stage:
                self._go(next_stage)
        QTimer.singleShot(PRAISE_MS, self, advance)

    def _tick(self):
        try:
            self._follow()
        except Exception:
            # Sem isto, o mesmo erro voltaria a cada batida do relógio.
            self.finish()
            raise

    def _follow(self):
        """Confere a tela: a ação foi feita? O alvo mudou de lugar?"""
        if not isValid(self.workspace):
            self.finish()
            return
        modal = QApplication.activeModalWidget()
        if self.coach is not None:
            if not isValid(self.coach):
                self.coach = None
            else:
                self.coach.set_suspended(modal is not None and modal is not self.coach.host)
        if not self._praising:
            self._check(modal)
        if not self._finished and self.coach is not None:
            self.coach.refresh()

    def _check(self, modal):
        check = getattr(self, f"_check_{self.stage}", None)
        if check is not None:
            check(modal)

    def _say(self, host, *, known=False, action=None, on_next=None, next_text="", help_text=None, **content):
        """Mostra o balão na janela ``host``.

        ``known`` é o que a pessoa já aprendeu: o balão só diz o que fazer.
        """
        if self.coach is None or not isValid(self.coach) or self.coach.host is not host:
            self._drop_coach()
            self.coach = CoachMark(host)
            self.coach.bubble.closeRequested.connect(self.finish)
            self.coach.bubble.helpRequested.connect(self._help)
            self.coach.bubble.nextRequested.connect(self._next)
        self._action, self._on_next = action, on_next
        if on_next is not None and not next_text:
            next_text = tr("Continuar")
        if help_text is None:
            help_text = tr("Fazer por mim") if action is not None else ""
        quiet = known and not self._revealed and content.get("targets") is not None
        self._hidden = None
        shown_help = help_text
        if quiet:
            self._hidden = (host, dict(content, action=action, on_next=on_next, next_text=next_text,
                                       help_text=help_text))
            shown_help = tr("Mostrar onde")
        self.coach.show_step(next_text=next_text, help_text=shown_help, quiet=quiet,
                             progress=self._progress(), **content)

    def _help(self):
        if self._praising:
            return
        if self._hidden is not None:
            host, content = self._hidden
            self._revealed = True
            self._say(host, **content)
        elif self._action is not None:
            # Várias ações abrem janelas que esperam resposta: elas não podem
            # começar de dentro do clique no balão.
            QTimer.singleShot(0, self, self._action)

    def _next(self):
        if not self._praising and self._on_next is not None:
            self._on_next()

    def _change_body(self, text):
        bubble = self.coach.bubble if self.coach is not None else None
        if bubble is not None and bubble.body.text() != text:
            bubble.body.setText(text)
            bubble.body.setVisible(bool(text))
            bubble.fit_height()

    def _drop_coach(self):
        if self.coach is not None and isValid(self.coach):
            self.coach.close()
        self.coach = self._action = self._on_next = self._hidden = None

    def _mute(self, *widgets):
        """Tira os cliques do que não faz parte da etapa (e devolve depois)."""
        for widget in widgets:
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self._muted_widgets.append(widget)

    def _unmute(self):
        while self._muted_widgets:
            widget = self._muted_widgets.pop()
            if isValid(widget):
                widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)

    def finish(self):
        if self._finished:
            return
        self._finished = True
        self._timer.stop()
        self._stop_menu_spotlight()
        self._stop_box_spotlight()
        self._unmute()
        self._restore_clipboard()
        self._drop_coach()
        self._forget_editor()
        self.dialog = self.demo = None
        if isValid(self.workspace) and getattr(self.workspace, "_active_tutorial", None) is self:
            self.workspace._active_tutorial = None
        self.deleteLater()

    # --- começo --------------------------------------------------------------

    def _table_warning(self):
        if self.workspace._table_has_data():
            return tr("Atenção: os dados que estão na tabela agora serão apagados.")
        return ""

    def _say_welcome(self, title, body, next_stage):
        self._say(
            self.workspace, title=title, body=body, tip=self._table_warning(),
            on_next=lambda: self._go(next_stage), next_text=tr("Começar"),
            action=self.finish, help_text=tr("Agora não"),
        )
        self.coach.bubble.next_button.setFocus()

    # --- novo modelo ---------------------------------------------------------

    def _new_model_rects(self):
        menu, bar = self.workspace._model_menu, self.workspace.menuBar()
        if menu.isVisible():
            return self._menu_item_rects(self.workspace, menu, self.workspace._new_model_action)
        if bar.isNativeMenuBar():
            return []
        rect = bar.actionGeometry(menu.menuAction())
        return [QRect(bar.mapTo(self.workspace, rect.topLeft()), rect.size()).adjusted(-2, -1, 2, 1)]

    @staticmethod
    def _menu_item_rects(host, menu, action):
        # O contorno do item é desenhado dentro do próprio menu; este fica
        # escondido atrás dele e só orienta a ponta do balão.
        rect = menu.actionGeometry(action)
        corner = host.mapFromGlobal(menu.mapToGlobal(QPoint(0, rect.top())))
        return [QRect(corner, QSize(menu.width(), rect.height())).adjusted(8, 8, -8, -8)]

    def _open_menu_rects(self):
        menu = self.workspace._model_menu
        if not menu.isVisible():
            return []
        return [QRect(self.workspace.mapFromGlobal(menu.mapToGlobal(QPoint(0, 0))), menu.size())]

    def _point_in_menu(self, menu, action):
        """Contorna uma opção dentro de um menu aberto."""
        if menu is None or not isValid(menu) or not menu.isVisible() or action is None:
            self._stop_menu_spotlight()
            return
        if self._menu_spotlight is not None and self._menu_action is not action:
            self._stop_menu_spotlight()
        if self._menu_spotlight is None:
            self._menu_spotlight, self._menu_action = Spotlight(menu, dim=False), action
            self._menu_spotlight.set_targets([menu.actionGeometry(action).adjusted(3, 2, -3, -2)])
            self._menu_spotlight.start()

    def _stop_menu_spotlight(self):
        if self._menu_spotlight is not None:
            if isValid(self._menu_spotlight):
                self._menu_spotlight.stop()
                self._menu_spotlight.deleteLater()
            self._menu_spotlight = self._menu_action = None

    def _check_new_model(self, modal):
        from features.editor.starter_dialog import StarterDialog
        if self._hidden is None:
            self._point_in_menu(self.workspace._model_menu, self.workspace._new_model_action)
        if isinstance(modal, StarterDialog):
            self._stop_menu_spotlight()
            self.dialog = modal
            self._editor_wait = 0
            self._go("model_type")

    def _dialog_left(self):
        """A janela de novo modelo fechou: escolheu ou desistiu?"""
        if self.dialog is not None and isValid(self.dialog) and self.dialog.isVisible():
            return False
        self._unmute()
        self._drop_coach()
        editor = getattr(self.workspace, "editor_window", None)
        if editor is not None and isValid(editor) and editor.isVisible():
            self.dialog = None
            self._watch_editor(editor)
            self._go(self.AFTER_BLANK)
            return True
        accepted = (self.dialog is not None and isValid(self.dialog)
                    and self.dialog.result() == QDialog.DialogCode.Accepted)
        self._editor_wait += TICK_MS
        # A janela já sumiu, mas o editor ainda vai abrir.
        if not accepted or self._editor_wait > EDITOR_WAIT_MS:
            self.dialog = None
            self._go("new_model")
        return True

    def _type_texts(self):
        return {
            CARDS: (tr("Escolha Cartões"), tr("É o tipo mais usado: convites, crachás, certificados…")),
            LONG_TEXT: (tr("Escolha Textos longos"), tr("O texto continua sozinho em quantas folhas precisar.")),
            ORGANOGRAM: (tr("Escolha Organogramas"), tr("Um cartão só, repetido para todas as pessoas do quadro.")),
        }[self.MODEL_KIND]

    def _show_model_type(self):
        wanted = self.dialog.type_buttons[self.MODEL_KIND]
        self._mute(*(button for button in self.dialog.type_buttons.values() if button is not wanted))
        title, body = self._type_texts()
        self._say(
            self.dialog, title=title, body=body,
            targets=lambda: [visible_rect(wanted, self.dialog, 0)],
            action=lambda: self.dialog.choose_model_type(self.MODEL_KIND),
        )

    def _check_model_type(self, _modal):
        if not self._dialog_left() and self.dialog.pages.currentIndex() == 1:
            self._unmute()
            self._go("blank")

    def _show_blank(self):
        use = self.dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.dialog.gallery.setCurrentRow(0)
        self._mute(self.dialog.gallery.viewport())
        self._say(
            self.dialog,
            title=tr("Comece em branco"),
            body=tr("Já está marcado: é só clicar em Usar modelo."),
            targets=lambda: [visible_rect(use, self.dialog)],
            lit=self._blank_tile_rect,
            action=self.dialog.accept,
        )

    def _blank_tile_rect(self):
        gallery = self.dialog.gallery
        rect = gallery.visualItemRect(gallery.item(0))
        return [QRect(gallery.viewport().mapTo(self.dialog, rect.topLeft()), rect.size())]

    def _check_blank(self, _modal):
        if not self._dialog_left() and self.dialog.pages.currentIndex() == 0:
            self._unmute()
            self._go("model_type")

    # --- editor --------------------------------------------------------------

    def _watch_editor(self, editor):
        self.editor = editor
        self._saved = False
        editor.modelSaved.connect(self._model_was_saved)
        editor.closed.connect(self._editor_closed)

    def _model_was_saved(self, name, *_args):
        self._saved = True
        self.model_name = name

    def _editor_closed(self):
        """Solta o editor, que é destruído logo depois de fechar."""
        self._drop_coach()
        self._forget_editor()
        if self._saved:
            # A janela principal reaparece em seguida.
            self._go(self.AFTER_SAVE)
        else:
            # Fechado no meio das etapas dele: não há como continuar dali.
            self.finish()

    def _forget_editor(self):
        self._stop_menu_spotlight()
        self._stop_box_spotlight()
        if self.editor is not None and isValid(self.editor):
            self.editor.ready_image = self.editor.start_folder = ""
        self.editor = None

    def _view_rect(self, polygon):
        """Um pedaço da folha, dado em medidas da cena, nas da janela."""
        view = self.editor.view
        rect = view.mapFromScene(polygon).boundingRect().intersected(view.viewport().rect())
        return QRect(view.viewport().mapTo(self.editor, rect.topLeft()), rect.size())

    def _paper_rect(self):
        return self._view_rect(self.editor._document_rect)

    def _fit_to_page(self, image):
        """Cobre a folha inteira, sem deformar, também com uma foto da pessoa."""
        page = self.editor._document_rect
        scale = max(page.width() / image._logical_w, page.height() / image._logical_h)
        width, height = image._logical_w * scale, image._logical_h * scale
        image.setRotation(0)
        image.resize_custom(width, height)
        image.setPos(page.center().x() - width / 2, page.center().y() - height / 2)

    def _row_lock(self, item):
        """O cadeado do objeto na lista de camadas."""
        rows = self.editor.layer_list
        for index in range(rows.count()):
            row = rows.item(index)
            if item is not None and row.data(Qt.ItemDataRole.UserRole) is item:
                return rows.itemWidget(row)._layer_controls[3]
        return None

    def _reveal(self, widget):
        """Abre a seção do painel da direita e rola até o controle."""
        from PySide6.QtWidgets import QScrollArea
        from features.editor.frontend import Section
        parent, area = widget.parentWidget(), None
        while parent is not None:
            if isinstance(parent, Section) and not parent.header.isChecked():
                parent.header.setChecked(True)
            if isinstance(parent, QScrollArea):
                area = parent
            parent = parent.parentWidget()
        if area is not None:
            # A seção abre com uma animação curta.
            QTimer.singleShot(260, widget, lambda: area.ensureWidgetVisible(widget, 0, 40))

    # --- salvar --------------------------------------------------------------

    def _free_model_name(self):
        from core.template_manager import slugify_model_name
        base, number = self._base_model_name(), 1
        while True:
            name = base if number == 1 else f"{base} {number}"
            path = get_models_dir() / f"{slugify_model_name(name)}.fornax"
            if not path.exists() and not path.with_suffix("").exists():
                return name
            number += 1

    def _check_save(self, modal):
        if modal is None or modal is self._answered_dialog:
            if modal is None:
                self._answered_dialog = None
                self._stop_box_spotlight()
                if self._saved:
                    self._change_body(tr("O modelo já está salvo. Salve de novo e escolha Encerrar edição."))
            return
        self._answered_dialog = modal
        if isinstance(modal, QInputDialog):
            line = modal.findChild(QLineEdit)
            if (line is not None and not line.text()
                    and line.echoMode() == QLineEdit.EchoMode.Normal):
                modal.setTextValue(self.model_name)
                line.selectAll()
        elif isinstance(modal, QMessageBox):
            for button in modal.buttons():
                if modal.buttonRole(button) == QMessageBox.ButtonRole.AcceptRole:
                    # A pergunta da própria caixa já explica; falta só mostrar
                    # qual botão leva ao próximo passo.
                    self._stop_box_spotlight()
                    self._box_spotlight = Spotlight(modal, dim=False)
                    self._box_button = button
                    self._box_spotlight.start()
                    QTimer.singleShot(0, self, self._point_box_button)
                    break

    def _point_box_button(self):
        if self._box_spotlight is not None and isValid(self._box_spotlight) and isValid(self._box_button):
            host = self._box_spotlight.parentWidget()
            self._box_spotlight.setGeometry(host.rect())
            self._box_spotlight.set_targets([visible_rect(self._box_button, host, 3)])

    def _stop_box_spotlight(self):
        if self._box_spotlight is not None:
            if isValid(self._box_spotlight):
                self._box_spotlight.stop()
                self._box_spotlight.deleteLater()
            self._box_spotlight = self._box_button = None

    # --- tabela --------------------------------------------------------------

    def _table(self):
        return self.workspace.table_panel.table

    def _column(self, field=None):
        table, field = self._table(), field or self.field
        for column in range(table.columnCount()):
            if table_column_key(table.horizontalHeaderItem(column)) == field:
                return column
        return -1

    def _filled_rows(self, field=None):
        table, column = self._table(), self._column(field)
        if column < 0:
            return []
        return [row for row in range(table.rowCount())
                if table.item(row, column) is not None and table.item(row, column).text().strip()]

    def _cells_rect(self, rows, field=None):
        table, column = self._table(), self._column(field)
        if column < 0 or not table.isVisible():
            return QRect()
        area = QRect()
        for row in rows:
            area = area.united(table.visualRect(table.model().index(row, column)))
        area = area.intersected(table.viewport().rect())
        if not area.isValid():
            return QRect()
        return QRect(table.viewport().mapTo(self.workspace, area.topLeft()), area.size()).adjusted(-3, -3, 3, 3)

    def _open_table_panel(self):
        if not self.workspace.table_panel.isVisible():
            self.workspace._workspace_data_toggle.click()

    # --- área de transferência -----------------------------------------------

    def _copy(self, text):
        clipboard = QApplication.clipboard()
        if self._clipboard_backup is None:
            self._clipboard_backup = self._clone_mime(clipboard)
        clipboard.setText(text)
        # Outro programa pode estar usando a área de transferência: nesse
        # instante a cópia é recusada, e o relógio tenta de novo.
        self._copied_text = text
        self._copied = clipboard.text() == text

    @staticmethod
    def _clone_mime(clipboard):
        source, clone = clipboard.mimeData(), QMimeData()
        if source is None:
            return clone
        if source.hasText():
            clone.setText(source.text())
        if source.hasHtml():
            clone.setHtml(source.html())
        if source.hasUrls():
            clone.setUrls(source.urls())
        if source.hasImage():
            clone.setImageData(clipboard.image())
        return clone

    def _restore_clipboard(self):
        backup, self._clipboard_backup = self._clipboard_backup, None
        clipboard = QApplication.clipboard()
        # Se a pessoa já copiou outra coisa, vale o que ela copiou.
        if backup is None or clipboard is None or clipboard.text() != self._copied_text:
            return
        if backup.formats():
            clipboard.setMimeData(backup)
        else:
            clipboard.clear()

    # --- gerar ---------------------------------------------------------------

    def _output_ready(self):
        text = self.workspace.txt_output_path.text().strip()
        return bool(text) and Path(text).is_dir()

    def _show_folder(self):
        self._say(
            self.workspace,
            title=tr("Escolha onde salvar"),
            body=tr("Clique na pasta e diga onde os arquivos prontos vão ficar."),
            targets=lambda: [visible_rect(self.workspace.btn_sel_out, self.workspace)],
        )

    def _check_folder(self, _modal):
        if self._output_ready():
            self._done("generate")

    def _prefer_jpeg(self):
        formats = self.workspace.cbo_export_format
        if formats.currentData() == "png":
            # Nos computadores antigos, o JPEG sai bem mais rápido.
            formats.setCurrentIndex(formats.findData("jpeg"))
        return formats.currentData() == "jpeg"

    def _generation_state(self):
        """"waiting" (ainda não clicou), "running", "failed" ou "finished"."""
        workspace = self.workspace
        if getattr(workspace, "start_time", None) == self._last_start_time:
            return "waiting"
        if getattr(workspace, "_generation_running", False):
            return "running"
        return "failed" if getattr(workspace, "_generation_failed", False) else "finished"

    # --- fim -----------------------------------------------------------------

    def _output_folder(self):
        folder = getattr(self.workspace, "_last_forge_output_dir", None)
        return Path(folder) if folder else None

    def _output_files(self, *suffixes):
        folder = self._output_folder()
        if folder is None or not folder.is_dir():
            return []
        return sorted(path for path in folder.iterdir() if path.suffix.lower() in suffixes)

    @staticmethod
    def _open(path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _generation_time(self):
        seconds = max(0.1, getattr(self.workspace, "_last_generation_duration", 0.1))
        return QLocale(current_locale()).toString(float(seconds), "f", 1)

    def _say_ready(self, *, title, body, tip="", pictures=None, action=None, help_text=""):
        """O fim da fase: o que saiu, e o caminho para as outras."""
        from .catalog import mark_done
        mark_done(self.ID)
        folder = self._output_folder()
        if action is None and folder is not None:
            action, help_text = lambda: self._open(folder), tr("Abrir a pasta")
        pictures = self._output_files(".jpg", ".png") if pictures is None else pictures
        width = min(700, self.workspace.width() - 60) if pictures else None
        self._say(
            self.workspace, width=width, title=title, body=body, tip=tip,
            # A folga dos dois lados do balão é de 18 px.
            extra=CardsReveal(pictures, width - 36) if pictures else None,
            on_next=self._show_phases, next_text=tr("Ver as fases"),
            action=action, help_text=help_text,
        )
        self.coach.bubble.next_button.setFocus()

    def _show_phases(self):
        workspace = self.workspace
        self.finish()
        from .menu import show_tutorial_menu
        QTimer.singleShot(0, workspace, lambda: show_tutorial_menu(workspace))


def start_tutorial(workspace, kind):
    """Começa uma fase, encerrando a que estiver em andamento."""
    current = getattr(workspace, "_active_tutorial", None)
    if current is not None:
        current.finish()
    tutorial = kind(workspace)
    workspace._active_tutorial = tutorial
    tutorial.start()
    return tutorial
