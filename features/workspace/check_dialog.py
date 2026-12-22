"""Janela "Conferir antes de gerar": lista o que sairia errado e leva até a linha.

A conferência roda aos poucos na thread da interface, em fatias curtas: a
janela continua respondendo mesmo com milhares de linhas num computador antigo.
Nada é gravado em disco.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem, QProgressBar,
    QVBoxLayout,
)

from core.dialog_buttons import style_dialog_button_box, style_form
from core.i18n import tr
from core.resources import action_icon_path, state_icon_path
from core.theme_icons import themed_svg_icon
from features.generator.model_check import ERROR, HINT, WARNING

SLICE_SECONDS = .03

_SHEET = """
QLabel#checkVerdict { font-size: 15px; font-weight: 600; }
QLabel#checkHint { color: @muted@; font-size: 12px; }
QListWidget { background: @field@; color: @text@; border: 1px solid @border@; border-radius: 6px;
    font-size: 13px; outline: none; }
QListWidget::item { padding: 9px 10px; border-bottom: 1px solid @border@; }
QListWidget::item:hover { background: @hover@; }
QListWidget::item:selected { background: @selection@; color: @text@; }
QProgressBar { background: @field@; border: 1px solid @border@; border-radius: 5px; height: 10px; }
QProgressBar::chunk { background: @accent@; border-radius: 4px; }
"""
_SHEET_GRAPHITE = "QProgressBar::chunk { background: #D3A64F; }"


def run_slice(steps, seconds=SLICE_SECONDS):
    """Avança a conferência por um instante; devolve o andamento, ou None no fim."""
    limit = time.monotonic() + seconds
    progress = None
    while time.monotonic() < limit:
        progress = next(steps, None)
        if progress is None:
            return None
    return progress


class CheckDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.workspace = window
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(tr("Conferir antes de gerar"))
        self.resize(620, 520)
        self._check = self._steps = None
        self.report = None
        self._visited: dict[int, int] = {}
        self._last_visit = 0.0

        layout = QVBoxLayout(self)
        style_form(self, action_icon_path("confirm"), 460, extra=_SHEET, graphite=_SHEET_GRAPHITE)
        self.lbl_verdict = QLabel()
        self.lbl_verdict.setObjectName("checkVerdict")
        self.lbl_verdict.setWordWrap(True)
        layout.addWidget(self.lbl_verdict)
        self.lbl_hint = QLabel()
        self.lbl_hint.setObjectName("checkHint")
        self.lbl_hint.setWordWrap(True)
        layout.addWidget(self.lbl_hint)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        self.problems = QListWidget()
        self.problems.setWordWrap(True)
        self.problems.setIconSize(QSize(18, 18))
        self.problems.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.problems.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.problems.itemClicked.connect(self._go_to)
        self.problems.itemActivated.connect(self._go_to)
        layout.addWidget(self.problems, 1)

        # Botões padrão do Qt: o estilo comum dos rodapés só alcança estes.
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Close)
        self.btn_again = buttons.button(QDialogButtonBox.StandardButton.Apply)
        self.btn_again.setText(tr("Conferir de novo"))
        self.btn_again.clicked.connect(self.start)
        self.btn_close = buttons.button(QDialogButtonBox.StandardButton.Close)
        self.btn_close.setText(tr("Fechar"))
        self.btn_close.clicked.connect(self.close)
        style_dialog_button_box(buttons)
        layout.addWidget(buttons)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._advance)
        # O resultado é do modelo que estava aberto: com outro, não vale mais.
        window.preview_panel.cbo_models.currentIndexChanged.connect(self.close)

    # -- conferência ----------------------------------------------------------

    def start(self):
        self._timer.stop()
        self.report = None
        self._visited.clear()
        self.problems.clear()
        self.problems.hide()
        self.btn_again.setEnabled(False)
        self.lbl_hint.clear()
        self.progress.setRange(0, 0)
        self.progress.show()
        self.lbl_verdict.setText(tr("Conferindo…"))
        try:
            self._check = self.workspace.create_model_check()
        except Exception as error:  # noqa: BLE001 - um modelo inesperado não derruba a janela
            self._failed(error)
            return
        self._steps = self._check.steps()
        self._timer.start(0)

    def _advance(self):
        try:
            progress = run_slice(self._steps)
        except Exception as error:  # noqa: BLE001
            self._failed(error)
            return
        if progress is not None:
            done, total = progress
            self.progress.setRange(0, max(1, total))
            self.progress.setValue(done)
            self._timer.start(0)
            return
        self._show(self._check.report(), len(self._check.rows))
        self._check = self._steps = None  # não segura os dados da tabela na memória

    def _failed(self, error):
        self._check = self._steps = None
        self.progress.hide()
        self.btn_again.setEnabled(True)
        self.lbl_verdict.setText(tr("Não foi possível conferir este modelo."))
        self.lbl_hint.setText(str(error))

    def _show(self, report, rows):
        self.report = report
        self.progress.hide()
        self.btn_again.setEnabled(True)
        errors, warnings = report.count(ERROR), report.count(WARNING)
        if errors or warnings:
            found = [text for text in (
                "" if not errors else tr("1 erro") if errors == 1 else tr("{total} erros").format(total=errors),
                "" if not warnings else tr("1 aviso") if warnings == 1 else tr("{total} avisos").format(total=warnings),
            ) if text]
            self.lbl_verdict.setText(tr("Encontrei {problemas}.").format(problemas=tr(" e ").join(found)))
        else:
            self.lbl_verdict.setText(tr("Tudo certo: nenhum erro encontrado."))
        checked = (tr("A tabela está vazia: conferi só o modelo.") if not rows else
                   tr("1 linha conferida.") if rows == 1 else
                   tr("{total} linhas conferidas.").format(total=rows))
        if any(problem.rows for problem in report.problems):
            checked += " " + tr("Clique num problema para ir até a linha; clique de novo para ir à próxima.")
        self.lbl_hint.setText(checked)
        for problem in report.problems:
            item = QListWidgetItem(self._icon(problem.level), problem.message)
            item.setToolTip({ERROR: tr("Erro: vai sair errado"), WARNING: tr("Aviso: vale olhar"),
                             HINT: tr("Dica: pode ser de propósito")}[problem.level])
            self.problems.addItem(item)
        self.problems.setVisible(bool(report.problems))

    @staticmethod
    def _icon(level):
        if level == ERROR:
            return themed_svg_icon(action_icon_path("cancel"), "danger")
        if level == WARNING:
            return themed_svg_icon(state_icon_path("eye"), "accent")
        return themed_svg_icon(action_icon_path("info"), "muted")

    # -- ir até a linha --------------------------------------------------------

    def _go_to(self, item):
        index = self.problems.row(item)
        problem = self.report.problems[index] if self.report is not None else None
        now = time.monotonic()
        if problem is None or not problem.rows or now - self._last_visit < .35:
            return  # o clique duplo chega como dois pedidos
        self._last_visit = now
        position = self._visited.get(index, -1) + 1
        self._visited[index] = position
        self.workspace.show_table_cell(problem.rows[position % len(problem.rows)], problem.column)

    def closeEvent(self, event):
        self._timer.stop()
        self._check = self._steps = None
        super().closeEvent(event)
