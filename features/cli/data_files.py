"""Leitura de dados tabulares (CSV, TSV e JSON) para a geração sem janela.

Os dados são lidos somente do arquivo indicado e mantidos em memória: nada é
copiado para pastas do aplicativo. As colunas seguem os nomes da planilha da
interface: campos do modelo, ``Cópias``, ``Bloco`` (organogramas) e uma coluna
por assinatura (``TRUE``/``FALSE``, como na cópia da planilha).

Os dados também podem vir escritos no próprio argumento, em JSON: assim quem
automatiza não precisa gravar dados pessoais num arquivo.
"""

from __future__ import annotations

import csv
import html
import json
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path

from core.model_document import document_signatures
from core.model_types import allows_copies, model_type
from features.generator.job import (
    MAX_COPIES_PER_ROW, DataRecord, copies_exceed_limit, parse_copies,
)

MAX_DATA_BYTES = 32 * 1024 * 1024
MAX_DATA_ROWS = 100_000
COPIES_ALIASES = {"cópias", "copias", "copies", "quantidade"}
BLOCK_ALIASES = {"bloco", "block"}
TRUE_VALUES = {"true", "verdadeiro", "sim", "s", "yes", "y", "1", "x", "✓"}
FALSE_VALUES = {"false", "falso", "não", "nao", "n", "no", "0", ""}


class DataFileError(ValueError):
    pass


@dataclass
class ColumnSpec:
    name: str
    kind: str  # "text", "copies", "block" ou "signature"
    signature_id: str | None = None

    def as_dict(self) -> dict:
        result = {"name": self.name, "kind": self.kind}
        if self.signature_id:
            result["signature_id"] = self.signature_id
        return result


def model_columns(document: dict) -> list[ColumnSpec]:
    """Mesma ordem de colunas da planilha da janela principal."""
    # Como na planilha: Cópias só nos cartões. Textos longos e organogramas
    # saem uma vez.
    columns = [ColumnSpec("Cópias", "copies")] if allows_copies(model_type(document)) else []
    for number, signature in enumerate(document_signatures(document), start=1):
        label = str(signature.get("custom_name") or "").strip() or f"Assinatura {number}"
        columns.append(ColumnSpec(label, "signature", signature.get("signature_id")))
    if document.get("organogram") is not None:
        columns.append(ColumnSpec("Bloco", "block"))
    columns.extend(ColumnSpec(name, "text") for name in document.get("placeholders", []))
    return columns


@dataclass
class LoadedData:
    records: list[DataRecord]
    warnings: list[str] = field(default_factory=list)
    columns_used: list[str] = field(default_factory=list)
    missing_columns: list[str] = field(default_factory=list)
    ignored_columns: list[str] = field(default_factory=list)


def _rich(value: str) -> str:
    """Texto simples como a planilha recebe uma colagem sem formatação."""
    escaped = html.escape(value, quote=False).replace("\n", "<br>")
    if "&" in escaped and "<" not in escaped:
        return "<span>" + escaped + "</span>"
    return escaped


def _read_text(path: Path) -> str:
    size = path.stat().st_size
    if size > MAX_DATA_BYTES:
        raise DataFileError(f"Arquivo de dados muito grande ({size} bytes; limite {MAX_DATA_BYTES}).")
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DataFileError("Não foi possível decodificar o arquivo; salve-o em UTF-8.")


def _rows_from_delimited(text: str, delimiter: str | None) -> tuple[list[str], list[list[str]]]:
    if delimiter is None:
        sample = text[:8192]
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
        except csv.Error:
            delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.reader(StringIO(text, newline=""), delimiter=delimiter)
    rows = [row for row in reader]
    if not rows:
        raise DataFileError("O arquivo de dados está vazio.")
    header, body = rows[0], rows[1:]
    while body and not any(cell.strip() for cell in body[-1]):
        body.pop()
    return [cell.strip() for cell in header], body


def _rows_from_json(text: str) -> tuple[list[str], list[list[str]]]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise DataFileError(f"JSON inválido: {error}") from error
    if isinstance(data, dict):
        data = data.get("linhas", data.get("rows"))
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise DataFileError('O JSON deve ser uma lista de objetos, ou {"linhas": [...]}.')
    header: list[str] = []
    for item in data:
        for key in item:
            if str(key) not in header:
                header.append(str(key))

    def text_value(value):
        if value is None:
            return ""
        if isinstance(value, bool):
            return "TRUE" if value else "FALSE"
        return str(value)

    body = [[text_value(item.get(key)) for key in header] for item in data]
    return header, body


def read_table(path: str | Path) -> tuple[list[str], list[list[str]]]:
    if isinstance(path, str) and path.lstrip()[:1] in ("[", "{"):
        header, body = _rows_from_json(path)
        if len(body) > MAX_DATA_ROWS:
            raise DataFileError(f"Os dados têm {len(body)} linhas; o limite é {MAX_DATA_ROWS}.")
        return header, body
    path = Path(path).expanduser()
    if not path.is_file():
        raise DataFileError(f"Arquivo de dados não encontrado: {path}")
    text = _read_text(path)
    suffix = path.suffix.lower()
    if suffix == ".json":
        header, body = _rows_from_json(text)
    elif suffix in (".tsv", ".tab"):
        header, body = _rows_from_delimited(text, "\t")
    else:
        header, body = _rows_from_delimited(text, None)
    if len(body) > MAX_DATA_ROWS:
        raise DataFileError(f"O arquivo tem {len(body)} linhas; o limite é {MAX_DATA_ROWS}.")
    return header, body


def _parse_bool(value: str, column: str, row_number: int) -> bool:
    normalized = value.strip().casefold()
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    raise DataFileError(
        f"Linha {row_number}, coluna '{column}': use TRUE ou FALSE para assinaturas (recebido '{value}')."
    )


def load_records(path: str | Path, document: dict) -> LoadedData:
    header, body = read_table(path)
    columns = model_columns(document)
    by_name = {column.name.casefold(): column for column in columns}
    for column in columns:
        if column.signature_id:
            by_name.setdefault(column.signature_id.casefold(), column)
    mapping: list[ColumnSpec | None] = []
    warnings: list[str] = []
    used: list[str] = []
    ignored: list[str] = []
    for name in header:
        key = name.casefold()
        column = by_name.get(key)
        if column is None and key in COPIES_ALIASES and allows_copies(model_type(document)):
            column = ColumnSpec("Cópias", "copies")
        if column is None and key in BLOCK_ALIASES and document.get("organogram") is not None:
            column = ColumnSpec("Bloco", "block")
        if column is None:
            warnings.append(f"Coluna '{name}' não existe no modelo e foi ignorada.")
            ignored.append(name)
        else:
            used.append(column.name)
        mapping.append(column)
    missing = [column.name for column in columns
               if column.kind == "text" and column.name not in used]
    if missing:
        warnings.append("Campos do modelo sem coluna nos dados (ficarão vazios): " + ", ".join(missing))

    records = []
    for row_number, row in enumerate(body, start=2):
        record = DataRecord()
        for column, value in zip(mapping, row):
            if column is None:
                continue
            if column.kind == "copies":
                record.copies = parse_copies(value)
                if copies_exceed_limit(value):
                    warnings.append(f"Linha {row_number}: {value.strip()} cópias pedidas; "
                                    f"usado o máximo de {MAX_COPIES_PER_ROW} por linha.")
            elif column.kind == "block":
                record.block = value.strip()
            elif column.kind == "signature":
                visible = _parse_bool(value, column.name, row_number)
                if column.signature_id:
                    if record.signature_visibility is None:
                        record.signature_visibility = {}
                    record.signature_visibility[column.signature_id] = visible
                else:
                    record.use_signature = visible
            else:
                plain = value.strip()
                record.values_plain[column.name] = plain
                record.values_rich[column.name] = _rich(plain)
        # Assinaturas sem coluna seguem o padrão da planilha: marcadas.
        for column in columns:
            if column.kind == "signature" and column.signature_id:
                if record.signature_visibility is None:
                    record.signature_visibility = {}
                record.signature_visibility.setdefault(column.signature_id, True)
        records.append(record)
    return LoadedData(records, warnings, used, missing, ignored)
