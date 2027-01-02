"""O motor das fases 2 em diante: cada fase é uma lista de passos.

Um passo tem uma ou mais partes. Cada parte sabe reconhecer que foi feita, onde
apontar e como fazer pela pessoa. Um passo novo aponta o caminho; um passo
``known``, que já apareceu em outra fase, só diz o objetivo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QGraphicsItem, QInputDialog, QWidget
from shiboken6 import isValid

from core.i18n import tr
from core.starter_templates import TEMPLATES_DIR
from core.text_layout import PLACEHOLDER_PATTERN
from features.spreadsheet.headers import is_block_header, is_quantity_header, is_signature_header, table_column_key

from . import base
from .base import Tutorial
from .coach_marks import visible_rect
from .demos import Checklist

ART = TEMPLATES_DIR / "tutorial"
# Quanto tempo o texto precisa ficar parado para o passo contar como feito.
SETTLE_TICKS = 12
# Até onde a imagem pode ficar da beirada da folha para o tutorial encaixá-la.
COVER_SLACK_MM = 2.5
_PX_PER_MM = 300 / 25.4


@dataclass
class Part:
    done: Callable[[], bool]
    targets: Callable | None = None
    action: Callable | None = None
    label: str = ""
    lit: Callable | None = None
    menu: Callable | None = None    # (menu, opção) para contornar dentro do menu
    hint: Callable | None = None    # texto que muda com o que a pessoa faz
    settle: Callable | None = None  # só conta depois que este valor parar de mudar


@dataclass
class Step:
    id: str
    title: str
    body: str = ""
    parts: tuple = ()
    tip: str = ""
    known: bool = False
    host: str = "editor"  # "editor", "workspace" ou "dialog"
    before: Callable | None = None
    after: Callable | None = None
    watch: Callable | None = None   # confere outras janelas a cada batida
    needs: tuple = ()               # objetos que precisam existir
    extra: Callable | None = None
    praise: str = ""
    wait: str = ""                  # depois de feito, espera a pessoa continuar
    output: bool = False            # precisa da pasta de saída
    reopen: str = ""                # passo que abre a janela, se ela for fechada
    closes: bool = False            # o passo que fecha a janela
    page: str = ""                  # página do modelo em que o passo acontece
    lit: Callable | None = None


class Phase(Tutorial):
    """Uma fase feita de passos declarados em ``build``."""

    MATERIALS = ()  # arquivos que a pessoa vai escolher

    def __init__(self, workspace):
        super().__init__(workspace)
        self.roles = {}      # papel do objeto -> número da camada
        self._made_in = {}   # papel -> passo em que ele nasceu
        self._kinds = {}     # papel -> tipo do objeto
        self.fields = self.field_names()
        self.rows = ()
        self._flags = []
        self._entered = False
        self._waiting = False
        self._strayed = False
        self._closing = False
        self._settled = {}
        self._extra = None
        self._folder = None
        self._framed = set()  # imagens de fundo já ajustadas à folha
        self.steps = {step.id: step for step in self.build()}
        self.order = list(self.steps)

    # --- o que cada fase define ----------------------------------------------

    def field_names(self):
        """Nome de cada campo no idioma da pessoa."""
        return {"nome": tr("nome")}

    def build(self):
        raise NotImplementedError

    def welcome(self):
        """(título, texto) do começo."""
        raise NotImplementedError

    def ready(self):
        """Argumentos do balão do fim."""
        raise NotImplementedError

    # --- andamento -----------------------------------------------------------

    @property
    def AFTER_BLANK(self):
        return self._after("new_model")

    @property
    def AFTER_SAVE(self):
        return self._after("save")

    def _after(self, stage):
        index = self.order.index(stage) + 1
        return self.order[index] if index < len(self.order) else "ready"

    def _progress(self):
        stage = {"model_type": "new_model", "blank": "new_model", "folder": "generate"}.get(self.stage, self.stage)
        return (self.order.index(stage), len(self.order)) if stage in self.order else None

    def _show_welcome(self):
        title, body = self.welcome()
        self._say_welcome(title, body, self.order[0])

    def _show_ready(self):
        self._say_ready(**self.ready())

    def _go(self, stage):
        step = self.steps.get(stage)
        if step is None or self._finished:
            super()._go(stage)
            return
        if step.output and not self._output_ready():
            super()._go("folder")
            return
        self.stage = stage
        self._praising = self._revealed = self._waiting = self._entered = self._closing = False
        self._settled = {}
        if step.host == "workspace" and not self.workspace.isVisible():
            # A janela principal reaparece logo depois de o editor fechar.
            QTimer.singleShot(base.TICK_MS, self, lambda: self.stage == stage and self._go(stage))
            return
        if step.host == "editor" and self.editor is None:
            self.finish()
            return
        if step.host == "dialog" and not self._dialog_open():
            self._go(step.reopen)
            return
        self._entered = True
        if step.before is not None:
            step.before()
        self._extra = None
        labels = [part.label for part in step.parts]
        self._flags = [False] * len(step.parts)
        if step.extra is not None:
            self._extra = step.extra()
        elif len(labels) > 1 and all(labels):
            self._extra = Checklist(labels)
        self._render()

    def _host(self, step):
        return {"editor": self.editor, "workspace": self.workspace, "dialog": self.dialog}[step.host]

    def _current(self):
        """A primeira parte que ainda falta."""
        parts = self.steps[self.stage].parts
        index = next((i for i, done in enumerate(self._flags) if not done), None)
        return parts[index] if index is not None else (parts[-1] if parts else None)

    def _render(self):
        step, part = self.steps[self.stage], self._current()
        if isinstance(self._extra, Checklist) and isValid(self._extra):
            self._extra.set_done(self._flags)
        lit = (part.lit if part is not None else None) or step.lit or self._usual_view(step)
        self._say(
            self._host(step), known=step.known, title=step.title, body=self._body(step, part), tip=step.tip,
            targets=part.targets if part is not None else None, lit=lit,
            action=part.action if part is not None else None, extra=self._extra,
            on_next=None if step.parts else (lambda: self._leave(step)),
        )

    def _usual_view(self, step):
        """O que o balão evita cobrir em cada janela."""
        if step.host == "editor":
            def view():
                # Antes do "Mostrar onde", o balão também não cobre o painel de texto.
                quiet = step.known and not self._revealed
                return [self._paper_rect(), *([self._at(self.editor._text_section)] if quiet else [])]
            return view
        if step.host == "workspace":
            return lambda: [visible_rect(self.workspace.preview_panel, self.workspace, 0)]
        if step.host == "dialog" and hasattr(self.dialog, "tiling_panel"):
            return lambda: [self._at(self.dialog.tiling_panel.preview)]
        return None

    @staticmethod
    def _body(step, part):
        text = part.hint() if part is not None and part.hint is not None else ""
        return text or step.body

    def _dialog_open(self):
        return self.dialog is not None and isValid(self.dialog) and self.dialog.isVisible()

    def _check(self, modal):
        step = self.steps.get(self.stage)
        if step is None:
            super()._check(modal)
            return
        if not self._entered:
            return
        if step.watch is not None:
            step.watch(modal)
            if self._finished or self.stage != step.id:
                return
        if step.host == "dialog" and not self._dialog_open():
            # A conferida pode cair entre o OK e a gravação da escolha. Concluir ali mandava
            # abrir de novo uma janela já confirmada; na seguinte, o programa já gravou.
            if self._closing:
                self._dialog_closed(step)
            self._closing = not self._closing
            return
        if step.host == "editor" and (self.editor is None or not self._still_there(step)):
            return
        if step.host == "editor" and self._on_another_page(step):
            return
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            return  # no meio de um arraste, nada ainda está decidido
        part = self._current()
        if part is not None and part.menu is not None and self._hidden is None and not self._waiting:
            self._point_in_menu(*part.menu())
        if (modal is not None and modal is not self._host(step)) or self._waiting or not step.parts:
            return
        flags = [self._part_done(index, item) for index, item in enumerate(step.parts)]
        if flags != self._flags:
            self._flags = flags
            if not all(flags):
                self._stop_menu_spotlight()
                self._revealed = False
                self._render()
        if all(flags):
            self._complete(step)
        elif part.hint is not None:
            self._change_body(self._body(step, self._current()))

    def _part_done(self, index, part):
        if not part.done():
            self._settled.pop(index, None)
            return False
        if part.settle is None or (self._flags and self._flags[index]):
            return True
        value = part.settle()
        previous, ticks = self._settled.get(index, (None, 0))
        self._settled[index] = (value, ticks + 1 if value == previous else 0)
        return self._settled[index][1] >= SETTLE_TICKS

    def _complete(self, step):
        self._stop_menu_spotlight()
        if isinstance(self._extra, Checklist) and isValid(self._extra):
            self._extra.set_done(self._flags)
        if step.wait:
            self._waiting = True
            self._hidden = None
            self._on_next = lambda: self._leave(step)
            self.coach.bubble.set_texts(title=step.praise or tr("Isso!"), done=True,
                                        body=step.wait, next_text=tr("Continuar"))
            return
        if step.after is not None:
            step.after()
        self._done(self._after(step.id), step.praise)

    def _leave(self, step):
        if step.after is not None:
            step.after()
        self._go(self._after(step.id))

    def _on_another_page(self, step):
        """O passo espera a pessoa voltar para a página dele."""
        strayed = bool(step.page) and self.editor._active_page_id != step.page
        if strayed != self._strayed and not self._waiting:
            self._strayed = strayed
            if not strayed:
                self._render()
        if strayed:
            self._change_body(tr("Este passo é em outra página: volte para ela nos botões embaixo da folha."))
        return strayed

    def _still_there(self, step):
        """Volta ao passo que criou um objeto que foi apagado."""
        for role in step.needs:
            if self._item(role) is None:
                self.roles.pop(role, None)
                self._go(self._made_in.get(role, self.order[1]))
                return False
        return True

    def _dialog_closed(self, step):
        """Fecharam a janela: já estava tudo pronto ou é preciso abri-la de novo?"""
        self.dialog = None
        self._drop_coach()
        last = step
        while not last.closes:
            last = self.steps[self._after(last.id)]
        self._go(self._after(last.id) if all(part.done() for part in last.parts) else step.reopen)

    # --- apontar -------------------------------------------------------------

    def _at(self, widget, margin=5):
        host = self._host(self.steps[self.stage])
        return visible_rect(widget, host, margin)

    def _scene_at(self, rect):
        return self._view_rect(rect).adjusted(-4, -4, 4, 4)

    def _item_at(self, role):
        item = self._item(role)
        return QRect() if item is None else self._scene_at(item.mapToScene(item.rect()).boundingRect())

    def _area(self, share):
        """Um pedaço da folha: (esquerda, topo, largura, altura) em partes dela."""
        page = self.editor._document_rect
        left, top, width, height = share
        return QRectF(page.left() + page.width() * left, page.top() + page.height() * top,
                      page.width() * width, page.height() * height)

    # --- objetos -------------------------------------------------------------

    def _item(self, role):
        """O objeto com este papel, procurado de novo a cada vez.

        Desfazer e refazer recriam os objetos, mas o número da camada fica. O
        número de um objeto apagado volta a ser usado, até pelas alças da
        seleção: por isso, o tipo também precisa ser o mesmo.
        """
        number, kind = self.roles.get(role), self._kinds.get(role)
        if number is None or self.editor is None:
            return None
        return next((item for item in self.editor.scene.items()
                     if type(item) is kind and item.layer_id == number), None)

    def _claim(self, role, wanted):
        """Dá um papel ao objeto novo que a pessoa acabou de criar."""
        item = self._item(role)
        if item is not None:
            return item, False
        taken = set(self.roles.values())
        found = [item for item in self.editor.scene.items() if wanted(item)]
        if any(item.layer_id is None for item in found):
            self.editor.refresh_layer_list()  # é a lista que numera as camadas
        found = [item for item in found if item.layer_id not in taken]
        if not found:
            return None, False
        item = max(found, key=lambda value: value.zValue())
        self._name(role, item)
        return item, True

    def _name(self, role, item):
        self.roles[role], self._kinds[role] = item.layer_id, type(item)
        self._made_in[role] = self.stage

    def _select(self, role):
        item = self._item(role)
        if item is None or self.editor._mask_edit_session:
            return
        self.editor.canvas_edit.finish()
        if self.editor.scene.selectedItems() != [item]:
            self.editor.scene.clearSelection()
            item.setSelected(True)

    def _selected(self, role):
        item = self._item(role)
        return item is not None and item.isSelected()

    def _refresh_panel(self, role):
        """O painel da direita só relê o objeto quando a seleção muda."""
        self.editor.scene.clearSelection()
        self._select(role)

    def _control(self, name):
        """Um controle do editor, pelo nome dele."""
        return self.editor.findChild(QWidget, name)

    @staticmethod
    def editor_class():
        from features.editor.editor_window import EditorWindow
        return EditorWindow

    def _changed(self):
        self.editor.refresh_layer_list()
        self.editor.save_snapshot()

    # --- arquivos do tutorial ------------------------------------------------

    def _watch_editor(self, editor):
        super()._watch_editor(editor)
        editor.start_folder = str(self.folder())

    def folder(self):
        """A pasta com os arquivos desta fase, onde a pessoa vai escolhê-los."""
        if self._folder is None:
            from .materials import tutorial_folder
            self._folder = tutorial_folder(self.ID, self.MATERIALS)
        return self._folder

    # --- partes que se repetem -----------------------------------------------

    def image_part(self, role, file, label="", placed=None):
        """Botão Imagens e a escolha do arquivo."""
        others = {Path(name).name for name in self.MATERIALS} - {Path(file).name}

        def wanted(item):
            return (self.editor._is_mask_image(item)
                    and Path(str(item._original_path)).name not in others)

        def done():
            item, new = self._claim(role, wanted)
            if new and placed is not None:
                placed(item)
            return item is not None
        return Part(
            done=done, label=label,
            targets=lambda: [self._at(self.editor.btn_add_img)],
            action=lambda: self.editor.add_image_file(str(self.folder() / Path(file).name)),
        )

    def _show_whole(self, image):
        """A arte chega maior que a folha: afasta a vista até as alças aparecerem."""
        role = next(role for role, number in self.roles.items() if number == image.layer_id)
        self._framed.discard(role)
        self._select(role)
        self.editor._zoom_to_fit()

    def cover_part(self, role, label="", hint=None):
        """Ajustar a imagem às beiradas da folha; perto delas, ela encaixa.

        Não basta cobrir a folha, porque as artes do tutorial são maiores que ela:
        a pessoa aprende a diminuir a imagem, e não a esticar uma pequena.
        """
        def done():
            image = self._item(role)
            if image is None or isinstance(image.parentItem(), QGraphicsItem):
                return False
            page = self.editor._document_rect
            rect = image.mapToScene(image.rect()).boundingRect()
            slack = COVER_SLACK_MM * _PX_PER_MM
            if not rect.adjusted(-slack, -slack, slack, slack).contains(page):
                return False
            # Uma das medidas basta: a foto da pessoa pode ter outra proporção.
            spare = min(rect.width() - page.width(), rect.height() - page.height())
            if spare > 2 * slack:
                return False
            if spare > 1 or not rect.adjusted(-0.01, -0.01, 0.01, 0.01).contains(page):
                self._fit_to_page(image)
                self._changed()
            if role not in self._framed:
                self._framed.add(role)
                self.editor._zoom_to_fit()
            return True

        def fit():
            image = self._item(role)
            if image is not None:
                self._fit_to_page(image)
                self._changed()

        def text():
            image = self._item(role)
            if image is not None and not image.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable:
                return tr("Ela já está trancada: abra o cadeado para poder ajustar.")
            return hint or ""
        return Part(done=done, label=label, action=fit, hint=text,
                    targets=lambda: [self._item_at(role)],
                    lit=lambda: [self._paper_rect().united(self._item_at(role))])

    def lock_part(self, role, label=""):
        def done():
            item = self._item(role)
            return item is not None and not item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable

        def button():
            return self._row_lock(self._item(role))
        return Part(
            done=done, label=label,
            targets=lambda: [self._at(button())],
            lit=lambda: [self._at(self.editor.layer_list), self._paper_rect()],
            action=lambda: button() is not None and button().click(),
        )

    def background_step(self, file, title, *, step_id="background", page="", lock=True):
        """O fundo inteiro num passo só: a pessoa já fez cada parte antes.

        Sem ``lock``, a imagem fica solta: uma camada trancada não muda de lugar na lista.
        """
        parts = [self.image_part("background", file, tr("Colocar a imagem"), placed=self._show_whole),
                 self.cover_part("background", tr("Ajustar à folha"),
                                 hint=tr("Puxe os cantos da imagem até a beirada da folha."))]
        if lock:
            parts.append(self.lock_part("background", tr("Trancar no cadeado")))
        return Step(
            step_id, title, tr("O arquivo se chama {arquivo}.").format(arquivo=Path(file).name), known=True, page=page,
            parts=tuple(parts),
        )

    def shape_part(self, role, kind, area, label="", hint=None):
        """Escolher a forma em Elementos e desenhá-la arrastando na folha."""
        from features.editor.canvas_items import RectangleItem
        kinds = ("ellipse", "circle") if kind == "ellipse" else (kind,)
        index = {"rectangle": 0, "ellipse": 1, "line": 2}[kind]

        def wanted(item):
            return (isinstance(item, RectangleItem) and item.shape_type in kinds
                    and not getattr(item, "is_document_background", False))

        def targets():
            if self.editor.shape_drawing.kind:
                return [self._scene_at(self._area(area))]
            return [self._at(self.editor.btn_elements)]

        def text():
            if self.editor.shape_drawing.kind and hint:
                return hint
            return ""

        def draw():
            self.editor.shape_drawing.cancel()
            rect = self._area(area)
            self.editor.shape_drawing.add_shape(kind, rect.topLeft(), rect.bottomRight())
        menu = self.editor_menu(lambda: self.editor.btn_elements, index)
        return Part(done=lambda: self._claim(role, wanted)[0] is not None, label=label,
                    targets=targets, lit=lambda: [self._paper_rect()], hint=text, action=draw, menu=menu)

    def photo_part(self, role, label=""):
        """Ligar "Usar imagem variável" na forma: cada linha traz a sua foto."""
        def done():
            shape = self._item(role)
            field = shape.dynamic_image_field if shape is not None else ""
            if field:
                self.fields["foto"] = field
            return bool(field)

        def switch():
            self._select(role)
            if not self._item(role).dynamic_image_field:
                self._control("dynamicImageEnabled").click()

        def text():
            if self._selected(role):
                return tr("Com o círculo selecionado, clique em Usar imagem variável.")
            return tr("Clique no círculo para selecioná-lo.")

        def targets():
            # A opção só aparece no painel com o círculo selecionado.
            return [self._at(self._control("dynamicImageEnabled")) if self._selected(role) else self._item_at(role)]
        return Part(done=done, label=label, targets=targets, lit=lambda: [self._paper_rect()], action=switch, hint=text)

    @staticmethod
    def editor_menu(button, index):
        """Contorna a opção ``index`` do menu do botão, quando ele abrir."""
        def current():
            menu = button().menu()
            actions = [action for action in menu.actions() if not action.isSeparator()] if menu is not None else []
            return menu, actions[index] if index < len(actions) else None
        return current

    # --- texto ---------------------------------------------------------------

    def local(self, text):
        """Troca cada ``{campo}`` do texto pelo nome dele no idioma da pessoa."""
        for key, name in self.fields.items():
            text = text.replace("{" + key + "}", "{" + name + "}")
        return text

    def _boxes(self):
        from features.editor.canvas_items import DesignerBox
        return [item for item in self.editor.scene.items() if isinstance(item, DesignerBox)]

    def _text_fields(self):
        """Os campos escritos nos textos, sem o do texto de exemplo."""
        found = []
        for box in self._boxes():
            for name in re.findall(PLACEHOLDER_PATTERN, box.text_item.toPlainText()):
                if name != "campo" and name not in found:
                    found.append(name)
        return found

    def _typed(self):
        return tuple(sorted(box.text_item.toPlainText() for box in self._boxes()))

    def text_part(self, role, text, area, *, count, label="", size=16, color="#000000", align="center",
                  vertical="center", bold=False, prompt=None):
        """Caixa de texto que já nasce no lugar certo: falta escrever.

        ``count`` é quantos campos os textos da folha precisam ter ao fim dela.
        Zero é um texto sem campo: basta a pessoa escrever alguma coisa.
        """
        text = self.local(text)

        def prepare(box):
            self._dress(box, area() if callable(area) else self._area(area), size, color, align, vertical, bold)
            self.editor.canvas_edit.begin(box)
            cursor = box.text_item.textCursor()
            cursor.select(QTextCursor.SelectionType.Document)
            box.text_item.setTextCursor(cursor)

        def done():
            from features.editor.canvas_items import DesignerBox
            box, new = self._claim(role, lambda item: isinstance(item, DesignerBox))
            if new:
                prepare(box)
            if not count:
                typed = box.text_item.toPlainText().strip() if box is not None else ""
                return len(typed) > 2 and "{" not in typed
            return len(self._text_fields()) >= count

        def targets():
            return [self._item_at(role) if self._item(role) is not None else self._at(self.editor.btn_add)]

        def write():
            from features.editor.canvas_items import DesignerBox
            if self._item(role) is None:
                self.editor.btn_add.click()
                box, _new = self._claim(role, lambda item: isinstance(item, DesignerBox))
                prepare(box)
            self._write(self._item(role), text)

        def hint():
            if self._item(role) is not None:
                box = self.editor.canvas_edit.box
                if box is None:
                    return tr("Dê dois cliques no texto para voltar a escrever.")
                if prompt is not None:
                    return prompt()
                return tr("Escreva: {texto}").format(texto=" ".join(text.split("\n")))
            return ""
        return Part(done=done, label=label, targets=targets, lit=lambda: [self._paper_rect()],
                    action=write, hint=hint, settle=self._typed)

    def _dress(self, box, rect, size, color, align, vertical, bold):
        """Tamanho, lugar e aparência de uma caixa que acabou de nascer."""
        box.setRect(0, 0, rect.width(), rect.height())
        box.setPos(rect.topLeft())
        box.state.font_size = size
        box.state.align, box.state.vertical_align = align, vertical
        box.state.font_color = color
        box.apply_state()
        self.editor.canvas_edit.begin(box)
        cursor = QTextCursor(box.text_item.document())
        cursor.select(QTextCursor.SelectionType.Document)
        look = QTextCharFormat()
        look.setForeground(QColor(color))
        look.setFontWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
        cursor.mergeCharFormat(look)
        self.editor.canvas_edit.checkpoint()

    def _write(self, box, text):
        if box is None:
            return
        self.editor.canvas_edit.begin(box)
        cursor = QTextCursor(box.text_item.document())
        cursor.select(QTextCursor.SelectionType.Document)
        first, *others = text.split("\n")
        cursor.insertText(first)
        for line in others:
            cursor.insertBlock()
            cursor.insertText(line)
        box.text_item.setTextCursor(cursor)
        self.editor.canvas_edit.checkpoint()

    def finish_text(self):
        self.editor.canvas_edit.finish()
        self.editor.sync_placeholders_list()

    # --- tamanho do documento ------------------------------------------------

    def size_step(self, width, height, title, body, *, preset="", known=False, tip="", praise=""):
        """O tamanho da folha, escolhido na lista (``preset``) ou digitado."""
        def controls():
            editor = self.editor
            return editor.spin_phys_w, editor.spin_phys_h

        def done():
            return all(abs(control.value() - wanted) < 0.05
                       for control, wanted in zip(controls(), (width, height)))

        def turned():
            wide, tall = (control.value() for control in controls())
            return abs(wide - height) < 0.05 and abs(tall - width) < 0.05

        def targets():
            sizes = self.editor.document_size_controls
            if turned():
                return [self._at(sizes.landscape if width > height else sizes.portrait)]
            if preset:
                return [self._at(sizes.combo)]
            return [self._at(control) for control in controls()]

        def text():
            if turned():
                return tr("Falta virar a folha: clique no botão da folha deitada.") if width > height else tr(
                    "Falta virar a folha: clique no botão da folha em pé.")
            return ""

        def apply():
            self.editor.document_size_controls.apply(preset or "custom", width, height)

        def after():
            self.editor._zoom_to_fit()
        return Step("size", title, body, tip=tip, praise=praise, known=known, after=after,
                    before=lambda: self._reveal(self.editor.document_size_controls),
                    parts=(Part(done=done, targets=targets, action=apply, hint=text, settle=done),))

    # --- começo e fim --------------------------------------------------------

    def new_model_step(self, title, body=""):
        return Step(
            "new_model", title, body or tr("Escolha o tipo e comece em branco, como antes."),
            known=True, host="workspace", watch=self._check_new_model,
            parts=(Part(done=lambda: False, targets=self._new_model_rects,
                        lit=lambda: self._open_menu_rects() if self._hidden is None else [
                            visible_rect(self.workspace.preview_panel, self.workspace, 0)],
                        action=self.workspace._new_model_action.trigger),),
        )

    def save_step(self, title=None, body=None, *, tip="", known=True):
        def before():
            self.model_name = self.model_name or self._free_model_name()
            self.finish_text()

        def after_saving():
            return False  # quem segue é o fechamento do editor
        return Step(
            "save", title or tr("Salve o modelo"),
            body or tr("Confirme o nome e depois encerre a edição."), known=known, tip=tip,
            before=before, watch=self._check_save,
            parts=(Part(done=after_saving, targets=lambda: [self._at(self.editor.btn_save)],
                        action=lambda: self.editor.btn_save.click()),),
        )

    # --- tabela de dados -----------------------------------------------------

    def _match_fields(self):
        """Liga cada campo da fase à coluna da tabela, mesmo com outro nome."""
        table = self._table()
        headers = [table.horizontalHeaderItem(column) for column in range(table.columnCount())]
        names = [table_column_key(header) for header in headers
                 if header is not None and not is_quantity_header(header.text())
                 and not is_signature_header(header) and not is_block_header(header)]
        spare = [name for name in names if name not in self.fields.values()]
        for key, name in self.fields.items():
            if self._column(name) < 0 and spare:
                self.fields[key] = spare.pop(0)

    def _paste_grid(self):
        """As linhas na ordem em que as colunas aparecem, e a primeira coluna."""
        table = self._table()
        header = table.horizontalHeader()
        places = {}
        for key, name in self.fields.items():
            column = self._column(name)
            if column >= 0:
                places[header.visualIndex(column)] = key
        if not places:
            return "", -1
        first, last = min(places), max(places)
        text = "\n".join("\t".join(str(row.get(places.get(place), "")) for place in range(first, last + 1))
                         for row in self.rows)
        return text, header.logicalIndex(first)

    def _copy_rows(self):
        text, _column = self._paste_grid()
        if text:
            self._copy(text)

    def _paste_rows(self):
        text, column = self._paste_grid()
        if column < 0:
            return
        self._copy(text)
        table = self._table()
        table.setCurrentCell(0, column)
        table._paste_from_clipboard()

    def choose_photos(self):
        """Usa as fotos da fase do crachá, que a pessoa já sabe escolher."""
        from .materials import tutorial_folder
        from .people import PHOTOS
        folder = tutorial_folder("cracha", tuple(f"fotos/{name}" for name in PHOTOS)) / "fotos"
        self.workspace._apply_dynamic_image_directory(str(folder))

    def paste_step(self, rows, title, body, *, tip="", known=True, main="nome", step_id="paste", before=None):
        """Colar uma lista pronta na primeira célula."""
        self.rows = rows
        prepare = before

        def before():
            if prepare is not None:
                prepare()
            self._open_table_panel()
            self._match_fields()
            self._copied = False
            self._copy_rows()
            table, (_text, column) = self._table(), self._paste_grid()
            if column >= 0 and table.rowCount():
                table.scrollTo(table.model().index(0, column))

        def done():
            if not self._copied:
                self._copy_rows()
            return len(self._filled_rows(self.fields[main])) >= 2

        def first_cell():
            table, (_text, column) = self._table(), self._paste_grid()
            if column < 0:
                return []
            return [self._cells_rect([0], table_column_key(table.horizontalHeaderItem(column)))]
        return Step(step_id, title, body, tip=tip, known=known, host="workspace", before=before,
                    after=self._restore_clipboard, needs=(),
                    parts=(Part(done=done, targets=first_cell, action=self._paste_rows),))

    def preview_step(self, title, body, *, known=True, praise=""):
        """Clicar em outra linha e ver o cartão dela."""
        def before():
            self._start_row = self._table().currentRow()

        def others():
            return [row for row in self._filled_rows(self.fields["nome"]) if row != self._start_row]

        def choose():
            rows = others()
            self._table().setCurrentCell(rows[0] if rows else 0, max(0, self._column(self.fields["nome"])))
        return Step("preview", title, body, known=known, host="workspace", before=before, praise=praise,
                    parts=(Part(done=lambda: self._table().currentRow() not in (-1, self._start_row),
                                targets=lambda: [self._cells_rect(others(), self.fields["nome"])],
                                lit=lambda: [visible_rect(self.workspace.preview_panel, self.workspace, 0)],
                                action=choose),))

    # --- gerar ---------------------------------------------------------------

    def format_part(self, wanted, label=""):
        formats = self.workspace.cbo_export_format
        return Part(done=lambda: formats.currentData() == wanted, label=label,
                    targets=lambda: [self._at(formats)],
                    action=lambda: formats.setCurrentIndex(formats.findData(wanted)))

    def generate_step(self, title, body, *, wanted="", format_label="", known=True, tip=""):
        def before():
            self._last_start_time = getattr(self.workspace, "start_time", None)
            if not wanted:
                self._prefer_jpeg()

        def done():
            state = self._generation_state()
            if state == "failed":
                # O programa já mostrou o motivo: é só tentar de novo.
                self._last_start_time = getattr(self.workspace, "start_time", None)
            return state == "finished"
        press = Part(done=done, label=tr("Gerar o material"),
                     targets=lambda: [self._at(self.workspace.btn_generate_cards)],
                     action=self.workspace.btn_generate_cards.click)
        parts = (self.format_part(wanted, format_label), press) if wanted else (press,)
        return Step("generate", title, body, known=known, host="workspace", before=before, output=True,
                    tip=tip, parts=parts)

    def drawn_cards(self, limit=10):
        """Os cartões desenhados de novo, para mostrar o que saiu em PDF."""
        workspace = self.workspace
        renderer = workspace._preview_renderers[0].fork()
        rows = self._filled_rows(self.fields["nome"])[:limit]
        return [lambda row=row: renderer.render_preview_image(
                    row_rich=workspace._get_row_data_rich(row), max_side=380) for row in rows]


class ConfigSteps:
    """Passos dentro da janela Configurar saída, a partir do menu Arquivo."""

    def output_step(self, title, body, *, known=False):
        workspace = self.workspace

        def rects():
            menu, bar = workspace._model_menu, workspace.menuBar()
            if menu.isVisible():
                return self._menu_item_rects(workspace, menu, workspace._output_config_action)
            if bar.isNativeMenuBar():
                return []
            place = bar.actionGeometry(menu.menuAction())
            return [QRect(bar.mapTo(workspace, place.topLeft()), place.size()).adjusted(-2, -1, 2, 1)]

        def watch(modal):
            from features.generator.export_dialog import ConfigDialog
            if self._hidden is None:
                self._point_in_menu(workspace._model_menu, workspace._output_config_action)
            if isinstance(modal, ConfigDialog):
                self._stop_menu_spotlight()
                self.dialog = modal
                self._go(self._after("output"))
        return Step("output", title, body, known=known, host="workspace", watch=watch,
                    parts=(Part(done=lambda: False, targets=rects,
                                lit=lambda: self._open_menu_rects() if self._hidden is None else [
                                    visible_rect(workspace.preview_panel, workspace, 0)],
                                action=workspace._output_config_action.trigger),))

    def name_preset(self, name):
        """Sugere o nome da predefinição, para a pessoa só confirmar."""
        def watch(modal):
            if isinstance(modal, QInputDialog) and modal is not self._answered_dialog:
                self._answered_dialog = modal
                if modal.textValue() in ("", tr("Personalizada")):
                    modal.setTextValue(name)
        return watch

    def confirm_part(self, saved):
        """O OK da janela; ``saved`` diz se a escolha ficou no modelo."""
        def button():
            return self.dialog.buttonBox.button(QDialogButtonBox.StandardButton.Ok)
        return Part(done=lambda: not self._dialog_open() and saved(), label=tr("Clicar em OK"),
                    targets=lambda: [self._at(button())], action=lambda: button().click())
