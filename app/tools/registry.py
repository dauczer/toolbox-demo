"""Liste des outils. Ajouter un outil = un dossier dans app/tools/ + une entrée ici.

Convention : un outil actif `x` fournit app/tools/x/routes.py (un `router` monté
sous /app/x), app/tools/x/templates/ (chargés sous le préfixe « x/ ») et ses
textes dans l'i18n (tools.x.name, tools.x.desc, roles.x.<role>).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    id: str
    icon: str
    roles: tuple[str, ...] = ()  # du plus faible au plus fort
    active: bool = True  # False = tuile « Bientôt »

    @property
    def url(self) -> str:
        return f"/app/{self.id}"


TOOLS: tuple[Tool, ...] = (
    Tool("reports", icon="file-text", roles=("viewer", "editor")),
    Tool("rooms", icon="calendar", roles=("user", "manager")),
    Tool("directory", icon="users", active=False),
    Tool("leave", icon="sun", active=False),
)

ACTIVE_TOOLS = tuple(tool for tool in TOOLS if tool.active)
SOON_TOOLS = tuple(tool for tool in TOOLS if not tool.active)


def get_tool(tool_id: str) -> Tool:
    return next(tool for tool in TOOLS if tool.id == tool_id)
