"""Générateur de rapports : préparation des données, rendu HTML et PDF.

Le même gabarit Jinja sert à l'aperçu dans la page et au PDF (WeasyPrint).
"""
from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from app import config
from app.core.clock import shift_month

if TYPE_CHECKING:
    from app.core.store import Store

HISTORY_MONTHS = 6
CHART_HEIGHT = 130  # px, hauteur de la plus grande barre


def load(store: Store, today: date) -> None:
    """Crochet on_reset : gabarits et activité (dates relatives au mois courant)."""
    store.report_templates = store.load("reports/templates")
    activity = store.load("reports/activity")[0]
    this_month = today.replace(day=1)
    store.agencies = activity["agencies"]
    store.activity = [{**row, "month": shift_month(this_month, -row["months_ago"])} for row in activity["rows"]]
    store.reports_generated = 11  # compteur fictif « rapports générés ce mois-ci »


def portal_activity(store: Store, user: dict, today: date) -> list[dict]:
    return [{"icon": "file-text", "tone": "accent", "value": store.reports_generated,
             "label": "activity.reports_generated", "url": "/app/reports"}]


class ReportError(Exception):
    """`code` : not_found | forbidden | invalid."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def get_template(store: Store, template_id: str) -> dict:
    template = next((tpl for tpl in store.report_templates if tpl["id"] == template_id), None)
    if template is None:
        raise ReportError("not_found")
    return template


def allowed_agencies(store: Store, user: dict, is_editor: bool) -> list[dict]:
    """Un lecteur ne voit que son agence ; un éditeur voit toutes les agences."""
    return [a for a in store.agencies if is_editor or a["id"] == user.get("agency")]


def allowed_employees(store: Store, user: dict, is_editor: bool) -> list[dict]:
    """Un lecteur ne génère que sa propre attestation ; un éditeur celle de tout le monde."""
    if not is_editor:
        return [user]
    return sorted(store.users, key=lambda u: (u["last_name"], u["first_name"]))


def available_months(store: Store) -> list[date]:
    months = sorted({row["month"] for row in store.activity}, reverse=True)
    return months[:-1]  # le plus ancien ne sert qu'à calculer l'évolution


def _evolution(current: float, previous: float | None) -> float | None:
    return (current - previous) / previous * 100 if previous else None


def _monthly_activity(store: Store, params: dict, user: dict, is_editor: bool) -> dict:
    agency = next((a for a in store.agencies if a["id"] == params.get("agency")), None)
    if agency is None:
        raise ReportError("invalid")
    if agency not in allowed_agencies(store, user, is_editor):
        raise ReportError("forbidden")
    try:
        month = date.fromisoformat(f"{params.get('month')}-01")
    except ValueError:
        raise ReportError("invalid")
    if month not in available_months(store):
        raise ReportError("invalid")

    by_month = {row["month"]: row for row in store.activity if row["agency_id"] == agency["id"]}

    def line(m: date) -> dict:
        return {**by_month[m], "selected": m == month}

    current, previous = line(month), by_month.get(shift_month(month, -1))
    history = [line(m) for i in range(HISTORY_MONTHS - 1, -1, -1) if (m := shift_month(month, -i)) in by_month]
    top = max(row["revenue"] for row in history)
    for row in history:
        row["bar"] = round(row["revenue"] / top * CHART_HEIGHT)
    return {
        "agency": agency,
        "month": month,
        "current": current,
        "evolution": {
            key: _evolution(current[key], previous and previous[key])
            for key in ("revenue", "active_sites", "hours")
        },
        "history": history,
        "filename": f"activity-{agency['id']}-{month:%Y-%m}.pdf",
    }


def _employment_certificate(store: Store, params: dict, user: dict, is_editor: bool) -> dict:
    employee = store.user(params.get("employee"))
    if employee is None:
        raise ReportError("invalid")
    if employee not in allowed_employees(store, user, is_editor):
        raise ReportError("forbidden")
    hr = sorted((u for u in store.users if u["department"] == "hr"), key=lambda u: u["hire_date"])
    return {
        "employee": employee,
        "hire_date": date.fromisoformat(employee["hire_date"]),
        "signatory": hr[0] if hr else None,
        "filename": f"certificate-{employee['id']}.pdf",
    }


BUILDERS = {
    "monthly_activity": _monthly_activity,
    "employment_certificate": _employment_certificate,
}


def build_document(store: Store, template_id: str, params: dict, user: dict, is_editor: bool) -> dict:
    """Contexte du gabarit ; lève ReportError si les paramètres sont invalides ou interdits."""
    template = get_template(store, template_id)
    context = BUILDERS[template_id](store, params, user, is_editor)
    return {
        **context,
        "template": template,
        "body_template": f"reports/documents/{template_id}.html",
        "generated_at": datetime.now(),
        "company": config.COMPANY_NAME,
    }


def render_pdf(document: dict) -> bytes:
    from weasyprint import HTML  # import tardif : l'app démarre même sans les libs système

    from app.i18n import get_lang
    from app.templating import env

    html = env.get_template("reports/documents/_layout.html").render(lang=get_lang(), **document)
    return HTML(string=html).write_pdf()
