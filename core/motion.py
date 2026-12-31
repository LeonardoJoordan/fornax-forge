"""Preferência do sistema por menos animação. O Qt 6.11 ainda não a informa."""
import os
from pathlib import Path
import re
import subprocess
import sys


def _output(*command):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=0.5)
    except (OSError, subprocess.SubprocessError):
        return ''
    return done.stdout.strip() if done.returncode == 0 else ''


def _windows():
    import ctypes
    enabled = ctypes.c_int(1)
    # SPI_GETCLIENTAREAANIMATION: "Efeitos de animação", nas opções de acessibilidade.
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
    return not enabled.value


def _linux():
    desktop = os.environ.get('XDG_CURRENT_DESKTOP', '').lower()
    if 'kde' in desktop:
        home = os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config'
        try:
            text = (Path(home) / 'kdeglobals').read_text(encoding='utf-8', errors='replace')
        except OSError:
            return False
        factor = re.search(r'^AnimationDurationFactor=([\d.]+)\s*$', text, re.MULTILINE)
        return bool(factor) and float(factor[1]) == 0
    family = 'cinnamon' if 'cinnamon' in desktop else 'gnome'
    return _output('gsettings', 'get', f'org.{family}.desktop.interface', 'enable-animations') == 'false'


def reduced_motion():
    """Verdadeiro quando a pessoa pediu menos animação; na dúvida, falso."""
    try:
        if sys.platform == 'win32':
            return _windows()
        if sys.platform == 'darwin':
            return _output('defaults', 'read', 'com.apple.universalaccess', 'reduceMotion') == '1'
        return _linux()
    except (OSError, ValueError, AttributeError):
        return False
