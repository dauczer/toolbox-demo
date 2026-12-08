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
    # Chargement des données de l'outil dans l'état en mémoire, « module:fonction » appelée avec
    # (store, date de référence) au démarrage et à chaque « Réinitialiser la démo ».
    on_reset: str | None = None
    # Bandeau d'activité du portail, « module:fonction » appelée avec (store, user, today) et qui renvoie
    # des éléments {icon, tone, value, label, url}.
    activity: str | None = None

    @property
    def url(self) -> str:
        return f"/app/{self.id}"


TOOLS: tuple[Tool, ...] = (
    Tool(
        "collect",
        icon="inbox",
        roles=("viewer", "reviewer", "manager"),
        daily_job="app.tools.collect.service:run_reminders",
        on_reset="app.tools.collect.service:load",
        activity="app.tools.collect.service:portal_activity",
    ),
    Tool(
        "reports",
        icon="file-text",
        roles=("viewer", "editor"),
        on_reset="app.tools.reports.service:load",
        activity="app.tools.reports.service:portal_activity",
    ),
    Tool("deadlines", icon="clock", active=False),
    Tool("excel_merge", icon="table", active=False),
    Tool("directory", icon="users", active=False),
)

ACTIVE_TOOLS = tuple(tool for tool in TOOLS if tool.active)
SOON_TOOLS = tuple(tool for tool in TOOLS if not tool.active)


def get_tool(tool_id: str) -> Tool:
    return next(tool for tool in TOOLS if tool.id == tool_id)


def _resolve(path: str):
    module, function = path.split(":")
    return getattr(import_module(module), function)


def run_reset_hooks(store, today: date) -> None:
    """Chaque outil actif charge ses données (appelé par Store.reset)."""
    for tool in ACTIVE_TOOLS:
        if tool.on_reset:
            _resolve(tool.on_reset)(store, today)


def run_daily_jobs(store, days: list[date]) -> list:
    """Joue les tâches quotidiennes des outils actifs, jour après jour. Renvoie tout ce qui a été fait."""
    done = []
    jobs = [_resolve(tool.daily_job) for tool in ACTIVE_TOOLS if tool.daily_job]
    for day in days:
        for job in jobs:
            done.extend(job(store, day))
    return done


def portal_activity(store, user: dict, accesses: dict, today: date) -> list[dict]:
    """Éléments du bandeau d'activité du portail, pour les outils auxquels l'utilisateur a accès."""
    items = []
    for tool in ACTIVE_TOOLS:
        if tool.activity and tool.id in accesses:
            items.extend(_resolve(tool.activity)(store, user, today))
    return items
