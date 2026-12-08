"""Panneau « Guide de la démo » : le scénario du README, étape par étape.

Chaque étape dit quel compte utiliser et où aller. Une étape « check » se coche seule quand l'action est faite
dans l'état de la démo ; une étape « visit » se coche quand on ouvre sa page (côté navigateur, localStorage) ;
une étape « event » se coche sur un événement de la page (ouverture d'une popup « Source »).
"""
from dataclasses import dataclass
from typing import Callable

from app import i18n
from app.core import permissions
from app.core.store import store
from app.tools.collect import service as collect

SAMPLE_TP = "bati-sud"
SAMPLE_DOC = "urssaf"


def _sample_submissions() -> list[dict]:
    return [s for s in store.submissions if s["third_party_id"] == SAMPLE_TP and s["document_type_id"] == SAMPLE_DOC]


@dataclass(frozen=True)
class Step:
    id: str
    user: str | None  # compte à prendre avant d'y aller (None : on garde le compte courant)
    url: Callable[[], str] | None
    check: Callable[[], bool] | None = None  # None : cochée à la visite de l'URL
    new_tab: bool = False
    action: str | None = None  # route POST à appeler au lieu de naviguer


STEPS: tuple[Step, ...] = (
    Step("dashboard", "karim.benali", lambda: "/app/collect"),
    Step("third_party", "karim.benali", lambda: f"/app/collect/third-parties/{SAMPLE_TP}"),
    Step("upload", None, lambda: f"/p/{collect.portal_token(SAMPLE_TP)}",
         check=lambda: any(s["status"] in ("pending", "accepted") for s in _sample_submissions()), new_tab=True),
    Step("validate", "julie.robert", lambda: "/app/collect/review",
         check=lambda: any(s["status"] == "accepted" for s in _sample_submissions())),
    Step("advance", "karim.benali", None, check=lambda: store.clock_offset > 0, action="/app/demo/advance"),
    Step("customize", "karim.benali", lambda: "/app/reports/monthly_activity/customize"),
    Step("admin", "claire.martin", lambda: "/app/admin",
         check=lambda: permissions.assigned_role(store.assignments, "group", "administratif", "collect") == "manager"),
    Step("source", None, None),
    Step("english", None, None, check=lambda: i18n.get_lang() == "en"),
)
STEPS_BY_ID = {step.id: step for step in STEPS}


def guide_steps() -> list[dict]:
    """Étapes prêtes pour le gabarit du panneau."""
    rows = []
    for number, step in enumerate(STEPS, start=1):
        if step.check:
            mode, done = "check", step.check()
        elif step.url:
            mode, done = "visit", False
        else:
            mode, done = "event", False
        rows.append({
            "id": step.id, "number": number, "user": step.user, "mode": mode, "done": done,
            "goto": f"/app/demo/goto/{step.id}" if step.url else None,
            "path": step.url() if step.url and mode == "visit" else None,
            "new_tab": step.new_tab, "action": step.action,
        })
    return rows
