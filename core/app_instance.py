"""Instância única e encaminhamento local de arquivos abertos pelo sistema."""

from __future__ import annotations

from enum import Enum
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QDeadlineTimer, QObject, QThread, Signal, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from core.paths import APP_ID
from core.file_transactions import file_lock

MAX_MESSAGE_BYTES = 256 * 1024
MAX_OPEN_FILES = 32
# Quanto a segunda abertura espera pela primeira. Num computador lento, o
# programa leva segundos para abrir, e a pessoa clica no ícone de novo.
BUSY_TIMEOUT_MS = 10_000
RETRY_MS = 200


class Start(Enum):
    PRIMARY = "primary"      # este processo é o programa
    FORWARDED = "forwarded"  # o que já estava aberto recebeu o pedido
    BUSY = "busy"            # há um aberto, mas ele não respondeu a tempo


def _server_name() -> str:
    owner = hashlib.sha256(str(Path.home()).encode("utf-8")).hexdigest()[:12]
    return f"{APP_ID}-{owner}"


def _claim_mutex():
    """Trava do Windows que só um programa tem; o sistema a solta se ele cair.

    O nome do servidor local não basta: no Windows, dois processos podem usar o
    mesmo nome. Com o primeiro travado e o ícone clicado mais de 16 vezes, as
    conexões reservadas acabavam e um segundo programa abria.
    Devolve None se outro processo já a tem, e 0 se o Windows não a criou: nesse
    caso o programa segue só com o nome do servidor, como antes.
    """
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.CreateMutexW(None, False, f"Global\\{_server_name()}")
    error = ctypes.get_last_error()
    access_denied, already_exists = 5, 183
    if not handle:
        # Negado: a trava é de um FORNAX aberto como administrador.
        return None if error == access_denied else 0
    if error == already_exists:
        kernel32.CloseHandle(handle)
        return None
    return handle


def _release_mutex(handle) -> None:
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle(handle)


class ApplicationInstance(QObject):
    filesReceived = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.server = None
        self._mutex = None
        self._clients = set()

    def start(self, paths: list[str], timeout_ms: int = BUSY_TIMEOUT_MS) -> Start:
        """Torna-se o programa ou entrega os arquivos ao que já está aberto."""
        deadline = QDeadlineTimer(timeout_ms)
        while True:
            # A entrega só termina quando o outro programa lê a mensagem.
            if self.forward_to_running(paths, max(1000, deadline.remainingTime())):
                return Start.FORWARDED
            if self.listen():
                return Start.PRIMARY
            if deadline.hasExpired():
                return Start.BUSY
            QThread.msleep(RETRY_MS)

    @staticmethod
    def forward_to_running(paths: list[str], timeout_ms: int = 1000) -> bool:
        if len(paths) > MAX_OPEN_FILES:
            return False
        socket = QLocalSocket()
        socket.connectToServer(_server_name())
        if not socket.waitForConnected(500):
            return False
        payload = json.dumps({"files": paths}, ensure_ascii=False).encode("utf-8") + b"\n"
        if len(payload) > MAX_MESSAGE_BYTES:
            socket.abort()
            return False
        socket.write(payload)
        if not socket.waitForBytesWritten(timeout_ms):
            return False
        socket.disconnectFromServer()
        return True

    def listen(self) -> bool:
        try:
            with file_lock(Path(tempfile.gettempdir()) / f"{_server_name()}.startup.lock"):
                listening = self._listen()
        except OSError:
            return False
        if not listening:
            self._drop_mutex()
        return listening

    def _listen(self) -> bool:
        # Com UserAccessOption o Qt pode publicar por rename no Unix. Verificar
        # o servidor ANTES de listen evita substituir um endpoint ainda ativo.
        probe = QLocalSocket()
        probe.connectToServer(_server_name())
        if probe.waitForConnected(500):
            probe.abort()
            return False
        if sys.platform == "win32" and self._mutex is None:
            self._mutex = _claim_mutex()
            if self._mutex is None:
                return False
        server = QLocalServer(self)
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not server.listen(_server_name()):
            probe = QLocalSocket()
            probe.connectToServer(_server_name())
            if probe.waitForConnected(500):
                probe.abort()
                return False
            QLocalServer.removeServer(_server_name())
            if not server.listen(_server_name()):
                return False
        server.newConnection.connect(self._accept_connections)
        self.server = server
        return True

    def close(self):
        if self.server is not None:
            self.server.close()
            self.server.deleteLater()
            self.server = None
        self._drop_mutex()
        for socket in tuple(self._clients):
            socket.abort()
        self._clients.clear()

    def _drop_mutex(self):
        if self._mutex:
            _release_mutex(self._mutex)
        self._mutex = None

    def _accept_connections(self):
        while self.server and self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            if len(self._clients) >= 32:
                socket.abort()
                socket.deleteLater()
                continue
            timeout = QTimer(socket)
            timeout.setSingleShot(True)
            timeout.timeout.connect(socket.abort)
            timeout.start(5000)
            socket.setReadBufferSize(MAX_MESSAGE_BYTES + 1)
            self._clients.add(socket)
            # Não capturar o wrapper Python em lambdas: readyRead pode já estar
            # enfileirado quando o Qt destrói o socket após disconnected.
            socket.readyRead.connect(self._read_ready_client)
            socket.disconnected.connect(self._drop_disconnected_client)
            self._read_client(socket)

    def _read_ready_client(self):
        socket = self.sender()
        if socket is None or socket not in self._clients:
            return
        self._read_client(socket)

    def _drop_disconnected_client(self):
        socket = self.sender()
        if socket is not None:
            self._drop_client(socket)

    def _drop_client(self, socket):
        self._clients.discard(socket)
        try:
            socket.readyRead.disconnect(self._read_ready_client)
            socket.disconnected.disconnect(self._drop_disconnected_client)
            socket.deleteLater()
        except RuntimeError:
            # O Qt pode ter destruído o objeto antes de entregar o sinal Python.
            pass

    def _read_client(self, socket):
        try:
            if socket.bytesAvailable() > MAX_MESSAGE_BYTES:
                socket.abort()
                return
            lines = []
            while socket.canReadLine():
                lines.append(bytes(socket.readLine()).strip())
        except RuntimeError:
            # Um readyRead enfileirado pode chegar depois da destruição nativa.
            self._clients.discard(socket)
            return
        for raw in lines:
            try:
                message = json.loads(raw.decode("utf-8"))
                files = message.get("files", [])
                if (not isinstance(files, list) or len(files) > MAX_OPEN_FILES
                        or not all(isinstance(path, str) and len(path) <= 4096
                                   and "\0" not in path for path in files)):
                    continue
            except (UnicodeError, json.JSONDecodeError, AttributeError, RecursionError):
                continue
            self.filesReceived.emit(files)
