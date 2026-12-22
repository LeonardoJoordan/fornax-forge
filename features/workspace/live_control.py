"""Controle do programa aberto por automações e agentes de IA.

A janela principal abre automaticamente um canal local restrito à conta do
usuário (QLocalServer). Nada passa pela rede.

Protocolo: cada pedido é uma linha JSON ``{"acao": "...", ...}``; cada resposta
é uma linha JSON ``{"ok": true, ...}`` ou ``{"ok": false, "erro": {...}}``.

A planilha continua só em memória: as ações leem e preenchem a tabela aberta,
mas nunca gravam os dados em disco. Com "Esconder a tabela dos assistentes de
IA" ligado (Configurações), nenhuma resposta traz os valores dela.
"""

from __future__ import annotations

import base64
import getpass
import json
import os
import re
import sys
import time
from collections import deque
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from core.data_privacy import NOTICE, mask_row, summarize_columns, table_hidden

FLATPAK_APP_ID = "com.leobelisario.FornaxForge"
SOCKET_NAME = "fornax-control"
MAX_REQUEST_BYTES = 16 * 1024 * 1024
MAX_ROWS = 10_000
TASK_SLICE_SECONDS = .03


def _user_tag() -> str:
    try:
        user = getpass.getuser()
    except Exception:  # noqa: BLE001 - sem usuário identificável, usa um nome fixo
        user = "usuario"
    return re.sub(r"[^A-Za-z0-9_.-]", "_", user)[:40] or "usuario"


def server_names() -> list[str]:
    """Endereços possíveis do canal, do preferido ao alternativo.

    No Linux o soquete fica em ``$XDG_RUNTIME_DIR`` (pasta 0700 do usuário).
    No Flatpak usamos a pasta do aplicativo dentro dela, visível também fora
    da caixa de areia, para que uma CLI instalada no sistema alcance o programa.
    """
    if sys.platform.startswith("linux"):
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if runtime and Path(runtime).is_dir():
            flatpak = str(Path(runtime) / "app" / FLATPAK_APP_ID / SOCKET_NAME)
            native = str(Path(runtime) / f"fornax-forge-{SOCKET_NAME}")
            if os.environ.get("FLATPAK_ID") == FLATPAK_APP_ID:
                return [flatpak]
            return [native, flatpak]
    return [f"fornax-forge-{SOCKET_NAME}-{_user_tag()}"]


class LiveControlError(Exception):
    def __init__(self, code: str, message: str, details=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


class LongTask:
    """Resposta que leva tempo: roda em fatias, sem parar a janela.

    ``steps`` é um gerador; ``finish`` monta a resposta quando ele acaba.
    """

    def __init__(self, steps, finish, *, hidden=False):
        self.steps, self.finish, self.hidden = steps, finish, hidden

    def advance(self, seconds=TASK_SLICE_SECONDS) -> bool:
        limit = time.monotonic() + seconds
        while time.monotonic() < limit:
            if next(self.steps, None) is None:
                return True
        return False

    def result(self) -> dict:
        while not self.advance():
            pass
        return self.finish()


def _column_lookup(table):
    columns = {}
    for index in range(table.columnCount()):
        header = table.horizontalHeaderItem(index)
        if header is not None:
            columns[header.text()] = index
    return columns


class LiveControlServer(QObject):
    """Recebe pedidos no canal local e os executa na janela principal."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.server: QLocalServer | None = None
        self._buffers: dict[QLocalSocket, bytearray] = {}
        self._tasks: deque = deque()
        self._task_timer = QTimer(self)
        self._task_timer.setSingleShot(True)
        self._task_timer.timeout.connect(self._advance_tasks)

    # -- ciclo de vida ------------------------------------------------------

    @property
    def active(self) -> bool:
        return self.server is not None and self.server.isListening()

    @property
    def address(self) -> str | None:
        return self.server.fullServerName() if self.active else None

    def start(self) -> bool:
        if self.active:
            return True
        name = server_names()[0]
        if os.path.isabs(name):
            try:
                Path(name).parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                return False
        server = QLocalServer(self)
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not server.listen(name):
            # Resto de uma sessão anterior encerrada sem limpar o canal.
            probe = QLocalSocket()
            probe.connectToServer(name)
            if probe.waitForConnected(300):
                probe.abort()
                server.deleteLater()
                return False  # outra janela do FORNAX já atende neste canal
            QLocalServer.removeServer(name)
            if not server.listen(name):
                server.deleteLater()
                return False
        server.newConnection.connect(self._accept)
        self.server = server
        return True

    def stop(self) -> None:
        self._task_timer.stop()
        self._tasks.clear()
        for socket in list(self._buffers):
            socket.abort()
        self._buffers.clear()
        if self.server is not None:
            self.server.close()
            self.server.deleteLater()
            self.server = None

    # -- transporte ---------------------------------------------------------

    def _accept(self):
        while self.server is not None and self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            self._buffers[socket] = bytearray()
            socket.readyRead.connect(lambda s=socket: self._read(s))
            socket.disconnected.connect(lambda s=socket: self._forget(s))
            if socket.bytesAvailable():
                # O pedido pode ter chegado antes da conexão do sinal readyRead.
                self._read(socket)

    def _forget(self, socket):
        import shiboken6
        self._buffers.pop(socket, None)
        if shiboken6.isValid(socket):
            socket.deleteLater()

    def _read(self, socket):
        buffer = self._buffers.get(socket)
        if buffer is None:
            return
        buffer.extend(bytes(socket.readAll()))
        if len(buffer) > MAX_REQUEST_BYTES:
            self._reply(socket, {"ok": False, "erro": {"codigo": "request_too_large",
                                                       "mensagem": "Pedido excede 16 MiB."}})
            socket.disconnectFromServer()
            return
        self._serve(socket)

    def _serve(self, socket):
        """Atende os pedidos que já chegaram, na ordem, um de cada vez."""
        buffer = self._buffers.get(socket)
        while buffer is not None and b"\n" in buffer:
            if any(waiting is socket for waiting, _task in self._tasks):
                return  # a resposta anterior ainda está sendo preparada
            line, _, rest = bytes(buffer).partition(b"\n")
            buffer[:] = rest
            if not line.strip():
                continue
            reply = self.handle_line(line)
            if isinstance(reply, LongTask):
                self._tasks.append((socket, reply))
                self._task_timer.start(0)
                return
            self._reply(socket, reply)

    def _advance_tasks(self):
        if not self._tasks:
            return
        socket, task = self._tasks[0]
        if socket not in self._buffers:
            self._tasks.popleft()  # quem pediu já foi embora
        else:
            reply = self._guarded(lambda: task.result() if task.advance() else None, task.hidden)
            if reply is not None:
                self._tasks.popleft()
                self._reply(socket, reply)
                self._serve(socket)
        if self._tasks:
            self._task_timer.start(0)

    @staticmethod
    def _reply(socket, payload):
        socket.write(json.dumps(payload, ensure_ascii=False).encode("utf-8") + b"\n")
        socket.flush()

    def handle_line(self, line: bytes) -> dict | LongTask:
        try:
            request = json.loads(line.decode("utf-8"))
        except ValueError as error:
            return {"ok": False, "erro": {"codigo": "invalid_json", "mensagem": str(error)}}
        if not isinstance(request, dict):
            return {"ok": False, "erro": {"codigo": "invalid_request",
                                          "mensagem": "O pedido deve ser um objeto JSON."}}
        return self._guarded(lambda: self.handle(request), self._hidden(request))

    @staticmethod
    def _guarded(work, hidden) -> dict | LongTask | None:
        """Executa e transforma qualquer falha em resposta de erro."""
        try:
            reply = work()
            return reply if reply is None or isinstance(reply, LongTask) else {"ok": True, **reply}
        except LiveControlError as error:
            payload = {"codigo": error.code, "mensagem": error.message}
            if error.details is not None:
                payload["detalhes"] = error.details
            return {"ok": False, "erro": payload}
        except Exception as error:  # noqa: BLE001 - o programa aberto nunca cai por um pedido
            # A mensagem de um erro inesperado pode trazer um valor da tabela.
            return {"ok": False, "erro": {"codigo": "internal_error",
                                          "mensagem": type(error).__name__ if hidden else str(error)}}

    # -- ações --------------------------------------------------------------

    def handle(self, request: dict) -> dict:
        action = request.get("acao")
        handler = getattr(self, f"action_{action}", None) if isinstance(action, str) else None
        if handler is None:
            raise LiveControlError("unknown_action", f"Ação desconhecida: {action!r}.",
                                   details={"acoes": self.actions()})
        return handler(request) or {}

    @classmethod
    def actions(cls) -> list[str]:
        return sorted(name.removeprefix("action_") for name in dir(cls) if name.startswith("action_"))

    def _hidden(self, request) -> bool:
        """Se esta resposta deve esconder os valores da tabela."""
        return table_hidden(self.window.settings, requested=request.get("ocultar_dados") is True)

    def _generating(self) -> bool:
        return bool(getattr(self.window, "_generation_running", False))

    def _models(self) -> list[str]:
        combo = self.window.preview_panel.cbo_models
        return [combo.itemText(index) for index in range(combo.count())]

    def action_acoes(self, _request):
        return {"acoes": self.actions()}

    def action_estado(self, request):
        from core.version import APP_VERSION
        window = self.window
        table = window.table_panel.table
        lines = window.log_panel.text.toPlainText().splitlines()
        count = request.get("mensagens", 15)
        count = count if isinstance(count, int) and 0 <= count <= 500 else 15
        editor = getattr(window, "editor_window", None)
        try:
            editor_open = bool(editor is not None and editor.isVisible())
        except RuntimeError:
            editor_open = False
        library = window._current_library_entry()
        status = getattr(window, "_active_fornax_status", None)
        last_output = getattr(window, "_last_forge_output_dir", None)
        hidden = self._hidden(request)
        return {
            "versao": APP_VERSION,
            "modelo_ativo": window.preview_panel.cbo_models.currentText() or None,
            "arquivo_modelo": str(library.path) if library is not None else None,
            "protecao": library.descriptor.mode if library is not None and library.descriptor else "none",
            "acesso": getattr(getattr(status, "state", None), "name", None),
            "modelos": self._models(),
            "planilha": {"colunas": list(_column_lookup(table)), "linhas": table.rowCount()},
            "tipo_de_modelo": self._model_type(),
            "texto_nao_gerado": window._long_text_unsaved(),
            "formato": window.cbo_export_format.currentData(),
            "pasta_saida": window.txt_output_path.text().strip() or None,
            "pasta_imagens": window.table_panel.txt_dynamic_image_dir.text().strip() or None,
            "gerando": self._generating(),
            "progresso": window.progress_bar.value(),
            "ultima_pasta_gerada": str(last_output) if last_output else None,
            "editor_aberto": editor_open,
            "dados_escondidos": hidden,
            # O log cita os nomes dos arquivos, que costumam ser os das pessoas.
            "mensagens": lines[-count:] if count and not hidden else [],
        }

    def _model_type(self):
        from core.model_types import CLI_NAMES, model_type
        document = getattr(self.window, "cached_model_document", None)
        return CLI_NAMES[model_type(document)] if document is not None else None

    def action_modelos(self, _request):
        return {"modelos": self._models(), "ativo": self.window.preview_panel.cbo_models.currentText()}

    def action_selecionar_modelo(self, request):
        name = request.get("nome")
        combo = self.window.preview_panel.cbo_models
        models = self._models()
        if not isinstance(name, str) or not name.strip():
            raise LiveControlError("invalid_value", "Informe 'nome'.", details={"modelos": models})
        matches = [index for index, value in enumerate(models) if value.casefold() == name.strip().casefold()]
        if not matches:
            raise LiveControlError("model_not_found", f"Modelo '{name}' não está na lista.",
                                   details={"modelos": models})
        self._ensure_idle()
        window = self.window
        if (models[matches[0]] != combo.currentText() and window._long_text_unsaved()
                and request.get("descartar") is not True):
            raise LiveControlError("unsaved_text", "O texto digitado neste texto longo ainda não foi "
                                   "gerado e seria descartado. Gere antes ou repita com "
                                   "\"descartar\": true.")
        window._discard_without_prompt = True
        try:
            combo.setCurrentIndex(matches[0])
        finally:
            window._discard_without_prompt = False
        return {"ativo": combo.currentText(),
                "colunas": list(_column_lookup(self.window.table_panel.table))}

    def action_recarregar(self, _request):
        """Relê a biblioteca, inclusive modelos alterados fora do programa (CLI/MCP)."""
        from core.fornax_container import FornaxError
        self._ensure_idle()
        window = self.window
        current = window.preview_panel.cbo_models.currentText() or None
        for entry in getattr(window, "_library_models_by_key", {}).values():
            if not entry.is_fornax:
                continue
            try:
                # Protegidos voltam bloqueados: a senha é pedida de novo (desbloquear).
                window._fornax_sessions.reload_if_changed(entry.path)
            except (FornaxError, OSError):
                window._fornax_sessions.forget(entry.path)
        window._reload_models_from_disk(select_name=current)
        return {"modelos": self._models(), "ativo": self.window.preview_panel.cbo_models.currentText()}

    def action_desbloquear(self, request):
        from core.fornax_container import PUBLIC_MODE, FornaxError
        password = request.get("senha")
        window = self.window
        model = window._current_library_entry()
        if model is None or not model.is_fornax or model.descriptor.mode == PUBLIC_MODE:
            raise LiveControlError("not_protected", "O modelo ativo não é protegido.")
        if not isinstance(password, str) or not password:
            raise LiveControlError("password_required", "Informe a senha.")
        try:
            status = window._fornax_sessions.unlock(model.path, password)
        except FornaxError as error:
            raise LiveControlError("password_invalid", str(error)) from error
        if status.public_changed and request.get("aceitar_alteracao_externa") is not True:
            window._fornax_sessions.forget(model.path)
            raise LiveControlError(
                "external_change", "O conteúdo deste modelo pode ter sido alterado desde o último "
                "salvamento protegido. Confira o modelo e repita com aceitar_alteracao_externa: true.")
        document = window._fornax_sessions.document()
        name = str(document.get("name") or model.display_name)
        window._remember_protected_model_name(status.descriptor.model_id, name)
        window._reload_models_from_disk(select_name=name)
        return {"ativo": window.preview_panel.cbo_models.currentText()}

    # -- planilha (somente em memória) ---------------------------------------

    def action_planilha_ler(self, request):
        table = self.window.table_panel.table
        columns = _column_lookup(table)
        if self._hidden(request):
            return {"dados_escondidos": True, "aviso": NOTICE, **self.action_planilha_resumo(request)}
        limit = request.get("limite", 1000)
        limit = limit if isinstance(limit, int) and limit > 0 else 1000
        from PySide6.QtCore import Qt
        checkable = set(table._signature_columns())
        rows = []
        for row in range(min(table.rowCount(), limit)):
            values = {}
            for name, column in columns.items():
                item = table.item(row, column)
                if column in checkable:
                    values[name] = item is None or item.checkState() == Qt.CheckState.Checked
                elif item is None:
                    values[name] = ""
                else:
                    values[name] = item.text()
            rows.append(values)
        return {"colunas": list(columns), "linhas": rows, "total": table.rowCount()}

    def action_planilha_resumo(self, _request):
        """O que há em cada coluna, sem mostrar nenhum valor."""
        table = self.window.table_panel.table
        checkable = set(table._signature_columns())
        columns = {name: index for name, index in _column_lookup(table).items() if index not in checkable}
        rows = [(row + 1, {name: item.text() if (item := table.item(row, column)) is not None else ""
                           for name, column in columns.items()}) for row in range(table.rowCount())]
        return {"colunas": list(_column_lookup(table)), "total": table.rowCount(),
                "resumo": summarize_columns(list(columns), rows)}

    def action_planilha_definir(self, request):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QTableWidgetItem
        from features.spreadsheet.clipboard import CellValue
        from features.spreadsheet.headers import is_quantity_header
        rows = request.get("linhas")
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise LiveControlError("invalid_value", "'linhas' deve ser uma lista de objetos "
                                   "{coluna: valor}.")
        if len(rows) > MAX_ROWS:
            raise LiveControlError("too_many_rows", f"No máximo {MAX_ROWS} linhas por pedido.")
        self._ensure_idle()
        table = self.window.table_panel.table
        columns = _column_lookup(table)
        folded = {name.casefold(): index for name, index in columns.items()}
        unknown = sorted({key for row in rows for key in row if key.casefold() not in folded})
        if unknown:
            raise LiveControlError("unknown_columns", f"Colunas inexistentes no modelo: {', '.join(unknown)}.",
                                   details={"colunas": list(columns)})
        checkable = set(table._signature_columns())
        append = request.get("acrescentar") is True
        if getattr(table, "single_row", False) and (append or len(rows) != 1):
            raise LiveControlError("single_row", "Modelos de textos longos têm um documento por vez: "
                                   "envie exatamente uma linha, sem 'acrescentar'.")
        start = table.rowCount() if append else 0
        if not append:
            table.clearContents()
            table.setRowCount(0)
        table.setRowCount(start + len(rows))
        table.blockSignals(True)
        try:
            for offset, row in enumerate(rows):
                target = start + offset
                table._initialize_functional_cells(target)
                for key, value in row.items():
                    column = folded[key.casefold()]
                    item = table.item(target, column)
                    if column in checkable and item is not None:
                        item.setCheckState(Qt.CheckState.Checked if value not in (False, 0, "0", "não", "nao", "")
                                           else Qt.CheckState.Unchecked)
                        continue
                    text = "" if value is None else str(value)
                    if item is None:
                        item = QTableWidgetItem()
                        table.setItem(target, column, item)
                    item.setText(text)
                    item.setData(table.RICH_ROLE, CellValue(text, "").html_for_document())
                    if is_quantity_header(table.horizontalHeaderItem(column).text()):
                        table._force_qty_alignment(item)
        finally:
            table.blockSignals(False)
        self._after_table_change()
        return {"linhas": table.rowCount()}

    def action_planilha_limpar(self, _request):
        self._ensure_idle()
        table = self.window.table_panel.table
        table.clearContents()
        table.setRowCount(1)
        table._initialize_functional_cells(0)
        self._after_table_change()
        return {"linhas": table.rowCount()}

    def _after_table_change(self):
        window = self.window
        table = window.table_panel.table
        table.viewport().update()
        for hook in ("_queue_all_row_heights",):
            if hasattr(table, hook):
                getattr(table, hook)()
        area = getattr(window.table_panel, "long_text_area", None)
        if area is not None:
            area.refresh_from_table()
        window._refresh_dynamic_image_status()
        window._on_preview_rows_changed()
        window._schedule_text_overflow()

    # -- saída e geração ------------------------------------------------------

    def action_formato(self, request):
        from features.cli.app import MODE_ALIASES
        mode = MODE_ALIASES.get(str(request.get("formato", "")).casefold())
        combo = self.window.cbo_export_format
        if mode is None:
            raise LiveControlError("invalid_value", "Formato inválido.", details={"formatos": sorted(MODE_ALIASES)})
        index = combo.findData(mode)
        combo.setCurrentIndex(index)
        return {"formato": combo.currentData()}

    def action_pasta_saida(self, request):
        folder = request.get("pasta")
        if not isinstance(folder, str) or not Path(folder).expanduser().is_dir():
            raise LiveControlError("invalid_value", "Informe 'pasta' com uma pasta existente.")
        folder = str(Path(folder).expanduser().resolve())
        self.window.txt_output_path.setText(folder)
        self.window.settings.setValue("last_output_dir", folder)
        return {"pasta_saida": folder}

    def action_pasta_imagens(self, request):
        folder = request.get("pasta")
        if not isinstance(folder, str) or not Path(folder).expanduser().is_dir():
            raise LiveControlError("invalid_value", "Informe 'pasta' com uma pasta existente.")
        folder = str(Path(folder).expanduser().resolve())
        self.window._apply_dynamic_image_directory(folder)
        return {"pasta_imagens": folder}

    def _ensure_idle(self):
        if self._generating():
            raise LiveControlError("busy", "Há uma geração em andamento. Aguarde ou use 'parar'.")

    # -- conferência e prévia --------------------------------------------------

    def _ready_model(self):
        window = self.window
        if not window.cached_model_document or not window.preview_panel.cbo_models.currentText():
            raise LiveControlError("no_model", "Nenhum modelo pronto. Use selecionar_modelo.")
        return window

    @staticmethod
    def _model_check(window):
        """Conferência do modelo aberto com a tabela atual, ainda sem rodar."""
        from features.generator.model_check import ModelCheck
        document = window.cached_model_document
        plain, rich, sources = window._scrape_table_data(include_sources=True, one_copy=True)
        fields = document.get("placeholders") or []
        if not any(str(row.get(name) or "").strip() for row in plain for name in fields):
            plain = rich = sources = None  # tabela em branco: confere só o modelo
        return ModelCheck(
            document, plain, rich, sources, asset_provider=window._fornax_asset_provider,
            image_dir=window.table_panel.txt_dynamic_image_dir.text().strip(),
            export_mode=window._current_export_mode()[0],
        )

    def action_conferir(self, request):
        """O que sairia errado com a tabela atual. Nunca traz os valores dela."""
        window = self._ready_model()
        check = self._model_check(window)
        ignored = request.get("ignorar") or []
        ignored = {code.strip() for code in (ignored.split(",") if isinstance(ignored, str) else map(str, ignored))}

        def finish():
            report = check.report()
            report.problems = [problem for problem in report.problems if problem.code not in ignored]
            return {**report.as_dict(), "dados_escondidos": self._hidden(request)}

        return LongTask(check.steps(), finish, hidden=self._hidden(request))

    def action_previa(self, request):
        """Uma linha da tabela (ou os piores casos) desenhada pelo programa, sem abrir nada."""
        from core.dynamic_images import dynamic_image_fields
        from features.cli.app import CliError, preview_image
        from features.generator.worst_cases import MAX_CASES, worst_cases_image, worst_rows
        window = self._ready_model()
        document, hidden = window.cached_model_document, self._hidden(request)
        side = self._whole(request, "lado_max", 1600, 200, 6000)
        worst = request.get("piores")
        if worst is not None:
            worst = self._whole(request, "piores", 6, 1, MAX_CASES)
            if document.get("organogram") is not None:
                raise LiveControlError("unsupported", "No organograma, as pessoas já saem juntas: use a prévia "
                                       "sem 'piores'.")
            check = self._model_check(window)
            if not check.rows:
                raise LiveControlError("empty_data", "A planilha está vazia ou com cópias = 0.")

            def finish():
                report = check.report()
                cases = worst_rows(check, worst)
                image = worst_cases_image(check, cases, max_side=side, hidden=hidden)
                return {"casos": [case.as_dict() for case in cases], "resumo": report.as_dict()["resumo"],
                        **self._image_reply(image, request)}

            return LongTask(check.steps(), finish, hidden=hidden)
        plain, rich, sources = window._scrape_table_data(include_sources=True, one_copy=True)
        if document.get("organogram") is None and request.get("linha") is not None:
            row = self._whole(request, "linha", 1, 1, max(1, window.table_panel.table.rowCount()))
            if row - 1 not in sources:
                raise LiveControlError("invalid_row", f"A linha {row} não existe ou está com cópias = 0.")
            index = sources.index(row - 1)
            plain, rich = [plain[index]], [rich[index]]
        elif document.get("organogram") is None:
            plain = rich = None  # sem linha pedida, mostra o modelo com os nomes dos campos
        if hidden and rich:
            images = set(dynamic_image_fields(document))
            plain, rich = [[mask_row(row, images) for row in rows] for rows in (plain, rich)]
        try:
            image = preview_image(document, window._fornax_asset_provider, plain=plain, rich=rich,
                                  page_number=self._whole(request, "pagina", 1, 1, 100), max_side=side,
                                  image_dir=window.table_panel.txt_dynamic_image_dir.text().strip())
        except CliError as error:
            raise LiveControlError(error.code, error.message) from error
        return self._image_reply(image, request)

    @staticmethod
    def _whole(request, key, default, minimum, maximum) -> int:
        value = request.get(key, default)
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise LiveControlError("invalid_value", f"'{key}' deve ser um número inteiro de {minimum} a {maximum}.")
        return value

    @staticmethod
    def _image_reply(image, request) -> dict:
        size = {"largura_px": image.width(), "altura_px": image.height()}
        output = request.get("saida")
        if isinstance(output, str) and output:
            path = Path(output).expanduser()
            if path.suffix.lower() != ".png":
                raise LiveControlError("invalid_output", "Use um nome terminado em .png.")
            path.parent.mkdir(parents=True, exist_ok=True)
            if not image.save(str(path), "PNG"):
                raise LiveControlError("write_failed", f"Não foi possível salvar {path}.")
            return {"arquivo": str(path.resolve()), **size}
        # Sem ``QBuffer`` do Python: gravar nele durante uma geração podia
        # travar o programa (ver core/image_bytes.py). Nada vai para o disco,
        # porque a imagem pode mostrar a planilha.
        from core.image_bytes import encode_png
        return {"png_base64": base64.b64encode(encode_png(image)).decode("ascii"), **size}

    def action_gerar(self, request):
        from features.generator.job import (
            GenerationProblem, check_dynamic_images, check_item_count, check_links_in_raster,
        )
        window = self.window
        self._ensure_idle()
        if not window.cached_model_data or not window.preview_panel.cbo_models.currentText():
            raise LiveControlError("no_model", "Nenhum modelo pronto. Use selecionar_modelo.")
        rows_plain, _rows_rich, source_rows = window._scrape_table_data(include_sources=True)
        if not rows_plain:
            raise LiveControlError("empty_data", "A planilha está vazia ou com cópias = 0.")
        confirmed = request.get("confirmar") is True
        try:
            check_item_count(len(rows_plain))
        except GenerationProblem as problem:
            if not problem.needs_confirmation or not confirmed:
                raise LiveControlError(problem.code, problem.message + (
                    " Repita com confirmar: true." if problem.needs_confirmation else ""),
                    details=problem.details) from problem
        try:
            check_dynamic_images(window.cached_model_document or {}, rows_plain, source_rows,
                                 window.table_panel.txt_dynamic_image_dir.text().strip())
        except GenerationProblem as problem:
            if self._hidden(request):
                problem = problem.without_values()
            raise LiveControlError(problem.code, problem.message, details=problem.details) from problem
        mode, _format, _single = window._current_export_mode()
        try:
            check_links_in_raster(window.cached_model_document or {}, mode)
        except GenerationProblem as problem:
            if not confirmed:
                raise LiveControlError(problem.code, problem.message + " Repita com confirmar: true.",
                                       details=problem.details) from problem
        if not window.txt_output_path.text().strip():
            raise LiveControlError("output_missing", "Defina a pasta de saída (ação pasta_saida).")
        window._auto_confirm_generation = confirmed
        QTimer.singleShot(0, window._generate_cards_async)
        return {"iniciado": True, "itens": len(rows_plain), "formato": mode,
                "dica": "Acompanhe com a ação estado (gerando, progresso, ultima_pasta_gerada)."}

    def action_parar(self, _request):
        manager = getattr(self.window, "manager", None)
        if manager is None or not self._generating():
            return {"parado": False}
        manager.stop()
        return {"parado": True}

    # -- janelas -------------------------------------------------------------

    def action_abrir_editor(self, _request):
        self._ensure_idle()
        if not self.window.preview_panel.cbo_models.currentText():
            raise LiveControlError("no_model", "Nenhum modelo selecionado.")
        QTimer.singleShot(0, self.window._open_model_dialog)
        return {"abrindo": True}

    def action_captura(self, request):
        """Imagem da janela principal ou do editor, em PNG (base64 ou arquivo)."""
        target = request.get("janela", "principal")
        widget = self.window
        if target == "editor":
            widget = getattr(self.window, "editor_window", None)
            try:
                if widget is None or not widget.isVisible():
                    raise LiveControlError("editor_closed", "O editor não está aberto.")
            except RuntimeError as error:
                raise LiveControlError("editor_closed", "O editor não está aberto.") from error
        pixmap = widget.grab()
        if widget is self.window and self._hidden(request):
            self._cover_data(pixmap)
        return self._image_reply(pixmap.toImage(), request)

    def _cover_data(self, pixmap):
        """Tapa na captura tudo o que mostra dados: tabela, prévia e log."""
        window = self.window
        painter = QPainter(pixmap)
        for area in (window.table_panel, window.preview_panel.preview_stack, window.log_panel):
            if not area.isVisible():
                continue
            rect = QRect(area.mapTo(window, QPoint(0, 0)), area.size())
            painter.fillRect(rect, QColor("#30343c"))
            painter.setPen(QColor("#c9d0db"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             "Dados escondidos dos assistentes de IA")
        painter.end()


# ---------------------------------------------------------------------------
# Cliente (usado pela CLI e pelo servidor MCP)
# ---------------------------------------------------------------------------

def send_request(request: dict, *, timeout_ms: int = 15_000) -> dict:
    """Envia um pedido ao programa aberto e devolve a resposta JSON."""
    last_error = None
    for name in server_names():
        socket = QLocalSocket()
        socket.connectToServer(name)
        if not socket.waitForConnected(1500):
            last_error = socket.errorString()
            continue
        socket.write(json.dumps(request, ensure_ascii=False).encode("utf-8") + b"\n")
        socket.waitForBytesWritten(timeout_ms)
        buffer = bytearray()
        while b"\n" not in buffer:
            if not socket.waitForReadyRead(timeout_ms):
                socket.abort()
                raise LiveControlError("timeout", "O programa aberto não respondeu a tempo.")
            buffer.extend(bytes(socket.readAll()))
        socket.disconnectFromServer()
        line = bytes(buffer).split(b"\n", 1)[0]
        return json.loads(line.decode("utf-8"))
    raise LiveControlError(
        "app_not_running",
        "Não foi possível falar com o FORNAX. Verifique se o programa está aberto "
        "na mesma conta de usuário." + (f" ({last_error})" if last_error else ""),
    )
