"""Générateur de rapports : données, personnalisation, rendu HTML et PDF.

Le même gabarit Jinja sert à l'aperçu dans la page et au PDF (WeasyPrint). La personnalisation
(identité, textes, sections, colonnes) est passée au gabarit : variables CSS et contexte.
"""
from __future__ import annotations

import base64
import binascii
import copy
import re
import secrets
import unicodedata
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from app import config
from app.core import clock
from app.core.clock import shift_month
from app.core.datasources import TableError, read_table
from app.i18n import t

if TYPE_CHECKING:
    from app.core.store import Store

HISTORY_MONTHS = 6
CHART_HEIGHT = 130  # px, hauteur de la plus grande barre
SAMPLES_DIR = config.DATA_DIR / "reports" / "samples"
SAMPLE_FILE = "suivi-chantiers"
MAX_UPLOADS = 30  # fichiers déposés gardés en mémoire
LOGO_MAX_BYTES = 500 * 1024
TEXT_MAX = {"intro": 600, "comment": 800, "purpose": 400}
SWATCHES = ("#c2410c", "#1d4ed8", "#15803d", "#0f766e", "#6d28d9", "#334155")
HEADING_FONTS = {
    "inter": '"Inter", "Helvetica Neue", Arial, sans-serif',
    "serif": '"Instrument Serif", Georgia, serif',
    "grotesk": '"Space Grotesk", "Inter", Arial, sans-serif',
}


class ReportError(Exception):
    """`code` : not_found | forbidden | invalid, ou une erreur de fichier (clé i18n reports.error.<code>)."""

    def __init__(self, code: str, **params):
        super().__init__(code)
        self.code = code
        self.params = params


# --- chargement --------------------------------------------------------------

def load(store: Store, today: date) -> None:
    """Crochet on_reset : gabarits et réglages d'origine, activité (dates relatives au mois courant),
    fichier d'exemple de la synthèse de chantiers."""
    store.report_templates = store.load("reports/templates")
    store.report_settings = {tpl["id"]: default_settings(tpl) for tpl in store.report_templates}
    activity = store.load("reports/activity")[0]
    this_month = today.replace(day=1)
    store.agencies = activity["agencies"]
    store.activity = [{**row, "month": shift_month(this_month, -row["months_ago"])} for row in activity["rows"]]
    store.reports_generated = 11  # compteur fictif « rapports générés ce mois-ci »
    sample = SAMPLES_DIR / f"{SAMPLE_FILE}.xlsx"
    store.report_uploads = {"sample": {"name": sample.name, "sites": parse_sites(sample.name, sample.read_bytes())}}


def portal_activity(store: Store, user: dict, today: date) -> list[dict]:
    return [{"icon": "file-text", "tone": "accent", "value": store.reports_generated,
             "label": "activity.reports_generated", "url": "/app/reports"}]


# --- personnalisation (fonctions pures) --------------------------------------

def default_settings(template: dict) -> dict:
    return {
        "texts": {key: None for key in template["texts"]},
        "sections": copy.deepcopy(template["sections"]),
        "columns": copy.deepcopy(template["columns"]),
    }


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _mix(color: str, other: tuple[int, int, int], weight: float) -> str:
    """`weight` de `color`, le reste de `other` (WeasyPrint ne connaît pas color-mix)."""
    rgb = _hex_to_rgb(color)
    return "#" + "".join(f"{round(c * weight + o * (1 - weight)):02x}" for c, o in zip(rgb, other))


def palette(color: str) -> dict[str, str]:
    white, black = (255, 255, 255), (20, 20, 24)
    return {
        "accent": color,
        "soft": _mix(color, white, 0.10),
        "muted": _mix(color, white, 0.32),
        "strong": _mix(color, black, 0.78),
    }


def doc_style(identity: dict) -> str:
    """Variables CSS du document, posées sur son élément racine (aperçu et PDF)."""
    colors = palette(identity["color"])
    key = identity.get("heading_font") if identity.get("heading_font") in HEADING_FONTS else "inter"
    weight = 400 if key == "serif" else 700  # la serif n'a qu'une graisse : pas de gras simulé
    return (f"--doc-accent: {colors['accent']}; --doc-accent-soft: {colors['soft']}; "
            f"--doc-accent-muted: {colors['muted']}; --doc-accent-strong: {colors['strong']}; "
            f"--doc-heading: {HEADING_FONTS[key]}; --doc-heading-weight: {weight};")


def check_logo(data_url: str) -> str:
    """Logo déposé (data URL PNG ou JPG, 500 Ko max). Renvoie la data URL vérifiée."""
    match = re.fullmatch(r"data:image/(png|jpeg);base64,([A-Za-z0-9+/=]+)", data_url.strip())
    if not match:
        raise ReportError("logo_format")
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except (binascii.Error, ValueError):
        raise ReportError("logo_format")
    signature = b"\x89PNG\r\n\x1a\n" if match.group(1) == "png" else b"\xff\xd8\xff"
    if not raw.startswith(signature):
        raise ReportError("logo_format")
    if len(raw) > LOGO_MAX_BYTES:
        raise ReportError("logo_size", max=LOGO_MAX_BYTES // 1024)
    return data_url.strip()


def settings_from_form(template: dict, form, identity: dict, settings: dict, text_defaults: dict) -> tuple[dict, dict, list]:
    """Réglages proposés par le formulaire de personnalisation. Les valeurs invalides sont ignorées
    (on garde l'existant) ; renvoie (identité, réglages, erreurs [(code, params)])."""
    identity, errors = dict(identity), []
    logo_text = form.get("logo_text", "").strip()[:40]
    if logo_text:
        identity["logo_text"] = logo_text
    color = form.get("color", "").strip().lower()
    if re.fullmatch(r"#[0-9a-f]{6}", color):
        identity["color"] = color
    if form.get("heading_font") in HEADING_FONTS:
        identity["heading_font"] = form.get("heading_font")
    logo = form.get("logo", "")
    if form.get("logo_remove") or not logo:
        identity["logo"] = None
    elif logo != identity.get("logo"):
        try:
            identity["logo"] = check_logo(logo)
        except ReportError as exc:
            errors.append((exc.code, exc.params))

    texts = {}
    for key in template["texts"]:
        value = form.get(f"text_{key}", "").strip()[: TEXT_MAX.get(key, 160)]
        texts[key] = None if not value or value == text_defaults.get(key) else value  # défaut : reste traduit

    known = {s["id"]: s for s in settings["sections"]}
    order = [sid for sid in dict.fromkeys(form.getlist("section_order")) if sid in known]
    order += [sid for sid in known if sid not in order]
    visible = set(form.getlist("section_visible"))
    sections = [{"id": sid, "visible": sid in visible} for sid in order]
    shown_columns = set(form.getlist("column_visible"))
    columns = [{"id": c["id"], "visible": c["id"] in shown_columns} for c in settings["columns"]]
    return identity, {"texts": texts, "sections": sections, "columns": columns}, errors


# --- synthèse de chantiers : lecture d'un fichier déposé ---------------------

# Colonnes attendues : identifiant → (en-têtes acceptés une fois normalisés, obligatoire)
SITE_COLUMNS: dict[str, tuple[tuple[str, ...], bool]] = {
    "site": (("chantier", "site", "projet", "project"), True),
    "client": (("client", "maitredouvrage", "customer"), False),
    "city": (("ville", "commune", "city"), False),
    "manager": (("conducteur", "conducteurdetravaux", "responsable", "manager"), False),
    "status": (("statut", "etat", "status"), True),
    "progress": (("avancement", "progress"), True),
    "budget": (("budget", "budgetht", "budgeteur"), True),
    "spent": (("depense", "depenses", "depenseht", "spent", "cost"), True),
    "end": (("finprevue", "datedefin", "fin", "livraison", "enddate", "end"), False),
}
SITE_STATUSES = {
    "encours": "in_progress", "inprogress": "in_progress",
    "enretard": "late", "retard": "late", "late": "late", "delayed": "late",
    "termine": "done", "livre": "done", "done": "done", "completed": "done", "finished": "done",
    "ademarrer": "not_started", "avenir": "not_started", "notstarted": "not_started", "planned": "not_started",
}
STATUS_ORDER = {"late": 0, "in_progress": 1, "not_started": 2, "done": 3}


def _norm(text: Any) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]+", "", text)


def _number(value: Any) -> float:
    if isinstance(value, bool):
        raise ValueError
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r"[\s  €%]", "", str(value or ""))
    if not text:
        raise ValueError
    if "," in text and "." in text:  # 1.250.000,50 ou 1,250,000.50
        text = text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") else text.replace(",", "")
    return float(text.replace(",", "."))


def _date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):  # numéro de série Excel
        return date(1899, 12, 30) + timedelta(days=int(value))
    text = str(value).strip()
    for pattern, order in ((r"(\d{1,2})/(\d{1,2})/(\d{4})", "dmy"), (r"(\d{4})-(\d{1,2})-(\d{1,2})", "ymd")):
        if m := re.fullmatch(pattern, text):
            a, b, c = (int(x) for x in m.groups())
            return date(c, b, a) if order == "dmy" else date(a, b, c)
    raise ValueError


def expected_columns() -> list[dict]:
    """Pour la documentation de l'écran : colonnes attendues, obligatoires ou non."""
    return [{"id": cid, "required": required} for cid, (_, required) in SITE_COLUMNS.items()]


def parse_sites(filename: str, content: bytes) -> list[dict]:
    """Lit un export de suivi de chantiers (.xlsx ou .csv). Erreurs claires : colonnes manquantes,
    valeur illisible (avec la ligne et la colonne)."""
    try:
        headers, rows = read_table(filename, content)
    except TableError as exc:
        raise ReportError(exc.code, **exc.params)
    index = {}
    for position, header in enumerate(headers):
        key = _norm(header)
        for cid, (aliases, _) in SITE_COLUMNS.items():
            if cid not in index and key in aliases:
                index[cid] = position
    missing = [cid for cid, (_, required) in SITE_COLUMNS.items() if required and cid not in index]
    if missing:
        raise ReportError("missing_columns", columns=missing, found=[h for h in headers if h])

    def cell(row: list, cid: str) -> Any:
        position = index.get(cid)
        return row[position] if position is not None and position < len(row) else None

    sites = []
    for line, row in enumerate(rows, start=2):
        site = str(cell(row, "site") or "").strip()
        if not site:
            continue
        current = "site"
        try:
            current = "status"
            status = SITE_STATUSES[_norm(cell(row, "status"))]
            current = "progress"
            progress = _number(cell(row, "progress"))
            current = "budget"
            budget = _number(cell(row, "budget"))
            current = "spent"
            spent = _number(cell(row, "spent"))
            current = "end"
            end = _date(cell(row, "end"))
        except (KeyError, ValueError, OverflowError):
            raise ReportError("bad_value", line=line, column=current, value=str(cell(row, current) or "")[:40])
        sites.append({
            "site": site[:90],
            "client": str(cell(row, "client") or "").strip()[:60],
            "city": str(cell(row, "city") or "").strip()[:40],
            "manager": str(cell(row, "manager") or "").strip()[:40],
            "status": status, "progress": progress, "budget": budget, "spent": spent, "end": end,
        })
    if not sites:
        raise ReportError("file_empty")
    if all(0 <= s["progress"] <= 1 for s in sites):  # cellules au format pourcentage (0,68 = 68 %)
        for s in sites:
            s["progress"] *= 100
    for s in sites:
        s["progress"] = max(0.0, min(100.0, s["progress"]))
    return sites


def store_upload(store: Store, filename: str, sites: list[dict]) -> str:
    """Garde un fichier lu en mémoire (les plus anciens sont oubliés). Renvoie son identifiant."""
    upload_id = secrets.token_urlsafe(8)
    store.report_uploads[upload_id] = {"name": filename, "sites": sites}
    removable = [key for key in store.report_uploads if key != "sample"]
    for key in removable[:-MAX_UPLOADS]:
        del store.report_uploads[key]
    return upload_id


# --- lectures ----------------------------------------------------------------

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


def sample_params(store: Store, template_id: str, user: dict) -> dict:
    """Paramètres de l'aperçu de personnalisation et des miniatures."""
    if template_id == "monthly_activity":
        agency = user.get("agency") if any(a["id"] == user.get("agency") for a in store.agencies) else store.agencies[0]["id"]
        return {"agency": agency, "month": available_months(store)[0].strftime("%Y-%m")}
    if template_id == "employment_certificate":
        return {"employee": user["id"]}
    return {"upload": "sample"}


# --- constructeurs de documents ----------------------------------------------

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
            for key in ("revenue", "active_sites", "hours", "headcount")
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
    signatory = hr[0] if hr else None
    return {
        "employee": employee,
        "hire_date": date.fromisoformat(employee["hire_date"]),
        "filename": f"certificate-{employee['id']}.pdf",
        "text_defaults": {
            "signatory_name": f"{signatory['first_name']} {signatory['last_name']}" if signatory else "",
            "signatory_role": signatory and signatory["job_title"],
        },
    }


def _site_summary(store: Store, params: dict, user: dict, is_editor: bool) -> dict:
    upload = store.report_uploads.get(params.get("upload", ""))
    if upload is None:
        raise ReportError("invalid")
    sites = sorted(upload["sites"], key=lambda s: (STATUS_ORDER[s["status"]], -s["budget"]))
    budget = sum(s["budget"] for s in sites)
    spent = sum(s["spent"] for s in sites)
    active = [s for s in sites if s["status"] != "done"]
    return {
        "upload": upload,
        "sites": sites,
        "totals": {
            "count": len(sites),
            "active": len(active),
            "late": sum(1 for s in sites if s["status"] == "late"),
            "budget": budget,
            "spent": spent,
            "consumed": spent / budget * 100 if budget else None,
            "progress": sum(s["progress"] for s in active) / len(active) if active else 100.0,
        },
        "chart_sites": sorted(active, key=lambda s: -s["budget"])[:10],
        "filename": "site-summary.pdf",
    }


BUILDERS = {
    "monthly_activity": _monthly_activity,
    "employment_certificate": _employment_certificate,
    "site_summary": _site_summary,
}


def build_document(store: Store, template_id: str, params: dict, user: dict, is_editor: bool,
                   identity: dict | None = None, settings: dict | None = None) -> dict:
    """Contexte du gabarit ; lève ReportError si les paramètres sont invalides ou interdits.
    `identity` et `settings` : réglages proposés (aperçu de personnalisation), sinon ceux enregistrés."""
    template = get_template(store, template_id)
    identity = identity or store.identity
    settings = settings or store.report_settings[template_id]
    context = BUILDERS[template_id](store, params, user, is_editor)
    text_defaults = {key: t(value, company=identity["logo_text"], city=config.COMPANY_CITY)
                     for key, value in template["texts"].items() if value}
    text_defaults.update(context.pop("text_defaults", {}))
    return {
        **context,
        "template": template,
        "body_template": f"reports/documents/{template_id}.html",
        "generated_at": clock.now(),
        "company": identity["logo_text"],
        "identity": identity,
        "doc_style": doc_style(identity),
        "settings": settings,
        "text_defaults": text_defaults,
        "texts": {key: settings["texts"].get(key) or text_defaults.get(key) or "" for key in template["texts"]},
        "sections": [s["id"] for s in settings["sections"] if s["visible"]],
        "columns": [c["id"] for c in settings["columns"] if c["visible"]],
    }


def render_body(document: dict) -> str:
    """Corps du document en HTML (miniatures de la liste des gabarits)."""
    from app.i18n import get_lang
    from app.templating import env

    return env.get_template(document["body_template"]).render(lang=get_lang(), **document)


def render_pdf(store: Store, document: dict) -> bytes:
    from weasyprint import HTML  # import tardif : l'app démarre même sans les libs système

    from app.i18n import get_lang
    from app.templating import env

    html = env.get_template("reports/documents/_layout.html").render(
        lang=get_lang(), fonts_dir=(config.APP_DIR / "static" / "vendor" / "fonts").as_uri(), **document
    )
    store.reports_generated += 1
    return HTML(string=html).write_pdf()
