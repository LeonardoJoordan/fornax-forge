"""Escolha, criação, edição e exclusão dos temas da interface."""

import copy

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget,
)

from core.color_dialog import get_color
from core.control_sizes import BUTTON
from core.dialog_buttons import style_dialog_button_box
from core.i18n import current_locale, tr
from core.themes import (
    DEFAULT_THEME_ID, DERIVED_COLORS, READABLE_CONTRAST, THEME_NAME_LIMIT, apply_color,
    contrast_ratio, keep_fixed_size, readable_on, theme_manager, themed_style,
)


def color_groups():
    """Todas as cores do tema, agrupadas e descritas pelo lugar onde aparecem."""
    return (
        (tr('Fundos'), (
            ('window', tr('Fundo da janela'), tr('Barra de menus, rodapé e contorno da janela.')),
            ('surface', tr('Fundo geral'), tr('Janelas de diálogo e áreas de controles.')),
            ('panel', tr('Painéis'), tr('Painéis laterais, réguas e dicas.')),
            ('field', tr('Campos'), tr('Caixas de texto, listas e tabela de dados.')),
            ('alternate', tr('Linhas alternadas'), tr('Uma linha sim, outra não, nas tabelas.')),
            ('header', tr('Cabeçalho da tabela'), tr('Títulos das colunas da tabela de dados.')),
            ('canvas', tr('Área de trabalho'), tr('Em volta da página, no editor e na prévia.')),
        )),
        (tr('Textos e ícones'), (
            ('text', tr('Texto'), tr('Texto principal de toda a interface.')),
            ('muted', tr('Texto secundário'), tr('Rótulos, legendas e informações complementares.')),
            ('disabled', tr('Texto desativado'), tr('Opções indisponíveis no momento.')),
            ('icon', tr('Ícones'), tr('Ícones das ferramentas e títulos das colunas.')),
        )),
        (tr('Botões'), (
            ('button', tr('Botões e menus'), tr('Botões comuns, menus e listas de opções.')),
            ('hover', tr('Botão sob o mouse'), tr('Botão comum quando o mouse passa por cima.')),
            ('selection', tr('Seleção'), tr('Item selecionado e botão pressionado.')),
            ('accent', tr('Botão principal'), tr('Gerar, Salvar, caixas marcadas e barra de progresso.')),
            ('accent_hover', tr('Botão principal sob o mouse'),
             tr('Botão principal quando o mouse passa por cima.')),
            ('on_accent', tr('Texto do botão principal'), tr('Texto e marcas sobre o botão principal.')),
            ('danger_background', tr('Cancelar e excluir sob o mouse'),
             tr('Fundo de Cancelar e dos itens de excluir quando o mouse passa por cima.')),
            ('on_danger', tr('Texto de cancelar e excluir'),
             tr('Texto sobre o fundo de Cancelar e excluir.')),
        )),
        (tr('Avisos'), (
            ('danger', tr('Erro'), tr('Mensagens de erro e ações que apagam algo.')),
            ('warning', tr('Atenção'), tr('Avisos e textos que não cabem no modelo.')),
            ('success', tr('Concluído'), tr('Mensagens de sucesso.')),
        )),
        (tr('Bordas e rolagem'), (
            ('border', tr('Bordas'), tr('Contorno de botões, campos e painéis.')),
            ('border_strong', tr('Bordas em destaque'),
             tr('Menus, caixas de marcação e contornos sob o mouse.')),
            ('grid', tr('Divisórias'), tr('Linhas entre painéis e grade da tabela.')),
            ('scroll_track', tr('Trilho de rolagem'), tr('Fundo das barras de rolagem.')),
            ('scroll_handle', tr('Barra de rolagem'), tr('Parte que se arrasta para rolar.')),
            ('scroll_hover', tr('Barra de rolagem sob o mouse'),
             tr('Barra de rolagem quando o mouse passa por cima.')),
        )),
        (tr('Editor'), (
            ('canvas_selection', tr('Objeto selecionado'), tr('Contorno do objeto selecionado.')),
            ('canvas_outline', tr('Contorno das caixas de texto'),
             tr('Contorno pontilhado das caixas de texto não selecionadas.')),
            ('handle', tr('Alças'), tr('Pontos para redimensionar objetos.')),
            ('guide', tr('Guias'), tr('Linhas-guia do editor.')),
        )),
    )


# Pares conferidos no editor: (texto, fundo, contraste mínimo). 4,5:1 é o
# mínimo da WCAG para texto comum; ícones pedem 3:1. Todos os temas do
# programa passam nestes pares.
CONTRAST_PAIRS = tuple(
    [('text', background, READABLE_CONTRAST)
     for background in ('window', 'surface', 'panel', 'field', 'button', 'hover', 'selection')]
    + [('muted', background, READABLE_CONTRAST) for background in ('surface', 'panel', 'field')]
    + [('icon', background, 3.0) for background in ('button', 'panel', 'header')]
    + [('on_accent', 'accent', READABLE_CONTRAST), ('on_accent', 'accent_hover', 3.0),
       ('on_danger', 'danger_background', READABLE_CONTRAST)]
)


def contrast_problems(colors):
    """Pares de ``CONTRAST_PAIRS`` abaixo do mínimo: [(texto, fundo, contraste)]."""
    problems = []
    for foreground, background, minimum in CONTRAST_PAIRS:
        ratio = contrast_ratio(colors[foreground], colors[background])
        if ratio < minimum:
            problems.append((foreground, background, ratio))
    return problems


def _ratio_text(ratio):
    return QLocale(current_locale()).toString(float(ratio), 'f', 1) + ':1'


class ThemeEditorDialog(QDialog):
    """Cria um tema a partir do atual ou edita um tema criado pela pessoa.

    As mudanças aparecem na interface inteira na hora; Cancelar volta ao tema
    anterior. As cores calculadas (texto e "sob o mouse") acompanham a cor de
    origem até a pessoa escolhê-las à mão.
    """

    def __init__(self, parent=None, theme_id=None):
        super().__init__(parent)
        self.manager = theme_manager()
        self.editing_id = theme_id
        self.original_id = self.manager.theme_id
        self.original = copy.deepcopy(self.manager.current)
        self.colors = dict(self.manager.current['colors'])
        self.manual = set()
        self.saved_id = None
        self.setWindowTitle(tr('Editar tema') if theme_id else tr('Criar tema'))
        self.setModal(True)
        self.resize(620, 680)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        title = QLabel(tr('Editar tema') if theme_id else tr('Criar tema'))
        title.setStyleSheet('font-size: 16px; font-weight: 600;')
        layout.addWidget(title)
        intro = QLabel(tr('As cores mudam na interface na hora, para você conferir. '
                          'Cancelar volta ao tema anterior.') if theme_id else
                       tr('O novo tema parte do tema atual. As cores mudam na interface '
                          'na hora, para você conferir.'))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.name = QLineEdit(self.original['name'] if theme_id else '')
        self.name.setPlaceholderText(tr('Nome do tema'))
        self.name.setMaxLength(THEME_NAME_LIMIT)
        layout.addWidget(self.name)

        self.summary = QLabel()
        self.summary.setWordWrap(True)
        themed_style(self.summary, 'color: @warning@; font-weight: 600;')
        layout.addWidget(self.summary)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 0, 12, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(1, 1)
        self.labels, self.swatches, self.warnings, self.auto_buttons = {}, {}, {}, {}
        row = 0
        groups = color_groups()
        names = {role: label for _, roles in groups for role, label, _ in roles}
        for group, roles in groups:
            heading = QLabel(group)
            themed_style(heading, 'font-size: 13px; font-weight: 600; color: @text@; padding-top: 10px;')
            grid.addWidget(heading, row, 0, 1, 3)
            row += 1
            for role, label, description in roles:
                self.labels[role] = label
                swatch = QPushButton()
                swatch.setObjectName('themeSwatch')
                keep_fixed_size(swatch, 96, BUTTON)
                swatch.setCursor(Qt.CursorShape.PointingHandCursor)
                swatch.setToolTip(tr('Escolher cor'))
                swatch.clicked.connect(lambda checked=False, role=role: self.choose_color(role))
                self.swatches[role] = swatch
                grid.addWidget(swatch, row, 0, 2, 1, Qt.AlignmentFlag.AlignTop)
                name = QLabel(label)
                themed_style(name, 'color: @text@;')
                grid.addWidget(name, row, 1)
                if role in DERIVED_COLORS:
                    auto = QToolButton()
                    auto.setText(tr('Automático'))
                    source = names[DERIVED_COLORS[role]]
                    auto.setToolTip(tr('Voltar a calcular esta cor a partir de "{cor}".').format(cor=source))
                    auto.clicked.connect(lambda checked=False, role=role: self.reset_automatic(role))
                    keep_fixed_size(auto, height=BUTTON)
                    self.auto_buttons[role] = auto
                    grid.addWidget(auto, row, 2)
                    description += ' ' + tr('Acompanha "{cor}" até você escolher outra.').format(cor=source)
                detail = QLabel(description)
                detail.setWordWrap(True)
                themed_style(detail, 'color: @muted@; font-size: 11px;')
                grid.addWidget(detail, row + 1, 1, 1, 2)
                warning = QLabel()
                warning.setWordWrap(True)
                themed_style(warning, 'color: @warning@; font-size: 11px;')
                grid.addWidget(warning, row + 2, 1, 1, 2)
                self.warnings[role] = warning
                row += 3
        grid.setRowStretch(row, 1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(tr('Salvar tema'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Cancelar'))
        style_dialog_button_box(buttons)
        layout.addWidget(buttons)
        self.refresh()

    def refresh(self):
        border = self.colors['border_strong']
        for role, swatch in self.swatches.items():
            color = self.colors[role]
            swatch.setText(color.upper())
            swatch.setStyleSheet(
                f'QPushButton#themeSwatch {{ background: {color}; color: {readable_on(color)}; '
                f'border: 1px solid {border}; border-radius: 4px; padding: 4px 5px; font-family: monospace; }}')
        for role, button in self.auto_buttons.items():
            button.setVisible(role in self.manual)
        messages = {role: [] for role in self.warnings}
        problems = contrast_problems(self.colors)
        for foreground, background, ratio in problems:
            text = tr('Pouco contraste entre "{texto}" e "{fundo}" ({contraste}).').format(
                texto=self.labels[foreground], fundo=self.labels[background], contraste=_ratio_text(ratio))
            messages[foreground].append(text)
            messages[background].append(text)
        for role, label in self.warnings.items():
            label.setText('\n'.join('⚠ ' + text for text in messages[role]))
            label.setVisible(bool(messages[role]))
        if problems:
            self.summary.setText(tr('Há cores com pouco contraste: o texto pode ficar difícil de ler. '
                                    'Veja os avisos abaixo.'))
        self.summary.setVisible(bool(problems))

    def _apply(self):
        data = {'version': 1, 'name': self.original['name'], 'colors': dict(self.colors)}
        self.manager.select(self.manager.theme_id, data)
        self.refresh()

    def set_color(self, role, value, manual=True):
        if manual and role in DERIVED_COLORS:
            self.manual.add(role)
        self.colors = apply_color(self.colors, role, value, self.manual)
        self._apply()

    def choose_color(self, role):
        color = get_color(QColor(self.colors[role]), self, tr('Escolher cor') + ' — ' + self.labels[role])
        if color.isValid():
            self.set_color(role, color.name())

    def reset_automatic(self, role):
        self.manual.discard(role)
        source = DERIVED_COLORS[role]
        self.colors = apply_color(self.colors, source, self.colors[source], self.manual)
        self._apply()

    def save(self):
        name = ' '.join(self.name.text().split())
        if not name:
            QMessageBox.warning(self, tr('Nome necessário'), tr('Informe um nome para o tema.'))
            self.name.setFocus()
            return
        try:
            self.saved_id = self.manager.save_custom(name, self.colors, self.editing_id)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, tr('Não foi possível salvar'), str(error))
            return
        self.accept()

    def reject(self):
        self.manager.select(self.original_id, self.original)
        super().reject()


class ThemeDialog(QDialog):
    """Escolhe o tema da interface e gerencia os temas criados pela pessoa."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Tema da interface"))
        self.setModal(True)
        self.setMinimumWidth(460)
        self.manager = theme_manager()
        self.original_id = self.manager.theme_id
        self.original = copy.deepcopy(self.manager.current)
        self._last_theme_id = self.original_id

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        title = QLabel(tr("Tema da interface"))
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        layout.addWidget(title)
        layout.addWidget(QLabel(tr("Escolha um perfil para a aparência do programa.")))
        self.choice = QComboBox()
        layout.addWidget(self.choice)

        manage = QHBoxLayout()
        self.btn_create_theme = QPushButton(tr('Criar tema'))
        self.btn_create_theme.setToolTip(tr('Cria um tema novo a partir do tema escolhido acima.'))
        self.btn_create_theme.clicked.connect(self.create_theme)
        self.btn_edit_theme = QPushButton(tr('Editar'))
        self.btn_edit_theme.clicked.connect(self.edit_theme)
        self.btn_delete_theme = QPushButton(tr('Excluir'))
        themed_style(self.btn_delete_theme, 'QPushButton:enabled { color: @danger@; }')
        self.btn_delete_theme.clicked.connect(self.delete_theme)
        for button in (self.btn_create_theme, self.btn_edit_theme, self.btn_delete_theme):
            manage.addWidget(button)
        # Os três com a mesma largura, como os botões do rodapé.
        for button in (self.btn_create_theme, self.btn_edit_theme, self.btn_delete_theme):
            button.ensurePolished()
        width = max(96, *(button.sizeHint().width() for button in (
            self.btn_create_theme, self.btn_edit_theme, self.btn_delete_theme)))
        for button in (self.btn_create_theme, self.btn_edit_theme, self.btn_delete_theme):
            keep_fixed_size(button, width, BUTTON)
        manage.addStretch(1)
        layout.addLayout(manage)
        self.builtin_note = QLabel(tr('Os temas do programa não podem ser alterados. '
                                      'Use "Criar tema" para fazer um a partir deste.'))
        self.builtin_note.setWordWrap(True)
        themed_style(self.builtin_note, 'color: @muted@; font-size: 11px;')
        layout.addWidget(self.builtin_note)
        layout.addStretch(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr('Aplicar'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Cancelar'))
        style_dialog_button_box(buttons)
        layout.addWidget(buttons)
        self.buttons = buttons

        self._load_choices(self.original_id)
        self.choice.currentIndexChanged.connect(self.select_theme)

    def _load_choices(self, selected):
        self.choice.blockSignals(True)
        self.choice.clear()
        builtin_names = {
            'carbon': tr('FORNAX Carbono'), 'graphite': tr('FORNAX Grafite'), 'light': tr('FORNAX Pérola'),
            'rose': tr('FORNAX Rosê'),
        }
        for theme_id, data in self.manager.builtins.items():
            self.choice.addItem(builtin_names.get(theme_id, data['name']), theme_id)
        custom = self.manager.custom_themes()
        if custom:
            self.choice.insertSeparator(self.choice.count())
        for theme_id, data in custom:
            self.choice.addItem(data['name'], theme_id)
        index = self.choice.findData(selected)
        self.choice.setCurrentIndex(index if index >= 0 else self.choice.findData(DEFAULT_THEME_ID))
        self.choice.blockSignals(False)
        self._update_buttons()

    def _update_buttons(self):
        custom = self.manager.is_custom(self.choice.currentData())
        self.btn_edit_theme.setEnabled(custom)
        self.btn_delete_theme.setEnabled(custom)
        self.builtin_note.setVisible(not custom)

    def select_theme(self, *args):
        selected = self.choice.currentData()
        try:
            self.manager.select(selected)
            self._last_theme_id = selected
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, tr('Tema indisponível'), str(error))
            self._load_choices(self._last_theme_id)
        self._update_buttons()

    def _after_editor(self, editor):
        if editor.exec():
            if editor.saved_id == self.original_id:
                # Cancelar aqui volta ao tema como foi salvo, não à versão antiga.
                self.original = copy.deepcopy(self.manager.current)
            self._last_theme_id = editor.saved_id
            self._load_choices(editor.saved_id)

    def create_theme(self):
        self._after_editor(ThemeEditorDialog(self))

    def edit_theme(self):
        theme_id = self.choice.currentData()
        if self.manager.is_custom(theme_id):
            self._after_editor(ThemeEditorDialog(self, theme_id))

    def delete_theme(self):
        theme_id = self.choice.currentData()
        if not self.manager.is_custom(theme_id):
            return
        name = self.choice.currentText()
        answer = QMessageBox.question(
            self, tr('Excluir tema'),
            tr("Tem certeza de que deseja excluir '{nome}'?").format(nome=name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.manager.delete_custom(theme_id)
        except OSError as error:
            QMessageBox.warning(self, tr('Não foi possível excluir'), str(error))
            return
        if theme_id == self.original_id:
            # O tema que estava em uso não existe mais: Cancelar volta ao padrão.
            self.original_id = DEFAULT_THEME_ID
            self.original = copy.deepcopy(self.manager.builtins[DEFAULT_THEME_ID])
        # Volta ao tema que estava em uso ao abrir a janela.
        self.manager.select(self.original_id, self.original)
        self._last_theme_id = self.original_id
        self._load_choices(self.original_id)

    def save(self):
        self.manager.persist()
        self.accept()

    def reject(self):
        self.manager.select(self.original_id, self.original)
        super().reject()
