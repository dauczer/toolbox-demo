"""Liste des outils. Ajouter un outil = un dossier dans app/tools/ + une entrée ici.

Convention : un outil actif `x` fournit app/tools/x/routes.py (un `router` monté
sous /app/x), app/tools/x/templates/ (chargés sous le préfixe « x/ ») et ses
textes dans l'i18n (tools.x.name, tools.x.desc, roles.x.<role>).
"""
from dataclasses import dataclass
from datetime import date
from importlib import import_module


@dataclass(frozen=True)
class Tool:
    id: str
    icon: str
    roles: tuple[str, ...] = ()  # du plus faible au plus fort
    active: bool = True  # False = tuile « Bientôt »
    # Tâche quotidienne facultative, « module:fonction » appelée avec (store, jour) et qui renvoie
    # la liste de ce qu'elle a fait. En production : un cron. En démo : le bouton « Avancer de 30 jours ».
    daily_job: str | None = None

    @property
    def url(self) -> str:
        return f"/app/{self.id}"


TOOLS: tuple[Tool, ...] = (
    Tool("reports", icon="file-text", roles=("viewer", "editor")),
    Tool("deadlines", icon="clock", active=False),
    Tool("excel_merge", icon="table", active=False),
    Tool("directory", icon="users", active=False),
)

ACTIVE_TOOLS = tuple(tool for tool in TOOLS if tool.active)
SOON_TOOLS = tuple(tool for tool in TOOLS if not tool.active)


def get_tool(tool_id: str) -> Tool:
    return next(tool for tool in TOOLS if tool.id == tool_id)


def run_daily_jobs(store, days: list[date]) -> list:
    """Joue les tâches quotidiennes des outils actifs, jour après jour. Renvoie tout ce qui a été fait."""
    done = []
    jobs = [tool.daily_job for tool in ACTIVE_TOOLS if tool.daily_job]
    for day in days:
        for job in jobs:
            module, function = job.split(":")
            done.extend(getattr(import_module(module), function)(store, day))
    return done
