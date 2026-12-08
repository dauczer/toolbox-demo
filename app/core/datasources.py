"""Sources de données.

En démo : JsonSource pour l'état de départ, CsvSource / ExcelSource pour les fichiers déposés.
Les connecteurs de production (annuaire, base de l'outil métier, API…) ne sont pas codés : ils sont
seulement décrits dans les popups « Source des données » via SOURCE_SCREENS.
"""
import csv
import io
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol


class DataSource(Protocol):
    def load(self, name: str) -> Any: ...


class JsonSource:
    def __init__(self, root: Path):
        self.root = root

    def load(self, name: str) -> Any:
        return json.loads((self.root / f"{name}.json").read_text(encoding="utf-8"))


class TableError(Exception):
    """Fichier tabulaire illisible. `code` : file_format | file_unreadable | file_empty | too_many_rows."""

    def __init__(self, code: str, **params):
        super().__init__(code)
        self.code = code
        self.params = params


MAX_TABLE_ROWS = 500


class CsvSource:
    """Fichier CSV exporté d'un tableur : séparateur ; ou , détecté, UTF-8 (avec ou sans BOM) ou Windows-1252."""

    def __init__(self, content: bytes):
        self.content = content

    def rows(self) -> list[list[Any]]:
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                text = self.content.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise TableError("file_unreadable")
        sample = text[:4096]
        delimiter = ";" if sample.count(";") >= sample.count(",") else ","
        return [row for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


class ExcelSource:
    """Classeur Excel (.xlsx) : première feuille, valeurs calculées (pas les formules)."""

    def __init__(self, content: bytes):
        self.content = content

    def rows(self) -> list[list[Any]]:
        from openpyxl import load_workbook

        try:
            workbook = load_workbook(io.BytesIO(self.content), read_only=True, data_only=True)
        except Exception:  # fichier corrompu ou pas un vrai .xlsx
            raise TableError("file_unreadable")
        sheet = workbook.worksheets[0]
        rows = [[_cell(value) for value in row] for row in sheet.iter_rows(values_only=True)]
        workbook.close()
        return rows


def _cell(value: Any) -> Any:
    return value.date() if isinstance(value, datetime) else value


def read_table(filename: str, content: bytes) -> tuple[list[str], list[list[Any]]]:
    """En-têtes et lignes d'un fichier déposé (.xlsx ou .csv). Lignes vides ignorées."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "xlsx" and content.startswith(b"PK"):
        source = ExcelSource(content)
    elif ext == "csv":
        source = CsvSource(content)
    else:
        raise TableError("file_format")
    rows = [row for row in source.rows() if any(str(v).strip() for v in row if v is not None)]
    if len(rows) < 2:
        raise TableError("file_empty")
    if len(rows) - 1 > MAX_TABLE_ROWS:
        raise TableError("too_many_rows", max=MAX_TABLE_ROWS)
    headers = [str(v).strip() if v is not None else "" for v in rows[0]]
    return headers, rows[1:]


# Écran → connecteurs présentés dans la modale (textes : clés i18n source.*)
SOURCE_SCREENS: dict[str, list[dict]] = {
    "portal": [
        {"id": "google_workspace", "icon": "users"},
        {"id": "entra", "icon": "shield"},
        {"id": "ldap", "icon": "server"},
    ],
    "admin": [
        {"id": "google_workspace", "icon": "users"},
        {"id": "entra", "icon": "shield"},
        {"id": "ldap", "icon": "server"},
    ],
    "collect": [
        {"id": "instance_storage", "icon": "server"},
        {"id": "company_email", "icon": "mail"},
        {"id": "accounting_import", "icon": "table"},
    ],
    "reports": [
        {"id": "sql", "icon": "database"},
        {"id": "warehouse", "icon": "layers"},
        {"id": "files", "icon": "folder"},
        {"id": "rest_api", "icon": "plug"},
    ],
}
