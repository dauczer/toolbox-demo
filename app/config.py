"""Réglages de l'application. Tout ce qui change d'un client à l'autre vit ici."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = BASE_DIR / "app"
DATA_DIR = BASE_DIR / "data"

PRODUCT_NAME = "Toolbox"
COMPANY_NAME = "Acme Bâtiment"
COMPANY_CITY = "Lyon"
ALLOWED_DOMAIN = "acme.example"
CONTACT_EMAIL = "contact@toolbox.example"

# groups | individual | both — choix par client (voir SPEC §6)
ASSIGNMENT_MODE = os.getenv("TOOLBOX_ASSIGNMENT_MODE", "both")

SECRET_KEY = os.getenv("TOOLBOX_SECRET_KEY", "demo-secret-change-me")

LANGS = ("fr", "en")
DEFAULT_LANG = "fr"

# Comptes proposés en connexion rapide et dans « Voir en tant que »
DEMO_ACCOUNT_IDS = ("claire.martin", "karim.benali", "julie.robert")
