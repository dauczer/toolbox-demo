"""Réglages de l'application. Tout ce qui change d'un client à l'autre vit ici."""
import os
from datetime import date
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = BASE_DIR / "app"
DATA_DIR = BASE_DIR / "data"

PRODUCT_NAME = "Toolbox"
COMPANY_NAME = "Acme Bâtiment"
COMPANY_CITY = "Lyon"
ALLOWED_DOMAIN = "acme.example"
CONTACT_EMAIL = "contact@toolbox.example"
# Adresse publique de l'application, pour les liens des e-mails (vide en démo : liens relatifs)
BASE_URL = os.getenv("TOOLBOX_BASE_URL", "").rstrip("/")
SENDER_EMAIL = "documents@acme.example"  # adresse d'envoi des e-mails aux tiers

# groups | individual | both — choix par client (voir SPEC §6)
ASSIGNMENT_MODE = os.getenv("TOOLBOX_ASSIGNMENT_MODE", "both")

SECRET_KEY = os.getenv("TOOLBOX_SECRET_KEY", "demo-secret-change-me")

# Date de référence de l'horloge de démo (AAAA-MM-JJ). Vide : la date du jour.
DEMO_TODAY: date | None = date.fromisoformat(os.environ["TOOLBOX_DEMO_TODAY"]) if os.getenv("TOOLBOX_DEMO_TODAY") else None

# Taille maximale d'un fichier déposé (documents des tiers, fichiers de données, logo)
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

LANGS = ("fr", "en")
DEFAULT_LANG = "fr"

# Comptes proposés en connexion rapide et dans « Voir en tant que »
DEMO_ACCOUNT_IDS = ("claire.martin", "karim.benali", "julie.robert")
