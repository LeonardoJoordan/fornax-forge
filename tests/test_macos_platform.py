"""Comportamento nativo no macOS, conferido também nas outras plataformas."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shiboken6 import isValid
from PySide6.QtCore import QEvent, QSettings
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QLabel

from core import settings as app_settings
from core.help_catalog import read_catalog
from core.macos import native_shortcut_text
from core.resources import HELP_DIR, PROJECT_ROOT
from features.workspace.main_window import MainWindow, _same_file


class ShortcutTextTest(unittest.TestCase):
    def test_written_shortcuts_use_mac_symbols_only_on_macos(self):
        cases = {
            'Negrito (Ctrl+B)': 'Negrito (⌘B)',
            'Agrupar (Ctrl+Shift+G)': 'Agrupar (⇧⌘G)',
            'Refazer (Ctrl+Y / Ctrl+Shift+Z)': 'Refazer (⌘Y / ⇧⌘Z)',
            'Ampliar (Ctrl +)': 'Ampliar (⌘ +)',
            'Ajustar à janela (Ctrl 0)': 'Ajustar à janela (⌘ 0)',
            'Ctrl + clique escolhe': '⌘ + clique escolhe',
            'Segure **Ctrl** ao clicar': 'Segure **⌘** ao clicar',
            'Control Center e Ctrlx': 'Control Center e Ctrlx',
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(native_shortcut_text(text, macos=True), expected)
                self.assertEqual(native_shortcut_text(text, macos=False), text)

    def test_help_articles_follow_the_platform(self):
        path = HELP_DIR / 'pt_BR' / 'catalog.json'
        with patch('core.help_catalog.native_shortcut_text',
                   side_effect=lambda text: native_shortcut_text(text, macos=True)):
            mac = read_catalog(path)
        with patch('core.help_catalog.native_shortcut_text',
                   side_effect=lambda text: native_shortcut_text(text, macos=False)):
            other = read_catalog(path)
        mac_text = ''.join(topic.markdown + topic.title for topic in mac.topics)
        other_text = ''.join(topic.markdown + topic.title for topic in other.topics)
        self.assertIn('Ctrl', other_text)
        self.assertNotIn('Ctrl', mac_text)
        self.assertIn('⌘', mac_text)


class SettingsLocationTest(unittest.TestCase):
    def test_settings_directory_override_keeps_real_preferences_untouched(self):
        with TemporaryDirectory() as temporary, \
                patch.dict(os.environ, {app_settings.SETTINGS_DIR_ENV: temporary}):
            settings = app_settings.get_app_settings()
            settings.setValue('teste/valor', 7)
            settings.sync()
            expected = (Path(temporary) / app_settings.SETTINGS_ORGANIZATION
                        / f'{app_settings.SETTINGS_APPLICATION}.ini')
            self.assertEqual(Path(settings.fileName()), expected)
            self.assertEqual(settings.format(), QSettings.Format.IniFormat)
            self.assertTrue(expected.is_file())

    def test_test_runner_isolates_settings_and_temporary_files(self):
        sys.path.insert(0, str(PROJECT_ROOT / 'tests'))
        try:
            import run_tests
        finally:
            sys.path.pop(0)
        with TemporaryDirectory() as temporary:
            home = Path(os.path.realpath(temporary))
            env = run_tests._isolated_environment(home)
            self.assertEqual(env['FORNAX_SETTINGS_DIR'], str(home / 'settings'))
            for name in ('TMPDIR', 'TEMP', 'TMP'):
                self.assertEqual(env[name], str(home / 'tmp'))
            if sys.platform == 'win32' and env['QT_QPA_PLATFORM'] == 'offscreen':
                self.assertTrue(Path(env['QT_QPA_FONTDIR']).is_dir())


class SameFileTest(unittest.TestCase):
    def test_links_and_letter_case_name_the_same_model(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'real').mkdir()
            model = root / 'real' / 'modelo.fornax'
            model.write_bytes(b'x')
            if sys.platform == 'win32':
                # O link simbólico pede administrador no Windows; a junção, não.
                import _winapi
                _winapi.CreateJunction(str(root / 'real'), str(root / 'atalho'))
            else:
                (root / 'atalho').symlink_to(root / 'real', target_is_directory=True)
            self.assertTrue(_same_file(root / 'atalho' / 'modelo.fornax', model))
            self.assertFalse(_same_file(root / 'real' / 'outro.fornax', model))
            upper = root / 'real' / 'MODELO.fornax'
            self.assertEqual(_same_file(upper, model), upper.exists())


class NativeMenuTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(patch('core.paths._data_home', return_value=self.root / 'data'))
        self.enterContext(patch.object(MainWindow, '_ensure_starter_pack', lambda self: None))
        self.enterContext(patch.object(MainWindow, '_reload_models_from_disk', lambda self, **kwargs: None))

    def test_only_quit_and_about_move_to_the_application_menu(self):
        settings = QSettings(str(self.root / 'settings.ini'), QSettings.Format.IniFormat)
        with patch('features.workspace.main_window.get_app_settings', return_value=settings):
            window = MainWindow()
        self.addCleanup(self.dispose, window)
        roles = {action.text(): action.menuRole()
                 for action in window.menuBar().findChildren(QAction) if action.text()}
        self.assertEqual(roles.pop('Sair'), QAction.MenuRole.QuitRole)
        self.assertEqual(roles.pop('Sobre o FORNAX Forge'), QAction.MenuRole.AboutRole)
        # "Configurar saída…" seria levado ao menu do aplicativo pela heurística.
        self.assertEqual(roles['Configurar saída…'], QAction.MenuRole.NoRole)
        self.assertEqual(set(roles.values()), {QAction.MenuRole.NoRole})

    @unittest.skipUnless(sys.platform == 'darwin', 'A fonte padrão menor que a do tema é do macOS')
    def test_output_labels_fit_their_text(self):
        settings = QSettings(str(self.root / 'settings.ini'), QSettings.Format.IniFormat)
        with patch('features.workspace.main_window.get_app_settings', return_value=settings):
            window = MainWindow()
        self.addCleanup(self.dispose, window)
        window.show()
        for width in (window.minimumWidth(), 1400):
            window.resize(width, 800)
            self.app.processEvents()
            labels = [window.findChild(QLabel, name)
                      for name in ('outputDestinationLabel', 'outputFormatLabel')]
            for label in labels:
                with self.subTest(width=width, label=label.text()):
                    self.assertGreaterEqual(label.width(), label.sizeHint().width())
            self.assertEqual(labels[0].width(), labels[1].width())

    def dispose(self, window):
        if isValid(window):
            window.close()
            window.deleteLater()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()


@unittest.skipUnless(sys.platform == 'darwin', 'Consulta Mach só existe no macOS')
class MacMemoryTest(unittest.TestCase):
    def test_available_memory_is_measured_and_plausible(self):
        from core.performance import available_memory_bytes
        total = int(subprocess.run(['sysctl', '-n', 'hw.memsize'], capture_output=True,
                                   text=True, check=True).stdout)
        available = available_memory_bytes()
        self.assertIsInstance(available, int)
        self.assertGreater(available, 0)
        self.assertLessEqual(available, total)


@unittest.skipUnless(sys.platform == 'darwin', 'Nome do processo só existe no macOS')
class ProcessNameTest(unittest.TestCase):
    def test_menu_bar_name_is_the_product_and_not_python(self):
        # Processo novo: o nome precisa ser aplicado antes de o Qt existir.
        code = ('from core.qt_bootstrap import configure_qt_environment\n'
                'configure_qt_environment()\n'
                'import ctypes, ctypes.util\n'
                'from PySide6.QtWidgets import QApplication\n'
                'app = QApplication([])\n'
                'objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))\n'
                'objc.objc_getClass.restype = objc.sel_registerName.restype = ctypes.c_void_p\n'
                'send = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)'
                '(ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value)\n'
                'text = ctypes.CFUNCTYPE(ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p)'
                '(ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value)\n'
                'bundle = send(objc.objc_getClass(b"NSBundle"), objc.sel_registerName(b"mainBundle"))\n'
                'name = send(bundle, objc.sel_registerName(b"infoDictionary"))\n'
                'key = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)'
                '(ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value)'
                '(objc.objc_getClass(b"NSString"), objc.sel_registerName(b"stringWithUTF8String:"), b"CFBundleName")\n'
                'get = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)'
                '(ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value)\n'
                'value = get(name, objc.sel_registerName(b"objectForKey:"), key)\n'
                'print(text(value, objc.sel_registerName(b"UTF8String")).decode())\n')
        result = subprocess.run([sys.executable, '-c', code], cwd=PROJECT_ROOT,
                                capture_output=True, text=True, timeout=60,
                                env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip().splitlines()[-1], 'FORNAX Forge')


if __name__ == '__main__':
    unittest.main()
