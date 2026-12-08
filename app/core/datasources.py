"""Sources de données.

Une seule implémentation en démo : JsonSource. Les connecteurs de production
(annuaire, entrepôt de données, agenda…) ne sont pas codés : ils sont seulement
décrits dans les popups « Source des données » via SOURCE_SCREENS.
"""
import json
from pathlib import Path
from typing import Any, Protocol


class DataSource(Protocol):
    def load(self, name: str) -> Any: ...


class JsonSource:
    def __init__(self, root: Path):
        self.root = root

    def load(self, name: str) -> Any:
        return json.loads((self.root / f"{name}.json").read_text(encoding="utf-8"))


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
