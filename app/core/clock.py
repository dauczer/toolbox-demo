"""Horloge de démo : la date du jour, que l'on peut avancer pour faire passer le temps.

En production, today() est simplement la date du jour ; le décalage n'existe que pour la démo.
"""
from datetime import date, datetime, timedelta

from app import config


def base_today() -> date:
    """Date de référence, sans décalage (TOOLBOX_DEMO_TODAY ou la date réelle)."""
    return config.DEMO_TODAY or date.today()


def offset() -> int:
    from app.core.store import store  # import tardif : le store dépend de base_today()

    return store.clock_offset


def today() -> date:
    return base_today() + timedelta(days=offset())


def now() -> datetime:
    return datetime.combine(today(), datetime.now().time())


def advance(days: int) -> list[date]:
    """Avance l'horloge et renvoie les jours écoulés, du plus ancien au plus récent."""
    from app.core.store import store

    start = today()
    store.clock_offset += days
    return [start + timedelta(days=i) for i in range(1, days + 1)]


def shift_month(day: date, months: int) -> date:
    """Premier jour du mois décalé de `months` mois."""
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def add_months(day: date, months: int) -> date:
    """Même jour, `months` mois plus tard (ramené au dernier jour du mois si besoin)."""
    first = shift_month(day, months)
    following = shift_month(day, months + 1)
    return first.replace(day=min(day.day, (following - timedelta(days=1)).day))
