"""A versão pode mudar sem criar outra instalação ou biblioteca de modelos."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from core.paths import APP_ID, WINDOWS_APP_DIR, get_models_dir
from core.settings import SETTINGS_APPLICATION, SETTINGS_ORGANIZATION
from core.version import APP_VERSION, NUMERIC_VERSION


ROOT = Path(__file__).resolve().parents[1]


class ReleaseIdentityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_installer_version_matches_runtime(self):
        installer = (ROOT / 'instalador.iss').read_text(encoding='utf-8')
        version = re.search(r'^#define AppVersion "([^"]+)"$', installer, re.M)
        self.assertIsNotNone(version)
        self.assertEqual(version.group(1), APP_VERSION)

    def test_file_metadata_uses_only_numbers(self):
        # Com "-alpha.1", o Nuitka e o Inno Setup recusariam a compilação.
        self.assertRegex(NUMERIC_VERSION, r'^\d+\.\d+\.\d+$')
        self.assertTrue(APP_VERSION == NUMERIC_VERSION or APP_VERSION.startswith(NUMERIC_VERSION + '-'))
        installer = (ROOT / 'instalador.iss').read_text(encoding='utf-8').splitlines()
        self.assertIn('VersionInfoVersion={#NumericVersion}', installer)
        self.assertIn('VersionInfoProductVersion={#NumericVersion}', installer)

    def test_upgrade_keeps_published_windows_identity_and_directory(self):
        # Identidade publicada no instalador 1.0.1, independente da nova versão.
        installer = (ROOT / 'instalador.iss').read_text(encoding='utf-8')
        for line in (
            'AppId={{F0599521-F254-4070-91F0-A13FF6F788DA}',
            '#define AppName "FORNAX Forge"',
            '#define AppExeName "FORNAX_Forge.exe"',
            'DefaultDirName={autopf}\\FORNAX Forge',
            'UsePreviousAppDir=yes',
            'PrivilegesRequired=admin',
            'ArchitecturesInstallIn64BitMode=x64compatible',
        ):
            self.assertIn(line, installer.splitlines())

    def test_data_and_settings_keep_published_names(self):
        self.assertEqual(APP_ID, 'com.leobelisario.FornaxForge')
        self.assertEqual(WINDOWS_APP_DIR, 'FornaxForge')
        self.assertEqual((SETTINGS_ORGANIZATION, SETTINGS_APPLICATION),
                         ('FORNAX Forge', 'MainApp'))
        manifest = (ROOT / 'com.leobelisario.FornaxForge.yaml').read_text()
        self.assertIn(f'app-id: {APP_ID}', manifest.splitlines())

    def test_version_change_reuses_existing_models_and_assets(self):
        previous_version = self.app.applicationVersion()
        self.addCleanup(self.app.setApplicationVersion, previous_version)
        with TemporaryDirectory() as temporary:
            for system, directory in (('Windows', WINDOWS_APP_DIR), ('Linux', APP_ID)):
                with self.subTest(system=system), \
                        patch('core.paths.platform.system', return_value=system), \
                        patch('core.paths._data_home', return_value=Path(temporary) / system):
                    self.app.setApplicationVersion('1.0.1')
                    models = get_models_dir()
                    model = models / 'Meu modelo'
                    model.mkdir()
                    saved = {'model.json': b'{"name":"Meu modelo"}',
                             'background.png': b'asset preservado'}
                    for name, content in saved.items():
                        (model / name).write_bytes(content)
                    self.app.setApplicationVersion(APP_VERSION)
                    reopened = get_models_dir()
                    self.assertEqual(reopened, Path(temporary) / system / directory / 'models')
                    self.assertEqual(reopened, models)
                    for name, content in saved.items():
                        self.assertEqual((reopened / model.name / name).read_bytes(), content)


    def test_linux_package_carries_input_methods_for_accents(self):
        # Sem compose/IBus no AppImage, ´ seguido de a não formava á no Linux.
        from scripts.release_tools import qt_plugin_families, remove_unavailable_input_plugins
        self.assertIn('platforminputcontexts', qt_plugin_families('Linux').split(','))
        for system in ('Windows', 'Darwin'):
            self.assertNotIn('platforminputcontexts', qt_plugin_families(system))
        script = (ROOT / 'script_nuitka.py').read_text(encoding='utf-8')
        self.assertIn('--include-qt-plugins={qt_plugin_families(', script)
        self.assertIn('remove_unavailable_input_plugins(standalone)', script)
        with TemporaryDirectory() as folder:
            plugins = Path(folder) / 'PySide6' / 'qt-plugins' / 'platforminputcontexts'
            plugins.mkdir(parents=True)
            names = ('libcomposeplatforminputcontextplugin.so', 'libibusplatforminputcontextplugin.so',
                     'libqtvirtualkeyboardplugin.so')
            for name in names:
                (plugins / name).write_bytes(b'')
            remove_unavailable_input_plugins(Path(folder))
            self.assertEqual(sorted(path.name for path in plugins.iterdir()), sorted(names[:2]))

    def test_every_linux_system_library_has_its_license_notice(self):
        from scripts.release_tools import LINUX_NATIVE
        folder = ROOT / 'docs' / 'licenses' / 'linux-native'
        records = json.loads((folder / 'packages.json').read_text(encoding='utf-8'))
        self.assertEqual([record['artifact'] for record in records], list(LINUX_NATIVE))
        self.assertEqual({record['notice'] for record in records},
                         {path.name for path in folder.glob('*-copyright.txt')})

    def test_linux_package_without_the_window_library_is_refused(self):
        # Sem a libxcb-cursor, o AppImage não abria num Ubuntu recém-instalado.
        from scripts.release_tools import LINUX_NATIVE, check_native_libraries
        self.assertIn('libxcb-cursor.so.0', LINUX_NATIVE)
        with TemporaryDirectory() as folder:
            artifact = Path(folder)
            for name in (*LINUX_NATIVE, 'libQt6Core.so.6', 'libicuuc.so.73', 'math.so'):
                (artifact / name).write_bytes(b'')
            check_native_libraries(artifact)
            (artifact / 'libxcb-cursor.so.0').unlink()
            with self.assertRaises(ValueError):
                check_native_libraries(artifact)
            (artifact / 'libxcb-cursor.so.0').write_bytes(b'')
            (artifact / 'libnova.so.1').write_bytes(b'')
            with self.assertRaises(ValueError):
                check_native_libraries(artifact)

    def test_appimage_is_built_on_the_older_ubuntu(self):
        # Compilado num Linux novo, o programa não abre nos mais antigos.
        recipe = (ROOT / 'scripts' / 'ubuntu-2204.Dockerfile').read_text(encoding='utf-8')
        self.assertIn('FROM ubuntu:22.04', recipe.splitlines())
        script = (ROOT / 'script_appimage_ubuntu.sh').read_text(encoding='utf-8')
        self.assertIn('OLDEST_GLIBC="GLIBC_2.35"', script.splitlines())


if __name__ == '__main__':
    unittest.main()
