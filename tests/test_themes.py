"""Temas da interface: contraste, cores calculadas, gerenciamento e troca rápida."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QApplication, QDialogButtonBox, QMainWindow, QMessageBox, QPushButton, QWidget,
)

from core.resources import PROJECT_ROOT
from core.themes import (
    BUILTIN_THEME_IDS, DEFAULT_THEME_ID, DERIVED_COLORS, WINDOW_TEMPLATE, apply_color,
    contrast_ratio, derived_color, readable_on, theme_manager, themed_style, themed_window,
)
from features.workspace.theme_dialogs import (
    CONTRAST_PAIRS, ThemeDialog, ThemeEditorDialog, color_groups, contrast_problems,
)

MARINHO_GOLD = '#d3a64f'


class ThemeColorsTest(unittest.TestCase):
    def test_contrast_ratio_matches_wcag_reference_values(self):
        self.assertAlmostEqual(contrast_ratio('#000000', '#ffffff'), 21.0, places=2)
        self.assertAlmostEqual(contrast_ratio('#777777', '#777777'), 1.0, places=2)
        # Dourado do Marinho: branco é ilegível (2,2:1); o tom escuro passa de 8:1.
        self.assertLess(contrast_ratio('#ffffff', MARINHO_GOLD), 2.3)
        self.assertGreater(contrast_ratio('#0e1622', MARINHO_GOLD), 8)

    def test_text_on_gold_button_is_dark_and_prefers_theme_tones(self):
        self.assertEqual(readable_on(MARINHO_GOLD), '#000000')
        self.assertEqual(readable_on(MARINHO_GOLD, ('#121316', '#efeff0')), '#121316')
        self.assertEqual(readable_on('#2a6eb2'), '#ffffff')

    def test_changing_the_main_button_recalculates_its_text_until_chosen_by_hand(self):
        # Carbono: o destaque dele é azul, então o dourado muda o resto.
        graphite = theme_manager().builtins['carbon']['colors']
        colors = apply_color(graphite, 'accent', MARINHO_GOLD)
        self.assertEqual(colors['accent'], MARINHO_GOLD)
        self.assertGreaterEqual(contrast_ratio(colors['on_accent'], MARINHO_GOLD), 4.5)
        self.assertNotEqual(colors['accent_hover'], graphite['accent_hover'])
        chosen = apply_color(colors, 'on_accent', '#ff00ff')
        kept = apply_color(chosen, 'accent', '#2a6eb2', manual={'on_accent'})
        self.assertEqual(kept['on_accent'], '#ff00ff')

    def test_every_derived_color_has_a_valid_automatic_value(self):
        for theme_id in BUILTIN_THEME_IDS:
            colors = theme_manager().builtins[theme_id]['colors']
            for role in DERIVED_COLORS:
                with self.subTest(theme=theme_id, role=role):
                    self.assertRegex(derived_color(colors, role), r'^#[0-9a-f]{6}$')


class BuiltinThemesTest(unittest.TestCase):
    def test_builtin_themes_define_every_color_instead_of_borrowing_from_marinho(self):
        reference = set(json.loads((PROJECT_ROOT / 'assets/themes/graphite.json').read_text())['colors'])
        for theme_id in BUILTIN_THEME_IDS:
            with self.subTest(theme=theme_id):
                data = json.loads((PROJECT_ROOT / 'assets/themes' / f'{theme_id}.json').read_text())
                self.assertEqual(set(data['colors']), reference)

    def test_builtin_themes_pass_the_contrast_checks_shown_in_the_editor(self):
        for theme_id in BUILTIN_THEME_IDS:
            with self.subTest(theme=theme_id):
                self.assertEqual(contrast_problems(theme_manager().builtins[theme_id]['colors']), [])

    def test_editor_lists_every_theme_color_once(self):
        roles = [role for _, group in color_groups() for role, _, _ in group]
        self.assertEqual(len(roles), len(set(roles)))
        self.assertEqual(set(roles), set(theme_manager().builtins['graphite']['colors']))
        for foreground, background, _ in CONTRAST_PAIRS:
            self.assertIn(foreground, roles)
            self.assertIn(background, roles)


class ThemeManagerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.manager = theme_manager()
        self.manager.select(DEFAULT_THEME_ID)
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.data_dir = Path(self.temporary.name)
        patcher = patch('core.themes.get_app_data_dir', return_value=self.data_dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.settings = QSettings(str(self.data_dir / 'settings.ini'), QSettings.Format.IniFormat)
        previous = self.manager.settings
        self.manager.settings = self.settings
        self.addCleanup(lambda: setattr(self.manager, 'settings', previous))
        self.addCleanup(lambda: self.manager.select(DEFAULT_THEME_ID))

    def test_application_stylesheet_stays_empty_and_windows_carry_the_common_rules(self):
        window = QMainWindow()
        self.addCleanup(window.deleteLater)
        themed_window(window, 'QMainWindow { background: @window@; }')
        child = QWidget(window)
        themed_style(child, 'QWidget { color: @text@; }')
        for theme_id in ('carbon', 'light'):
            self.manager.select(theme_id)
            self.assertEqual(self.app.styleSheet(), '')
            self.assertIn(self.manager.resolve(WINDOW_TEMPLATE), window.styleSheet())
            self.assertTrue(window.styleSheet().endswith(
                'QMainWindow { background: ' + self.manager.color('window') + '; }'))
            self.assertNotIn('QCheckBox::indicator', child.styleSheet())

    def test_marinho_was_merged_into_graphite(self):
        self.assertNotIn('dark', BUILTIN_THEME_IDS)
        self.assertFalse((PROJECT_ROOT / 'assets/themes/dark.json').exists())
        graphite = self.manager.builtins['graphite']['colors']
        self.assertEqual(graphite['accent'], MARINHO_GOLD)  # destaque do Marinho
        self.assertEqual(graphite['surface'], '#2f3137')  # escuro do Grafite
        # Quem tinha o Marinho salvo, ou a antiga opção de modo escuro, abre no Grafite.
        self.manager.select('carbon')
        self.manager.select('dark')
        self.assertEqual(self.manager.theme_id, 'graphite')
        for saved in ({'theme/id': 'dark'}, {'dark_mode': True}):
            settings = QSettings(str(self.data_dir / 'antigo.ini'), QSettings.Format.IniFormat)
            settings.clear()
            for key, value in saved.items():
                settings.setValue(key, value)
            self.manager.select('carbon')
            self.manager.initialize(settings)
            self.assertEqual(self.manager.theme_id, 'graphite', saved)

    def test_selecting_the_same_theme_again_does_not_restyle_the_interface(self):
        widget = QWidget()
        self.addCleanup(widget.deleteLater)
        themed_style(widget, 'QWidget { color: @text@; }')
        with patch.object(QWidget, 'setStyleSheet') as restyle:
            self.manager.select(DEFAULT_THEME_ID)
            self.manager.select(DEFAULT_THEME_ID, self.manager.builtins[DEFAULT_THEME_ID])
        restyle.assert_not_called()
        with patch.object(QWidget, 'setStyleSheet') as restyle:
            self.manager.select('carbon')
        restyle.assert_called()

    def test_custom_theme_can_be_created_renamed_edited_and_deleted(self):
        colors = apply_color(self.manager.current['colors'], 'accent', MARINHO_GOLD)
        theme_id = self.manager.save_custom('  Grafite   dourado ', colors)
        path = self.data_dir / 'themes' / f'{theme_id}.json'
        self.assertTrue(path.is_file())
        self.assertEqual(self.manager.theme_id, theme_id)
        self.assertEqual(self.manager.color('on_accent'), colors['on_accent'])
        self.assertEqual([(i, d['name']) for i, d in self.manager.custom_themes()],
                         [(theme_id, 'Grafite dourado')])

        edited = apply_color(colors, 'panel', '#303030')
        self.assertEqual(self.manager.save_custom('Dourado', edited, theme_id), theme_id)
        self.assertEqual(len(list((self.data_dir / 'themes').glob('*.json'))), 1)
        saved = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual((saved['name'], saved['colors']['panel']), ('Dourado', '#303030'))

        self.manager.persist()
        self.manager.delete_custom(theme_id)
        self.assertFalse(path.exists())
        self.assertEqual(self.manager.custom_themes(), [])
        self.assertEqual(self.settings.value('theme/id'), DEFAULT_THEME_ID)

    def test_builtin_themes_and_foreign_files_are_never_written_or_deleted(self):
        for theme_id in ('graphite', '../graphite', 'custom-x'):
            with self.subTest(theme_id=theme_id):
                with self.assertRaises(ValueError):
                    self.manager.delete_custom(theme_id)
                with self.assertRaises(ValueError):
                    self.manager.save_custom('Nome', self.manager.current['colors'], theme_id)
        with self.assertRaises(ValueError):
            self.manager.save_custom('   ', self.manager.current['colors'])


class ThemeDialogsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.manager = theme_manager()
        self.manager.select(DEFAULT_THEME_ID)
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.data_dir = Path(self.temporary.name)
        for target in ('core.themes.get_app_data_dir',):
            patcher = patch(target, return_value=self.data_dir)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(lambda: self.manager.select(DEFAULT_THEME_ID))

    def test_gold_main_button_gets_readable_text_in_the_editor_and_cancel_restores(self):
        editor = ThemeEditorDialog()
        self.addCleanup(editor.deleteLater)
        editor.set_color('accent', MARINHO_GOLD)
        self.assertEqual(self.manager.color('accent'), MARINHO_GOLD)
        self.assertGreaterEqual(contrast_ratio(self.manager.color('on_accent'), MARINHO_GOLD), 4.5)
        self.assertTrue(editor.summary.isHidden())

        editor.set_color('on_accent', '#ffffff')
        self.assertFalse(editor.auto_buttons['on_accent'].isHidden())
        self.assertFalse(editor.summary.isHidden())
        self.assertIn('2,2:1', editor.warnings['on_accent'].text())
        editor.set_color('accent', '#d4a650')
        self.assertEqual(self.manager.color('on_accent'), '#ffffff')

        editor.reset_automatic('on_accent')
        self.assertTrue(editor.auto_buttons['on_accent'].isHidden())
        self.assertGreaterEqual(contrast_ratio(self.manager.color('on_accent'), '#d4a650'), 4.5)

        editor.reject()
        self.assertEqual(self.manager.current, self.manager.builtins[DEFAULT_THEME_ID])

    def test_theme_dialog_edits_and_deletes_only_custom_themes(self):
        theme_id = self.manager.save_custom('Meu tema', self.manager.current['colors'])
        self.manager.select(DEFAULT_THEME_ID)
        dialog = ThemeDialog()
        self.addCleanup(dialog.deleteLater)
        self.assertFalse(dialog.btn_edit_theme.isEnabled())
        self.assertFalse(dialog.btn_delete_theme.isEnabled())
        self.assertFalse(dialog.builtin_note.isHidden())

        dialog.choice.setCurrentIndex(dialog.choice.findData(theme_id))
        self.assertEqual(self.manager.theme_id, theme_id)
        self.assertTrue(dialog.btn_edit_theme.isEnabled())
        self.assertTrue(dialog.btn_delete_theme.isEnabled())

        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No):
            dialog.delete_theme()
        self.assertTrue((self.data_dir / 'themes' / f'{theme_id}.json').exists())
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            dialog.delete_theme()
        self.assertFalse((self.data_dir / 'themes' / f'{theme_id}.json').exists())
        self.assertEqual(dialog.choice.findData(theme_id), -1)
        self.assertEqual(self.manager.theme_id, DEFAULT_THEME_ID)

    def test_editing_the_theme_in_use_keeps_the_saved_version_after_cancel(self):
        theme_id = self.manager.save_custom('Em uso', self.manager.current['colors'])
        dialog = ThemeDialog()
        self.addCleanup(dialog.deleteLater)

        def edit_and_save(editor):
            editor.name.setText('Em uso, revisado')
            editor.set_color('panel', '#303030')
            editor.save()
            return editor.result()

        with patch.object(ThemeEditorDialog, 'exec', edit_and_save):
            dialog.edit_theme()
        self.assertEqual(dialog.choice.currentText(), 'Em uso, revisado')
        dialog.reject()
        self.assertEqual(self.manager.theme_id, theme_id)
        self.assertEqual(self.manager.color('panel'), '#303030')

    def test_action_buttons_keep_their_height_when_the_theme_changes(self):
        # A janela principal tem min-height nos botões; ao refazer o estilo,
        # essa regra passava por cima do tamanho fixo e o botão encolhia.
        window = QWidget()
        self.addCleanup(window.deleteLater)
        themed_window(window, 'QPushButton { padding: 7px 10px; min-height: 20px; }')
        dialog = ThemeDialog(window)
        self.addCleanup(dialog.deleteLater)
        buttons = [dialog.buttons.button(standard) for standard in (
            QDialogButtonBox.StandardButton.Ok, QDialogButtonBox.StandardButton.Cancel)]
        sizes = [button.size() for button in buttons]
        self.assertTrue(all(size.height() >= 30 for size in sizes))

        other = next(theme for theme in BUILTIN_THEME_IDS if theme != self.manager.theme_id)
        dialog.choice.setCurrentIndex(dialog.choice.findData(other))
        self.assertEqual(self.manager.theme_id, other)
        self.assertEqual([button.minimumSize() for button in buttons], sizes)

        # O rodapé tem a altura dos botões; antes a janela ficava baixa demais
        # e cortava a parte de baixo deles.
        dialog.show()
        QApplication.processEvents()
        self.assertGreaterEqual(dialog.buttons.height(), sizes[0].height())
        dialog.reject()

    def test_delete_button_uses_the_danger_color_only_when_enabled(self):
        dialog = ThemeDialog()
        self.addCleanup(dialog.deleteLater)
        self.assertIn('QPushButton:enabled', dialog.btn_delete_theme.styleSheet())
        self.assertIsInstance(dialog.btn_delete_theme, QPushButton)


if __name__ == '__main__':
    unittest.main()
