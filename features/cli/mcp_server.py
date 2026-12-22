"""Servidor MCP (Model Context Protocol) do FORNAX Forge, via stdio.

Uso: ``fornax-forge mcp`` (ou ``python main.py mcp``). Um assistente de IA
compatível com MCP passa a ver cada comando da linha de comando como uma
ferramenta, com parâmetros descritos em JSON Schema gerado do próprio parser —
então CLI e MCP nunca divergem.

Senhas nunca são aceitas como parâmetro de ferramenta (ficariam no histórico
da conversa): informe o nome de uma variável de ambiente em ``senha_env``.

O stdout pertence ao protocolo. Durante a execução, qualquer saída do Python
ou de bibliotecas nativas é desviada para o stderr.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import io
import json
import os
import sys
from pathlib import Path

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SKIPPED_COMMANDS = {"comandos", "mcp"}
HIDDEN_OPTIONS = {"senha_stdin"}  # a entrada padrão pertence ao protocolo
MAX_INLINE_IMAGE_BYTES = 4 * 1024 * 1024

JSON_OPTIONS = {
    "ops": "JSON direto (lista de operações) ou caminho de arquivo JSON.",
    "documento": "JSON direto (objeto) ou caminho de arquivo JSON.",
    "parametros": "JSON direto (objeto) ou caminho de arquivo JSON.",
    "dados": "Lista de objetos, um por registro, ou caminho de arquivo CSV, TSV ou JSON.",
}
NUMBER_LISTS = {"cantos": 8, "area_mm": 4}

INSTRUCTIONS = """FORNAX Forge cria materiais personalizados em lote (crachás, certificados, cartões, \
boletins, organogramas). Medidas sempre em milímetros a partir do canto superior esquerdo; fonte em pt.

Fluxo: fornax_listar → fornax_inspecionar (camadas, colunas de dados) → fornax_criar/fornax_editar \
(operações; leia fornax_operacoes uma vez) → fornax_conferir → fornax_previa → fornax_gerar.

1. Não calcule posições de cabeça: use as chaves abaixo_de, a_direita_de, centralizar_em, distancia_mm, \
e as operações alinhar e distribuir. Tabelas e organogramas têm operações próprias (adicionar_tabela, \
montar_organograma).
2. Depois de editar, chame fornax_conferir com os dados, corrija o que ela apontar e confira de novo até \
'aprovado' ser verdadeiro. Ela mede cada registro: texto que não cabe, sobreposição, contraste, fotos.
3. A conferência não julga a aparência. Veja fornax_previa com piores=6: uma imagem só, com os registros \
mais longos, mais curtos e com problemas.
4. Para refazer um documento a partir de uma foto, siga os passos descritos em fornax_comparar.
5. Dados pessoais: envie-os direto em 'dados', sem criar arquivos; a planilha do programa nunca é gravada em \
disco. Se a resposta trouxer 'dados_escondidos', a pessoa escolheu não mostrar os valores: trabalhe com o \
resumo das colunas e com a conferência e não procure os dados por outros caminhos.
6. Para o programa aberto na tela da pessoa, use fornax_app (as ações estão na descrição dela)."""


def _schema_for(subparser: argparse.ArgumentParser) -> tuple[dict, list[str]]:
    properties, required = {}, []
    for action in subparser._actions:
        if isinstance(action, argparse._HelpAction) or action.dest in HIDDEN_OPTIONS:
            continue
        name = action.dest
        if action.nargs == 0:
            schema = {"type": "boolean"}
        elif action.type is int:
            schema = {"type": "integer"}
        elif action.type is float:
            schema = {"type": "number"}
        elif name in JSON_OPTIONS:
            schema = {"type": ["array", "object", "string"], "description": JSON_OPTIONS[name]}
        elif name in NUMBER_LISTS:
            schema = {"type": ["array", "string"], "items": {"type": "number"},
                      "minItems": NUMBER_LISTS[name], "maxItems": NUMBER_LISTS[name]}
        else:
            schema = {"type": "string"}
        if action.choices:
            schema["enum"] = list(action.choices)
        description = action.help or ""
        if name == "senha_env":
            description = ("Nome da variável de ambiente do servidor que contém a senha do modelo "
                           "protegido. Nunca envie a senha em si.")
        if description:
            schema["description"] = (schema.get("description", "") + " " + description).strip()
        if action.default not in (None, argparse.SUPPRESS, False):
            schema["default"] = action.default
        properties[name] = schema
        if not action.option_strings or action.required:
            required.append(name)
    return {"type": "object", "properties": properties, "required": required,
            "additionalProperties": False}, required


def build_tools(parser: argparse.ArgumentParser) -> dict:
    subparsers = next(action for action in parser._actions
                      if isinstance(action, argparse._SubParsersAction))
    tools = {}
    for command, subparser in subparsers.choices.items():
        if command in SKIPPED_COMMANDS:
            continue
        schema, _required = _schema_for(subparser)
        tools[f"fornax_{command}"] = {
            "name": f"fornax_{command}",
            "description": subparser.description or command,
            "inputSchema": schema,
            "command": command,
            "parser": subparser,
        }
    return tools


def _argv_for(tool: dict, arguments: dict) -> list[str]:
    parser = tool["parser"]
    argv = ["--json", "--silencioso", tool["command"]]
    positionals, options = [], []
    known = set()
    for action in parser._actions:
        if isinstance(action, argparse._HelpAction) or action.dest in HIDDEN_OPTIONS:
            continue
        known.add(action.dest)
        if action.dest not in arguments:
            continue
        value = arguments[action.dest]
        if value == "-":
            raise ValueError("'-' (entrada padrão) não vale no MCP: envie o JSON diretamente.")
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        if not action.option_strings:
            positionals.append(str(value))
        elif action.nargs == 0:
            if value:
                options.append(action.option_strings[-1])
        elif value is not None:
            # Com "=", um valor que começa com "-" (como a área "-5,0,60,40") não é lido como opção.
            options.append(f"{action.option_strings[-1]}={value}")
    unknown = sorted(set(arguments) - known)
    if unknown:
        raise ValueError(f"Parâmetros desconhecidos: {', '.join(unknown)}.")
    return argv + positionals + options


@contextlib.contextmanager
def _stdout_to_stderr():
    """Desvia o descritor 1 para o 2, protegendo o canal do protocolo."""
    sys.stdout.flush()
    saved = os.dup(1)
    os.dup2(2, 1)
    try:
        yield
    finally:
        sys.stdout.flush()
        os.dup2(saved, 1)
        os.close(saved)


class McpServer:
    def __init__(self, output=None):
        from .app import build_parser
        self.parser = build_parser()
        self.tools = build_tools(self.parser)
        self.output = output

    # -- protocolo ------------------------------------------------------------

    def handle(self, message: dict) -> dict | None:
        method = message.get("method")
        request_id = message.get("id")
        if request_id is None:
            return None  # notificação (initialized, cancelled...)
        try:
            if method == "initialize":
                result = self._initialize(message.get("params") or {})
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": [
                    {key: tool[key] for key in ("name", "description", "inputSchema")}
                    for tool in self.tools.values()
                ]}
            elif method == "tools/call":
                result = self._call(message.get("params") or {})
            elif method in ("resources/list", "prompts/list"):
                result = {method.split("/")[0]: []}
            else:
                return {"jsonrpc": "2.0", "id": request_id,
                        "error": {"code": -32601, "message": f"Método não suportado: {method}"}}
        except _InvalidParams as error:
            return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32602, "message": str(error)}}
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def _initialize(self, params: dict) -> dict:
        from core.version import APP_VERSION
        requested = params.get("protocolVersion")
        version = requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
        return {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "fornax-forge", "title": "FORNAX Forge", "version": APP_VERSION},
            "instructions": INSTRUCTIONS,
        }

    def _call(self, params: dict) -> dict:
        from .app import main as cli_main
        tool = self.tools.get(params.get("name"))
        if tool is None:
            raise _InvalidParams(f"Ferramenta desconhecida: {params.get('name')!r}.")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            raise _InvalidParams("'arguments' deve ser um objeto.")
        try:
            argv = _argv_for(tool, arguments)
        except ValueError as error:
            return _error_result(str(error))
        captured = io.StringIO()
        try:
            with _stdout_to_stderr(), contextlib.redirect_stdout(captured):
                cli_main(argv)
        except SystemExit as exit_error:  # argparse recusou os parâmetros
            return _error_result(f"Parâmetros inválidos para {tool['name']} (código {exit_error.code}).")
        lines = [line for line in captured.getvalue().splitlines() if line.strip()]
        try:
            payload = json.loads(lines[-1]) if lines else {"ok": False}
        except json.JSONDecodeError:
            payload = {"ok": False, "erro": {"mensagem": captured.getvalue()[-2000:]}}
        content = []
        image = payload.pop("png_base64", None) if isinstance(payload, dict) else None
        content.append({"type": "text", "text": json.dumps(payload, ensure_ascii=False)})
        if image:
            content.append({"type": "image", "data": image, "mimeType": "image/png"})
        for path in _preview_files(payload):
            try:
                data = Path(path).read_bytes()
            except OSError:
                continue
            if len(data) <= MAX_INLINE_IMAGE_BYTES:
                content.append({"type": "image", "data": base64.b64encode(data).decode("ascii"),
                                "mimeType": "image/png"})
        return {"content": content, "isError": not payload.get("ok", False),
                "structuredContent": payload}

    # -- laço stdio -----------------------------------------------------------

    def serve(self, stdin=None, stdout=None) -> int:
        stdin = stdin or sys.stdin
        # O canal do protocolo é uma cópia do stdout original; o descritor 1 passa a apontar
        # para o stderr, para que nenhuma mensagem de biblioteca corrompa o JSON-RPC.
        if stdout is None:
            sys.stdout.flush()
            stdout = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
            os.dup2(2, 1)
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError as error:
                reply = {"jsonrpc": "2.0", "id": None,
                         "error": {"code": -32700, "message": f"JSON inválido: {error}"}}
            else:
                if isinstance(message, list):
                    replies = [reply for reply in map(self.handle, message) if reply is not None]
                    reply = replies or None
                elif isinstance(message, dict):
                    reply = self.handle(message)
                else:
                    reply = {"jsonrpc": "2.0", "id": None,
                             "error": {"code": -32600, "message": "Pedido inválido."}}
            if reply is not None:
                stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
                stdout.flush()
        return 0


class _InvalidParams(Exception):
    pass


def _error_result(message: str) -> dict:
    payload = {"ok": False, "erro": {"codigo": "invalid_arguments", "mensagem": message}}
    return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
            "isError": True, "structuredContent": payload}


def _preview_files(payload) -> list[str]:
    """Prévias PNG geradas pela ferramenta voltam também como imagem para a IA."""
    if not isinstance(payload, dict) or not payload.get("ok"):
        return []
    found = []
    preview = payload.get("previa")
    if isinstance(preview, dict) and str(preview.get("arquivo", "")).endswith(".png"):
        found.append(preview["arquivo"])
    if "largura_px" in payload and str(payload.get("arquivo", "")).endswith(".png"):
        found.append(payload["arquivo"])
    return found


def main() -> int:
    from .app import _ensure_qt_application
    _ensure_qt_application()
    return McpServer().serve()
