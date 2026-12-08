"""Collecte de documents auprès de tiers : statuts, relances, dépôts, validations.

Le haut du fichier est fait de fonctions pures (testées) ; le bas agit sur l'état en mémoire.
Les dates des données de démo sont relatives (« déposé il y a 5 mois ») et converties au chargement.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from typing import TYPE_CHECKING

from itsdangerous import BadSignature, URLSafeSerializer

from app import config
from app.core import clock, outbox
from app.core.clock import add_months

if TYPE_CHECKING:
    from app.core.store import Store

EXPIRING_SOON_DAYS = 30  # en dessous : orange
SEED_LOOKBACK_DAYS = 60  # historique rejoué au chargement (relances déjà parties)
FORMATS = {  # extension → (type MIME, premiers octets attendus)
    "pdf": ("application/pdf", (b"%PDF",)),
    "jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    "png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
}
STATUS_OF_STATE = {
    "missing": "red",
    "expired": "red",
    "rejected": "red",
    "expiring": "orange",
    "pending": "orange",
    "valid": "green",
}
STATUS_ORDER = {"red": 0, "orange": 1, "green": 2}


class CollectError(Exception):
    """Refus métier. `code` : clé i18n collect.error.<code>."""

    def __init__(self, code: str, **params):
        super().__init__(code)
        self.code = code
        self.params = params


# --- fonctions pures --------------------------------------------------------

def as_of(submission: dict, day: date) -> dict | None:
    """Le dépôt tel qu'il était à la date `day` (None s'il n'existait pas encore)."""
    if submission["submitted_on"] > day:
        return None
    reviewed = submission.get("reviewed_on")
    if submission["status"] != "pending" and reviewed and reviewed > day:
        return {**submission, "status": "pending"}
    return submission


def document_state(submissions: list[dict], today: date) -> dict:
    """État d'un document exigé, d'après les dépôts de ce type pour ce tiers.

    missing (jamais fourni) · pending (à valider) · valid · expiring (moins de 30 jours) ·
    expired · rejected (refusé sans nouveau dépôt). Un document est valable jusqu'à sa date
    d'expiration incluse.
    """
    subs = sorted(submissions, key=lambda s: (s["submitted_on"], s["id"]), reverse=True)
    latest = subs[0] if subs else None
    accepted = next((s for s in subs if s["status"] == "accepted"), None)
    valid = accepted if accepted and (accepted["expires_on"] is None or accepted["expires_on"] >= today) else None

    if latest and latest["status"] == "pending":
        state = "pending"
    elif valid:
        soon = valid["expires_on"] and (valid["expires_on"] - today).days < EXPIRING_SOON_DAYS
        state = "expiring" if soon else "valid"
    elif latest and latest["status"] == "rejected":
        state = "rejected"
    elif accepted:
        state = "expired"
    else:
        state = "missing"

    expires_on = (valid or accepted or {}).get("expires_on")
    return {
        "state": state,
        "latest": latest,
        "valid": valid,
        "accepted": accepted,
        "expires_on": expires_on,
        "days_left": (expires_on - today).days if expires_on else None,
    }


def third_party_status(states: list[str]) -> str:
    """rouge si un document manque, est expiré ou refusé ; orange si l'un expire bientôt ou attend
    une validation ; vert sinon."""
    colors = {STATUS_OF_STATE[s] for s in states}
    if "red" in colors:
        return "red"
    if "orange" in colors:
        return "orange"
    return "green"


def reminders_due(third_party: dict, docs: dict[str, dict], rules: dict, today: date, sent: set) -> dict:
    """Relances dues à la date `today`, sans doublon (`sent` : clés déjà envoyées).

    Renvoie {"missing": [...], "expiry": [...], "alert": [...]}, chaque élément étant
    (doc_type_id, seuil, clés à marquer). En rattrapage (plusieurs seuils atteints d'un coup),
    seul le plus récent part ; les précédents sont marqués comme faits.
    """
    due = {"missing": [], "expiry": [], "alert": []}
    tp = third_party["id"]
    for doc_id, doc in docs.items():
        state = doc["state"]
        if state in ("missing", "rejected", "expired"):
            anchor = {
                "missing": third_party["invited_on"],
                "rejected": doc["latest"] and doc["latest"].get("reviewed_on"),
                "expired": doc["expires_on"] and doc["expires_on"] + timedelta(days=1),
            }[state] or third_party["invited_on"]
            reached = sorted(n for n in rules["missing_after_days"] if today >= anchor + timedelta(days=n))
            keys = [(tp, doc_id, "missing", anchor.isoformat(), n) for n in reached]
            if reached and keys[-1] not in sent:
                due["missing"].append((doc_id, reached[-1], keys))
            if state == "expired" and rules.get("alert_on_expiry"):
                key = (tp, doc_id, "alert", doc["expires_on"].isoformat())
                if key not in sent:
                    due["alert"].append((doc_id, None, [key]))
        elif state in ("valid", "expiring") and doc["expires_on"]:
            expires = doc["expires_on"]
            reached = sorted((n for n in rules["expiry_before_days"] if today >= expires - timedelta(days=n)), reverse=True)
            keys = [(tp, doc_id, "expiry", expires.isoformat(), n) for n in reached]
            if reached and keys[-1] not in sent:
                due["expiry"].append((doc_id, reached[-1], keys))
    return due


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "tiers"


def is_valid_siret(siret: str) -> bool:
    """14 chiffres et clé de Luhn correcte."""
    if not re.fullmatch(r"\d{14}", siret):
        return False
    total = 0
    for i, char in enumerate(siret):
        digit = int(char) * (2 if i % 2 == 0 else 1)
        total += digit - 9 if digit > 9 else digit
    return total % 10 == 0


def check_upload(filename: str, content: bytes, formats: list[str]) -> dict:
    """Vérifie un fichier déposé (taille, extension, contenu). Renvoie ses métadonnées."""
    if not content:
        raise CollectError("empty_file")
    if len(content) > config.MAX_UPLOAD_BYTES:
        raise CollectError("too_big", max=config.MAX_UPLOAD_BYTES // (1024 * 1024))
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
    ext = "jpg" if ext == "jpeg" else ext
    if ext not in formats or ext not in FORMATS:
        raise CollectError("bad_format", formats=", ".join(f.upper() for f in formats))
    mime, signatures = FORMATS[ext]
    if not content.startswith(signatures):
        raise CollectError("bad_content")
    safe_name = re.sub(r"[^\w.\- ]+", "_", filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1])[:80]
    return {"name": safe_name, "size": len(content), "content_type": mime, "data": content}


def check_expiry(doc_type: dict, raw: str, today: date) -> date | None:
    """Date d'expiration saisie par le tiers : obligatoire si le type en a une, dans le futur, plausible."""
    if doc_type["validity_months"] is None:
        return None
    if not raw:
        raise CollectError("expiry_required")
    try:
        value = date.fromisoformat(raw)
    except ValueError:
        raise CollectError("expiry_invalid")
    if value < today:
        raise CollectError("expiry_past")
    if value > add_months(today, doc_type["validity_months"] + 1):
        raise CollectError("expiry_too_far", months=doc_type["validity_months"])
    return value


# --- jetons du portail externe ----------------------------------------------

def _serializer() -> URLSafeSerializer:
    return URLSafeSerializer(config.SECRET_KEY, salt="collect-portal")


def portal_token(third_party_id: str) -> str:
    """Jeton signé qui identifie un tiers dans l'adresse de son portail. En production : avec une
    date d'expiration et une liste de révocation."""
    return _serializer().dumps({"tp": third_party_id})


def portal_url(third_party_id: str) -> str:
    return f"{config.BASE_URL}/p/{portal_token(third_party_id)}"


def third_party_from_token(store: Store, token: str) -> dict | None:
    try:
        payload = _serializer().loads(token)
    except BadSignature:
        return None
    tp = get_third_party(store, payload.get("tp") if isinstance(payload, dict) else None)
    return tp if tp and tp["active"] else None


# --- chargement --------------------------------------------------------------

def load(store: Store, today: date) -> None:
    """Crochet on_reset : données de la collecte, dates converties, historique rejoué."""
    days = lambda n: today - timedelta(days=n) if n is not None else None  # noqa: E731

    store.doc_types = store.load("collect/document_types")
    store.profiles = store.load("collect/profiles")
    store.reminder_rules = store.load("collect/reminders")
    store.third_parties = []
    for raw in store.load("collect/third_parties"):
        raw["invited_on"] = days(raw.pop("invited_days_ago"))
        store.third_parties.append(raw)
    store.submissions = []
    store.submission_seq = 0
    for raw in store.load("collect/submissions"):
        store.submission_seq += 1
        expires = raw.pop("expires_in_days")
        store.submissions.append(
            {
                "id": store.submission_seq,
                "third_party_id": raw["third_party_id"],
                "document_type_id": raw["document_type_id"],
                "submitted_on": days(raw["submitted_days_ago"]),
                "expires_on": today + timedelta(days=expires) if expires is not None else None,
                "status": raw["status"],
                "reviewed_on": days(raw.get("reviewed_days_ago")),
                "reviewer_id": raw.get("reviewer_id"),
                "reason": raw.get("reason"),
                "file": {"name": raw["file_name"], "size": None, "content_type": "application/pdf", "data": None},
                "by_portal": True,
            }
        )
    store.collect_events = []
    store.collect_sent = set()
    store.sample_pdfs = {}

    # Historique : invitations, dépôts, validations, puis relances rejouées jour par jour.
    for tp in store.third_parties:
        recent = (today - tp["invited_on"]).days <= SEED_LOOKBACK_DAYS
        if recent and store.reminder_rules.get("invitation"):
            send_invitation(store, tp, tp["invited_on"])
        else:
            _event(store, tp["id"], tp["invited_on"], "invited")
    for sub in store.submissions:
        _event(store, sub["third_party_id"], sub["submitted_on"], "submitted", doc=sub["document_type_id"], sub=sub["id"])
        if sub["status"] != "pending":
            _event(store, sub["third_party_id"], sub["reviewed_on"], sub["status"], doc=sub["document_type_id"],
                   sub=sub["id"], actor=sub["reviewer_id"], reason=sub["reason"])
    # Ce qui était déjà dû au début de la fenêtre est réputé envoyé avant : pas de rafale le premier jour.
    start = today - timedelta(days=SEED_LOOKBACK_DAYS)
    for tp in store.third_parties:
        if tp["active"] and tp["invited_on"] <= start:
            due = reminders_due(tp, documents_of(store, tp, start), store.reminder_rules, start, store.collect_sent)
            for items in due.values():
                for _, _, keys in items:
                    store.collect_sent.update(keys)
    for n in range(SEED_LOOKBACK_DAYS - 1, -1, -1):
        run_reminders(store, today - timedelta(days=n))


# --- lectures ----------------------------------------------------------------

def get_third_party(store: Store, tp_id: str | None) -> dict | None:
    return next((tp for tp in store.third_parties if tp["id"] == tp_id), None)


def get_doc_type(store: Store, doc_id: str) -> dict | None:
    return next((d for d in store.doc_types if d["id"] == doc_id), None)


def get_profile(store: Store, profile_id: str) -> dict | None:
    return next((p for p in store.profiles if p["id"] == profile_id), None)


def get_submission(store: Store, sub_id: int) -> dict | None:
    return next((s for s in store.submissions if s["id"] == sub_id), None)


def required_types(store: Store, tp: dict) -> list[dict]:
    profile = get_profile(store, tp["profile_id"])
    ids = profile["document_type_ids"] if profile else []
    return [d for d in store.doc_types if d["id"] in ids]


def documents_of(store: Store, tp: dict, today: date) -> dict[str, dict]:
    """{doc_type_id: état} pour les documents exigés d'un tiers, à la date `today`."""
    docs = {}
    for doc_type in required_types(store, tp):
        subs = [
            snapshot
            for s in store.submissions
            if s["third_party_id"] == tp["id"] and s["document_type_id"] == doc_type["id"]
            and (snapshot := as_of(s, today))
        ]
        docs[doc_type["id"]] = {**document_state(subs, today), "type": doc_type}
    return docs


def overview(store: Store, today: date) -> dict:
    """Tableau de bord : une ligne par tiers actif, triée du plus urgent au plus serein, et les compteurs."""
    rows = []
    for tp in store.third_parties:
        if not tp["active"]:
            continue
        docs = documents_of(store, tp, today)
        status = third_party_status([d["state"] for d in docs.values()])
        rows.append({"tp": tp, "docs": docs, "status": status, "profile": get_profile(store, tp["profile_id"])})
    rows.sort(key=lambda r: (STATUS_ORDER[r["status"]], slugify(r["tp"]["name"])))
    counts = {color: sum(1 for r in rows if r["status"] == color) for color in STATUS_ORDER}
    return {"rows": rows, "counts": counts, "pending": len(pending_submissions(store))}


def pending_submissions(store: Store) -> list[dict]:
    active = {tp["id"] for tp in store.third_parties if tp["active"]}
    subs = [s for s in store.submissions if s["status"] == "pending" and s["third_party_id"] in active]
    return sorted(subs, key=lambda s: (s["submitted_on"], s["id"]))


def events_of(store: Store, tp_id: str) -> list[dict]:
    events = [e for e in store.collect_events if e["tp"] == tp_id]
    return sorted(events, key=lambda e: (e["date"], e["seq"]), reverse=True)


def portal_activity(store: Store, user: dict, today: date) -> list[dict]:
    """Bandeau d'activité du portail."""
    week_ago = today - timedelta(days=7)
    received = sum(1 for s in store.submissions if week_ago < s["submitted_on"] <= today)
    reminders = sum(1 for e in store.outbox if e["audience"] == "third_party" and (today - e["sent_on"]).days < 30)
    items = [
        {"icon": "inbox", "tone": "ok", "value": received, "label": "activity.received_week", "url": "/app/collect"},
        {"icon": "bell", "tone": "brand", "value": reminders, "label": "activity.reminders_month", "url": "/app/outbox"},
    ]
    pending = len(pending_submissions(store))
    if pending:
        items.insert(1, {"icon": "hourglass", "tone": "warn", "value": pending, "label": "activity.to_review",
                         "url": "/app/collect/review"})
    return items


# --- écritures ---------------------------------------------------------------

def _event(store: Store, tp_id: str, day: date, kind: str, **data) -> dict:
    event = {"tp": tp_id, "date": day, "kind": kind, "seq": len(store.collect_events), **data}
    store.collect_events.append(event)
    return event


def _recipient(tp: dict) -> list[dict]:
    return [{"name": f"{tp['contact']['name']} · {tp['name']}", "email": tp["contact"]["email"]}]


def send_invitation(store: Store, tp: dict, day: date) -> dict:
    email = outbox.send(
        store,
        to=_recipient(tp),
        subject="collect.email.invitation.subject",
        subject_params={"company": store.identity["logo_text"]},
        template="collect/emails/invitation.html",
        context={"tp_id": tp["id"], "contact": tp["contact"]["name"], "doc_ids": [d["id"] for d in required_types(store, tp)],
                 "link": portal_url(tp["id"])},
        kind="invitation",
        sent_on=day,
        third_party_id=tp["id"],
    )
    _event(store, tp["id"], day, "invited", email=email["id"])
    return email


def _send_reminder(store: Store, tp: dict, kind: str, items: list[tuple], day: date, actor: dict | None = None) -> dict:
    """Une relance groupée par tiers : documents à fournir (kind=reminder|manual) ou qui expirent (expiry)."""
    docs = documents_of(store, tp, day)
    lines = [{"doc": doc_id, "state": docs[doc_id]["state"], "expires_on": docs[doc_id]["expires_on"]} for doc_id, *_ in items]
    email = outbox.send(
        store,
        to=_recipient(tp),
        subject=f"collect.email.{kind}.subject",
        subject_params={"company": store.identity["logo_text"], "n": len(lines)},
        template="collect/emails/reminder.html",
        context={"tp_id": tp["id"], "contact": tp["contact"]["name"], "lines": lines, "reminder_kind": kind,
                 "link": portal_url(tp["id"])},
        kind=kind,
        sent_on=day,
        third_party_id=tp["id"],
    )
    for doc_id, threshold, *_ in items:
        _event(store, tp["id"], day, kind, doc=doc_id, threshold=threshold, email=email["id"],
               actor=actor["id"] if actor else None)
    return email


def run_reminders(store: Store, today: date) -> list[dict]:
    """Tâche quotidienne : envoie les relances dues (sans doublon) et l'alerte interne d'expiration.
    Renvoie les e-mails envoyés."""
    from app.core.permissions import users_with_role  # import tardif : permissions dépend du store

    rules = store.reminder_rules
    sent: list[dict] = []
    alerts: list[tuple[dict, str, date]] = []
    for tp in store.third_parties:
        if not tp["active"] or tp["invited_on"] > today:
            continue
        docs = documents_of(store, tp, today)
        due = reminders_due(tp, docs, rules, today, store.collect_sent)
        for kind, email_kind in (("missing", "reminder"), ("expiry", "expiry")):
            if due[kind]:
                sent.append(_send_reminder(store, tp, email_kind, due[kind], today))
                for _, _, keys in due[kind]:
                    store.collect_sent.update(keys)
        for doc_id, _, keys in due["alert"]:
            alerts.append((tp, doc_id, docs[doc_id]["expires_on"]))
            store.collect_sent.update(keys)
    if alerts:
        managers = users_with_role(store, "collect", "manager")
        email = outbox.send(
            store,
            to=[{"name": f"{u['first_name']} {u['last_name']}", "email": u["email"]} for u in managers],
            subject="collect.email.alert.subject",
            subject_params={"n": len(alerts)},
            template="collect/emails/alert.html",
            context={"lines": [{"tp_id": tp["id"], "tp_name": tp["name"], "doc": doc_id, "expires_on": exp} for tp, doc_id, exp in alerts]},
            kind="alert",
            audience="internal",
            sent_on=today,
        )
        for tp, doc_id, _ in alerts:
            _event(store, tp["id"], today, "alert", doc=doc_id, email=email["id"])
        sent.append(email)
    return sent


def remind_now(store: Store, tp: dict, today: date, actor: dict) -> dict | None:
    """« Relancer maintenant » : un e-mail qui liste ce qui manque ou expire bientôt. None si rien à demander."""
    docs = documents_of(store, tp, today)
    items = [(doc_id, None) for doc_id, d in docs.items() if d["state"] in ("missing", "expired", "rejected", "expiring")]
    if not items:
        return None
    return _send_reminder(store, tp, "manual", items, today, actor)


def submit_document(store: Store, tp: dict, doc_type_id: str, file: dict, expires_on: date | None, today: date) -> dict:
    """Dépôt par le portail du tiers : le document passe « à valider »."""
    if doc_type_id not in {d["id"] for d in required_types(store, tp)}:
        raise CollectError("not_requested")
    store.submission_seq += 1
    sub = {
        "id": store.submission_seq,
        "third_party_id": tp["id"],
        "document_type_id": doc_type_id,
        "submitted_on": today,
        "expires_on": expires_on,
        "status": "pending",
        "reviewed_on": None,
        "reviewer_id": None,
        "reason": None,
        "file": file,
        "by_portal": True,
    }
    store.submissions.append(sub)
    _event(store, tp["id"], today, "submitted", doc=doc_type_id, sub=sub["id"])
    return sub


def review(store: Store, sub: dict, decision: str, reviewer: dict, reason: str, today: date) -> dict:
    """Valider ou refuser un dépôt en attente. Un refus prévient le tiers par e-mail, avec le motif."""
    if sub["status"] != "pending":
        raise CollectError("already_reviewed")
    if decision not in ("accepted", "rejected"):
        raise CollectError("invalid")
    reason = reason.strip()
    if decision == "rejected" and not reason:
        raise CollectError("reason_required")
    sub.update(status=decision, reviewed_on=today, reviewer_id=reviewer["id"], reason=reason or None)
    tp = get_third_party(store, sub["third_party_id"])
    _event(store, tp["id"], today, decision, doc=sub["document_type_id"], sub=sub["id"], actor=reviewer["id"], reason=sub["reason"])
    if decision == "rejected":
        outbox.send(
            store,
            to=_recipient(tp),
            subject="collect.email.rejection.subject",
            subject_params={"company": store.identity["logo_text"]},
            template="collect/emails/rejection.html",
            context={"tp_id": tp["id"], "contact": tp["contact"]["name"], "doc": sub["document_type_id"], "reason": reason,
                     "link": portal_url(tp["id"])},
            kind="rejection",
            sent_on=today,
            third_party_id=tp["id"],
        )
    return sub


# --- réglages (manager) ------------------------------------------------------

def save_third_party(store: Store, data: dict, today: date, tp: dict | None = None) -> dict:
    """Ajoute (tp=None, avec invitation) ou modifie un tiers."""
    name = data.get("name", "").strip()
    siret = re.sub(r"\s+", "", data.get("siret", ""))
    contact_name = data.get("contact_name", "").strip()
    contact_email = data.get("contact_email", "").strip().lower()
    profile_id = data.get("profile_id", "")
    if not name or not contact_name:
        raise CollectError("tp_required")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", contact_email):
        raise CollectError("tp_email")
    if not is_valid_siret(siret):
        raise CollectError("tp_siret")
    if get_profile(store, profile_id) is None:
        raise CollectError("invalid")
    values = {"name": name, "siret": siret, "profile_id": profile_id, "city": data.get("city", "").strip(),
              "contact": {"name": contact_name, "email": contact_email}}
    if tp:
        tp.update(values)
        return tp
    base, n = slugify(name), 1
    tp_id = base
    while get_third_party(store, tp_id):
        n += 1
        tp_id = f"{base}-{n}"
    tp = {"id": tp_id, **values, "invited_on": today, "active": True}
    store.third_parties.append(tp)
    if store.reminder_rules.get("invitation"):
        send_invitation(store, tp, today)
    else:
        _event(store, tp["id"], today, "invited")
    return tp


def save_doc_type(store: Store, data: dict, doc_type: dict | None = None) -> dict:
    name_fr, name_en = data.get("name_fr", "").strip(), data.get("name_en", "").strip()
    if not name_fr or not name_en:
        raise CollectError("type_required")
    raw = data.get("validity_months", "").strip()
    if raw:
        try:
            months = int(raw)
        except ValueError:
            raise CollectError("type_validity")
        if not 1 <= months <= 60:
            raise CollectError("type_validity")
    else:
        months = None
    values = {"name": {"fr": name_fr, "en": name_en}, "short": {"fr": name_fr[:14], "en": name_en[:14]}, "validity_months": months}
    if doc_type:
        short = doc_type.get("short", {})
        doc_type.update(values, short=short if doc_type["name"] == values["name"] else values["short"])
        return doc_type
    base, n = slugify(name_fr), 1
    doc_id = base
    while get_doc_type(store, doc_id):
        n += 1
        doc_id = f"{base}-{n}"
    doc_type = {"id": doc_id, **values, "formats": ["pdf", "jpg", "png"]}
    store.doc_types.append(doc_type)
    return doc_type


def toggle_requirement(store: Store, profile: dict, doc_id: str, required: bool) -> None:
    ids = [d for d in profile["document_type_ids"] if d != doc_id]
    if required:
        ids.append(doc_id)
    order = [d["id"] for d in store.doc_types]
    profile["document_type_ids"] = sorted(ids, key=order.index)


def _day_list(raw: str) -> list[int]:
    try:
        values = sorted({int(x) for x in re.split(r"[\s,;]+", raw.strip()) if x})
    except ValueError:
        raise CollectError("rules_days")
    if any(not 1 <= v <= 365 for v in values) or len(values) > 4:
        raise CollectError("rules_days")
    return values


def save_rules(store: Store, data: dict) -> dict:
    rules = {
        "invitation": bool(data.get("invitation")),
        "missing_after_days": _day_list(data.get("missing_after_days", "")),
        "expiry_before_days": sorted(_day_list(data.get("expiry_before_days", "")), reverse=True),
        "alert_on_expiry": bool(data.get("alert_on_expiry")),
    }
    store.reminder_rules.update(rules)
    return store.reminder_rules


# --- fichiers ----------------------------------------------------------------

def sample_expiry(doc_type: dict, today: date) -> date | None:
    """Date de validité inscrite sur un document d'exemple tout neuf."""
    return add_months(today, doc_type["validity_months"]) if doc_type["validity_months"] else None


def sample_html(store: Store, sub: dict | None, lang: str, tp: dict | None = None, doc_type: dict | None = None) -> str:
    """Document d'exemple, clairement marqué comme tel, pour les dépôts du jeu de démo (pas de vrai fichier),
    ou à télécharger depuis le portail du tiers pour essayer un dépôt.
    En HTML pour l'aperçu dans la page, qui s'affiche dans tous les navigateurs."""
    from app.templating import env

    if sub:
        tp = get_third_party(store, sub["third_party_id"])
        doc_type = get_doc_type(store, sub["document_type_id"])
        issued, valid_until = sub["submitted_on"], sub["expires_on"]
    else:
        issued = clock.today()
        valid_until = sample_expiry(doc_type, issued)
    return env.get_template("collect/sample_document.html").render(
        lang=lang, tp=tp, doc_type=doc_type, issued=issued, valid_until=valid_until, identity=store.identity
    )


def sample_pdf(store: Store, sub: dict | None, lang: str, tp: dict | None = None, doc_type: dict | None = None) -> bytes:
    """Le même document d'exemple en PDF (WeasyPrint), gardé en cache."""
    from weasyprint import HTML  # import tardif : l'app démarre même sans les libs système

    key = (sub["id"] if sub else f"sample-{tp and tp['id']}-{doc_type and doc_type['id']}-{clock.today()}", lang)
    if key not in store.sample_pdfs:
        store.sample_pdfs[key] = HTML(string=sample_html(store, sub, lang, tp, doc_type)).write_pdf()
    return store.sample_pdfs[key]
