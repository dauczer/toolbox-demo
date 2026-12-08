"""État en mémoire, chargé depuis data/. On n'écrit jamais dans les JSON."""
import copy
from datetime import date

from app import config
from app.core.clock import base_today
from app.core.datasources import DataSource, JsonSource


def shift_month(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


class Store:
    def __init__(self, source: DataSource):
        self.source = source
        self.generation = 0
        self.reset()

    def load(self, name: str):
        return copy.deepcopy(self.source.load(name))

    def reset(self, today: date | None = None) -> None:
        """Repart des fichiers de data/ : horloge à zéro, boîte d'envoi vide, réglages d'origine."""
        today = today or base_today()
        self.generation += 1
        self.clock_offset = 0
        self.outbox: list[dict] = []
        self.outbox_seq = 0

        self.users: list[dict] = self.load("users")
        self.groups: list[dict] = self.load("groups")
        self.assignments: list[dict] = self.load("assignments")
        reports = self.load("reports/templates")
        self.identity: dict = reports["identity"]
        self.report_templates: list[dict] = reports["templates"]

        # Dates relatives → dates réelles, pour que la démo ait toujours l'air vivante.
        this_month = today.replace(day=1)
        activity = self.load("reports/activity")[0]
        self.agencies: list[dict] = activity["agencies"]
        self.activity: list[dict] = [
            {**row, "month": shift_month(this_month, -row["months_ago"])} for row in activity["rows"]
        ]
        # Point de départ du compteur « non lus » de la boîte d'envoi (les e-mails du jeu de démo sont lus).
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
