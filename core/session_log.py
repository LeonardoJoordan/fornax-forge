"""Registro de como cada sessão do programa terminou.

Quando o programa some da tela sem aviso, estes arquivos, na pasta de logs,
dizem se ele foi fechado ou se caiu:

- ``sessoes.log``: início e fim de cada sessão. Uma sessão sem fim é apontada
  na abertura seguinte.
- ``queda_nativa.log``: a pilha de uma falha dentro do Qt ou do Windows, que não
  passa pelo tratamento de erros do Python e por isso não abre "Erro fatal".

Nada do que foi digitado é registrado: só datas, versão, sistema, e nomes de
arquivos e funções do próprio programa.
"""

from __future__ import annotations

from datetime import datetime
import faulthandler
import platform
import sys

from core.diagnostic_logs import append_diagnostic_log
from core.paths import get_logs_dir
from core.version import APP_VERSION

SESSIONS_LOG = "sessoes.log"
NATIVE_LOG = "queda_nativa.log"
OPEN_MARKER = "sessao_aberta.txt"
MAX_NATIVE_BYTES = 256 * 1024

_native_file = None


def _write(message: str) -> None:
    append_diagnostic_log(SESSIONS_LOG, message, sanitize=False)


def _system() -> str:
    if sys.platform == "win32":
        # platform.platform() consulta o WMI, que pode levar segundos num
        # computador antigo; isto lê direto do Windows.
        version = sys.getwindowsversion()
        return f"Windows {version.major}.{version.minor}.{version.build}"
    return platform.platform()


def start_session() -> None:
    """Abre os registros. Nenhuma falha aqui pode impedir o programa de abrir."""
    global _native_file
    try:
        marker = get_logs_dir() / OPEN_MARKER
        if marker.exists():
            previous = marker.read_text(encoding="utf-8", errors="replace").strip()
            _write(f"A sessão iniciada em {previous} terminou sem registro de fechamento: "
                   "o programa caiu, foi encerrado à força ou o computador desligou.")
        started = f"{datetime.now():%Y-%m-%d %H:%M:%S} (versão {APP_VERSION})"
        marker.write_text(started, encoding="utf-8")
        _write(f"Início: versão {APP_VERSION}, {_system()}")
    except (OSError, ValueError):
        pass
    try:
        path = get_logs_dir() / NATIVE_LOG
        # O arquivo fica aberto até o fim: a troca só pode ser feita aqui.
        if path.exists() and path.stat().st_size > MAX_NATIVE_BYTES:
            path.replace(path.with_name(f"{NATIVE_LOG}.1"))
        _native_file = path.open("a", encoding="utf-8", buffering=1)
        _native_file.write(f"=== {datetime.now():%Y-%m-%d %H:%M:%S} versão {APP_VERSION} ===\n")
        faulthandler.enable(file=_native_file, all_threads=True)
    except (OSError, ValueError, RuntimeError):
        _native_file = None


def note_session(message: str) -> None:
    """Anota um acontecimento da sessão, sem conteúdo do usuário."""
    try:
        _write(message)
    except (OSError, ValueError):
        pass


def end_session() -> None:
    """Marca que o programa terminou por conta própria."""
    global _native_file
    if _native_file is not None:
        faulthandler.disable()
        _native_file.close()
        _native_file = None
    try:
        _write("Fim: o programa encerrou normalmente.")
        (get_logs_dir() / OPEN_MARKER).unlink(missing_ok=True)
    except (OSError, ValueError):
        pass
