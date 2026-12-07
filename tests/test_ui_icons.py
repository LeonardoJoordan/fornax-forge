"""Os ícones da interface vêm de tools/generate_icons.py e precisam existir."""
import importlib.util
import os
import re
import sys
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QByteArray
from PySide6.QtSvg import QSvgRenderer

ICONS_DIR = ROOT / 'assets' / 'icons' / 'ui'
FOLDERS = {'object': 'objects', 'state': 'state', 'action': 'actions',
           'align': 'align', 'navigation': 'navigation'}


def load_generator():
    spec = importlib.util.spec_from_file_location('generate_icons', ROOT / 'tools' / 'generate_icons.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class UiIconsTest(unittest.TestCase):
    def test_files_match_the_generator(self):
        generator = load_generator()
        expected = {f'{name}.svg': generator.render(body) for name, body in generator.ICONS.items()}
        present = {path.relative_to(ICONS_DIR).as_posix() for path in ICONS_DIR.rglob('*.svg')}
        self.assertEqual(present, set(expected), 'Rode python tools/generate_icons.py')
        for name, content in expected.items():
            with self.subTest(icon=name):
                self.assertEqual((ICONS_DIR / name).read_text(encoding='utf-8'), content,
                                 'Rode python tools/generate_icons.py')

    def test_every_icon_is_a_valid_monochrome_svg(self):
        for path in sorted(ICONS_DIR.rglob('*.svg')):
            with self.subTest(icon=path.name):
                data = path.read_bytes()
                self.assertTrue(QSvgRenderer(QByteArray(data)).isValid())
                # A cor vem do tema: nenhuma cor fixa no desenho.
                self.assertIsNone(re.search(rb'#[0-9a-fA-F]{3,6}\b', data))

    def test_icons_named_in_the_code_exist(self):
        pattern = re.compile(r"\b(object|state|action|align|navigation)_icon_path\(\s*['\"]([^'\"]+)['\"]")
        sources = [*ROOT.joinpath('features').rglob('*.py'), *ROOT.joinpath('core').rglob('*.py')]
        missing = []
        for source in sources:
            for kind, name in pattern.findall(source.read_text(encoding='utf-8')):
                if not (ICONS_DIR / FOLDERS[kind] / f'{name}.svg').is_file():
                    missing.append(f'{source.relative_to(ROOT)}: {FOLDERS[kind]}/{name}')
        self.assertEqual(missing, [])


if __name__ == '__main__':
    unittest.main()
