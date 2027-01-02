"""Cobertura dos idiomas da interface e dos textos dinâmicos distribuídos."""
import ast
from collections import Counter
import json
import os
from pathlib import Path
import re
from string import Formatter
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QSettings, QTranslator
from PySide6.QtWidgets import QApplication, QDialogButtonBox

from core import i18n
from core.i18n import decimal_text, initialize_i18n, tr
from core.resources import PROJECT_ROOT
from features.generator.image_output import export_choices
from features.generator.pdf_naming import page_suffix, sheet_name, side_suffix, without_suffix
from features.help.help_dialog import HelpDialog
from features.editor.properties import CaixaDeTextoPanel, EditorDeTextoPanel
from features.workspace.model_info_dialog import _display_timestamp
from scripts.release_tools import QT_TRANSLATIONS, copy_qt_translations

# Textos que a pessoa não vê: linha de comando e respostas para a IA, sempre em
# português, registros de falhas e avisos para quem programa.
NOT_ON_SCREEN = (
    'features/cli/', 'features/workspace/live_control.py', 'features/generator/reference_compare.py',
    'features/generator/model_check.py', 'features/generator/worst_cases.py',
    'core/diagnostic_logs.py', 'core/session_log.py', 'core/backlight.py', 'core/ui_font.py',
    'core/help_catalog.py', 'core/i18n.py', 'core/paths.py', 'features/spreadsheet/', 'features/tutorial/',
    'features/editor/history_capture.py', 'features/editor/main.py',
)
# Chamadas que põem o primeiro argumento na tela.
SHOWS_TEXT = {
    'setText', 'setToolTip', 'setWindowTitle', 'setPlaceholderText', 'setStatusTip', 'setLabelText',
    'setAccessibleName', 'setAccessibleDescription', 'setInformativeText', 'setDetailedText', 'setTitle',
    'setHeaderLabels', 'setHorizontalHeaderLabels', 'setSpecialValueText', 'addAction', 'addItem', 'addMenu',
    'addTab', 'addButton', 'addRow', 'setItemText', 'setTabText', 'QLabel', 'QPushButton', 'QAction',
    'QCheckBox', 'QRadioButton', 'QGroupBox', 'QToolButton',
}


def program_files():
    for directory in ('core', 'features', 'shared'):
        for path in sorted((PROJECT_ROOT / directory).rglob('*.py')):
            yield path.relative_to(PROJECT_ROOT).as_posix(), path


def called(node):
    return getattr(node.func, 'id', getattr(node.func, 'attr', None))


def untranslated_texts(node):
    """Textos fixos de um argumento que não passam por tr()."""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, str):
            yield node.value
    elif isinstance(node, ast.JoinedStr):
        yield ''.join(value.value for value in node.values if isinstance(value, ast.Constant))
    elif isinstance(node, (ast.List, ast.Tuple)):
        for value in node.elts:
            yield from untranslated_texts(value)
    elif isinstance(node, ast.IfExp):
        yield from untranslated_texts(node.body)
        yield from untranslated_texts(node.orelse)
    elif isinstance(node, ast.BoolOp):
        for value in node.values:
            yield from untranslated_texts(value)
    elif isinstance(node, ast.BinOp):
        yield from untranslated_texts(node.left)
        yield from untranslated_texts(node.right)


def is_prose(text):
    """Frase ou palavra em português, e não um código, um estilo ou um símbolo."""
    text = re.sub(r'<[^>]+>|&\w+;', ' ', text)
    return bool(re.search(r'[^\W\d_]{2,} [^\W\d_]|[à-ü]', text, re.IGNORECASE))


def interface_sources():
    sources = set()
    paths = [PROJECT_ROOT / 'main.py']
    for directory in ('core', 'features', 'shared'):
        paths.extend((PROJECT_ROOT / directory).rglob('*.py'))
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in ('tr', '_fail', 'TableValidationError')
                    and node.args):
                # Inclui as duas opções de tr("a" if condição else "b").
                options = ([node.args[0].body, node.args[0].orelse]
                           if isinstance(node.args[0], ast.IfExp) else [node.args[0]])
                sources.update(option.value for option in options
                               if isinstance(option, ast.Constant) and isinstance(option.value, str))
    # A galeria e a lista de papéis traduzem valores carregados dinamicamente.
    catalog = json.loads((PROJECT_ROOT / 'assets/templates/catalog.json').read_text(encoding='utf-8'))
    for template in catalog['templates']:
        sources.update((template['title'], template['description']))
    sources.update(('Carta', 'Personalizado', 'Definição do Modelo'))
    return sources


class InterfaceCatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def test_current_interface_and_starters_have_finished_compiled_translations(self):
        fields = lambda text: Counter(
            (name, spec, conversion) for _, name, spec, conversion in Formatter().parse(text)
            if name is not None)
        sources = interface_sources()
        for locale in ('en_US', 'es_ES'):
            path = PROJECT_ROOT / f'assets/translations/fornax_{locale}'
            contexts = ET.parse(path.with_suffix('.ts')).findall('context')
            entries = [message for context in contexts if not context.findtext('name')
                       for message in context.findall('message')]
            messages = {message.findtext('source'): message for message in entries}
            self.assertEqual(len(messages), len(entries), 'Entradas duplicadas no contexto global')
            translator = QTranslator()
            self.assertTrue(translator.load(str(path.with_suffix('.qm'))))
            for source in sources:
                with self.subTest(locale=locale, source=source):
                    self.assertIn(source, messages)
                    translation = messages[source].find('translation')
                    self.assertNotIn(translation.get('type'), ('unfinished', 'obsolete', 'vanished'))
                    value = translation.text
                    self.assertTrue(value)
                    self.assertEqual(fields(source), fields(value))
                    self.assertEqual(translator.translate('', source), value)

    def test_error_messages_are_translated(self):
        # Os erros aparecem em avisos na tela; antes, saíam sempre em português.
        missing = []
        for name, path in program_files():
            if name.startswith(NOT_ON_SCREEN):
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                    missing += [f'{name}:{node.lineno} {text}' for argument in node.exc.args
                                for text in untranslated_texts(argument) if is_prose(text)]
        self.assertEqual(missing, [])

    def test_screen_texts_are_translated(self):
        missing = []
        for name, path in program_files():
            if name.startswith('features/cli/'):
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node, ast.Call) and called(node) in SHOWS_TEXT:
                    missing += [f'{name}:{node.lineno} {text}' for argument in node.args
                                for text in untranslated_texts(argument) if is_prose(text)]
        self.assertEqual(missing, [])

    def test_spanish_treats_the_person_the_same_way(self):
        # Sempre "usted" e "plantilla"; os textos já misturaram "tú" e "modelo".
        messages = {message.findtext('source'): message.findtext('translation') for message in
                    ET.parse(PROJECT_ROOT / 'assets/translations/fornax_es_ES.ts').iter('message')}
        informal = re.compile(r'(?<!se )\b(haz|elige|escribe|selecciona|arrastra|introduce|puedes|podrás|'
                              r'quieres|tienes|tu|tus|modelos?)\b', re.IGNORECASE)
        self.assertEqual([text for text in messages.values()
                          if informal.search(re.sub(r'\{[^{}]*\}', '', text))], [])

    def select(self, locale):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = QSettings(str(Path(folder.name) / 'language.ini'), QSettings.Format.IniFormat)

        def restore():
            settings.setValue('language/locale', 'pt_BR')
            initialize_i18n(self.app, settings)
        self.addCleanup(restore)
        settings.setValue('language/locale', locale)
        initialize_i18n(self.app, settings)

    def test_qt_buttons_follow_the_language_in_the_compiled_program(self):
        # O programa compilado não traz as traduções do Qt: elas vão junto das nossas.
        with TemporaryDirectory() as folder:
            copy_qt_translations(Path(folder))
            packaged = Path(folder) / 'assets/translations'
            self.assertEqual(sorted(path.name for path in packaged.iterdir()), sorted(QT_TRANSLATIONS))
            empty = Path(folder) / 'sem-qt'
            empty.mkdir()
            standard = QDialogButtonBox.StandardButton
            with patch.object(i18n, 'TRANSLATIONS_DIR', packaged), \
                    patch.object(i18n.QLibraryInfo, 'path', return_value=str(empty)):
                for locale, cancel, close in (('pt_BR', 'Cancelar', 'Fechar'), ('en_US', 'Cancel', 'Close'),
                                              ('es_ES', 'Cancelar', 'Cerrar')):
                    with self.subTest(locale=locale):
                        self.select(locale)
                        box = QDialogButtonBox(standard.Cancel | standard.Close)
                        self.assertEqual(box.button(standard.Cancel).text().replace('&', ''), cancel)
                        self.assertEqual(box.button(standard.Close).text().replace('&', ''), close)
        script = (PROJECT_ROOT / 'script_nuitka.py').read_text(encoding='utf-8')
        self.assertIn('copy_qt_translations(stage_dir)', script)

    def test_generated_file_names_follow_the_language(self):
        for locale, front, back, page, sheet in (
            ('pt_BR', '_frente', '_verso', '_pag2', 'Ana_Folha_03'),
            ('en_US', '_front', '_back', '_page2', 'Ana_Sheet_03'),
            ('es_ES', '_anverso', '_reverso', '_pag2', 'Ana_Hoja_03'),
        ):
            with self.subTest(locale=locale):
                self.select(locale)
                self.assertEqual((side_suffix(0), side_suffix(1), page_suffix(1)), (front, back, page))
                self.assertEqual(sheet_name('Ana', 3), sheet)
                for suffix in (front, back, page, '_frente', '_verso', '_pag12'):
                    self.assertEqual(without_suffix('Ana' + suffix), 'Ana')
                self.assertEqual(without_suffix('Ana_01'), 'Ana_01')

    def test_dates_follow_the_language(self):
        for locale, start in (('pt_BR', '05/12'), ('en_US', '12/5'), ('es_ES', '5/12')):
            with self.subTest(locale=locale):
                self.select(locale)
                self.assertTrue(_display_timestamp('2026-12-05T12:00:00').startswith(start))

    def test_decimals_follow_the_language(self):
        for locale, expected in (('pt_BR', '1,5'), ('en_US', '1.5'), ('es_ES', '1,5')):
            with self.subTest(locale=locale):
                self.select(locale)
                self.assertEqual(decimal_text(1.5), expected)

    def test_help_controls_and_export_labels_use_the_selected_language(self):
        app = QApplication.instance() or QApplication([])
        app.setQuitOnLastWindowClosed(False)
        with TemporaryDirectory() as temporary:
            settings = QSettings(str(Path(temporary) / 'language.ini'), QSettings.Format.IniFormat)
            try:
                for locale, heading, separate, grouped in (
                    ('en_US', 'Help Center', 'Separate PDFs', 'Combined PDF'),
                    ('es_ES', 'Centro de ayuda', 'PDF separado', 'PDF agrupado'),
                ):
                    settings.setValue('language/locale', locale)
                    initialize_i18n(app, settings)
                    dialog = HelpDialog()
                    text_panel = EditorDeTextoPanel()
                    properties = CaixaDeTextoPanel()
                    try:
                        self.assertEqual(dialog.windowTitle(), heading + ' — FORNAX Forge')
                        self.assertEqual(dialog.category_filter.itemText(0), tr('Todas as categorias'))
                        self.assertNotEqual(dialog.search.placeholderText(),
                                            'Buscar na ajuda… Ex.: máscara, guias, transparência')
                        self.assertEqual([entry[0] for entry in export_choices()],
                                         ['PNG', 'JPEG', separate, grouped])
                        self.assertEqual([entry[1] for entry in export_choices()],
                                         ['png', 'jpeg', 'pdf_item', 'pdf_grouped'])
                        for control, source in (
                            (text_panel.cbo_font, 'Selecionar a família da fonte'),
                            (text_panel.spin_size, 'Alterar o tamanho da fonte'),
                            (text_panel.btn_color, 'Selecionar a cor do texto'),
                            (properties.chk_link, '<b>HABILITAR LINK (URL)</b><br><br>Cria uma área clicável no PDF exportado.'),
                        ):
                            self.assertEqual(control.toolTip(), tr(source))
                            self.assertNotEqual(control.toolTip(), source)
                        # Os artigos acompanham o idioma do programa.
                        query, passage = {
                            'en_US': ('floating bar', 'eight positions'),
                            'es_ES': ('barra flotante', 'ocho posiciones'),
                        }[locale]
                        dialog.search.setText(query)
                        dialog.open_topic('UI-17')
                        self.assertIn(passage, dialog.content.toPlainText())
                        self.assertNotIn('Descrição ainda não disponível', dialog.content.toPlainText())
                    finally:
                        dialog.close()
                        dialog.deleteLater()
                        text_panel.deleteLater()
                        properties.deleteLater()
                        app.processEvents()
            finally:
                settings.setValue('language/locale', 'pt_BR')
                initialize_i18n(app, settings)


if __name__ == '__main__':
    unittest.main()
