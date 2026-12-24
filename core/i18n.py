"""Carregamento centralizado das traduções da interface do FORNAX."""

import re

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QTranslator

from core.macos import native_shortcut_text
from core.resources import PROJECT_ROOT, TRANSLATIONS_DIR, translation_path


LANGUAGE_SETTING = "language/locale"
# O idioma em que os textos são escritos no código, sem catálogo.
DEFAULT_LOCALE = "pt_BR"
# Para quem usa o computador em um idioma que o programa não tem.
FALLBACK_LOCALE = "en_US"
# Gravado pelo instalador do Windows com o idioma escolhido nele.
INSTALLER_CHOICE = PROJECT_ROOT / "instalacao.ini"
SUPPORTED_LANGUAGES = (
    ("pt_BR", "Português (Brasil)"),
    ("en_US", "English"),
    ("es_ES", "Español"),
)

_app_translator = None
_qt_translator = None
_current_locale = DEFAULT_LOCALE


def tr(source: str, disambiguation=None, n: int = -1) -> str:
    # Funções globais `tr()` são catalogadas pelo lupdate no contexto vazio.
    # No macOS, "Ctrl+V" dos textos aparece como "⌘V".
    return native_shortcut_text(QCoreApplication.translate("", source, disambiguation, n))


def current_locale() -> str:
    return _current_locale


def decimal_text(value, places: int = 1) -> str:
    """Número com casas decimais no idioma escolhido: 1,5 em português, 1.5 em inglês."""
    return f"{float(value):.{places}f}".replace(".", QLocale(_current_locale).decimalPoint())


def _supported(locale) -> bool:
    return locale in {code for code, _name in SUPPORTED_LANGUAGES}


def system_locale(languages=None) -> str:
    """O idioma do computador; inglês quando ele não é um dos nossos.

    É o idioma das telas do sistema, e não o do formato de datas e números:
    há quem use o Windows em inglês com as datas do Brasil.
    """
    languages = QLocale.system().uiLanguages() if languages is None else languages
    language = languages[0].replace("_", "-").split("-")[0].lower() if languages else ""
    return next((code for code, _name in SUPPORTED_LANGUAGES if code.split("_")[0] == language), FALLBACK_LOCALE)


def installer_locale() -> str | None:
    """O idioma escolhido ao instalar no Windows, se houver."""
    try:
        found = re.search(r"^idioma\s*=\s*(\w+)", INSTALLER_CHOICE.read_text(encoding="utf-8", errors="ignore"), re.M)
    except OSError:
        return None
    return found[1] if found and _supported(found[1]) else None


def preferred_locale(settings) -> str:
    """A escolha feita no programa; sem ela, a do instalador e, por fim, a do computador."""
    saved = str(settings.value(LANGUAGE_SETTING, "") or "")
    return saved if _supported(saved) else installer_locale() or system_locale()


def localized_file(path):
    """A versão do arquivo no idioma atual (``arte-en.jpg``), ou o próprio arquivo."""
    other = path.with_name(f"{path.stem}-{_current_locale.split('_')[0]}{path.suffix}")
    return other if other.is_file() else path


def set_preferred_locale(settings, locale: str) -> None:
    if not _supported(locale):
        raise ValueError(f"Idioma não suportado: {locale}")
    settings.setValue(LANGUAGE_SETTING, locale)
    settings.sync()


def initialize_i18n(app, settings) -> str:
    """Instala os tradutores antes da construção de qualquer janela."""
    global _app_translator, _qt_translator, _current_locale

    locale = preferred_locale(settings)
    _current_locale = locale

    if _app_translator is not None:
        app.removeTranslator(_app_translator)
    if _qt_translator is not None:
        app.removeTranslator(_qt_translator)
    _app_translator = QTranslator(app)
    _qt_translator = QTranslator(app)

    if locale != DEFAULT_LOCALE:
        catalog = translation_path(locale)
        if catalog.is_file() and _app_translator.load(str(catalog)):
            app.installTranslator(_app_translator)

    # Os textos do próprio Qt: Cancelar, Fechar, janela de cores. O programa
    # compilado leva os arquivos junto dos nossos (copy_qt_translations, em
    # scripts/release_tools.py); nos outros casos, vêm com o PySide6 instalado.
    for folder in (str(TRANSLATIONS_DIR), QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        if _qt_translator.load(QLocale(locale), "qtbase", "_", folder):
            app.installTranslator(_qt_translator)
            break
    return locale
