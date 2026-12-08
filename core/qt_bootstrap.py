"""Configure platform defaults before importing Qt or constructing its application."""

import os
import sys


def configure_qt_environment() -> None:
    """Use FreeType on Windows unless the caller selected another Qt platform.

    On macOS, name the process "FORNAX Forge" so the menu bar does not say
    "python" when running from source (the .app bundle already does this).
    """
    if sys.platform == 'win32':
        os.environ.setdefault('QT_QPA_PLATFORM', 'windows:fontengine=freetype')
    elif sys.platform == 'darwin':
        from core.branding import APP_DISPLAY_NAME
        from core.macos import set_process_name
        set_process_name(APP_DISPLAY_NAME)
