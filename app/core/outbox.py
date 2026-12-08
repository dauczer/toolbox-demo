"""Boîte d'envoi simulée : aucun e-mail ne part, ils sont gardés en mémoire pour être montrés.

Un e-mail garde son gabarit et son contexte : il est rendu à l'affichage, dans la langue de l'écran.
En production, send() passerait le même rendu à un serveur SMTP ou à une API d'envoi.
"""
from datetime import date

from app.core import clock


def send(
    store,
    *,
    to: list[dict],
    subject: str,
    template: str,
    context: dict | None = None,
    subject_params: dict | None = None,
    kind: str = "info",
    audience: str = "third_party",
    sent_on: date | None = None,
    third_party_id: str | None = None,
) -> dict:
    """Ajoute un e-mail à la boîte d'envoi. `to` : [{"name", "email"}] ; `subject` : clé i18n ;
    `audience` : third_party (un tiers) ou internal (un collègue)."""
    store.outbox_seq += 1
    email = {
        "id": store.outbox_seq,
        "to": to,
        "subject": subject,
        "subject_params": subject_params or {},
        "template": template,
        "context": context or {},
        "kind": kind,
        "audience": audience,
        "sent_on": sent_on or clock.today(),
        "third_party_id": third_party_id,
    }
    store.outbox.append(email)
    return email


def emails(store) -> list[dict]:
    """Du plus récent au plus ancien."""
    return sorted(store.outbox, key=lambda e: (e["sent_on"], e["id"]), reverse=True)


def get(store, email_id: int) -> dict | None:
    return next((e for e in store.outbox if e["id"] == email_id), None)


def unread_count(store, seen_id: int) -> int:
    return sum(1 for e in store.outbox if e["id"] > seen_id)
