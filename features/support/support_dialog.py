"""Suporte e sugestões: a pessoa escolhe o assunto e segue três passos curtos.

A janela não trava o programa: a pessoa precisa voltar às outras telas para
tirar o print, com os passos ainda à vista.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys

from PySide6.QtCore import QProcess, QRect, QRectF, QTimer, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QDialog, QDialogButtonBox, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)
from shiboken6 import isValid

from core import support
from core.backlight import install_backlight
from core.control_sizes import BUTTON
from core.dialog_buttons import style_action_pair, style_dialog_button_box, style_neutral
from core.i18n import tr
from core.macos import IS_MACOS
from core.resources import action_icon_path, navigation_icon_path
from core.theme_icons import themed_svg_icon
from core.themes import graphite_sheet, keep_fixed_size, sheet_color, theme_manager, themed_style

_STYLE = """
QDialog, QStackedWidget, QWidget#supportPage, QScrollArea#supportArea { background: @surface@; border: none; }
QLabel { background: transparent; color: @text@; }
QLabel#supportTitle { font-size: 21px; font-weight: 700; }
QLabel#supportHint, QLabel#stepText, QLabel#cardText { color: @muted@; font-size: 13px; }
QLabel#cardTitle { font-size: 15px; font-weight: 700; }
QLabel#stepTitle { font-size: 15px; font-weight: 600; }
QLabel#stepNumber { background: @selection@; color: @text@; border-radius: 14px;
    font-size: 14px; font-weight: 700; }
QLabel#stepResult { color: @success@; font-size: 13px; font-weight: 600; }
QLabel#stepResult[failed="true"] { color: @danger@; }
QWidget#supportPage QPushButton { min-height: """ + str(BUTTON - 2) + """px; }
QLabel#key { background: @button@; border: 1px solid @border_strong@; border-bottom-width: 3px;
    border-radius: 6px; padding: 4px 11px; font-size: 13px; font-weight: 600; }
QFrame#mailFields { background: @panel@; border-radius: 7px; }
QFrame#mailFields QLabel#fieldName { color: @muted@; font-size: 12px; }
QFrame#mailFields QLabel#fieldValue { font-size: 13px; }
"""

_COPIED_MS = 1600


@dataclass(frozen=True)
class Subject:
    kind: str
    icon: str
    title: str
    text: str


def subjects():
    return (
        Subject(support.ERROR, "alert", tr("Deu erro, travou ou fechou sozinho"),
                tr("Mostramos onde fica o relatório do erro, para você anexar.")),
        Subject(support.DEFECT, "screenshot", tr("Algo aparece ou funciona errado"),
                tr("Um print da parte com defeito já ajuda muito.")),
        Subject(support.IDEA, "idea", tr("Tenho uma sugestão"),
                tr("Conte sua ideia e mostre a parte que pode melhorar.")),
        Subject(support.CONTACT, "mail", tr("Outro assunto"),
                tr("Dúvidas, elogios ou qualquer outra conversa.")),
    )


def _word_wrapped(text, name):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


def _button(text, clicked, *, primary=False):
    button = QPushButton(text)
    button.setAutoDefault(False)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        style_action_pair([button], [])
        # O contorno do foco, de 2 px, encostava na última letra.
        keep_fixed_size(button, button.width() + 8, button.height())
    else:
        style_neutral(button)
    button.clicked.connect(clicked)
    return button


def _row(*widgets):
    row = QHBoxLayout()
    row.setSpacing(8)
    for widget in widgets:
        row.addWidget(widget)
    row.addStretch(1)
    return row


class SubjectCard(QAbstractButton):
    """A linha inteira é o botão."""

    def __init__(self, entry, parent=None):
        super().__init__(parent)
        self.entry = entry
        self.setObjectName("supportCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(72)
        self.setAccessibleName(entry.title)
        self.setAccessibleDescription(entry.text)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.symbol = themed_svg_icon(action_icon_path(entry.icon))
        self.arrow = themed_svg_icon(navigation_icon_path("chevron-right"), "muted")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(68, 8, 46, 8)
        layout.setSpacing(3)
        layout.addStretch()
        for text, name in ((entry.title, "cardTitle"), (entry.text, "cardText")):
            label = _word_wrapped(text, name)
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(label)
        layout.addStretch()
        self.light = install_backlight(self, radius=11)
        theme_manager().changed.connect(self.update)

    def paintEvent(self, _event):
        state, hovered = self.light.state()
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(QColor(sheet_color("hover" if hovered else "button")))
            painter.setPen(QPen(QColor(sheet_color("accent" if state else "border")), 1.4 if state else 1))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(.7, .7, -.7, -.7), 11, 11)
            middle = self.height() // 2
            self.symbol.paint(painter, QRect(22, middle - 14, 28, 28))
            self.arrow.paint(painter, QRect(self.width() - 34, middle - 9, 18, 18))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)


class SupportDialog(QDialog):
    def __init__(self, parent=None, *, kind=None):
        super().__init__(parent)
        self.kind, self.report_path = None, None
        self._only_kind = kind is not None
        self.setObjectName("supportDialog")
        self.setWindowTitle(tr("Suporte e sugestões"))
        themed_style(self, graphite_sheet(_STYLE))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 20, 22, 16)
        outer.setSpacing(12)
        self.pages = QStackedWidget()
        self.choice_page = self._build_choice()
        self.pages.addWidget(self.choice_page)
        outer.addWidget(self.pages, 1)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close = self.buttons.button(QDialogButtonBox.StandardButton.Close)
        close.setText(tr("Fechar"))
        close.setAutoDefault(False)
        self.back_button = _button(tr("Voltar"), self.show_choice)
        self.back_button.setIcon(themed_svg_icon(navigation_icon_path("chevron-back")))
        self.buttons.rejected.connect(self.reject)
        style_dialog_button_box(self.buttons)
        self.back_button.setFixedHeight(close.height())
        bottom = QHBoxLayout()
        bottom.setContentsMargins(6, 0, 6, 0)
        bottom.addWidget(self.back_button)
        bottom.addStretch(1)
        bottom.addWidget(self.buttons)
        outer.addLayout(bottom)

        self.setMinimumSize(520, 400)
        screen = self.screen().availableGeometry()
        self.resize(min(640, screen.width() - 40), min(575, screen.height() - 60))
        if kind is None:
            self.show_choice()
        else:
            self.show_guide(kind)

    # --- escolha -------------------------------------------------------------

    def _build_choice(self):
        page = QWidget()
        page.setObjectName("supportPage")
        layout = QVBoxLayout(page)
        # A folga deixa a luz dos cartões aparecer inteira.
        layout.setContentsMargins(6, 0, 6, 6)
        layout.setSpacing(10)
        layout.addWidget(_word_wrapped(tr("Sobre o que você quer falar?"), "supportTitle"))
        layout.addWidget(_word_wrapped(
            tr("O programa prepara o e-mail e mostra o que mandar. Nada é enviado sem você ver."), "supportHint"))
        layout.addSpacing(2)
        self.cards = {}
        for entry in subjects():
            card = SubjectCard(entry)
            card.clicked.connect(lambda _checked=False, value=entry.kind: self.show_guide(value))
            self.cards[entry.kind] = card
            layout.addWidget(card, 1)
        return page

    def show_choice(self):
        self.pages.setCurrentWidget(self.choice_page)
        self.back_button.hide()
        self.cards[self.kind or support.ERROR].setFocus()

    # --- passos --------------------------------------------------------------

    def show_guide(self, kind):
        self.kind = kind
        while self.pages.count() > 1:
            old = self.pages.widget(1)
            self.pages.removeWidget(old)
            old.deleteLater()
        page = QWidget()
        page.setObjectName("supportPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(6, 0, 6, 6)
        layout.setSpacing(16)
        entry = next(entry for entry in subjects() if entry.kind == kind)
        layout.addWidget(_word_wrapped(entry.title, "supportTitle"))
        for number, (title, text, controls) in enumerate(self._steps(kind), 1):
            layout.addLayout(self._step(number, title, text, controls))
        if kind == support.ERROR and self.report_path is not None:
            self._report_saved()  # só agora os botões têm a página como pai
        layout.addStretch(1)
        area = QScrollArea()
        area.setObjectName("supportArea")
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(page)
        self.area = area
        self.pages.addWidget(area)
        self.pages.setCurrentWidget(area)
        self.back_button.setVisible(not self._only_kind)
        (self.save_button if kind == support.ERROR else self.mail_button).setFocus()

    def _steps(self, kind):
        if kind == support.ERROR:
            return (
                (tr("Salve o relatório do erro"),
                 tr("É um arquivo com a versão, o sistema e as falhas do programa. "
                    "Não leva nada do que você digitou."), self._report_controls()),
                (tr("Abra o e-mail pronto"),
                 tr("O endereço, o assunto e as perguntas já vêm preenchidos."), self._mail_controls()),
                (tr("Anexe o relatório e envie"),
                 tr("Arraste o arquivo para dentro do e-mail e responda às perguntas."), None),
            )
        if kind == support.CONTACT:
            return (
                (tr("Abra o e-mail pronto"), tr("O endereço e o assunto já vêm preenchidos."),
                 self._mail_controls()),
                (tr("Escreva e envie"), tr("Conte o que precisar, com as suas palavras."), None),
            )
        text = self._print_text()
        if kind == support.DEFECT:
            title = tr("Tire um print da parte com defeito")
        else:
            title = tr("Tire um print da parte que pode melhorar")
            text += " " + tr("Se a ideia não for sobre a tela, pule este passo.")
        return (
            (tr("Abra o e-mail pronto"),
             tr("O endereço, o assunto e as perguntas já vêm preenchidos."), self._mail_controls()),
            (title, text, self._print_keys()),
            (tr("Cole no e-mail e envie"),
             tr("Clique no texto do e-mail e aperte Ctrl+V. Antes de enviar, confira se não aparecem "
                "nomes, notas ou fotos de ninguém."), None),
        )

    def _step(self, number, title, text, controls):
        row = QHBoxLayout()
        row.setSpacing(13)
        mark = QLabel(str(number))
        mark.setObjectName("stepNumber")
        mark.setFixedSize(28, 28)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        column = QVBoxLayout()
        column.setSpacing(5)
        column.addWidget(_word_wrapped(title, "stepTitle"))
        column.addWidget(_word_wrapped(text, "stepText"))
        if controls is not None:
            column.addSpacing(3)
            # Os botões entram direto na página: uma faixa da altura deles
            # cortaria a luz em cima e embaixo.
            if isinstance(controls, QWidget):
                column.addWidget(controls)
            else:
                column.addLayout(controls)
        row.addLayout(column, 1)
        return row

    # --- o relatório do erro -------------------------------------------------

    def _report_controls(self):
        column = QVBoxLayout()
        column.setSpacing(7)
        self.report_result = _word_wrapped("", "stepResult")
        self.report_result.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.report_result.hide()
        self.save_button = _button(tr("Salvar relatório"), self._save_report, primary=True)
        self.show_button = _button(tr("Mostrar o arquivo"), self._show_report)
        self.show_button.hide()
        column.addWidget(self.report_result)
        column.addLayout(_row(self.save_button, self.show_button))
        return column

    def _save_report(self):
        try:
            self.report_path = support.save_error_report()
        except OSError as error:
            self._set_result(tr("Não foi possível salvar o relatório: {erro}").format(
                erro=error.strerror or error), failed=True)
            return
        self._report_saved()
        self.show_button.setFocus()

    def _report_saved(self):
        path = self.report_path
        if path.parent != support.desktop_dir():
            text = tr("Salvo na pasta {pasta}: {arquivo}")
        elif IS_MACOS:
            text = tr("Salvo na Mesa: {arquivo}")
        else:
            text = tr("Salvo na Área de Trabalho: {arquivo}")
        self._set_result(text.format(pasta=path.parent, arquivo=path.name))
        self.save_button.hide()
        self.show_button.show()

    def _set_result(self, text, *, failed=False):
        self.report_result.setProperty("failed", failed)
        self.report_result.style().unpolish(self.report_result)
        self.report_result.style().polish(self.report_result)
        self.report_result.setText(text)
        self.report_result.show()

    def _show_report(self):
        if not self.report_path.exists():
            # A pessoa apagou ou moveu o arquivo: volta a oferecer o botão de salvar.
            self.report_path = None
            self.report_result.hide()
            self.show_button.hide()
            self.save_button.show()
            return
        reveal_file(self.report_path)

    # --- o e-mail ------------------------------------------------------------

    def _mail_controls(self):
        column = QVBoxLayout()
        column.setSpacing(8)
        self.mail_button = _button(
            tr("Abrir meu e-mail"), lambda: self._open(support.mail_url(self.kind, self._screen())), primary=True)
        self.gmail_button = _button(
            tr("Abrir no Gmail"), lambda: self._open(support.gmail_url(self.kind, self._screen())))
        self.other_button = _button(tr("Uso outro e-mail"), self._toggle_fields)
        column.addLayout(_row(self.mail_button, self.gmail_button, self.other_button))
        self.mail_hint = _word_wrapped(
            tr("Se nada abrir, use o Gmail ou o botão {botao}.").format(botao=f"“{tr('Uso outro e-mail')}”"),
            "stepText")
        self.mail_hint.hide()
        column.addWidget(self.mail_hint)

        self.mail_fields = QFrame()
        self.mail_fields.setObjectName("mailFields")
        grid = QGridLayout(self.mail_fields)
        grid.setContentsMargins(12, 9, 9, 9)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        subject = support.subject(self.kind).strip()
        self.copy_buttons = {}
        for row, (name, label, shown, value) in enumerate((
            ("address", tr("Para"), support.SUPPORT_EMAIL, support.SUPPORT_EMAIL),
            ("subject", tr("Assunto"), subject, subject),
            ("body", tr("Mensagem"), tr("O começo do texto, já pronto"), None),
        )):
            caption, content = QLabel(label), QLabel(shown)
            caption.setObjectName("fieldName")
            content.setObjectName("fieldValue")
            content.setWordWrap(True)  # a versão no assunto pode ser comprida: 1.4.4-alpha.1
            if value is not None:
                content.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            copy = _button(tr("Copiar"), lambda _checked=False, key=name, text=value: self._copy(key, text))
            grid.addWidget(caption, row, 0)
            grid.addWidget(content, row, 1)
            grid.addWidget(copy, row, 2)
            self.copy_buttons[name] = copy
        self.mail_fields.hide()
        column.addWidget(self.mail_fields)
        return column

    def _screen(self):
        """O tamanho da tela só interessa quando algo aparece errado nela."""
        if self.kind != support.DEFECT:
            return ""
        screen = self.screen()
        ratio = screen.devicePixelRatio()
        return tr("tela {largura} × {altura}, {escala}%").format(
            largura=round(screen.size().width() * ratio), altura=round(screen.size().height() * ratio),
            escala=round(ratio * 100))

    def _open(self, address):
        opened = QDesktopServices.openUrl(QUrl(address, QUrl.ParsingMode.StrictMode))
        # Nem sempre o sistema avisa que não há programa de e-mail: a dica fica
        # à vista mesmo quando ele diz que abriu.
        self.mail_hint.show()
        if not opened:
            self._show_fields()

    def _toggle_fields(self):
        if self.mail_fields.isVisible():
            self.mail_fields.hide()
        else:
            self._show_fields()

    def _show_fields(self):
        self.mail_fields.show()
        QTimer.singleShot(0, self, self._reveal_fields)

    def _reveal_fields(self):
        if isValid(self.mail_fields):
            self.area.ensureWidgetVisible(self.mail_fields, 0, 12)

    def _copy(self, name, text):
        QApplication.clipboard().setText(text if text is not None else support.body(self.kind, self._screen()))
        button = self.copy_buttons[name]
        button.setFixedWidth(max(button.width(), button.sizeHint().width()))
        button.setText(tr("Copiado"))
        QTimer.singleShot(_COPIED_MS, button, lambda: button.setText(tr("Copiar")))

    # --- o print -------------------------------------------------------------

    @staticmethod
    def _print_text():
        if sys.platform in ("win32", "darwin"):
            return tr("Volte à tela que quer mostrar, aperte estas teclas juntas e arraste em volta da parte.")
        return tr("Volte à tela que quer mostrar, aperte esta tecla e arraste em volta da parte.")

    @staticmethod
    def _print_keys():
        keys = {"win32": ("Windows", "Shift", "S"), "darwin": ("control ⌃", "shift ⇧", "⌘", "4")}.get(
            sys.platform, ("Print Screen",))
        box = QWidget()
        box.setObjectName("supportPage")
        widgets = []
        for key in keys:
            if widgets:
                widgets.append(_word_wrapped("+", "stepText"))
                widgets[-1].setWordWrap(False)
            label = QLabel(key)
            label.setObjectName("key")
            widgets.append(label)
        row = _row(*widgets)
        row.setContentsMargins(0, 0, 0, 0)
        box.setLayout(row)
        return box


def reveal_file(path: Path):
    """Abre a pasta, com o arquivo já marcado onde o sistema permite."""
    command = {"win32": ("explorer.exe", ["/select,", str(path)]),
               "darwin": ("/usr/bin/open", ["-R", str(path)])}.get(sys.platform)
    if command is not None:
        started = QProcess.startDetached(*command)
        if started[0] if isinstance(started, tuple) else started:
            return
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))


def show_support(parent):
    """Reutiliza uma janela só; reaberta, começa de novo pela escolha."""
    dialog = getattr(parent, "_support_dialog", None)
    if dialog is None or not isValid(dialog):
        dialog = parent._support_dialog = SupportDialog(parent)
    elif not dialog.isVisible():
        dialog.show_choice()
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    return dialog


def report_fatal_error():
    """Vai direto aos passos do erro. Roda dentro do aviso de erro fatal."""
    dialog = SupportDialog(kind=support.ERROR)
    dialog.exec()
    dialog.deleteLater()
