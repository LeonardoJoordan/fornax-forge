"""Atalhos de células; a estrutura flutuante é compartilhada com o editor."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from shiboken6 import isValid
from core.color_dialog import get_color
from core.i18n import tr
from core.resources import object_icon_path, align_icon_path, action_icon_path
from core.theme_icons import themed_svg_icon
from .floating_bar import FloatingBar


class TableFloatingBar(FloatingBar):
    def dock_gap(self, edge):
        from .table_selectors import TableSelectors
        return TableSelectors.BAR_GAP if edge in ('top', 'left') else super().dock_gap(edge)

    def __init__(self, controller):
        super().__init__(controller)
        for axis, label, operations in (
            ('rows', tr('Linhas'), (
                ('row_before', tr('Adicionar acima')), ('row_after', tr('Adicionar abaixo')),
                ('remove_rows', tr('Remover linhas')))),
            ('columns', tr('Colunas'), (
                ('column_before', tr('Adicionar à esquerda')), ('column_after', tr('Adicionar à direita')),
                ('remove_columns', tr('Remover colunas'))))):
            path = object_icon_path('table-rows') if axis == 'rows' else object_icon_path('table-columns')
            button = self.button(axis, label, themed_svg_icon(path), label, label_mode='horizontal')
            menu = self.menu(button)
            for key, text in operations:
                action = menu.addAction(text)
                self.actions[key] = action
                action.triggered.connect(lambda _=False, op=key: self.invoke(
                    'structure', op, 1, from_menu=True))
        self.separator()
        for key, label, asset in (
            ('merge', tr('Mesclar células'), 'merge-cells'),
            ('split', tr('Separar células'), 'split-cells')):
            button = self.button(key, '', themed_svg_icon(action_icon_path(asset)), label)
            button.clicked.connect(lambda _=False, op=key: self.invoke('structure', op))
        self.separator()
        for axis, choices in (
            ('align', (('left', 'left-align', tr('Esquerda')), ('center', 'center-align', tr('Centro')),
                       ('right', 'right-align', tr('Direita')))),
            ('vertical_align', (('top', 'top-alignment', tr('Topo')), ('center', 'mid-alignment', tr('Meio')),
                                ('bottom', 'bot-alignment', tr('Base'))))):
            button = self.button(axis, '', themed_svg_icon(align_icon_path(choices[0][1])),
                                 tr('Alinhamento horizontal') if axis == 'align' else tr('Alinhamento vertical'))
            self.choice_menu(axis, [
                (value, themed_svg_icon(align_icon_path(asset)), label)
                for value, asset, label in choices
            ], lambda value, key=axis: self.invoke('cell_style', {key: value}, from_menu=True))
        self.separator()
        button = self.color_button('fill', tr('Cor do preenchimento das células'))
        button.clicked.connect(self.choose_fill)
        self.object_align_tool()
        self.finish_setup()

    def tool_keys(self):
        keys = super().tool_keys()
        # Na vista estreita a barra da tabela não cabe com o Alinhar; ele
        # continua na barra superior e no menu do botão direito.
        if self.compact_layout:
            keys = tuple(key for key in keys if key != self.OBJECT_ALIGN_KEY)
        return keys

    def collapse_tooltip(self, collapsed):
        return tr('Expandir barra da tabela') if collapsed else tr('Recolher barra da tabela')

    def invoke(self, method, *args, from_menu=False):
        item = self.controller.selected()
        if item is None or (from_menu and item.data['object_id'] != self._menu_target):
            return
        getattr(self.controller, method)(*args)
        self.refresh()
        self.restore_focus()

    def restore_focus(self):
        self.view.setFocus(Qt.FocusReason.OtherFocusReason)
        session = self.controller.window.table_edit
        if session.text is not None and isValid(session.text):
            session.text.setFocus(Qt.FocusReason.OtherFocusReason)

    def choose_fill(self):
        item = self.controller.selected()
        if item is None:
            return
        target = item.data['object_id']
        color = get_color(QColor(self.controller.panel.fill.text() or '#ffffff'),
                                      self.controller.window, tr('Cor'))
        current = self.controller.selected()
        if color.isValid() and current is not None and current.data['object_id'] == target:
            self.controller.cell_style({'fill_color': color.name()})
        self.restore_focus()

    def refresh(self):
        item = self.controller.selected()
        states = dict.fromkeys(('merge', 'split', 'remove_rows', 'remove_columns'), False)
        if item is not None:
            top,left,bottom,right = self.controller.bounds(item)
            entries = self.controller.entries(item)
            states.update(
                merge=len(entries) > 1 and item.selection_is_rectangular(),
                split=any(e.cell['row_span'] > 1 or e.cell['column_span'] > 1 for e in entries),
                remove_rows=len(item.selected_track_indexes('row')) < item.data['rows'],
                remove_columns=len(item.selected_track_indexes('column')) < item.data['columns'])
        for key in ('merge', 'split'):
            self.buttons[key].setEnabled(states[key])
        for key in ('remove_rows', 'remove_columns'):
            self.actions[key].setEnabled(states[key])
        self.buttons['fill'].set_swatch(self.controller.panel.fill.text())
        text_panel = self.controller.window.editor_texto_panel
        for axis, combo, values in (
            ('align', text_panel.cbo_align, ('left', 'center', 'right')),
            ('vertical_align', text_panel.cbo_valign, ('top', 'center', 'bottom'))):
            for index, value in enumerate(values):
                action = self.actions[axis+'_'+value]
                action.setChecked(combo.currentIndex() == index)
                self.alignment_choices[axis][value].setChecked(action.isChecked())
            selected = combo.currentIndex()
            # Mistos não devem sugerir que todas as células têm a mesma opção.
            icon = (self.actions[axis+'_'+values[selected]].icon() if selected in range(len(values))
                    else themed_svg_icon(align_icon_path('mixed-align')))
            self.buttons[axis].setIcon(icon)
            self.buttons[axis].setProperty('mixed', selected < 0)
        self.refresh_object_align()
        self.reposition()

