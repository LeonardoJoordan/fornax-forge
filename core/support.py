"""Suporte: o e-mail já preenchido e o relatório de erro que a pessoa anexa.

O programa não envia nada sozinho. Ele abre o e-mail pronto no programa da
pessoa ou no navegador, e ela vê tudo antes de enviar. O endereço é o mesmo de
outros projetos: o começo do assunto, entre colchetes, nunca muda nem é
traduzido, para servir de filtro.

Nem o e-mail nem o relatório levam o que foi digitado: nada da tabela, dos
textos, dos nomes de modelos ou de arquivos.
"""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import platform
import re
import sys
from urllib.parse import quote

from PySide6.QtCore import QStandardPaths

from core.branding import APP_DISPLAY_NAME
from core.i18n import current_locale, tr
from core.paths import get_fallback_logs_dir, get_logs_dir
from core.session_log import NATIVE_LOG, SESSIONS_LOG
from core.version import APP_VERSION

SUPPORT_EMAIL = "contact@leobelisario.com"

ERROR, DEFECT, IDEA, CONTACT = "erro", "defeito", "sugestao", "contato"
KINDS = (ERROR, DEFECT, IDEA, CONTACT)

# O Windows corta endereços com mais de 2.048 caracteres, inclusive os de e-mail.
MAX_URL = 1900

CRASH_LOG = "crash_log.txt"
_TAIL_LINES = 300
_FLATPAK_FOLDER = "FORNAX_Forge_Saida"  # a única pasta de documentos liberada no Flatpak


def _in_flatpak() -> bool:
    return Path("/.flatpak-info").exists()


def system_name() -> str:
    if sys.platform == "win32":
        # platform.platform() consulta o WMI, lento em computadores antigos.
        version = sys.getwindowsversion()
        return f"Windows {11 if version.build >= 22000 else version.major} ({version.build})"
    if sys.platform == "darwin":
        return f"macOS {platform.mac_ver()[0]}"
    try:
        name = platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    except OSError:
        name = "Linux"
    package = "Flatpak" if _in_flatpak() else "AppImage" if os.environ.get("APPIMAGE") else ""
    return f"{name}, {package}" if package else name


def program_line(screen: str = "") -> str:
    """Versão, sistema, idioma e, quando ajuda, o tamanho da tela."""
    return " · ".join(filter(None, (
        f"{APP_DISPLAY_NAME} {APP_VERSION}", system_name(), current_locale(), screen)))


# --- e-mail ------------------------------------------------------------------

def subject(kind: str) -> str:
    label = {ERROR: tr("Erro"), DEFECT: tr("Defeito"), IDEA: tr("Sugestão"), CONTACT: tr("Contato")}[kind]
    return f"[{APP_DISPLAY_NAME}] {label} ({APP_VERSION}): "


def body(kind: str, screen: str = "") -> str:
    questions = {
        ERROR: (tr("O que eu estava fazendo:"), tr("O que aconteceu:"),
                tr("Foi só uma vez ou sempre acontece:")),
        DEFECT: (tr("Em que tela ou botão:"), tr("O que acontece:"), tr("O que eu esperava:")),
        IDEA: (tr("Minha ideia:"), tr("Em que parte do programa:"), tr("Como ela ajudaria:")),
        CONTACT: ("",),
    }[kind]
    lines = []
    for question in questions:
        lines += [question, "", ""]
    if kind == ERROR:
        lines += [tr("(Não esqueça de anexar o relatório do erro.)"), ""]
    return "\n".join([*lines, "--", program_line(screen)])


def _escaped(text: str) -> str:
    return quote(text.replace("\n", "\r\n"), safe="")


def mail_url(kind: str, screen: str = "") -> str:
    """Abre no programa de e-mail do computador."""
    return (f"mailto:{SUPPORT_EMAIL}?subject={_escaped(subject(kind))}"
            f"&body={_escaped(body(kind, screen))}")


def gmail_url(kind: str, screen: str = "") -> str:
    """Abre no Gmail, pelo navegador, para quem não tem programa de e-mail."""
    return (f"https://mail.google.com/mail/?view=cm&fs=1&to={_escaped(SUPPORT_EMAIL)}"
            f"&su={_escaped(subject(kind))}&body={_escaped(body(kind, screen))}")


# --- relatório ---------------------------------------------------------------

def _without_home(text: str) -> str:
    """Tira a pasta da pessoa, que costuma ter o nome dela."""
    home = str(Path.home())
    if len(home) < 4:  # "/" ou "C:\": trocar estragaria todos os caminhos
        return text
    for variant in {home, home.replace("\\", "/")}:
        text = re.sub(re.escape(variant), "~", text, flags=re.IGNORECASE)
    return text


def _tail(path: Path) -> str:
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(content.splitlines()[-_TAIL_LINES:]).strip()


def error_report() -> str:
    """Junta num texto só o fim de cada registro de falhas."""
    heading = tr("Relatório de erro do {programa}").format(programa=APP_DISPLAY_NAME)
    parts = [f"{heading}, {datetime.now():%Y-%m-%d %H:%M:%S}\n{program_line()}"]
    titles = {CRASH_LOG: tr("Erros do programa"), NATIVE_LOG: tr("Falhas do sistema e do Qt"),
              SESSIONS_LOG: tr("Aberturas e fechamentos")}
    for folder in (get_logs_dir, get_fallback_logs_dir):
        try:
            root = folder()
        except (OSError, ValueError):
            continue
        for name, title in titles.items():
            content = _tail(root / name)
            if content:
                parts.append(f"===== {title} ({name}) =====\n{content}")
    return _without_home("\n\n".join(parts)) + "\n"


def desktop_dir() -> Path | None:
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
    return Path(location) if location else None


def _report_folders():
    """Primeiro onde a pessoa acha o arquivo sem ajuda."""
    documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    if _in_flatpak():
        # O programa isolado não enxerga a Área de Trabalho.
        if documents:
            yield Path(documents) / _FLATPAK_FOLDER, True
    else:
        if desktop_dir() is not None:
            yield desktop_dir(), False
        if documents:
            yield Path(documents), False
    yield get_logs_dir(), False


def save_error_report() -> Path:
    """Grava o relatório, sem nunca escrever por cima de outro arquivo."""
    content = error_report()
    stem = f"{tr('relatorio-fornax')}-{datetime.now():%Y-%m-%d-%H%M%S}"
    failure = None
    for folder, create in _report_folders():
        try:
            if create:
                folder.mkdir(parents=True, exist_ok=True)
            for number in range(1, 100):
                path = folder / (f"{stem}.txt" if number == 1 else f"{stem}-{number}.txt")
                try:
                    with path.open("x", encoding="utf-8") as stream:
                        stream.write(content)
                    return path
                except FileExistsError:
                    continue
        except OSError as error:
            failure = error
    raise failure or OSError(tr("Nenhuma pasta disponível para o relatório."))
