from datetime import datetime

from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QTextEdit
from PySide6.QtCore import Qt, QTimer
from core.diagnostic_logs import append_diagnostic_entries, clear_diagnostic_log
from core.i18n import tr

# Intervalo dos lotes gravados em app.log. Na geração chega uma linha por
# cartão; gravar cada uma na hora fazia a interface disputar o GIL com as
# threads da geração a cada chamada ao disco, e a janela parava de responder.
LOG_FLUSH_MS = 500

class LogPanel(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        title = QLabel(tr("Log"))
        title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        title.setContentsMargins(14, 8, 14, 0)
        title.setStyleSheet("font-size: 14px; font-weight: 600;")
        layout.addWidget(title)

        self.text = QTextEdit()
        self.text.setReadOnly(True)
        self.text.setMinimumHeight(180)
        layout.addWidget(self.text, 1)

        self._pending = []
        self._flush_timer = QTimer(self)
        self._flush_timer.setSingleShot(True)
        self._flush_timer.setInterval(LOG_FLUSH_MS)
        self._flush_timer.timeout.connect(self.flush)
        application = QApplication.instance()
        if application is not None:
            application.aboutToQuit.connect(self.flush)

    def clear(self):
        self.text.clear()
        self._pending.clear()
        self._flush_timer.stop()
        try:
            clear_diagnostic_log("app.log")
        except OSError:
            pass

    def append(self, msg: str):
        self.text.append(msg)
        self._pending.append((datetime.now(), msg))
        if not self._flush_timer.isActive():
            self._flush_timer.start()

    def flush(self):
        """Grava em app.log as linhas que ainda estão só na tela."""
        self._flush_timer.stop()
        entries, self._pending = self._pending, []
        try:
            append_diagnostic_entries("app.log", entries)
        except OSError:
            pass  # Falha silenciosa para não quebrar a UI se o disco estiver bloqueado/cheio.
