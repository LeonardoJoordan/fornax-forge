import os
from pathlib import Path

from PySide6.QtCore import QSettings


SETTINGS_ORGANIZATION = "FORNAX Forge"
SETTINGS_APPLICATION = "MainApp"
LEGACY_SETTINGS_ORGANIZATION = "Projeto ComSoc"
LEGACY_SETTINGS_APPLICATION = "MainApp"
MIGRATION_MARKER = "migration/comsocSettingsCopied"
# Pasta alternativa para as preferências, em arquivos .ini. Usada pelos testes:
# no macOS (e no registro do Windows) as preferências nativas ignoram HOME e
# as variáveis XDG, e os testes gravariam nas preferências reais do usuário.
SETTINGS_DIR_ENV = "FORNAX_SETTINGS_DIR"


def _open_settings(organization: str, application: str) -> QSettings:
    directory = os.environ.get(SETTINGS_DIR_ENV)
    if directory:
        path = Path(directory) / organization / f"{application}.ini"
        return QSettings(str(path), QSettings.Format.IniFormat)
    return QSettings(organization, application)


def get_app_settings() -> QSettings:
    """Abre preferências FORNAX e copia chaves COMSOC que ainda não existem."""
    settings = _open_settings(SETTINGS_ORGANIZATION, SETTINGS_APPLICATION)
    if settings.value(MIGRATION_MARKER, False, type=bool):
        return settings

    legacy = _open_settings(LEGACY_SETTINGS_ORGANIZATION, LEGACY_SETTINGS_APPLICATION)
    existing = set(settings.allKeys())
    for key in legacy.allKeys():
        if key not in existing:
            settings.setValue(key, legacy.value(key))
    settings.setValue(MIGRATION_MARKER, True)
    settings.sync()
    return settings
