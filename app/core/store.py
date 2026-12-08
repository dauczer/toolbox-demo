"""État en mémoire, chargé depuis data/. On n'écrit jamais dans les JSON.

Le socle (comptes, groupes, droits, horloge, boîte d'envoi) est chargé ici ; chaque outil charge
ses propres données via son crochet `on_reset` déclaré dans app/tools/registry.py.
"""
import copy
from datetime import date

from app import config
from app.core.clock import base_today
from app.core.datasources import DataSource, JsonSource


class Store:
    def __init__(self, source: DataSource):
        self.source = source
        self.generation = 0

    def load(self, name: str):
        return copy.deepcopy(self.source.load(name))

    def reset(self, today: date | None = None) -> None:
        """Repart des fichiers de data/ : horloge à zéro, boîte d'envoi vide, réglages d'origine."""
        from app.tools.registry import run_reset_hooks  # import tardif : les outils dépendent du store

        today = today or base_today()
        self.generation += 1
        self.clock_offset = 0
        self.outbox: list[dict] = []
        self.outbox_seq = 0

        self.users: list[dict] = self.load("users")
        self.groups: list[dict] = self.load("groups")
        self.assignments: list[dict] = self.load("assignments")
        # Identité de l'entreprise (logo, couleur, police) : partagée par les e-mails, le portail du tiers
        # et les rapports, qui peuvent la modifier.
        self.identity: dict = self.load("company")["identity"]

        run_reset_hooks(self, today)
        # Point de départ du compteur « non lus » : les e-mails du jeu de démo sont déjà lus.
        self.outbox_baseline = self.outbox_seq

    # --- petits accès ---
    def user(self, user_id: str | None) -> dict | None:
        return next((u for u in self.users if u["id"] == user_id), None)

    def user_by_email(self, email: str) -> dict | None:
        return next((u for u in self.users if u["email"] == email.strip().lower()), None)

    def group(self, group_id: str) -> dict | None:
        return next((g for g in self.groups if g["id"] == group_id), None)

    def demo_accounts(self) -> list[dict]:
        return [u for uid in config.DEMO_ACCOUNT_IDS if (u := self.user(uid))]


store = Store(JsonSource(config.DATA_DIR))
# Premier chargement : dans app/main.py, une fois tous les modules importés (les crochets des outils
# importent les droits, qui importent le store).
