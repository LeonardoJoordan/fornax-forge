"""Temas de interface. Cores do documento nunca passam por este módulo."""
import json
import re
import uuid
import weakref
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QObject, Signal, QSaveFile, QIODevice
from PySide6.QtGui import QColor, QPalette, QPen
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from core.i18n import tr
from core.paths import get_app_data_dir
from core.resources import PROJECT_ROOT, navigation_icon_path

TOKEN = re.compile(r"@([a-z][a-z0-9_]*)@")
DEFAULT_THEME_ID = 'graphite'
BUILTIN_THEME_IDS = ('carbon', 'graphite', 'rose', 'light')
# Temas que deixaram de existir e o tema que os substitui. O Marinho ('dark')
# foi misturado ao Grafite em 2026-12-17: escuros do Grafite, claros e
# destaques do Marinho.
RETIRED_THEME_IDS = {'dark': 'graphite'}
CUSTOM_THEME_ID = re.compile(r'custom-[0-9a-f]{32}')
THEME_NAME_LIMIT = 60
# Contraste mínimo para texto comum (WCAG AA).
READABLE_CONTRAST = 4.5

# Regras comuns a todas as janelas. Ficam na folha de cada janela principal
# (themed_window), não na do aplicativo: trocar a folha do aplicativo obriga o
# Qt a refazer o estilo de todos os widgets de uma vez, e depois os widgets com
# folha própria eram refeitos de novo. Com o editor aberto a troca de tema
# levava ~0,7 s numa máquina rápida; assim, ~0,2 s. Janelas sem pai e sem folha
# (avisos antes da janela principal) seguem a paleta, que também é do tema.
WINDOW_TEMPLATE = '''
    QDialog { background: @surface@; color: @text@; }
    QMenu { background: @button@; color: @text@; border: 1px solid @border@; }
    QMenu::item:selected { background: @selection@; }
    QToolTip { background: @button@; color: @text@; border: 1px solid @border@; }
    QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid @border_strong@;
        border-radius: 3px; background: @field@; }
    QCheckBox::indicator:hover { border: 1px solid @accent@; background: @hover@; }
    QCheckBox::indicator:checked, QCheckBox::indicator:indeterminate {
        background: @accent@; border: 1px solid @accent@; }
    QCheckBox::indicator:checked { image: url(@check@); }
    QCheckBox::indicator:indeterminate { image: url(@partial@); }
    QCheckBox::indicator:disabled { background: @button@; border: 1px solid @disabled@; }
    QCheckBox::indicator:checked:disabled, QCheckBox::indicator:indeterminate:disabled {
        background: @disabled@; }
    QRadioButton::indicator { width: 14px; height: 14px; border-radius: 8px;
        border: 1px solid @border_strong@; background: @field@; }
    QRadioButton::indicator:hover { border: 1px solid @accent@; background: @hover@; }
    QRadioButton::indicator:checked { background: @accent@; border: 1px solid @accent@;
        image: url(@radio_dot@); }
    QRadioButton::indicator:disabled { border: 1px solid @disabled@; background: @button@; }
    QRadioButton::indicator:checked:disabled { background: @disabled@; }
'''

MENU_STYLE = """
QMenu { background: @surface@; color: @text@; font-size: 13px; border: 1px solid @border@; padding: 6px; }
QMenu::item { padding: 9px 28px 9px 18px; border-radius: 6px; }
QMenu::icon { left: 10px; }
QMenu::item:selected { background: @selection@; }
QMenu::item:disabled { color: @disabled@; }
QMenu::separator { height: 1px; background: @border@; margin: 5px 10px; }
QMenu::indicator { width: 15px; height: 15px; left: 9px; }
QMenu::indicator:checked { border: 1px solid @accent@; image: url(@check@); background: @accent@; border-radius: 4px; }
QMenu::indicator:unchecked { background: @field@; border: 1px solid @border_strong@; border-radius: 4px; }
QMenu::indicator:exclusive { border-radius: 8px; }
QMenu::indicator:exclusive:checked { image: url(@radio_dot@); }
"""

# Cores calculadas a partir de outra enquanto a pessoa não as escolhe à mão.
DERIVED_COLORS = {
    'accent_hover': 'accent', 'on_accent': 'accent', 'hover': 'button',
    'scroll_hover': 'scroll_handle', 'on_danger': 'danger_background',
}


def relative_luminance(color):
    """Luminância relativa da WCAG 2 (0 = preto, 1 = branco)."""
    color = QColor(color)

    def channel(value):
        value /= 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(color.red()) + 0.7152 * channel(color.green()) + 0.0722 * channel(color.blue())


def contrast_ratio(first, second):
    """Contraste da WCAG 2, de 1:1 (iguais) a 21:1 (preto e branco)."""
    lighter, darker = sorted((relative_luminance(first), relative_luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def readable_on(background, preferred=()):
    """Cor de texto legível sobre ``background``.

    Usa a mais contrastante das cores do próprio tema (``preferred``) quando ela
    atinge o contraste mínimo; senão, branco ou preto. Escolher pela claridade
    (HSL) errava em cores como o dourado do Marinho: claridade média, mas
    luminância alta, e o texto saía branco com contraste 2,2:1.
    """
    candidates = [QColor(color).name() for color in preferred]
    if candidates:
        best = max(candidates, key=lambda color: contrast_ratio(color, background))
        if contrast_ratio(best, background) >= READABLE_CONTRAST:
            return best
    return max(('#ffffff', '#000000'), key=lambda color: contrast_ratio(color, background))


def is_light_theme(colors):
    return relative_luminance(colors['surface']) > 0.4


def derived_color(colors, role):
    """Valor automático de uma cor de ``DERIVED_COLORS`` a partir da sua origem."""
    source = QColor(colors[DERIVED_COLORS[role]])
    if role.startswith('on_'):
        return readable_on(source, (colors['field'], colors['text']))
    light = is_light_theme(colors)
    factor = {'accent_hover': (115, 112), 'hover': (106, 135), 'scroll_hover': (115, 130)}[role]
    return (source.darker(factor[0]) if light else source.lighter(factor[1])).name()


def apply_color(colors, role, value, manual=()):
    """Troca uma cor e recalcula as que dependem dela (exceto as escolhidas à mão)."""
    colors = dict(colors)
    colors[role] = QColor(value).name()
    for derived, source in DERIVED_COLORS.items():
        if source == role and derived not in manual:
            colors[derived] = derived_color(colors, derived)
    return colors


def load_theme(path, fallback=None):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_theme(data, fallback)


def validate_theme(data, fallback=None):
    if not isinstance(data, dict):
        raise ValueError(tr('Formato de tema inválido'))
    if data.get('version') != 1 or not isinstance(data.get('colors'), dict):
        raise ValueError(tr('Formato de tema inválido'))
    result = dict(fallback or {})
    for key, value in data['colors'].items():
        if fallback is not None and key not in fallback:
            raise ValueError(tr("Cor desconhecida: {chave}").format(chave=key))
        if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
            raise ValueError(tr("Cor inválida: {chave}").format(chave=key))
        result[key] = value.lower()
    return {'version': 1, 'name': str(data.get('name', 'Tema')), 'colors': result}


class ThemeManager(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        # Cores de reserva para temas incompletos (os criados pela pessoa).
        self.dark = load_theme(PROJECT_ROOT / 'assets/themes/graphite.json')
        self.light = load_theme(PROJECT_ROOT / 'assets/themes/light.json', self.dark['colors'])
        self.builtins = {}
        self._applied = False
        for theme_id in BUILTIN_THEME_IDS:
            self.builtins[theme_id] = load_theme(
                PROJECT_ROOT / 'assets/themes' / (theme_id + '.json'), self.dark['colors'])
        self.current = self.builtins[DEFAULT_THEME_ID]
        self.theme_id = DEFAULT_THEME_ID
        self.styles = weakref.WeakKeyDictionary()
        self.settings = None
        self._icon_directory = tempfile.TemporaryDirectory(prefix='fornax-theme-icons-')
        self._icon_paths = {}
        self._prepare_icons()

    def _prepare_icons(self):
        # Setas preenchidas nos campos numéricos; chevron nas comboboxes.
        for name, icon_name in [('spin_up', 'arrow_drop_up'),
                                ('spin_down', 'arrow_drop_down'),
                                ('combo_arrow', 'chevron-down')]:
            color = self.color('icon')
            target = Path(self._icon_directory.name) / (name + color[1:] + '.svg')
            if not target.exists():
                svg = navigation_icon_path(icon_name).read_text(encoding='utf-8')
                svg = re.sub(r'#[0-9a-fA-F]{6}', color, svg)
                svg = svg.replace('currentColor', color)
                target.write_text(svg, encoding='utf-8')
            self._icon_paths[name] = target.as_posix()
        # Marcas explícitas: não dependem do contraste do estilo nativo do SO.
        for name, shape in [('check', '<path d="M3 7l3 3 5-6" fill="none" stroke-width="2"/>'),
                            ('partial', '<path d="M3 7h8" fill="none" stroke-width="2"/>'),
                            ('radio_dot', '<circle cx="7" cy="7" r="3" fill="none" stroke-width="3"/>')]:
            color = self.color('on_accent')
            target = Path(self._icon_directory.name) / (name + color[1:] + '.svg')
            if not target.exists():
                target.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14"><g stroke="{color}" stroke-linecap="round" stroke-linejoin="round">{shape}</g></svg>', encoding='utf-8')
            self._icon_paths[name] = target.as_posix()

    def color(self, role):
        return self.current['colors'][role]

    def resolve(self, template):
        return TOKEN.sub(lambda match: self._icon_paths[match[1]] if match[1] in self._icon_paths else self.color(match[1]), template)

    def style(self, widget, template, window=False):
        if window:
            widget.setProperty('fornaxThemeWindow', True)
        self.styles[widget] = template
        widget.setStyleSheet(self._widget_style(widget, template))

    def _widget_style(self, widget, template):
        # Uma janela pode especializar a folha para um tema sem mudar a paleta
        # global nem precisar de uma segunda aplicação após o sinal changed.
        if callable(template):
            template = template(self.theme_id)
        css = self.resolve(template)
        if widget.property('fornaxThemeWindow'):
            # Antes das regras da janela: elas prevalecem nos empates.
            css = self.resolve(WINDOW_TEMPLATE) + css
        if widget.property('hiddenSpinButtons'):
            # Ver core/spinbox_buttons.py: as setas escondidas fazem parte
            # do estilo do próprio campo e não podem se perder na troca de tema.
            from core.spinbox_buttons import HIDDEN_BUTTONS_STYLE
            css = (css + ' ' if css else '') + HIDDEN_BUTTONS_STYLE
        return css

    def select(self, theme_id, data=None):
        theme_id = RETIRED_THEME_IDS.get(theme_id, theme_id)
        if data is None:
            if theme_id in self.builtins:
                data = self.builtins[theme_id]
            else:
                data = load_theme(self.custom_path(theme_id), self.dark['colors'])
        data = validate_theme(data, self.dark['colors'])
        if self._applied and data == self.current and theme_id == self.theme_id:
            # Reaplicar o mesmo tema refaria o estilo de toda a interface à toa
            # (por exemplo, ao cancelar a janela de temas sem ter mudado nada).
            return
        self.current, self.theme_id = data, theme_id
        self._applied = True
        self._prepare_icons()
        app = QApplication.instance()
        if app:
            palette = QPalette()
            roles = {'Window': 'surface', 'WindowText': 'text', 'Base': 'field',
                     'AlternateBase': 'alternate', 'Text': 'text', 'Button': 'button',
                     'ButtonText': 'text', 'Highlight': 'selection', 'HighlightedText': 'text',
                     'ToolTipBase': 'button', 'ToolTipText': 'text', 'Link': 'accent',
                     'PlaceholderText': 'muted'}
            for role, color in roles.items():
                palette.setColor(getattr(QPalette.ColorRole, role), QColor(self.color(color)))
            for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
                palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(self.color('disabled')))
            app.setPalette(palette)
        for widget, template in list(self.styles.items()):
            if isValid(widget):
                widget.setStyleSheet(self._widget_style(widget, template))
        self.changed.emit()
        if app:
            for widget in app.topLevelWidgets():
                widget.update()

    def initialize(self, settings):
        self.settings = settings
        default = DEFAULT_THEME_ID
        if settings.contains('dark_mode'):
            # Conservar a escolha das instalações anteriores ao seletor de temas.
            default = 'graphite' if settings.value('dark_mode', True, type=bool) else 'light'
        chosen = settings.value('theme/id', default)
        try:
            self.select(chosen)
        except (OSError, ValueError, TypeError):
            self.select(default)

    @staticmethod
    def custom_path(theme_id):
        if not isinstance(theme_id, str) or not CUSTOM_THEME_ID.fullmatch(theme_id):
            raise ValueError(tr('Identificador de tema inválido'))
        return get_app_data_dir() / 'themes' / (theme_id + '.json')

    @staticmethod
    def is_custom(theme_id):
        return isinstance(theme_id, str) and bool(CUSTOM_THEME_ID.fullmatch(theme_id))

    def custom_themes(self):
        """Temas criados pela pessoa, em ordem alfabética: [(id, tema)]."""
        themes = []
        for path in (get_app_data_dir() / 'themes').glob('custom-*.json'):
            if not CUSTOM_THEME_ID.fullmatch(path.stem):
                continue
            try:
                themes.append((path.stem, load_theme(path, self.dark['colors'])))
            except (OSError, ValueError, TypeError):
                continue
        return sorted(themes, key=lambda item: (item[1]['name'].casefold(), item[0]))

    def save_custom(self, name, colors, theme_id=None):
        """Grava um tema novo, ou regrava ``theme_id``, e o aplica."""
        name = ' '.join(str(name).split())[:THEME_NAME_LIMIT]
        if not name:
            raise ValueError(tr('Informe um nome para o tema.'))
        theme_id = theme_id or 'custom-' + uuid.uuid4().hex
        path = self.custom_path(theme_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = validate_theme({'version': 1, 'name': name, 'colors': colors}, self.dark['colors'])
        target = QSaveFile(str(path))
        if not target.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(target.errorString())
        encoded = json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')
        if target.write(encoded) != len(encoded) or not target.commit():
            raise OSError(target.errorString())
        self.select(theme_id, data)
        return theme_id

    def delete_custom(self, theme_id):
        """Apaga um tema criado pela pessoa; os do programa não podem ser apagados."""
        self.custom_path(theme_id).unlink(missing_ok=True)
        if self.settings is not None and self.settings.value('theme/id') == theme_id:
            # A preferência não pode apontar para um arquivo que não existe mais.
            self.settings.setValue('theme/id', DEFAULT_THEME_ID)
            self.settings.sync()

    def persist(self):
        if self.settings is not None:
            self.settings.setValue('theme/id', self.theme_id)
            self.settings.sync()


_manager = None


def theme_manager():
    global _manager
    if _manager is None:
        _manager = ThemeManager()
    return _manager


# O cobre vem do fogo da marca. O azul continua identificando a seleção e
# os controles ativos, inclusive no desenho. Estes papéis são locais ao QSS.
_GRAPHITE = {
    'surface': '#20232B', 'window': '#171A20', 'panel': '#191C23',
    'button': '#2D323D', 'hover': '#383F4C', 'field': '#15181F',
    'border': '#333944', 'border_strong': '#636F83', 'disabled': '#80899A',
    'text': '#EEF2F7', 'muted': '#A3AFC0', 'selection': '#284A73',
    'grid': '#303641', 'alternate': '#1B1F27', 'header': '#292F3A',
    'scroll_track': '#1B1E25', 'scroll_handle': '#414955',
}


def graphite_sheet(template, details=''):
    """Usa o mesmo Grafite no editor e na janela principal, sem alterar os demais temas."""
    graphite = template
    for role, color in _GRAPHITE.items():
        graphite = graphite.replace(f'@{role}@', color)
    graphite += details
    return lambda theme_id: graphite if theme_id == 'graphite' else template


# Botões que ficam ligados ou desligados: as cores de "Habilitar link", no
# programa todo e em todos os temas (decisão do usuário, 2026-12-30). As folhas
# da tela inicial e do editor já trazem estas regras para QPushButton; usar
# esta nos botões com folha própria.
TOGGLE_STYLE = """
QPushButton { background: @button@; color: @text@; border: 1px solid @border@; border-radius: 6px; }
QPushButton:hover { background: @hover@; border-color: @border_strong@; }
QPushButton:checked { background: @selection@; border-color: @accent@; }
QPushButton:disabled { color: @disabled@; background: @surface@; }
"""


def paint_paper_shadow(painter, page, exposed):
    """Contorno em coordenadas da tela, sem imagem intermediária ou item na cena."""
    if page is None or page.contains(exposed) or theme_manager().theme_id != 'graphite':
        return
    painter.save()
    sheet = painter.worldTransform().mapRect(page)
    painter.resetTransform()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    # Contornos concêntricos de baixa opacidade, com peso maior sob a folha.
    for spread, alpha in ((14, 6), (10, 10), (7, 15), (4, 24), (2, 36)):
        painter.setPen(QPen(QColor(0, 0, 0, alpha), spread * 2))
        painter.drawRect(sheet.translated(0, spread * .3))
    painter.restore()


def themed_style(widget, template):
    theme_manager().style(widget, template)


class _FixedSize(QObject):
    """Devolve o tamanho fixo do controle depois de cada troca de tema."""

    def __init__(self, widget):
        super().__init__(widget)
        self.width = self.height = None
        theme_manager().changed.connect(self.apply)

    def apply(self):
        widget = self.parent()
        if self.width is not None:
            widget.setFixedWidth(self.width)
        if self.height is not None:
            widget.setFixedHeight(self.height)


def keep_fixed_size(widget, width=None, height=None):
    """Fixa a largura e/ou a altura e as mantém nas trocas de tema.

    A troca refaz o estilo, e o ``min-height`` das folhas das janelas passa
    por cima do ``setFixedSize``: um botão de 34 px encolhia para ~22 px.
    """
    keeper = getattr(widget, '_fornax_fixed_size', None)
    if keeper is None:
        keeper = widget._fornax_fixed_size = _FixedSize(widget)
    if width is not None:
        keeper.width = width
    if height is not None:
        keeper.height = height
    keeper.apply()


def themed_window(widget, template):
    """Estilo de uma janela principal, com as regras comuns a todas as janelas."""
    theme_manager().style(widget, template, window=True)


def theme_color(role):
    return theme_manager().color(role)


def sheet_color(role):
    """Cor que as folhas do tema atual usam, com os ajustes de ``graphite_sheet``."""
    manager = theme_manager()
    if manager.theme_id == 'graphite' and role in _GRAPHITE:
        return _GRAPHITE[role]
    return manager.color(role)
